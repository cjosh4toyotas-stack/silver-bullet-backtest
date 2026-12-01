#!/usr/bin/env python3
"""
Silver Bullet accumulating backtest pipeline.

Usage:
    python3 update.py --new NEW_BARS.csv --contract NQ202609
    python3 update.py            (re-run backtest on existing data only)

--new      CSV of fresh 5-min bars (columns: timestamp_utc,open,high,low,close,volume)
--contract label of the futures contract the new bars belong to (e.g. NQ202609).
           Data is stored per contract under data/<label>.csv so different
           contract months are never stitched into one price series (avoids
           artificial roll gaps).

Each run: merge new bars (dedupe by timestamp) -> run the mechanical Silver
Bullet rules over the FULL accumulated history of every contract -> dedupe
trades by (day, window) across contracts (prefer the contract with higher
volume that day) -> regenerate results.json, trades.csv, results/equity.svg,
README.md and report.html.

Mechanical rules (fixed since 2026-08-17, do not change without noting it):
windows 3-4AM / 10-11AM / 2-3PM NY; sweep = bar takes out prior 2h extreme and
closes back inside, scanned from 30min before window; first FVG (>=0.5pt,
displacement candle closes in bias direction) with 3rd candle in window after
sweep; limit entry at near gap edge, must fill before window close; stop 1
tick beyond sweep extreme (skip if risk>60pt or stop on wrong side of entry);
target 2R; 2h time exit; same-bar stop+target counts as loss; one trade per
window; $10 round-trip costs; $20/point.
"""
import argparse, csv, json, os, glob
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
TICK = 0.25
POINT_VALUE = 20.0
COST_RT_DOLLARS = 10.0
WINDOWS = [("London 3-4am", 180), ("AM 10-11am", 600), ("PM 2-3pm", 840)]

# Oil-native candidate windows (minutes after NY midnight, 1h each) — CL's
# liquidity events differ from equity indices: Brent/London flow, the NYMEX
# open, the Wednesday 10:30 EIA inventory report, and the 2:30 settlement.
OIL_WINDOWS = [
    ("Brent/London 3-4a", 180),
    ("NYMEX open 9-10a", 540),
    ("EIA 10:30-11:30a", 630),
    ("Midday 12-1p", 720),
    ("Pre-settle 1:30-2:30p", 810),
]
LOOKBACK = 24
PRE_WINDOW_BARS = 6
MAX_HOLD = 24
MAX_STOP_PTS = 60.0
MIN_GAP_PTS = 0.5
RULES_VERSION = "1.1 (2026-08-18)"

# Cross-market configs. NQ keeps its original absolute v1.0 thresholds for
# continuity; other markets use the same thresholds expressed RELATIVE to
# price (NQ's 0.5pt gap ≈ 0.0017% and 60pt stop cap ≈ 0.2% at ~30,000).
MARKETS = {
    "NQ": {"tick": 0.25, "pv": 20.0,
           "min_gap": lambda p: 0.5, "max_stop": lambda p: 60.0},
    "ES": {"tick": 0.25, "pv": 50.0,
           "min_gap": lambda p: max(0.5, p * 1.7e-5),
           "max_stop": lambda p: p * 0.002},
    "CL": {"tick": 0.01, "pv": 1000.0,
           "min_gap": lambda p: max(0.02, p * 1.7e-5),
           "max_stop": lambda p: p * 0.002},
}
MARKETS_INBOX = "/tmp/sb_markets"   # fetch_yahoo.py drops extra-market CSVs here

# "NEW" spec per market — v3, re-selected 2026-09-19 from the full-history
# grid scan (legs = window set + management). v2 (ES London+AM, breakeven)
# FAILED its forward test: -5.4R over 7 trades in the month after selection —
# documented proof of selection bias. v3 carries the same risk; its forward
# record here is the only verdict that counts. CL has no profitable
# configuration in the data, so v3 does not trade CL at all.
NEW_SPECS = {
    "NQ": [{"windows": [("Midday 12-1p", 720)],
            "variant": {"target_r": 1.0, "stop_mode": "sweep"}}],
    "ES": [{"windows": [("NYMEX open 9-10a", 540),
                        ("Pre-settle 1:30-2:30p", 810)],
            "variant": {"target_r": 1.0, "stop_mode": "sweep"}},
           {"windows": [("London 3-4am", 180)],
            "variant": {"target_r": 2.0, "stop_mode": "sweep"}}],
    "CL": [],
}
V3_LABEL = ("NEW v3 (sel. Sep 19) — NQ midday·1R · ES open+pre-settle·1R "
            "& London·2R · CL not traded")

# v4.1 spec as the LIVE BOT trades it (on SPY/QQQ proxies), replayed here on
# the underlying futures so the bot-vs-engine panel compares the SAME
# playbook on both instruments. Each leg carries its own stop_frac
# (max-stop as a fraction of price), matching bot/sb_paper_bot.py LEGS.
V41_SPECS = {
    "ES": [
        {"windows": [("London 3-4am", 180)], "stop_frac": 0.002,
         "variant": {"target_r": 3.0, "stop_mode": "sweep", "max_hold": 24}},
        {"windows": [("Pre-market 8-9a", 480)], "stop_frac": 0.003,
         "variant": {"target_r": 3.0, "stop_mode": "sweep", "max_hold": 24}},
        {"windows": [("NYMEX open 9-10a", 540)], "stop_frac": 0.0015,
         "variant": {"target_r": 3.0, "stop_mode": "sweep", "max_hold": 12,
                     "breakeven": True}},
        {"windows": [("Late-morning 11a-12p", 660)], "stop_frac": 0.003,
         "variant": {"target_r": 2.5, "stop_mode": "sweep", "max_hold": 12,
                     "breakeven": True}},
        {"windows": [("Midday 12-1p", 720)], "stop_frac": 0.002,
         "variant": {"target_r": 2.0, "stop_mode": "gap", "max_hold": 12}},
        {"windows": [("Pre-settle 1:30-2:30p", 810)], "stop_frac": 0.002,
         "variant": {"target_r": 3.0, "stop_mode": "gap", "max_hold": 36}},
    ],
    "NQ": [
        {"windows": [("Midday 12-1p", 720)], "stop_frac": 0.002,
         "variant": {"target_r": 1.0, "stop_mode": "sweep", "max_hold": 24}},
    ],
}

# ---- Walk-forward validation ----
# Every WF_STEP_DAYS, re-select the best specs using ONLY data before the
# selection date (n>=8, positive total & avg R), then score the NEXT period's
# trades. No hindsight anywhere. This is the honest simulation of "keep
# re-optimizing and trading the winner" — the strategy v2 and v3 embody.
WF_STEP_DAYS = 14
WF_MIN_HISTORY_DAYS = 30
WF_MAX_PICKS = 4
WF_SCAN_WINDOWS = [("London 3-4am", 180), ("AM 10-11am", 600),
                   ("PM 2-3pm", 840), ("NYMEX open 9-10a", 540),
                   ("Midday 12-1p", 720), ("Pre-settle 1:30-2:30p", 810)]


