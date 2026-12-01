#!/usr/bin/env python3
"""
Silver Bullet end-of-day watchdog (2026-12-01).

Runs on GitHub Actions after the close and checks the day's evidence in the
repo itself. It needs no Claude session and no human: on a healthy day it
exits 0 and nobody hears from it; when something is wrong it prints the
problems, writes them to the job summary and exits 1, which marks the
workflow run FAILED - and GitHub emails the repo owner about failed runs.

Checks (NY date = today):
  1. every block (london / morning / afternoon) has a
     "bot: run started (<block>)" commit today  -> a block never launched
  2. data/bot_status.json is from today, connected, outcome success,
     no halt                                     -> gateway / login / breaker
  3. no journal row today is "rejected"          -> IBKR refused an order
  4. no closed trade today lost worse than 1.3R  -> a stop failed to protect
  5. no closed trade today exceeded ~1.5x the
     $1,000 risk budget in dollars               -> sizing / slippage bug
Weekends and NYSE full-day holidays are skipped.
"""
import csv
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BLOCKS = ("london", "morning", "afternoon")
RISK_USD = 1000.0
WORST_R = -1.3              # a stop that "worked" never loses more than this
WORST_USD = -1.5 * RISK_USD

NYSE_HOLIDAYS = {
    "2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25",
    "2026-06-19", "2026-07-03", "2026-09-07", "2026-11-26", "2026-12-25",
    "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26", "2027-05-31",
    "2027-06-18", "2027-07-05", "2027-09-06", "2027-11-25", "2027-12-24",
}


def ny_date(utc_str):
    try:
        t = datetime.strptime(utc_str, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        return t.astimezone(NY).strftime("%Y-%m-%d")
    except Exception:
        return None


def run_started_blocks(today):
    """Blocks with a 'bot: run started (<block>)' commit dated today (NY)."""
    out = subprocess.run(
        ["git", "log", "--format=%aI %s", "--since=2 days ago"],
        cwd=ROOT, capture_output=True, text=True, check=True).stdout
    seen = set()
    for line in out.splitlines():
        if "run started (" not in line:
            continue
        stamp, _, msg = line.partition(" ")
        try:
            day = datetime.fromisoformat(stamp).astimezone(NY).strftime("%Y-%m-%d")
        except ValueError:
            continue
        if day != today:
            continue
        blk = msg.split("run started (", 1)[1].split(")", 1)[0]
        seen.add(blk)
    return seen


def main():
    now_ny = datetime.now(NY)
    today = now_ny.strftime("%Y-%m-%d")
    if now_ny.weekday() >= 5 or today in NYSE_HOLIDAYS:
        print(f"{today}: market closed - nothing to check")
        return 0

    problems = []
    notes = []

    # 1. did every block launch?
    started = run_started_blocks(today)
    for blk in BLOCKS:
        if blk not in started:
            problems.append(f"{blk} block NEVER STARTED today - check cron-job.org "
                            f"and the GitHub Actions page")
    notes.append("blocks started: " + (", ".join(b for b in BLOCKS if b in started) or "none"))

    # 2. last status
    try:
        with open(os.path.join(ROOT, "data", "bot_status.json")) as f:
            st = json.load(f)
    except Exception as e:
        st = None
        problems.append(f"data/bot_status.json unreadable ({e})")
    if st:
        sday = ny_date(st.get("utc", ""))
        if sday != today:
            problems.append(f"bot_status.json is stale (last written {st.get('utc')}) - "
                            f"no run finished today")
        else:
            if st.get("halt"):
                problems.append(f"TRADING HALTED by risk limit: {st['halt']}")
            elif st.get("outcome") == "running":
                age_h = (datetime.now(timezone.utc)
                         - datetime.strptime(st["utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
                         ).total_seconds() / 3600
                if age_h > 7:
                    problems.append(f"a run has been 'running' for {age_h:.1f}h - it died "
                                    f"without writing a result")
            elif st.get("outcome") != "success":
                problems.append(f"last run outcome '{st.get('outcome')}' "
                                f"(block {st.get('block')}, run {st.get('run_id')})")
            elif not st.get("connected"):
                problems.append(f"last run ({st.get('block')}) never connected to IBKR "
                                f"(run {st.get('run_id')})")
        notes.append(f"status: {st.get('block')} {st.get('outcome')} connected={st.get('connected')} "
                     f"equity={st.get('equity')} at {st.get('utc')}")

    # 3-5. today's journal rows
    rows = []
    try:
        with open(os.path.join(ROOT, "data", "bot_journal.csv"), newline="") as f:
            rows = [r for r in csv.DictReader(f) if r.get("date") == today]
    except Exception as e:
        problems.append(f"data/bot_journal.csv unreadable ({e})")
    closed = []
    for r in rows:
        oc = (r.get("outcome") or "").strip()
        tag = f"{r.get('proxy')} {r.get('window')} {r.get('bias')}"
        if oc == "rejected":
            problems.append(f"IBKR REJECTED an order: {tag}")
        if oc in ("stop", "target", "time", "breakeven"):
            try:
                rr = float(r.get("r") or 0)
                usd = float(r.get("dollars") or 0)
            except ValueError:
                continue
            closed.append((tag, oc, rr, usd))
            if rr < WORST_R:
                problems.append(f"STOP FAILURE: {tag} closed {rr:+.2f}R ({usd:+,.0f}$) - "
                                f"a working stop never loses more than {WORST_R}R")
            elif usd < WORST_USD:
                problems.append(f"OVERSIZED LOSS: {tag} lost {usd:+,.0f}$ on a "
                                f"${RISK_USD:,.0f} risk budget")
    if closed:
        tot_r = sum(c[2] for c in closed)
        tot_usd = sum(c[3] for c in closed)
        notes.append(f"trades today: {len(closed)} closed, {tot_r:+.2f}R ({tot_usd:+,.0f}$): "
                     + "; ".join(f"{t} {o} {r:+.2f}R" for t, o, r, _ in closed))
    else:
        notes.append(f"trades today: none closed ({len(rows)} journal rows)")

    # report
    head = f"Silver Bullet watchdog - {today}"
    lines = [head, ""] + [f"- {n}" for n in notes]
    if problems:
        lines += ["", "PROBLEMS:"] + [f"- {p}" for p in problems]
    text = "\n".join(lines)
    print(text)
    summ = os.environ.get("GITHUB_STEP_SUMMARY")
    if summ:
        with open(summ, "a") as f:
            f.write(("## " if problems else "## OK - ") + text.replace("\n", "\n\n") + "\n")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
