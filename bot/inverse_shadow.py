#!/usr/bin/env python3
"""Straight vs inverse, side by side. LOG ONLY - this file never places,
changes or cancels an order.

When the bot gets a real paper fill it calls record_fill(), which writes an
"open" row. Once the hold window is over, resolve() replays IBKR 1-minute
bars and scores that same fill both ways:
  straight = the side the bot took
  inverse  = the opposite side, same entry, same stop size, same target R
Both arms use identical rules and costs, so the comparison is fair. Neither
is the bot's actual P&L; that stays in data/bot_journal.csv.

Scoring rules: start with the first full minute after the fill; if one bar
touches both stop and target, count the stop; a gap through the stop fills at
that bar's open; breakeven arms at +1R and applies from the next bar; exit at
the time limit or the block's end, whichever is first; COST per share, round
trip, charged to both.

Rebuild the scoreboard:  python3 bot/inverse_shadow.py --scoreboard
"""
import csv
import os
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_DATA = os.path.join(os.path.dirname(HERE), "data")
LOCAL = os.path.join(HERE, "sb_inverse_journal.csv")
MERGED = os.path.join(REPO_DATA, "inverse_journal.csv")
BOARD = os.path.join(REPO_DATA, "inverse_scoreboard.md")
COST = 0.02          # $ per share, round trip
MAX_PER_RUN = 10     # bar requests per run (IBKR pacing)
COLS = ["fill_utc", "proxy", "window", "status", "straight_side", "qty",
        "entry", "risk", "target_r", "breakeven", "deadline_utc",
        "straight_outcome", "straight_r", "straight_dollars",
        "inverse_outcome", "inverse_r", "inverse_dollars"]


def _iso(t):
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def _append(row):
    new = not os.path.exists(LOCAL)
    with open(LOCAL, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS, lineterminator="\n")
        if new:
            w.writeheader()
        w.writerow(row)


def load(paths=None):
    """{(fill_utc, proxy, window): row}; a closed row replaces its open row."""
    out = {}
    for p in paths or (MERGED, LOCAL):
        if not os.path.exists(p):
            continue
        with open(p, newline="") as f:
            for r in csv.DictReader(f):
                k = (r["fill_utc"], r["proxy"], r["window"])
                if k not in out or r["status"] == "closed":
                    out[k] = r
    return out


def record_fill(m, entry_px, now, block_end=None):
    deadline = now + timedelta(minutes=5 * m["max_hold"])
    if block_end:
        deadline = min(deadline, block_end)
    row = dict.fromkeys(COLS, "")
    row.update({
        "fill_utc": _iso(now), "proxy": m["symbol"], "window": m["window"],
        "status": "open", "straight_side": "long" if m["side"] == "BUY" else "short",
        "qty": m["qty"], "entry": round(entry_px, 4), "risk": round(m["risk"], 4),
        "target_r": m["target_r"], "breakeven": int(bool(m["breakeven"])),
        "deadline_utc": _iso(deadline)})
    _append(row)


def score(bars, side, entry, risk, target_r, breakeven):
    """bars: [(open, high, low, close)] after the fill. Returns (outcome, pts
    per share before costs)."""
    d = 1 if side == "long" else -1
    stop, armed = -risk, False          # in points of profit, our direction
    for o, h, l, c in bars:
        po = d * (o - entry)
        worst = d * ((l if d > 0 else h) - entry)
        best = d * ((h if d > 0 else l) - entry)
        if worst <= stop:
            return ("breakeven" if armed else "stop"), min(stop, po)
        if best >= target_r * risk:
            return "target", target_r * risk
        if breakeven and not armed and best >= risk:
            stop, armed = 0.0, True
    return "time", d * (bars[-1][3] - entry)


def close_row(row, bars):
    entry, risk = float(row["entry"]), float(row["risk"])
    qty, tr = int(float(row["qty"])), float(row["target_r"])
    be = row["breakeven"] == "1"
    out = dict(row, status="closed")
    other = {"long": "short", "short": "long"}[row["straight_side"]]
    for arm, side in (("straight", row["straight_side"]), ("inverse", other)):
        kind, pts = score(bars, side, entry, risk, tr, be)
        pts -= COST
        out[arm + "_outcome"] = kind
        out[arm + "_r"] = round(pts / risk, 2)
        out[arm + "_dollars"] = round(pts * qty, 2)
    return out


def resolve(ib, make_contract, log):
    """Score every open row whose window is over. Reads price history only."""
    now = datetime.now(timezone.utc)
    due = [r for r in load().values() if r["status"] == "open"
           and now >= _parse(r["deadline_utc"]) + timedelta(minutes=2)]
    for r in sorted(due, key=lambda x: x["fill_utc"])[:MAX_PER_RUN]:
        try:
            start = _parse(r["fill_utc"]).replace(second=0) + timedelta(minutes=1)
            end = _parse(r["deadline_utc"])
            c = make_contract(r["proxy"])
            ib.qualifyContracts(c)
            secs = max(int((end - start).total_seconds()) + 120, 300)
            raw = ib.reqHistoricalData(
                c, endDateTime=end + timedelta(minutes=1),
                durationStr=f"{secs} S", barSizeSetting="1 min",
                whatToShow="TRADES", useRTH=False, formatDate=2)
            bars = [(float(b.open), float(b.high), float(b.low), float(b.close))
                    for b in raw if start <= b.date.astimezone(timezone.utc) < end]
            if not bars:
                log(f"inverse log: no bars yet for {r['proxy']} {r['window']} "
                    f"{r['fill_utc']} - will retry next run")
                continue
            done = close_row(r, bars)
            _append(done)
            log(f"INVERSE LOG {r['proxy']} {r['window']}: straight "
                f"{done['straight_r']:+.2f}R ({done['straight_outcome']}) vs inverse "
                f"{done['inverse_r']:+.2f}R ({done['inverse_outcome']})")
        except Exception as e:
            log(f"inverse log: could not score {r['proxy']} {r['fill_utc']}: {e}")


def scoreboard():
    rows = list(load([MERGED]).values())
    closed = sorted((r for r in rows if r["status"] == "closed"),
                    key=lambda r: r["fill_utc"])
    L = ["# Straight vs inverse", "",
         "Simulated scoring of the same paper fills in both directions. "
         "No inverse orders are placed.", "",
         f"Scored: {len(closed)} | waiting: {len(rows) - len(closed)}", "",
         "| | Wins | Total R | Dollars |", "|---|---|---|---|"]
    for arm in ("straight", "inverse"):
        rs = [float(r[arm + "_r"]) for r in closed]
        usd = sum(float(r[arm + "_dollars"]) for r in closed)
        L.append(f"| {arm.title()} | {sum(x > 0 for x in rs)} of {len(rs)} | "
                 f"{sum(rs):+.2f} | {usd:+,.0f} |")
    L += ["", "| Fill (UTC) | Proxy | Window | Bot side | Straight R | Inverse R |",
          "|---|---|---|---|---|---|"]
    for r in reversed(closed):
        L.append(f"| {r['fill_utc'][:16].replace('T', ' ')} | {r['proxy']} | "
                 f"{r['window']} | {r['straight_side']} | "
                 f"{float(r['straight_r']):+.2f} | {float(r['inverse_r']):+.2f} |")
    with open(BOARD, "w") as f:
        f.write("\n".join(L) + "\n")


if __name__ == "__main__":
    if "--scoreboard" in sys.argv:
        if not os.path.exists(MERGED):
            with open(MERGED, "w") as f:
                f.write(",".join(COLS) + "\n")
        scoreboard()