def run_walk_forward(market_bars):
    from datetime import date, timedelta as td
    cells = []
    for m, mb in market_bars.items():
        for wname, wmin in WF_SCAN_WINDOWS:
            for tgt in (1.0, 2.0):
                for be in (False, True):
                    if be and tgt == 1.0:
                        continue   # BE arms at +1R = the target; identical cell
                    tr = run_backtest(
                        mb, m, market=m,
                        variant={"target_r": tgt, "stop_mode": "sweep",
                                 "breakeven": be},
                        windows=[(wname, wmin)])
                    if not tr:
                        continue
                    tr.sort(key=lambda t: (t["day"], t["entry_time"]))
                    cells.append({"id": f"{m}·{wname}·{tgt:g}R"
                                        + ("·BE" if be else ""),
                                  "trades": tr})
    all_days = sorted({t["day"] for c in cells for t in c["trades"]})
    if not all_days:
        return {}
    d0 = date.fromisoformat(all_days[0])
    dend = date.fromisoformat(all_days[-1])
    sel = d0 + td(days=WF_MIN_HISTORY_DAYS)
    periods, wf_trades = [], []
    while sel <= dend:
        pe = sel + td(days=WF_STEP_DAYS)
        scored = []
        for c in cells:
            hist = [t for t in c["trades"] if t["day"] < sel.isoformat()]
            if len(hist) >= 8:
                tot = sum(t["r_net"] for t in hist)
                if tot > 0 and tot / len(hist) > 0:
                    scored.append((tot, c["id"], c))
        scored.sort(key=lambda x: (-x[0], x[1]))
        picks = [c for _, _, c in scored[:WF_MAX_PICKS]]
        ptr, seen = [], set()
        for c in picks:   # rank order; never take the same setup twice
            for t in c["trades"]:
                if sel.isoformat() <= t["day"] < pe.isoformat():
                    key = (t["market"], t["day"], t["window"], t["entry_time"])
                    if key not in seen:
                        seen.add(key)
                        ptr.append(t)
        ptr.sort(key=lambda t: (t["day"], t["entry_time"]))
        wf_trades += ptr
        periods.append({"start": sel.isoformat(),
                        "picked": [c["id"] for c in picks],
                        "n": len(ptr),
                        "r": round(sum(t["r_net"] for t in ptr), 2)})
        sel = pe
    cum, curve = 0.0, []
    for t in wf_trades:
        cum += t["r_net"]
        curve.append({"day": t["day"], "cum_r": round(cum, 2)})
    s = lab_stats(wf_trades)
    # slippage stress: doubled round-trip costs (r has no costs; r_net has 1x)
    stress = round(sum(2 * t["r_net"] - t["r"] for t in wf_trades), 2)
    return {"periods": periods, "curve": curve, "summary": s,
            "total_r_double_costs": stress,
            "distinct_specs_picked":
                len({p for per in periods for p in per["picked"]}),
            "step_days": WF_STEP_DAYS, "max_picks": WF_MAX_PICKS}

# ---- System Lab: mechanical variants of the Silver Bullet spec ----
# Every variant runs on every market; scored in cost-adjusted R with an
# in-sample (first 70% of trades) vs out-of-sample (last 30%) split.
VARIANTS = [
    {"id": "t10-sweep", "label": "1R target · stop@sweep",
     "target_r": 1.0, "stop_mode": "sweep"},
    {"id": "t15-sweep", "label": "1.5R target · stop@sweep",
     "target_r": 1.5, "stop_mode": "sweep"},
    {"id": "t20-sweep", "label": "2R target · stop@sweep (base)",
     "target_r": 2.0, "stop_mode": "sweep"},
    {"id": "t30-sweep", "label": "3R target · stop@sweep",
     "target_r": 3.0, "stop_mode": "sweep"},
    {"id": "t10-gap", "label": "1R target · stop@gap edge",
     "target_r": 1.0, "stop_mode": "gap"},
    {"id": "t15-gap", "label": "1.5R target · stop@gap edge",
     "target_r": 1.5, "stop_mode": "gap"},
    {"id": "t20-gap", "label": "2R target · stop@gap edge",
     "target_r": 2.0, "stop_mode": "gap"},
    {"id": "t30-gap", "label": "3R target · stop@gap edge",
     "target_r": 3.0, "stop_mode": "gap"},
    {"id": "fade", "label": "FADE the setup (take opposite side)",
     "target_r": 2.0, "stop_mode": "sweep", "reversed": True},
    {"id": "notime", "label": "2R · no time exit (hold 6.5h)",
     "target_r": 2.0, "stop_mode": "sweep", "max_hold": 78},
    {"id": "be1r", "label": "2R · breakeven stop after +1R",
     "target_r": 2.0, "stop_mode": "sweep", "breakeven": True},
]

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(ROOT, "data")
RESULTS_DIR = os.path.join(ROOT, "results")


# ---------- data handling ----------

def read_bars_csv(path):
    bars = []
    with open(path) as f:
        reader = csv.DictReader(f)
        # data/ also holds non-price CSVs (e.g. the paper bot's trade
        # journal); anything without a timestamp_utc column is not bars.
        if not reader.fieldnames or "timestamp_utc" not in reader.fieldnames:
            return []
        for row in reader:
            ts = row["timestamp_utc"].strip().replace("Z", "+00:00")
            t = datetime.fromisoformat(ts)
            bars.append({
                "utc": t, "ny": t.astimezone(NY),
                "o": float(row["open"]), "h": float(row["high"]),
                "l": float(row["low"]), "c": float(row["close"]),
                "v": int(float(row.get("volume") or 0)),
            })
    return bars


def write_bars_csv(path, bars):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["timestamp_utc", "open", "high", "low", "close", "volume"])
        for b in bars:
            w.writerow([b["utc"].strftime("%Y-%m-%dT%H:%M:%SZ"),
                        b["o"], b["h"], b["l"], b["c"], b["v"]])


def merge_bars(existing, new):
    by_ts = {b["utc"]: b for b in existing}
    added = 0
    for b in new:
        if b["utc"] not in by_ts:
            added += 1
        by_ts[b["utc"]] = b  # newer pull wins (finalizes in-progress bars)
    merged = sorted(by_ts.values(), key=lambda b: b["utc"])
    return merged, added


# ---------- strategy ----------

def find_sweep(bars, i0, i1):
    for i in range(max(i0, LOOKBACK), i1):
        window = bars[i - LOOKBACK:i]
        ref_low = min(b["l"] for b in window)
        ref_high = max(b["h"] for b in window)
        b = bars[i]
        if b["l"] < ref_low and b["c"] > ref_low:
            return i, "bull", b["l"]
        if b["h"] > ref_high and b["c"] < ref_high:
            return i, "bear", b["h"]
    return None


def find_fvg(bars, start, end, bias, min_gap_fn):
    for k in range(max(start, 2), end):
        c1, c2, c3 = bars[k - 2], bars[k - 1], bars[k]
        gap_min = min_gap_fn(c2["c"])
        if bias == "bull" and c3["l"] - c1["h"] >= gap_min and c2["c"] > c2["o"]:
            return k, c1["h"], c3["l"]
        if bias == "bear" and c1["l"] - c3["h"] >= gap_min and c2["c"] < c2["o"]:
            return k, c1["l"], c3["h"]
    return None


def run_backtest(bars, contract, market="NQ", variant=None, windows=None):
    wlist = windows or WINDOWS
    cfg = MARKETS.get(market, MARKETS["NQ"])
    tick, pv = cfg["tick"], cfg["pv"]
    v = variant or {}
    target_r = v.get("target_r", 2.0)
    stop_mode = v.get("stop_mode", "sweep")
    rev = v.get("reversed", False)
    max_hold = v.get("max_hold", MAX_HOLD)
    breakeven = v.get("breakeven", False)
    cost_pts = COST_RT_DOLLARS / pv
    trades = []
    n = len(bars)
    days = sorted({b["ny"].date() for b in bars})
    for day in days:
        for wname, wmin in wlist:
            wopen = (datetime(day.year, day.month, day.day, tzinfo=NY)
                     + timedelta(minutes=wmin))
            wclose = wopen + timedelta(hours=1)
            scan_start = wopen - timedelta(minutes=30)
            idx = [i for i, b in enumerate(bars) if scan_start <= b["ny"] < wclose]
            if not idx:
                continue
            i0, i1 = idx[0], idx[-1] + 1
            win_idx = [i for i in idx if bars[i]["ny"] >= wopen]
            if len(win_idx) < 4:
                continue
            sw = find_sweep(bars, i0, i1)
            if not sw:
                continue
            si, bias, sweep_ext = sw
            fvg = find_fvg(bars, max(si + 1, win_idx[0]), i1, bias,
                           cfg["min_gap"])
            if not fvg:
                continue
            fi, gfar, gnear = fvg
            entry = gnear
            if stop_mode == "gap":
                stop = gfar - tick if bias == "bull" else gfar + tick
            else:
                stop = sweep_ext - tick if bias == "bull" else sweep_ext + tick
            if bias == "bull" and stop >= entry:
                continue
            if bias == "bear" and stop <= entry:
                continue
            risk = abs(entry - stop)
            if risk <= 0 or risk > cfg["max_stop"](entry):
                continue
            # fill condition is defined by the SETUP direction (price returning
            # to the gap edge), regardless of which side the variant then takes
            setup_bias = bias
            if rev:
                bias = "bear" if bias == "bull" else "bull"
                stop = entry + risk if bias == "bear" else entry - risk
            tgt = (entry + target_r * risk if bias == "bull"
                   else entry - target_r * risk)
            fill_i = None
            for j in range(fi + 1, i1):
                b = bars[j]
                if (b["l"] <= entry) if setup_bias == "bull" else (b["h"] >= entry):
                    fill_i = j
                    break
            if fill_i is None:
                continue
            outcome, exit_px, exit_i = None, None, None
            be_armed = False
            for j in range(fill_i, min(fill_i + max_hold + 1, n)):
                b = bars[j]
                if bias == "bull":
                    hit_stop, hit_tgt = b["l"] <= stop, b["h"] >= tgt
                else:
                    hit_stop, hit_tgt = b["h"] >= stop, b["l"] <= tgt
                # 2026-12-01: the fill bar can stop us out but cannot be
                # credited with the target - the order of events inside a
                # 5-min bar is unknown and claiming it inflated ES by 28R
                if j == fill_i:
                    hit_tgt = False
                if hit_stop:
                    outcome, exit_px, exit_i = ("breakeven" if be_armed and
                        abs(stop - entry) < tick / 2 else "stop"), stop, j
                    break
                if hit_tgt:
                    outcome, exit_px, exit_i = "target", tgt, j
                    break
                if breakeven and not be_armed:
                    reached_1r = (b["h"] >= entry + risk if bias == "bull"
                                  else b["l"] <= entry - risk)
                    if reached_1r:
                        stop = entry          # applies from the NEXT bar
                        be_armed = True
            if outcome is None:
                exit_i = min(fill_i + max_hold, n - 1)
                outcome, exit_px = "time", bars[exit_i]["c"]
            pts = (exit_px - entry) if bias == "bull" else (entry - exit_px)
            trades.append({
                "market": market,
                "contract": contract,
                "day": str(day), "window": wname, "bias": bias,
                "sweep_time": bars[si]["ny"].strftime("%Y-%m-%d %H:%M"),
                "sweep_px": round(sweep_ext, 2),
                "fvg_time": bars[fi]["ny"].strftime("%Y-%m-%d %H:%M"),
                "gap_far": round(gfar, 2), "gap_near": round(gnear, 2),
                "entry_time": bars[fill_i]["ny"].strftime("%Y-%m-%d %H:%M"),
                "exit_time": bars[exit_i]["ny"].strftime("%Y-%m-%d %H:%M"),
                "entry": entry, "stop": stop, "target": round(tgt, 2),
                "risk_pts": round(risk, 2), "outcome": outcome,
                "exit": round(exit_px, 2), "pts": round(pts, 2),
                "r": round(pts / risk, 2),
                "r_net": round((pts - cost_pts) / risk, 3),
                "dollars": round(pts * pv - COST_RT_DOLLARS, 2),
            })
    return trades


def lab_stats(trades):
    """Cost-adjusted R stats for a set of trades."""
    if not trades:
        return {"n": 0}
    rs = [t["r_net"] for t in trades]
    pos = sum(r for r in rs if r > 0)
    neg = -sum(r for r in rs if r < 0)
    return {
        "n": len(trades),
        "win_rate": round(100 * sum(1 for t in trades if t["pts"] > 0) / len(trades), 1),
        "avg_r": round(sum(rs) / len(rs), 3),
        "total_r": round(sum(rs), 2),
        "pf": (round(pos / neg, 2) if neg > 0 else None),
    }


def run_system_lab(market_bars):
    """Run every variant on every market. market_bars: {market: bars}."""
    rows = []
    for v in VARIANTS:
        per_market, all_trades, is_trades, oos_trades = {}, [], [], []
        for m, bars in market_bars.items():
            tr = run_backtest(bars, m, market=m, variant=v)
            tr.sort(key=lambda t: (t["day"], t["entry_time"]))
            split = int(len(tr) * 0.7)
            is_trades += tr[:split]
            oos_trades += tr[split:]
            all_trades += tr
            s = lab_stats(tr)
            per_market[m] = {"n": s.get("n", 0), "avg_r": s.get("avg_r")}
        row = {"id": v["id"], "label": v["label"], **lab_stats(all_trades),
               "per_market": per_market,
               "is_avg_r": lab_stats(is_trades).get("avg_r"),
               "oos_avg_r": lab_stats(oos_trades).get("avg_r")}
        # robustness flag: positive overall AND positive out-of-sample AND
        # positive in at least 2 markets with trades
        pos_mkts = sum(1 for pm in per_market.values()
                       if pm["n"] > 0 and (pm["avg_r"] or 0) > 0)
        row["robust"] = bool(row.get("n", 0) >= 10
                             and (row.get("avg_r") or 0) > 0
                             and (row.get("oos_avg_r") or 0) > 0
                             and pos_mkts >= 2)
        rows.append(row)
    rows.sort(key=lambda r: r.get("total_r") or -999, reverse=True)
    return rows


def run_retro(base_pooled_trades, new_pooled_trades):
    """OLD (base spec, all markets/windows) vs NEW (current re-selected spec).
    Every NEW spec is selected on historical data (selection bias) — v2's
    forward failure (-5.4R in the month after its Aug-18 selection) is the
    documented proof. The forward record accumulating here is the real test."""
    def pack(trades):
        trades = sorted(trades, key=lambda t: (t["day"], t["entry_time"]))
        cum, curve = 0.0, []
        for t in trades:
            cum += t["r_net"]
            curve.append({"day": t["day"], "cum_r": round(cum, 2)})
        s = lab_stats(trades)
        split = int(len(trades) * 0.7)
        s["is_avg_r"] = lab_stats(trades[:split]).get("avg_r")
        s["oos_avg_r"] = lab_stats(trades[split:]).get("avg_r")
        s["curve"] = curve
        return s
    return {"old": {"label": "OLD — base spec · all markets · all windows",
                    **pack(base_pooled_trades)},
            "new": {"label": V3_LABEL, **pack(new_pooled_trades)}}


def run_oil_lab(cl_bars):
    """Window scan for CL: oil-native windows x {1R, 2R}, IS/OOS split."""
    rows = []
    for wname, wmin in OIL_WINDOWS:
        for tr_ in (1.0, 2.0):
            t = run_backtest(cl_bars, "CL-continuous", market="CL",
                             variant={"target_r": tr_, "stop_mode": "sweep"},
                             windows=[(wname, wmin)])
            t.sort(key=lambda x: (x["day"], x["entry_time"]))
            split = int(len(t) * 0.7)
            row = {"id": f"cl-{wmin}-{tr_:g}",
                   "label": f"{wname} · {tr_:g}R", **lab_stats(t),
                   "is_avg_r": lab_stats(t[:split]).get("avg_r"),
                   "oos_avg_r": lab_stats(t[split:]).get("avg_r")}
            row["robust"] = bool(row.get("n", 0) >= 10
                                 and (row.get("avg_r") or 0) > 0
                                 and (row.get("oos_avg_r") or 0) > 0)
            rows.append(row)
    rows.sort(key=lambda r: r.get("total_r") or -999, reverse=True)
    return rows


def summarize_market(trades, market):
    """Instrument-agnostic stats in R-multiples (profit per unit of risk)."""
    row = {"market": market, "n": len(trades)}
    if not trades:
        return row
    wins = [t for t in trades if t["pts"] > 0]
    pos_r = sum(t["r"] for t in trades if t["r"] > 0)
    neg_r = -sum(t["r"] for t in trades if t["r"] < 0)
    row.update({
        "wins": len(wins),
        "win_rate": round(100 * len(wins) / len(trades), 1),
        "total_r": round(sum(t["r"] for t in trades), 2),
        "avg_r": round(sum(t["r"] for t in trades) / len(trades), 2),
        "profit_factor_r": (round(pos_r / neg_r, 2) if neg_r > 0 else None),
        "total_dollars": round(sum(t["dollars"] for t in trades), 2),
        "targets": sum(1 for t in trades if t["outcome"] == "target"),
        "stops": sum(1 for t in trades if t["outcome"] == "stop"),
        "time_exits": sum(1 for t in trades if t["outcome"] == "time"),
    })
    return row


def summarize(trades, label):
    if not trades:
        return {"label": label, "n": 0}
    wins = [t for t in trades if t["pts"] > 0]
    gross_w = sum(t["dollars"] for t in trades if t["dollars"] > 0)
    gross_l = -sum(t["dollars"] for t in trades if t["dollars"] < 0)
    eq, peak, mdd = 0.0, 0.0, 0.0
    for t in trades:
        eq += t["dollars"]
        peak = max(peak, eq)
        mdd = max(mdd, peak - eq)
    return {
        "label": label, "n": len(trades), "wins": len(wins),
        "win_rate": round(100 * len(wins) / len(trades), 1),
        "total_pts": round(sum(t["pts"] for t in trades), 2),
        "total_dollars": round(sum(t["dollars"] for t in trades), 2),
        "avg_dollars": round(sum(t["dollars"] for t in trades) / len(trades), 2),
        "profit_factor": (round(gross_w / gross_l, 2) if gross_l > 0 else None),
        "max_drawdown_dollars": round(mdd, 2),
        "stops": sum(1 for t in trades if t["outcome"] == "stop"),
        "targets": sum(1 for t in trades if t["outcome"] == "target"),
        "time_exits": sum(1 for t in trades if t["outcome"] == "time"),
    }


# ---------- outputs ----------

def equity_svg(trades, path):
    vals = [0.0]
    for t in trades:
        vals.append(vals[-1] + t["dollars"])
    W, H, ml, mr, mt, mb = 800, 260, 60, 20, 16, 28
    iw, ih = W - ml - mr, H - mt - mb
    lo, hi = min(vals), max(vals)
    span = max(hi - lo, 1.0)
    lo -= span * 0.08
    hi += span * 0.08
    def x(i):
        return ml + iw * (i / max(len(vals) - 1, 1))
    def y(v):
        return mt + ih * (1 - (v - lo) / (hi - lo))
    pts = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in enumerate(vals))
    grid = ""
    for gv in (0, lo + span * 0.5, hi - span * 0.16):
        pass
    lines = []
    step = max(round(span / 4 / 500) * 500, 500)
    g = (int(lo // step)) * step
    while g <= hi:
        if lo <= g <= hi:
            lines.append(
                f'<line x1="{ml}" x2="{W-mr}" y1="{y(g):.1f}" y2="{y(g):.1f}" '
                f'stroke="#898781" stroke-opacity="0.25" stroke-width="1"/>'
                f'<text x="{ml-8}" y="{y(g)+4:.1f}" text-anchor="end" '
                f'font-size="11" fill="#898781">${g:,.0f}</text>')
        g += step
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" '
        f'font-family="system-ui,sans-serif">'
        + "".join(lines)
        + f'<polyline points="{pts}" fill="none" stroke="#2a78d6" '
          f'stroke-width="2" stroke-linejoin="round"/>'
        + (f'<circle cx="{x(len(vals)-1):.1f}" cy="{y(vals[-1]):.1f}" r="4" '
           f'fill="#2a78d6"/>'
           f'<text x="{x(len(vals)-1)-8:.1f}" y="{y(vals[-1])-10:.1f}" '
           f'text-anchor="end" font-size="12" font-weight="600" fill="#898781">'
           f'${vals[-1]:,.0f}</text>')
        + f'<text x="{ml}" y="{H-6}" font-size="11" fill="#898781">'
          f'trade 0 → {len(trades)}</text></svg>')
    with open(path, "w") as f:
        f.write(svg)


def fmt_money(d):
    return ("+$" if d >= 0 else "−$") + f"{abs(d):,.0f}"


def make_readme(res, coverage, path):
    o = res["overall"]
    lines = []
    a = lines.append
    a("# Silver Bullet Strategy — Accumulating NQ Backtest")
    a("")
    a("Fully mechanical backtest of the ICT \"Silver Bullet\" setup on E-mini "
      "Nasdaq 100 (NQ) futures, 5-minute bars, updated automatically on a "
      "schedule (GitHub Actions pulling delayed Yahoo Finance data, plus "
      "optional IBKR pulls). Every run re-tests the entire accumulated "
      "history, so the trade sample below grows over time.")
    a("")
    a(f"**Last updated:** {res['generated_utc']} UTC · "
      f"**Rules:** v{RULES_VERSION} · **Data:** "
      + "; ".join(f"{c['contract']}: {c['bars']} bars, {c['first_ny'][:10]} → {c['last_ny'][:10]}"
                  for c in coverage))
    a("")
    a("> ⚠️ **Small-sample warning:** results below are not "
      "statistically meaningful until the sample reaches well over 100 trades "
      "across different market regimes. Treat everything here as an ongoing "
      "experiment, not evidence of an edge. Not financial advice.")
    a("")
    a("## Headline (1 contract, after $10/trade costs)")
    a("")
    a("| Net P&L | Trades | Win rate | Profit factor | Max drawdown | Avg/trade |")
    a("|---|---|---|---|---|---|")
    if o["n"]:
        pf = o["profit_factor"] if o["profit_factor"] is not None else "∞"
        a(f"| **{fmt_money(o['total_dollars'])}** | {o['n']} "
          f"({o['targets']}T/{o['stops']}S/{o['time_exits']}X) | {o['win_rate']}% "
          f"| {pf} | ${o['max_drawdown_dollars']:,.0f} | {fmt_money(o['avg_dollars'])} |")
    else:
        a("| — | 0 | — | — | — | — |")
    a("")
    a("T = target hit, S = stopped, X = 2-hour time exit")
    a("")
    a("## Equity curve")
    a("")
    a("![Cumulative P&L](results/equity.svg)")
    a("")
    a("## By window (New York time)")
    a("")
    a("| Window | Trades | Win rate | Net $ | Profit factor |")
    a("|---|---|---|---|---|")
    for w in res["by_window"]:
        if w["n"]:
            pf = w["profit_factor"] if w["profit_factor"] is not None else "∞"
            a(f"| {w['label']} | {w['n']} | {w['win_rate']}% | "
              f"{fmt_money(w['total_dollars'])} | {pf} |")
        else:
            a(f"| {w['label']} | 0 | — | — | — |")
    a("")
    a("## Cross-market robustness")
    a("")
    a("Same mechanical rules run on other markets (continuous front-month, "
      "Yahoo data). Scored in **R-multiples** — profit measured in units of "
      "initial risk — so different point values compare fairly. NQ row uses "
      "the NQ trades above.")
    a("")
    a("| Market | Trades | Win % | Avg R | Total R | Profit factor (R) | Net $ (1 contract) |")
    a("|---|---|---|---|---|---|---|")
    for mrow in res.get("markets", []):
        if mrow.get("n"):
            pf = mrow["profit_factor_r"] if mrow.get("profit_factor_r") is not None else "∞"
            a(f"| {mrow['market']} | {mrow['n']} | {mrow['win_rate']}% | "
              f"{mrow['avg_r']} | {mrow['total_r']} | {pf} | "
              f"{fmt_money(mrow['total_dollars'])} |")
        else:
            a(f"| {mrow['market']} | 0 | — | — | — | — | — |")
    a("")
    if res.get("retro"):
        a("## Old vs New — the retro comparison")
        a("")
        a("**The v2 lesson (read this first):** the Aug-18 'optimized' spec "
          "(ES · London+AM · breakeven) showed +0.49R/trade at selection — "
          "then lost **−5.4R over its next 7 live trades**. That is selection "
          "bias demonstrated with real forward data: the best-looking retro "
          "spec is mostly luck. **v3** (selected Sep 19 from the full-history "
          "grid: NQ midday·1R, ES NYMEX-open+pre-settle·1R and London·2R, CL "
          "not traded — no CL configuration is profitable) carries exactly "
          "the same risk. Its retro numbers below are overstated by "
          "construction; only its forward record from Sep 19 onward counts, "
          "and v2's fate is the base rate for what to expect.")
        a("")
        a("| Spec | Trades | Win % | Avg R | Total R | PF | IS → OOS |")
        a("|---|---|---|---|---|---|---|")
        for key in ("old", "new"):
            rr = res["retro"].get(key)
            if not rr or not rr.get("n"):
                continue
            pf = rr["pf"] if rr.get("pf") is not None else "∞"
            a(f"| {rr['label']} | {rr['n']} | {rr['win_rate']}% | "
              f"{rr['avg_r']} | {rr['total_r']} | {pf} | "
              f"{rr.get('is_avg_r', '—')} → {rr.get('oos_avg_r', '—')} |")
        a("")
    a("## System Lab — which variant is most profitable?")
    a("")
    a("Every mechanical variant of the strategy, run on all markets, ranked by "
      "total cost-adjusted R (profit in units of risk, after $10/trade costs). "
      "**How to read this honestly:** with this many variants, the top row "
      "will always look good by luck alone. Trust a variant only if it has a "
      "✅ robust flag — positive overall, positive **out-of-sample** (the last "
      "30% of trades, which it was not selected on), and positive in at least "
      "two markets — and only if it KEEPS its flag as data accumulates over "
      "the coming months.")
    a("")
    a("| Rank | Variant | Trades | Win % | Avg R | Total R | PF | "
      "NQ avg R | ES avg R | CL avg R | IS → OOS | Robust |")
    a("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for i, lr in enumerate(res.get("lab", []), 1):
        if not lr.get("n"):
            a(f"| {i} | {lr['label']} | 0 | — | — | — | — | — | — | — | — | — |")
            continue
        pm = lr.get("per_market", {})
        def cell(mk):
            d = pm.get(mk)
            return ("—" if not d or not d["n"]
                    else f"{d['avg_r']} ({d['n']})")
        pf = lr["pf"] if lr.get("pf") is not None else "∞"
        a(f"| {i} | {lr['label']} | {lr['n']} | {lr['win_rate']}% | "
          f"{lr['avg_r']} | {lr['total_r']} | {pf} | {cell('NQ')} | "
          f"{cell('ES')} | {cell('CL')} | "
          f"{lr.get('is_avg_r', '—')} → {lr.get('oos_avg_r', '—')} | "
          f"{'✅' if lr.get('robust') else '—'} |")
    a("")
    if res.get("oil_lab"):
        a("## Oil Lab — a Silver Bullet restructured for CL")
        a("")
        a("Crude oil's liquidity clock differs from equity indices, so the "
          "same sweep→FVG mechanics are scanned across oil-native windows: "
          "Brent/London flow, the NYMEX open, the 10:30 EIA report hour, "
          "midday, and pre-settlement. Same honesty rules as the System Lab — "
          "trust ✅ rows only, and only if they persist as data grows.")
        a("")
        a("| Rank | CL window · target | Trades | Win % | Avg R | Total R | PF | IS → OOS | Robust |")
        a("|---|---|---|---|---|---|---|---|---|")
        for i, orow in enumerate(res["oil_lab"], 1):
            if not orow.get("n"):
                a(f"| {i} | {orow['label']} | 0 | — | — | — | — | — | — |")
                continue
            pf = orow["pf"] if orow.get("pf") is not None else "∞"
            a(f"| {i} | {orow['label']} | {orow['n']} | {orow['win_rate']}% | "
              f"{orow['avg_r']} | {orow['total_r']} | {pf} | "
              f"{orow.get('is_avg_r', '—')} → {orow.get('oos_avg_r', '—')} | "
              f"{'✅' if orow.get('robust') else '—'} |")
        a("")
    wf = res.get("walk_forward") or {}
    if wf.get("summary", {}).get("n"):
        s = wf["summary"]
        a("## Walk-Forward Verdict — the honest number")
        a("")
        a(f"Simulation of adaptive re-optimization with **zero hindsight**: "
          f"every {wf['step_days']} days, the top specs (up to "
          f"{wf['max_picks']}) are re-selected using only data available "
          f"before that date, then traded blind for the next period. This is "
          f"what 'keep tuning and trade the winner' — the v2/v3 approach — "
          f"would actually have earned.")
        a("")
        pf = s["pf"] if s.get("pf") is not None else "∞"
        a(f"| Trades | Win % | Avg R | **Total R** | PF | At 2× costs | Specs churned |")
        a(f"|---|---|---|---|---|---|---|")
        a(f"| {s['n']} | {s['win_rate']}% | {s['avg_r']} | **{s['total_r']}** "
          f"| {pf} | {wf['total_r_double_costs']} | "
          f"{wf['distinct_specs_picked']} distinct specs |")
        a("")
        if (s.get("total_r") or 0) <= 0:
            a("**Reading:** negative or flat walk-forward means the "
              "re-optimization process itself has no demonstrated edge — "
              "each period's 'best' specs did not stay best. High spec churn "
              "reinforces it: a real edge picks the same specs repeatedly; "
              "noise picks new ones each time.")
        else:
            a("**Reading:** positive walk-forward is a meaningfully stronger "
              "signal than any retro number — but with this few periods it "
              "is still fragile. Watch whether it persists and whether the "
              "picked specs stabilize (low churn) as data accumulates.")
        a("")
    a("## Recent trades")
    a("")
    a("| Date | Window | Dir | Entry | Risk (pts) | Exit | P&L |")
    a("|---|---|---|---|---|---|---|")
    for t in res["trades"][-15:][::-1]:
        a(f"| {t['day']} | {t['window']} | {t['bias']} | {t['entry']} | "
          f"{t['risk_pts']} | {t['outcome']} | {fmt_money(t['dollars'])} |")
    a("")
    a("Full log: [trades.csv](trades.csv) · raw stats: "
      "[results.json](results.json) · interactive report: "
      "[report.html](report.html) (download to view)")
    a("")
    a("## The mechanical rules")
    a("")
    a("Windows 3–4 AM / 10–11 AM / 2–3 PM NY. Liquidity sweep = "
      "bar takes out the prior 2-hour extreme and closes back inside (scanned "
      "from 30 min before the window). First fair value gap (≥0.5 pt, "
      "displacement candle closing in bias direction) forming inside the "
      "window after the sweep. Limit entry at the near gap edge, must fill "
      "before window close. Stop 1 tick beyond the sweep extreme (skip if "
      "risk > 60 pts). Target 2R. 2-hour time exit. Same-bar stop+target "
      "counts as a loss. One trade per window. $10 round-trip costs, "
      "$20/point, 1 contract.")
    a("")
    a("## Caveats")
    a("")
    a("Data is IBKR's 10-minute-delayed consolidated feed (fine for "
      "end-of-day analysis). IBKR serves at most 3,500 bars (~13.5 trading "
      "days of 5-min) per pull, which is why this repo accumulates them "
      "twice weekly — a missed fortnight of runs would leave a permanent "
      "gap. Contract months are kept as separate price series to avoid roll "
      "artifacts; trades are deduplicated per (day, window) across contracts. "
      "Limit fills are assumed at the touched price with no queue — real "
      "fills would be somewhat worse.")
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")


REPORT_TEMPLATE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Silver Bullet Backtest — NQ</title>
<style>
.viz-root{color-scheme:light;--surface-1:#fcfcfb;--page:#f9f9f7;--ink-1:#0b0b0b;
--ink-2:#52514e;--ink-muted:#898781;--grid:#e1e0d9;--baseline:#c3c2b7;
--border:rgba(11,11,11,.10);--pos:#2a78d6;--neg:#e34948}
@media (prefers-color-scheme:dark){:root:where(:not([data-theme=light])) .viz-root{
color-scheme:dark;--surface-1:#1a1a19;--page:#0d0d0d;--ink-1:#fff;--ink-2:#c3c2b7;
--grid:#2c2c2a;--baseline:#383835;--border:rgba(255,255,255,.10);--pos:#3987e5;--neg:#e66767}}
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:system-ui,-apple-system,"Segoe UI",sans-serif}
.viz-root{background:var(--page);color:var(--ink-1);min-height:100vh;padding:32px 16px}
.wrap{max-width:880px;margin:0 auto;display:flex;flex-direction:column;gap:20px}
.card{background:var(--surface-1);border:1px solid var(--border);border-radius:10px;padding:20px 24px}
h1{font-size:22px;font-weight:650}h2{font-size:15px;font-weight:650;margin-bottom:12px}
.sub{color:var(--ink-2);font-size:13px;margin-top:6px;line-height:1.5}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}
.tile{background:var(--surface-1);border:1px solid var(--border);border-radius:10px;padding:14px 16px}
.tile .k{font-size:12px;color:var(--ink-muted);margin-bottom:6px}
.tile .v{font-size:26px;font-weight:650}.tile .d{font-size:12px;color:var(--ink-2);margin-top:4px}
table{width:100%;border-collapse:collapse;font-size:13px}
th{text-align:left;color:var(--ink-muted);font-weight:550;padding:6px 8px;border-bottom:1px solid var(--baseline)}
td{padding:7px 8px;border-bottom:1px solid var(--grid);font-variant-numeric:tabular-nums}
tr:last-child td{border-bottom:none}.r{text-align:right}th.r{text-align:right}
footer{font-size:12px;color:var(--ink-muted);line-height:1.6}
svg text{font-family:system-ui,sans-serif}
</style></head><body class="viz-root"><div class="wrap">
<div><h1>Silver Bullet — accumulating mechanical backtest on NQ</h1>
<div class="sub" id="meta"></div></div>
<div class="tiles" id="tiles"></div>
<div class="card"><h2>Cumulative P&amp;L</h2><svg id="eq" viewBox="0 0 800 260" width="100%"></svg></div>
<div class="card"><h2>By window</h2><table id="wtable"></table></div>
<div class="card"><h2>Trade log</h2><table id="ttable"></table></div>
<footer>Mechanical rules v__RULES__. IBKR 10-min-delayed data, 5-min bars, $20/pt,
$10 round-trip costs, 1 contract. Small samples are not evidence of an edge.
Educational only — not financial advice.</footer>
</div>
<script>
const R = __DATA__;
const fm = d => (d>=0?"+$":"−$")+Math.abs(Math.round(d)).toLocaleString();
const o = R.overall;
document.getElementById("meta").textContent =
  `Updated ${R.generated_utc} UTC · ${R.coverage.map(c=>`${c.contract}: ${c.first_ny.slice(0,10)} → ${c.last_ny.slice(0,10)}`).join(" · ")}`;
const tiles=[["Net P&L",fm(o.total_dollars||0),`${o.total_pts||0} pts after costs`],
["Trades",o.n||0,`${o.wins||0} wins`],["Win rate",(o.win_rate||0)+"%",`${o.targets||0} tgt · ${o.stops||0} stop · ${o.time_exits||0} time`],
["Profit factor",o.profit_factor==null?"∞":o.profit_factor,`max DD $${(o.max_drawdown_dollars||0).toLocaleString()}`]];
document.getElementById("tiles").innerHTML=tiles.map(t=>`<div class="tile"><div class="k">${t[0]}</div><div class="v">${t[1]}</div><div class="d">${t[2]}</div></div>`).join("");
document.getElementById("wtable").innerHTML=`<thead><tr><th>Window (NY)</th><th class="r">Trades</th><th class="r">Win rate</th><th class="r">Net $</th><th class="r">PF</th></tr></thead><tbody>`+
R.by_window.map(w=>w.n?`<tr><td>${w.label}</td><td class="r">${w.n}</td><td class="r">${w.win_rate}%</td><td class="r">${fm(w.total_dollars)}</td><td class="r">${w.profit_factor==null?"∞":w.profit_factor}</td></tr>`:`<tr><td>${w.label}</td><td class="r">0</td><td class="r">—</td><td class="r">—</td><td class="r">—</td></tr>`).join("")+"</tbody>";
document.getElementById("ttable").innerHTML=`<thead><tr><th>Date</th><th>Window</th><th>Dir</th><th class="r">Entry</th><th class="r">Risk</th><th>Exit</th><th class="r">P&L</th></tr></thead><tbody>`+
R.trades.slice().reverse().map(t=>`<tr><td>${t.day}</td><td>${t.window}</td><td>${t.bias}</td><td class="r">${t.entry.toLocaleString()}</td><td class="r">${t.risk_pts}</td><td>${t.outcome}</td><td class="r">${fm(t.dollars)}</td></tr>`).join("")+"</tbody>";
(function(){
const css=n=>getComputedStyle(document.body).getPropertyValue(n).trim();
function draw(){
const svg=document.getElementById("eq");svg.innerHTML="";
const W=800,H=260,m={t:16,r:44,b:28,l:60},iw=W-m.l-m.r,ih=H-m.t-m.b;
let cum=0;const pts=[0].concat(R.trades.map(t=>cum+=t.dollars));
let lo=Math.min(...pts),hi=Math.max(...pts);const span=Math.max(hi-lo,1);lo-=span*.08;hi+=span*.08;
const x=i=>m.l+iw*(i/Math.max(pts.length-1,1)),y=v=>m.t+ih*(1-(v-lo)/(hi-lo));
const ns="http://www.w3.org/2000/svg",el=(t,a)=>{const n=document.createElementNS(ns,t);for(const k in a)n.setAttribute(k,a[k]);return n};
const step=Math.max(Math.round(span/4/500)*500,500);
for(let g=Math.floor(lo/step)*step;g<=hi;g+=step){if(g<lo)continue;
svg.appendChild(el("line",{x1:m.l,x2:W-m.r,y1:y(g),y2:y(g),stroke:g===0?css("--baseline"):css("--grid"),"stroke-width":1}));
const t=el("text",{x:m.l-8,y:y(g)+4,"text-anchor":"end","font-size":11,fill:css("--ink-muted")});t.textContent="$"+g.toLocaleString();svg.appendChild(t);}
svg.appendChild(el("polyline",{points:pts.map((v,i)=>`${x(i)},${y(v)}`).join(" "),fill:"none",stroke:css("--pos"),"stroke-width":2,"stroke-linejoin":"round"}));
svg.appendChild(el("circle",{cx:x(pts.length-1),cy:y(pts[pts.length-1]),r:4,fill:css("--pos")}));
const f=el("text",{x:x(pts.length-1)-8,y:y(pts[pts.length-1])-10,"text-anchor":"end","font-size":12,"font-weight":650,fill:css("--ink-1")});
f.textContent=fm(pts[pts.length-1]);svg.appendChild(f);}
draw();
if(window.matchMedia)window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change",draw);
})();
</script></body></html>
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--new", help="CSV of new bars to merge")
    ap.add_argument("--contract", help="contract label, e.g. NQ202609")
    args = ap.parse_args()

    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(RESULTS_DIR, exist_ok=True)

    added = 0
    if args.new:
        if not args.contract:
            raise SystemExit("--contract is required with --new")
        target = os.path.join(DATA_DIR, args.contract + ".csv")
        existing = read_bars_csv(target) if os.path.exists(target) else []
        merged, added = merge_bars(existing, read_bars_csv(args.new))
        write_bars_csv(target, merged)
        print(f"[update] {args.contract}: +{added} new bars "
              f"({len(existing)} -> {len(merged)})")

    # ingest comparison-market bars dropped off by fetch_yahoo.py
    markets_dir = os.path.join(DATA_DIR, "markets")
    if os.path.isdir(MARKETS_INBOX):
        os.makedirs(markets_dir, exist_ok=True)
        for p in sorted(glob.glob(os.path.join(MARKETS_INBOX, "*.csv"))):
            m = os.path.splitext(os.path.basename(p))[0]
            if m not in MARKETS:
                continue
            target = os.path.join(markets_dir, m + ".csv")
            existing = read_bars_csv(target) if os.path.exists(target) else []
            merged, add_m = merge_bars(existing, read_bars_csv(p))
            write_bars_csv(target, merged)
            print(f"[update] market {m}: +{add_m} new bars "
                  f"({len(existing)} -> {len(merged)})")

    # ETF proxy bars (SPY/QQQ) — accumulated for the IBKR page's candlestick
    # view only; kept out of data/markets so they are never backtested
    proxies_inbox = "/tmp/sb_proxies"
    if os.path.isdir(proxies_inbox):
        proxies_dir = os.path.join(DATA_DIR, "proxies")
        os.makedirs(proxies_dir, exist_ok=True)
        for p in sorted(glob.glob(os.path.join(proxies_inbox, "*.csv"))):
            m = os.path.splitext(os.path.basename(p))[0]
            target = os.path.join(proxies_dir, m + ".csv")
            existing = read_bars_csv(target) if os.path.exists(target) else []
            merged, add_m = merge_bars(existing, read_bars_csv(p))
            write_bars_csv(target, merged)
            print(f"[update] proxy {m}: +{add_m} new bars "
                  f"({len(existing)} -> {len(merged)})")

    # backtest every contract series
    all_trades, coverage, daily_vol = [], [], {}
    for path in sorted(glob.glob(os.path.join(DATA_DIR, "*.csv"))):
        contract = os.path.splitext(os.path.basename(path))[0]
        bars = read_bars_csv(path)
        if not bars:
            continue
        coverage.append({
            "contract": contract, "bars": len(bars),
            "first_ny": bars[0]["ny"].strftime("%Y-%m-%d %H:%M"),
            "last_ny": bars[-1]["ny"].strftime("%Y-%m-%d %H:%M"),
        })
        for b in bars:
            k = (contract, str(b["ny"].date()))
            daily_vol[k] = daily_vol.get(k, 0) + b["v"]
        all_trades.extend(run_backtest(bars, contract))

    # dedupe trades across contracts by (day, window): keep higher-volume contract
    best = {}
    for t in all_trades:
        key = (t["day"], t["window"])
        vol = daily_vol.get((t["contract"], t["day"]), 0)
        if key not in best or vol > best[key][0]:
            best[key] = (vol, t)
    trades = sorted((v[1] for v in best.values()),
                    key=lambda t: (t["day"], t["entry_time"]))

    # cross-market robustness backtests (one continuous series per market)
    market_rows = [summarize_market(trades, "NQ")]
    market_trades = {}
    market_bars = {}
    # longest NQ series represents NQ in the system lab
    nq_candidates = [(len(read_bars_csv(p)), p) for p in
                     sorted(glob.glob(os.path.join(DATA_DIR, "*.csv")))]
    if nq_candidates:
        market_bars["NQ"] = read_bars_csv(max(nq_candidates)[1])
    for p in (sorted(glob.glob(os.path.join(markets_dir, "*.csv")))
              if os.path.isdir(markets_dir) else []):
        m = os.path.splitext(os.path.basename(p))[0]
        mbars = read_bars_csv(p)
        if not mbars:
            continue
        coverage.append({
            "contract": m, "bars": len(mbars),
            "first_ny": mbars[0]["ny"].strftime("%Y-%m-%d %H:%M"),
            "last_ny": mbars[-1]["ny"].strftime("%Y-%m-%d %H:%M"),
        })
        mtr = run_backtest(mbars, m + "-continuous", market=m)
        market_trades[m] = mtr
        market_rows.append(summarize_market(mtr, m))
        market_bars[m] = mbars

    now_utc = datetime.now(ZoneInfo("UTC")).strftime("%Y-%m-%d %H:%M")
    # v3 "NEW" spec: multi-leg per market (empty list = market not traded)
    new_map = {}
    for m in market_bars:
        legs = NEW_SPECS.get(m, [])
        tl = []
        for leg in legs:
            tl += run_backtest(market_bars[m], m, market=m,
                               variant=leg["variant"], windows=leg["windows"])
        tl.sort(key=lambda t: (t["day"], t["entry_time"]))
        new_map[m] = tl

    v41_map = {}
    for m, legs in V41_SPECS.items():
        if m not in market_bars:
            continue
        tl = []
        for leg in legs:
            saved = dict(MARKETS[m])
            frac = leg["stop_frac"]
            MARKETS[m]["max_stop"] = (lambda f: (lambda p: p * f))(frac)
            try:
                tl += run_backtest(market_bars[m], m, market=m,
                                   variant=leg["variant"],
                                   windows=leg["windows"])
            finally:
                MARKETS[m].update(saved)
        tl.sort(key=lambda t: (t["day"], t["entry_time"]))
        v41_map[m] = tl

    res = {
        "generated_utc": now_utc,
        "rules_version": RULES_VERSION,
        "coverage": coverage,
        "overall": summarize(trades, "ALL"),
        "by_window": [summarize([t for t in trades if t["window"] == w], w)
                      for w, _ in WINDOWS],
        "trades": trades,
        "markets": market_rows,
        "market_trades": market_trades,
        "lab": run_system_lab(market_bars),
        "oil_lab": (run_oil_lab(market_bars["CL"])
                    if "CL" in market_bars else []),
        "retro": run_retro(
            trades + [t for mtr in market_trades.values() for t in mtr],
            [t for tl in new_map.values() for t in tl]),
        "walk_forward": run_walk_forward(market_bars),
        "spec_trades": {
            "old": {"NQ": trades, **market_trades},
            "new": new_map,
            "v41": v41_map,
        },
    }

    with open(os.path.join(ROOT, "results.json"), "w") as f:
        json.dump(res, f, indent=1)
    with open(os.path.join(ROOT, "trades.csv"), "w", newline="") as f:
        if trades:
            w = csv.DictWriter(f, fieldnames=list(trades[0].keys()))
            w.writeheader()
            w.writerows(trades)
        else:
            f.write("no trades yet\n")
    equity_svg(trades, os.path.join(RESULTS_DIR, "equity.svg"))
    make_readme(res, coverage, os.path.join(ROOT, "README.md"))
    html = REPORT_TEMPLATE.replace("__DATA__", json.dumps(res)) \
                          .replace("__RULES__", RULES_VERSION)
    with open(os.path.join(ROOT, "report.html"), "w") as f:
        f.write(html)

    # rebuild the trading-terminal site page (index.html) if the template exists
    tpl_path = os.path.join(ROOT, "terminal_template.html")
    if os.path.exists(tpl_path):
        bars_payload = {}
        data_files = {}
        for path in (sorted(glob.glob(os.path.join(DATA_DIR, "*.csv")))
                     + sorted(glob.glob(os.path.join(DATA_DIR, "markets",
                                                     "*.csv")))):
            contract = os.path.splitext(os.path.basename(path))[0]
            data_files[contract] = os.path.relpath(path, ROOT)
            bars_payload[contract] = [
                [int(b["utc"].timestamp()), b["o"], b["h"], b["l"], b["c"],
                 b["v"], b["ny"].strftime("%Y-%m-%d"),
                 b["ny"].hour * 60 + b["ny"].minute, b["ny"].strftime("%H:%M")]
                for b in read_bars_csv(path)]
        payload = json.dumps({"results": res, "bars": bars_payload,
                              "data_files": data_files},
                             separators=(",", ":"))
        with open(tpl_path) as f:
            tpl = f.read()
        with open(os.path.join(ROOT, "index.html"), "w") as f:
            f.write(tpl.replace("__PAYLOAD__", payload))
        print("[update] terminal site page (index.html) rebuilt")
    o = res["overall"]
    print(f"[update] {o.get('n', 0)} trades, net "
          f"${o.get('total_dollars', 0):,} | +{added} bars this run")


if __name__ == "__main__":
    main()
