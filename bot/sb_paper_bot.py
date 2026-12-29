#!/usr/bin/env python3
"""
Silver Bullet v4 — automated PAPER trading bot (SPY/QQQ proxies).

v4.13 (2026-12-28): MIN STOP 0.08% -> 0.12%. Replay of the v4.1 playbook on
ES/NQ futures, out of sample (after the 2026-09-19 selection date): losers'
median stop was 0.06% of price, winners' 0.12%. Threshold scan 0 -> 0.25%
improves monotonically; at 0.12% the honest period goes from 95 trades
-22.5R to 22 trades +14.2R (55% wins, 6 of 7 months positive, spread over
pre-market, late-morning and QQQ midday). Caveats recorded: 22 trades and a
7-value scan - same selection risk as v3/v4.1. Change is asymmetric: fewer
trades either way (~1/week at Dec vol). Reversing tight-stop setups was
tested and rejected (-47R OOS). Auto-bench (v4.10) stays on top.

v4.12.2 (2026-12-28): OVERNIGHT BASE $100,000 -> $500,000 (Josh's call).
Exposure rule unchanged: notional = base x min(1.5, 0.15 / rv20), so at
today's 20% realized vol that is ~0.75x = ~$375,000 of VOO, never more
than $750,000 (within the paper account's cash, no margin). The 28-day
loss halt scales with it: -$6,000 -> -$30,000 (still 6% of base). The
5-year study's worst single night (-3.7% of base) is now ~-$18,500.
Silver Bullet legs and their breakers untouched.

v4.12.1 (2026-12-28): OVERNIGHT LEG - closed-market guard. 12/24 was a
1pm early close and 12/25 a holiday; the 15:57 market BUY on each day went
"unfilled" but was left working as a DAY order, so IBKR filled BOTH at
Monday's open (212 VOO) and the 09:30 exit sold them minutes later for
-$275: bought at the open instead of the close, the one thing this leg
must never do. Fixes: (1) an entry is placed only if VOO's latest 1-min
bar is less than 3 minutes old (market actually open now; early closes
and holidays journal "overnight-skip-closed"); (2) any entry or exit
order that is not filled after the wait is CANCELLED, never left working;
(3) before an exit, open VOO orders are cancelled first so two sells can
never stack into a short. No strategy change.

v4.12 (2026-12-16): INVERSE LOG (no trading change). Every real fill is also
scored in the opposite direction, after the fact, from IBKR 1-min bars, next
to the same fill scored straight. See bot/inverse_shadow.py. It places no
orders, and any error in it is logged and ignored. Results:
data/inverse_journal.csv and data/inverse_scoreboard.md.

v4.11.1 (2026-12-07): OVERNIGHT LEG FIXED - it never actually held
overnight. Two defects, both visible in data/overnight_journal.csv (12/4
and 12/7: bought 15:57, sold 20 seconds later, +$24; 12/7 twice):
  1. the exit rule "sell in regular hours after 09:30" also matched the
     poll right after the 15:57 entry. Exits now happen only BEFORE 15:50
     ET (a position seen after that is tonight's, not last night's), and
     an entry is skipped when the merged journal already shows an
     "overnight-open" row today (a second run cannot double-buy).
  2. GitHub kills a job after 6 hours. The afternoon run was being
     launched at ~10:00 ET (dispatch 09:47 + 90-min early claim), so it
     was cancelled at 15:58 ET every day - right after the entry; a fresh
     run then started, found no position, bought again, and sold again.
     bot/block_gate.py now claims the afternoon block at most 15 minutes
     early, the afternoon block now ends 16:20 instead of 16:35 (the only
     effect: a Pre-settle position still open at 16:20 is flattened 15 min
     sooner), and the cron-job.org afternoon launcher moves to 9:42 CT
     (10:42 ET), so the job clock (358 min) ends well after the block.
No strategy change otherwise; the Silver Bullet legs are untouched.

v4.11 (2026-12-04): OVERNIGHT LEG (VOO close->open), a second engine that
competes with Silver Bullet on the same account. Evidence, 5 years of
daily SPY from IBKR (Dec 2021-Dec 2026, dividends not counted): holding
only overnight (buy the close, sell the next open) made +58% with a 16%
worst drawdown while holding only intraday made +24%; the market's gain
is paid while it is closed. Sizing the overnight position to volatility
(15% target, 20-day realized, capped 1.5x) kept the return (+58%) with a
12.6% drawdown, Sharpe 1.16, +24%/+27% in the two halves; a 200-day
trend filter HURT it (cuts the best nights) and is not used. The grid of
targets/caps is smooth, so this is not a tuned number.
Mechanics: the afternoon run buys VOO at 15:57 ET (market order, RTH),
notional = $100,000 x exposure where exposure = min(1.5, 0.15 / rv20);
the next run that is connected in regular hours after 09:30:05 (normally
the morning block) sells it at market. VOO instead of SPY so the position
never collides with the SPY/QQQ legs (IBKR nets same-symbol positions):
flatten_all, the daily cutoff and fill reconciliation ignore VOO, and VOO
is never in the one-trade-per-symbol check. Own journal
(data/overnight_journal.csv) and own breaker: no new entry while the last
28 days of overnight P&L are <= -$6,000 (6% of base), self-clearing.
STOP_OVERNIGHT file next to this script disables entries. The afternoon
run now stays alive until 16:00 instead of leaving at 14:30. Silver
Bullet legs, breakers and the DU-only lock are untouched.

v4.10.1 (2026-12-03): DEPENDENCY CRASH. ib_async 3.0.0 was released on
12/2 17:26 UTC and the workflow installed whatever was newest; 3.0 returns
bar prices as decimal.Decimal, so the first window with a sweep crashed in
min_gap ("unsupported operand type(s) for *: 'decimal.Decimal' and
'float'"): 12/3 morning run died at 08:30 ET inside the pre-market window,
the afternoon block then started 4 hours late and the day traded nothing.
Fixes: the workflow pins ib_async==2.1.0 (the version every live trade so
far ran on) and fetch_bars()/bar_px() cast every price to float so a
future library change cannot take the bot down the same way. No strategy
change.

v4.10 (2026-12-01): TREND FILTER OFF + LEG AUTO-BENCH. The v4.8 trend
filter was justified only on the ES futures engine; replayed over the 28
live IBKR SPY trades (9/22-12/1) it removes 3 of the 6 winners (9/25, 9/28,
11/4 pre-market, +3R each) and keeps most losers: 12 trades -5.4R kept vs
-6.3R unfiltered. The 0.08% stop floor alone turns the same 28 trades into
14 trades +3.6R, so the floor stays and does the work; TREND_FILTER=False
(code kept). Second change: every leg now judges itself on its own live
record, no human or Claude needed. Once a proxy/window pair has 10 closed
live trades, if the last 10 sum to <= -4R and the latest of them is less
than 30 days old, the leg is BENCHED: setups are still detected and
journaled as "skip-leg-benched" but no order is placed. After 30 quiet
days the leg gets a fresh try (at half risk via earn-your-size); if it
keeps losing it benches itself again after the next 10. Applies to the
QQQ/NQ Midday leg too (live -3.7R over 7 trades vs the NQ engine's 71%:
it earns its place or sits). Breakers, DU-only lock and every leg's rules
untouched.

v4.9 (2026-12-01): MIN STOP 0.03% -> 0.08%. Audit of the engine benchmark
found it was crediting "target" on the same 5-min bar the entry filled
(order of events inside the bar unknown; 12 such wins = 28R of the ES
engine's 50R). With that artifact removed, setups whose structural stop is
tighter than 0.08% of price are the losers: ES Jun-Aug +30.2R -> +38.9R,
Sep-Nov +4.0R -> +9.7R, Oct-Nov -14.0R -> +1.9R when they are skipped
(fewer, better trades; win rate 40% -> 54% Jun-Aug). Live confirmation:
11/23 pre-market long, 0.062% stop, stopped by 7 cents of proxy noise
minutes before a +3R move. The 10/8 study that lowered the floor to 0.03%
was done against the inflated benchmark. Refusals journal as
"skip-stop-too-tight" as before. Trend filter (v4.8) kept.

v4.8 (2026-11-16): TREND FILTER. Only take a setup whose direction agrees
with the 50-bar EMA of 5-min closes at setup time (long only above it,
short only below it). Evidence, same playbook replayed on ES futures:
  Jun-Aug: 78 trades +23.7R unfiltered -> 36 trades +13.9R filtered
           (+0.30R/trade -> +0.39R/trade)
  Sep-Nov: 74 trades  -0.1R           -> 21 trades  +5.1R
  Oct-Nov: 49 trades -16.2R           -> 13 trades  -3.0R
The playbook went cold in Oct-Nov (18% winners on futures, not an
execution problem); the filter cuts ~2/3 of trades and removes most of the
counter-trend losers. Refused setups are journaled "skip-against-trend".
NQ/QQQ Midday leg is EXEMPT (too few trades to judge; record preserved).
TREND_FILTER = False turns it off.

v4.7.3 (2026-11-06): fill reconciliation + scheduling fix (gate). Two
accounting/infrastructure defects, no strategy change:
  * reconcile_fills(): at the end of every run the bot compares today's IBKR
    executions (per symbol, FIFO-matched) with today's closed journal rows.
    Any realized P&L the journal does not carry is written as an
    "unjournaled" row (qty, pts, dollars; window "unreconciled") and logged
    loudly, so the dashboard, the day/7-day/all-time breakers and the tally
    see every dollar the account actually made or lost. Found by reconciling
    30 days of get_account_trades against the journal: 10/22 13:41 ET a
    230-share SPY short at 766.34 closed at 762.19 (+$949) inside run
    39798799050 with no journal row at all (the run's Midday "signal" row
    never got a close). Mechanism still unknown - the run log is needed.
  * bot/block_gate.py: a firing that lands while today's run of a block is
    already live/finished claims the NEXT block if it starts within 90 min,
    instead of re-running the covered block for a minute. The exact-time
    pings are fixed UTC times, so after the 11/1 DST change the 14:45 UTC
    "afternoon" ping landed at 09:45 ET inside the morning block; the
    afternoon block then started only when a backup firing happened to land
    (11/3 12:46, 11/4 13:51, 11/6 12:27 ET) and the Late-morning window was
    missed on all three days. The pings themselves should also move to
    New-York clock times (02:10 / 07:10 / 10:45 ET).

v4.7.2 (2026-11-03): fresh off-hours price. 11/3 pre-market: the streaming
ticker's "last" was stale by >2 points at 8:30 (pre-market ticks are sparse
on the paper feed), so the stop-breach guard let a SELL limit at 751.28 go
out with the market already at 753.65, above its 752.30 stop; it filled
there, the bracket stop-limit triggered at once, and the software stop was
blind for 30 min (same stale ticker) while price sat up to 2.3R past the
stop - a 10/14 repeat waiting to happen (it closed +0.82R by luck when the
stop-limit's 752.81 limit filled). Fix (execution only): every price-based
decision (stop-breach guard, pre-fill invalidation, software stop, chase,
breakeven, exit reference prices) now goes through fresh_px(), which off
hours reads the latest 1-min TRADES bar from IBKR (forming bar included,
cached 10 s per symbol) instead of the ticker, and in regular hours falls
back to that bar when the ticker has no last. Detection and sizing unchanged.

v4.7.1 (2026-10-26): three execution guards.
  * pre-fill invalidation: a resting entry whose stop price has already
    traded is cancelled instead of left to fill through the stop (10/23
    pre-market: buy limit 761.94 filled at 760.79, below its 761.14 stop,
    then stopped for -$59; harmless thanks to the stop-limit, but pointless)
  * one-at-a-time per symbol: no new SPY (or QQQ) entry while a position or
    working entry already exists in that symbol - IBKR nets same-symbol
    trades into one position and the journal can't tell them apart (9/25)
  * chase deadline buffer 5 -> 2 min before window close (10/22 midday
    chase missed by seconds)
  Journal outcomes added: "skip-invalidated" (pre-fill cancel),
  "skip-position-open".

v4.7 (2026-10-20): CHASE. If the limit at the gap edge is still unfilled
CHASE_AFTER_MIN minutes after placement and price has already moved in the
trade's direction past the entry (the setup "ran away", e.g. 10/20 late-
morning short: price never retraced to 771.25 and fell to target without us),
cancel the resting bracket and enter at a marketable limit. Stop stays on
structure; target = R x the new (wider) risk; size from the same $ risk
budget, so a chased trade risks the same dollars on a wider stop. Only
inside the window, only if the new stop distance is <= 1.5x the leg's cap.
Replay on SPY/QQQ bars Jun-Oct: +0.6R Jun-Aug, +0.8R Sep-Oct, ~17 extra
trades over 4 months; modest, positive in both halves. Journaled as a second
"signal" row (the chase entry) after the original.

v4.6.1 (2026-10-20): paper-evaluation limits. The 7-day breaker (-$5,000)
kept re-tripping on the 10/14 bug loss and blocked the test the fixes need;
raised to -$10,000 and all-time to -$20,000. Daily -$2,000 and the % drawdown
breakers are unchanged. Also: IBKR error/reject messages now go to the bot
log, and an order IBKR cancels or rejects before it fills is journaled as
"rejected" instead of vanishing silently.

v4.6 (2026-10-16): off-hours stop protection. 10/14 pre-market: the bracket
stop (a plain STP) could not execute before 9:30 - IBKR will not run a
triggered stop-market for US stocks outside regular hours - so a 1R loser
was held until the open and closed at -4.36R (-$4,361), which then tripped
the 7-day breaker. Fixes (execution only; detection unchanged):
  * off-hours brackets use a STOP-LIMIT (limit 0.5R past the trigger)
  * software stop: every poll, if price is past the stop-limit's limit
    (the resting stop failed), cancel the bracket and exit for real
  * refuse an entry whose stop is already breached (skip-invalidated)
  * off-hours flatten/time-exit use marketable limits, not market orders
  * a breaker halt is written to sb_halt.txt so the dashboard says so

v4.5 (2026-10-13): regular-session windows detect on 9:30-16:00 bars only,
matching the validated replay (live bot had been reading pre-market bars
into its sweep lookback -> different setups than the ones that tested positive).

v4.4.1 (2026-10-09): off-hours "no quote" no longer refuses the order (it was
blocking pre-market, the best live window, since Oct 1).

v4.4 (2026-10-09): "earn your size" - each window trades at half risk while
its cumulative LIVE R is negative, full risk once it is back >= 0.

v4.3.1 (2026-10-08): min-stop floor 0.05%->0.03% (fill study), one journal
row per setup (signal | skip-reason).

v4.3 (2026-10-07): 2-cent entry shade (fill study: +31%% total R on SPY/QQQ
bars, held on train/holdout split) on top of v4.2 execution hygiene on top of v4.1 — uniform $1,000 risk
per trade (notional cap raised to $2M + 0.05% minimum stop distance) and an
off-hours spread filter (skip entries when live spread > 15% of the stop
distance). Signal detection, targets, windows and holds are UNCHANGED.

v4.1 (window scan + grid tuned 2026-09-24 on ES/NQ 5-min data,
Jun 9 - Aug 31 train, Sep 1-24 holdout; v3 stays the spec for real futures):

    SPY (proxy for ES):  London 3-4a           .. 3R, sweep stop, 2h hold
                         Pre-market 8-9a       .. 3R, sweep stop, 2h hold
                         NYMEX open 9-10a      .. 3R, sweep stop, 1h hold, BE +1R
                         Late-morning 11a-12p  .. 2.5R, sweep stop, 1h, BE +1R
                         Midday 12-1p          .. 2R, GAP stop, 1h hold
                         Pre-settle 1:30-2:30p .. 3R, GAP stop, 3h hold
    QQQ (proxy for NQ):  Midday 12-1p          .. v3 kept (1R, sweep, 2h)
    CL: not traded (no profitable configuration in the data)

Detection logic is a line-for-line port of update.py rules v1.1
(sweep of prior 2h extreme -> FVG with displacement -> limit at gap edge,
stop beyond sweep or gap edge, R-multiple target, time exit, one
trade per window).

SAFETY:
  * Refuses to run unless every managed account starts with "DU" (paper).
  * Connects only to paper API ports (4002 IB Gateway paper, 7497 TWS paper).
  * One trade per window per day. Daily loss cutoff. Kill switch file.
  * --dry-run mode logs setups without sending any order.

Run:  python3 sb_paper_bot.py            (live paper trading)
      python3 sb_paper_bot.py --dry-run  (signals only, no orders)
Stop: create a file named STOP next to this script (flattens + exits),
      or Ctrl-C.
"""

import csv
import os
import sys
import time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

try:
    from ib_async import IB, Stock, LimitOrder, StopOrder, StopLimitOrder, MarketOrder, util
except ImportError:
    try:
        from ib_insync import IB, Stock, LimitOrder, StopOrder, StopLimitOrder, MarketOrder, util
    except ImportError:
        sys.exit("Install the API library first:  pip3 install ib_async")

try:
    import inverse_shadow            # v4.12: log only, never required to trade
except Exception as _e:
    inverse_shadow = None
    print(f"inverse log unavailable: {_e}", flush=True)

NY = ZoneInfo("America/New_York")
HERE = os.path.dirname(os.path.abspath(__file__))

# ---------------- configuration ----------------
PAPER_PORTS = [4002, 7497]        # IB Gateway paper, TWS paper. NEVER 4001/7496.
CLIENT_ID = 7
RISK_DOLLARS = 1000.0             # $ risked per trade (0.1% of the $1M sim account)
MAX_DAILY_LOSS = 2000.0           # stop trading for the day at -$2,000 realized
WEEK_LOSS_HALT = 10000.0          # circuit breaker: halt if last 7 days <= -$10,000 (v4.6.1)
TOTAL_LOSS_HALT = 20000.0         # circuit breaker: halt if all-time <= -$20,000 (v4.6.1)

# Tiered drawdown breakers (fire on actual P&L, % of account equity):
#   daily DD > 2%  -> all position sizes cut 50% for the rest of the day
#   daily DD > 3%  -> close ALL, halt rest of day
#   weekly DD > 5% -> sizes cut 50% for the rest of the ISO week
#   weekly DD > 7% -> close ALL, halt rest of week
#   peak DD > 10%  -> halt ALL trading; a "halted" row is written to the
#                     journal and trading stays halted until that row is
#                     manually deleted from data/bot_journal.csv
DAILY_DD_REDUCE, DAILY_DD_HALT = 0.02, 0.03
WEEK_DD_REDUCE, WEEK_DD_HALT = 0.05, 0.07
PEAK_DD_HALT = 0.10
MAX_RISK_PCT = 0.01               # hard cap: risk per trade <= 1% of equity
# v4.2: raised so the full $1,000 risk budget is reachable with stops as
# tight as MIN_STOP_FRAC (0.05%): $1,000 / 0.0005 = $2M notional. Within
# intraday margin on the $1M paper account. Before this, most trades were
# notional-capped at $400k and risked far less than budgeted, which made
# dollar P&L disagree with R.
MAX_POSITION_VALUE = 2_000_000.0  # sanity cap on notional per trade
# v4.3.1: floor lowered 0.05% -> 0.03%. The 0.05% value was chosen from
# sizing arithmetic, not outcomes; the fill study (71 days SPY/QQQ, 2c shade)
# shows it refusing 44 of 85 setups and costing ~14R: total R +25.6 at 0.05%,
# +39.6 at 0.03%, better on both halves of a Jun-Aug / Sep-Oct split. Trades
# in the 0.03-0.05% band hit the $2M notional cap and risk ~$600-1,000
# instead of a full $1,000 - accepted; R stays honest, dollars run a bit light.
MIN_STOP_FRAC = 0.0012            # v4.13: skip setups with stops tighter than
                                  # 0.12% of price (inside spread noise); was
                                  # 0.08% (v4.9), 0.03% (v4.3.1), 0.05% (v4.2)
# v4.3: shade the entry limit 2 cents past the FVG edge. Fill study on 71
# days of SPY/QQQ 5-min bars: fills 61%->66%, total R +22.6->+29.7, and the
# improvement held on both halves of a Jun-Aug / Sep-Oct split. Fixes the
# adverse-selection leak where winners retrace almost-but-not-quite to the
# edge (losers always fill; winners were escaping unfilled).
ENTRY_SHADE = 0.02
SPREAD_MAX_FRAC = 0.15            # v4.2: off-hours, skip entries when the
                                  # live spread exceeds 15% of stop distance
POLL_SECONDS = 20
KILL_FILE = os.path.join(HERE, "STOP")
JOURNAL = os.path.join(HERE, "sb_bot_journal.csv")

# Strategy constants — must match update.py rules v1.1
LOOKBACK = 24            # bars (2h of 5-min) for the sweep reference extreme
MAX_HOLD = 24            # bars (2h) default max hold after fill
TICK = 0.01              # ETF tick
# v4.6 off-hours protection
STOP_CUSHION_R = 0.5     # stop-limit's limit sits 0.5R past its trigger
CHASE_AFTER_MIN = 15     # v4.7: unfilled this long + price ran away -> chase
CHASE_MAX_STOP_MULT = 1.5   # chased stop distance <= 1.5x the leg's cap
CHASE_SLIP = 0.03        # marketable limit: this far through last price
OFFHOURS_EXIT_SLIP = 0.003   # off-hours exits: limit 0.3% through last price
HALT_FILE = os.path.join(HERE, "sb_halt.txt")

# v4.11 overnight leg (see changelog). Separate symbol, journal, breaker.
OVERNIGHT = {
    "on": True, "sym": "VOO", "base": 500_000.0,   # $ notional at 1.0x exposure (v4.12.2)
    "target_vol": 0.15, "max_lev": 1.5, "vol_n": 20,
    "entry": (15, 57, 0), "deadline": (15, 59, 30), "exit": (9, 30, 5),
    "halt_28d": 30000.0,                           # no entries while 28-day P&L <= -$30,000 (6% of base)
}
ON_JOURNAL = os.path.join(HERE, "sb_overnight_journal.csv")
ON_KILL = os.path.join(HERE, "STOP_OVERNIGHT")
ON_COLS = ["date", "proxy", "window", "qty", "entry", "exit", "outcome",
           "pts", "dollars", "exposure", "note"]


def is_rth(now=None):
    now = now or datetime.now(NY)
    return now.weekday() < 5 and (9, 30) <= (now.hour, now.minute) < (16, 0)


def live_px(tk):
    """Last trade price from a streaming ticker, or None. Never falls back
    to tk.close - that is YESTERDAY's close and would fake a stop-out."""
    if tk is None:
        return None
    v = tk.last
    if v is not None and v == v and v > 0:
        return float(v)
    return None


_PX_CACHE = {}   # symbol -> (monotonic time, price): v4.7.2 bar-price cache
FRESH_PX_TTL = 10.0


def bar_px(ib, contract):
    """v4.7.2: last traded price from IBKR's 1-min TRADES bars, forming bar
    included - a second source that cannot go stale the way the off-hours
    streaming ticker did on 11/3. None on any failure. Cached per symbol so
    one poll never sends the same request twice (pacing)."""
    key = getattr(contract, "symbol", str(contract))
    t = time.monotonic()
    hit = _PX_CACHE.get(key)
    if hit and t - hit[0] < FRESH_PX_TTL:
        return hit[1]
    try:
        raw = ib.reqHistoricalData(
            contract, endDateTime="", durationStr="300 S",
            barSizeSetting="1 min", whatToShow="TRADES", useRTH=False,
            formatDate=2)
        px = float(raw[-1].close) if raw else None
        if px is not None and not (px == px and px > 0):
            px = None
    except Exception as e:
        log(f"bar price fetch failed for {key}: {e}")
        px = None
    _PX_CACHE[key] = (t, px)
    return px


def fresh_px(ib, contract, tk):
    """v4.7.2: the price every execution decision uses. Off hours the 1-min
    bar is the primary source (the ticker's last lagged the market by >2
    points on 11/3 pre-market); in regular hours the ticker is primary and
    the bar is the fallback when it has no last."""
    if is_rth():
        return live_px(tk) or bar_px(ib, contract)
    return bar_px(ib, contract) or live_px(tk)


def exit_order(action, qty, ref_px=None):
    """Market order in regular hours. Off-hours IBKR rejects/holds market
    orders on US stocks, so use a marketable limit through the last price."""
    if is_rth() or not ref_px:
        o = MarketOrder(action, qty)
    else:
        px = ref_px * (1 + OFFHOURS_EXIT_SLIP) if action == "BUY" \
            else ref_px * (1 - OFFHOURS_EXIT_SLIP)
        o = LimitOrder(action, qty, round(px, 2))
    o.outsideRth = True
    return o


def write_halt(reason):
    try:
        with open(HALT_FILE, "w") as f:
            f.write(reason.replace("\n", " ")[:300])
    except Exception:
        pass

def min_gap(p):  return max(0.01, p * 1.7e-5)    # relative thresholds, as ES/CL
def max_stop(p): return p * 0.002

# v4 legs. Each dict: window start in minutes after NY midnight, target R,
# stop_mode ("sweep" = beyond the sweep extreme, "gap" = beyond the far gap
# edge), max_hold in 5-min bars, breakeven (move stop to entry once +1R
# trades), stop_frac (max stop distance as fraction of price).
LEGS = [
    {"sym": "SPY", "window": "London 3-4a",           "wmin": 180,
     "target_r": 3.0, "stop_mode": "sweep", "max_hold": 24,
     "breakeven": False, "stop_frac": 0.002},
    {"sym": "SPY", "window": "Pre-market 8-9a",       "wmin": 480,
     "target_r": 3.0, "stop_mode": "sweep", "max_hold": 24,
     "breakeven": False, "stop_frac": 0.003},   # v4.1
    {"sym": "SPY", "window": "NYMEX open 9-10a",      "wmin": 540,
     "target_r": 3.0, "stop_mode": "sweep", "max_hold": 12,
     "breakeven": True,  "stop_frac": 0.0015},
    {"sym": "SPY", "window": "Late-morning 11a-12p",  "wmin": 660,
     "target_r": 2.5, "stop_mode": "sweep", "max_hold": 12,
     "breakeven": True,  "stop_frac": 0.003},   # v4.1: best Sept holdout
    {"sym": "QQQ", "window": "Midday 12-1p",          "wmin": 720,
     "target_r": 1.0, "stop_mode": "sweep", "max_hold": 24,
     "breakeven": False, "stop_frac": 0.002},   # v3 kept: beat tuned on holdout
    {"sym": "SPY", "window": "Midday 12-1p",          "wmin": 720,
     "target_r": 2.0, "stop_mode": "gap",   "max_hold": 12,
     "breakeven": False, "stop_frac": 0.002},   # v4.1
    {"sym": "SPY", "window": "Pre-settle 1:30-2:30p", "wmin": 810,
     "target_r": 3.0, "stop_mode": "gap",   "max_hold": 36,
     "breakeven": False, "stop_frac": 0.002},
]
PROXY_OF = {"SPY": "ES", "QQQ": "NQ"}

# Cloud "block" mode: GitHub Actions runs one block per job. SB_BLOCK env
# selects the legs and sets a hard end-of-block flatten. (minutes after NY
# midnight: start, end, window names)
BLOCKS = {
    "london":    (145, 370, ["London 3-4a"]),
    "morning":   (445, 655, ["Pre-market 8-9a", "NYMEX open 9-10a"]),
    "afternoon": (656, 980, ["Late-morning 11a-12p", "Midday 12-1p",
                             "Pre-settle 1:30-2:30p"]),   # v4.11.1: ends 16:20
}

# ---------------- detection (ported verbatim from update.py) ----------------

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


def detect_setup(bars, day, wmin, target_r,
                 tick=TICK, min_gap_fn=min_gap, max_stop_fn=max_stop,
                 stop_mode="sweep"):
    """Given completed 5-min bars (dicts with ny/o/h/l/c), return the setup
    for `day`'s window starting at `wmin` minutes after NY midnight, or None.
    Identical decision path to update.py run_backtest up to order placement.
    stop_mode "sweep" places the stop beyond the sweep extreme (v3);
    "gap" places it beyond the far gap edge (v4 pre-settle leg)."""
    wopen = datetime(day.year, day.month, day.day, tzinfo=NY) + timedelta(minutes=wmin)
    wclose = wopen + timedelta(hours=1)
    scan_start = wopen - timedelta(minutes=30)
    idx = [i for i, b in enumerate(bars) if scan_start <= b["ny"] < wclose]
    if not idx:
        return None
    i0, i1 = idx[0], idx[-1] + 1
    win_idx = [i for i in idx if bars[i]["ny"] >= wopen]
    if len(win_idx) < 4:
        return None
    sw = find_sweep(bars, i0, i1)
    if not sw:
        return None
    si, bias, sweep_ext = sw
    fvg = find_fvg(bars, max(si + 1, win_idx[0]), i1, bias, min_gap_fn)
    if not fvg:
        return None
    fi, gfar, gnear = fvg
    entry = gnear
    if stop_mode == "gap":
        stop = gfar - tick if bias == "bull" else gfar + tick
    else:
        stop = sweep_ext - tick if bias == "bull" else sweep_ext + tick
    if bias == "bull" and stop >= entry:
        return None
    if bias == "bear" and stop <= entry:
        return None
    risk = abs(entry - stop)
    if risk <= 0 or risk > max_stop_fn(entry):
        return None
    tgt = entry + target_r * risk if bias == "bull" else entry - target_r * risk
    return {
        "bias": bias, "entry": round(entry, 2), "stop": round(stop, 2),
        "target": round(tgt, 2), "risk": risk,
        "sweep_time": bars[si]["ny"], "fvg_time": bars[fi]["ny"],
        "wopen": wopen, "wclose": wclose,
    }


# ---------------- live plumbing ----------------

def log(msg):
    line = f"[{datetime.now(NY):%Y-%m-%d %H:%M:%S}] {msg}"
    print(line, flush=True)
    with open(os.path.join(HERE, "sb_bot.log"), "a") as f:
        f.write(line + "\n")


def journal_row(row):
    new = not os.path.exists(JOURNAL)
    with open(JOURNAL, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=[
            "date", "proxy", "market", "window", "bias", "qty", "entry",
            "stop", "target", "exit", "outcome", "pts", "r", "dollars"])
        if new:
            w.writeheader()
        w.writerow(row)


def record_close(m, entry_px, exit_px, outcome):
    """Journal a completed trade with realized numbers."""
    sign = 1 if m["side"] == "BUY" else -1
    pts = (exit_px - entry_px) * sign
    dollars = pts * m["qty"]
    r = pts / m["risk"] if m["risk"] else 0.0
    journal_row({
        "date": str(datetime.now(NY).date()), "proxy": m["symbol"],
        "market": PROXY_OF[m["symbol"]], "window": m["window"],
        "bias": "bull" if m["side"] == "BUY" else "bear", "qty": m["qty"],
        "entry": round(entry_px, 2), "stop": "", "target": "",
        "exit": round(exit_px, 2), "outcome": outcome,
        "pts": round(pts, 2), "r": round(r, 2), "dollars": round(dollars, 2)})
    log(f"CLOSED {m['symbol']} {m['window']} {outcome} {pts:+.2f} pts "
        f"({r:+.2f}R, ${dollars:+.0f})")


def journal_rows():
    """All journal rows, local + the repo copy cloud runs commit, deduped."""
    rows, seen = [], set()
    repo_journal = os.path.join(os.path.dirname(HERE), "data", "bot_journal.csv")
    for p in (JOURNAL, repo_journal):
        if os.path.exists(p):
            with open(p) as f:
                for r in csv.DictReader(f):
                    key = tuple(sorted(r.items()))
                    if key not in seen:
                        seen.add(key)
                        rows.append(r)
    return rows


def _dollars(r):
    try:
        return float(r.get("dollars") or 0)
    except ValueError:
        return 0.0


def log_breaker(kind, detail, equity, closed_positions, halt_row=False):
    """Log every trigger: breaker type, actual DD, equity, positions closed."""
    log(f"BREAKER {kind}: {detail} · equity ${equity:,.0f} · "
        f"positions closed: {closed_positions}")
    if halt_row:
        # a 'halted' row persists via the journal commit; deleting it from
        # data/bot_journal.csv is the manual reset the peak breaker requires
        already = any(r.get("outcome") == "halted" and r.get("window") == kind
                      for r in journal_rows())
        if not already:
            journal_row({"date": str(datetime.now(NY).date()), "proxy": "-",
                         "market": "-", "window": kind, "bias": "-", "qty": "",
                         "entry": "", "stop": "", "target": "", "exit": "",
                         "outcome": "halted", "pts": "", "r": "", "dollars": ""})


def window_live_r(sym, wname):
    """v4.4: cumulative live R and trade count for one proxy/window pair,
    from the merged journal (closed trades only)."""
    n, tot = 0, 0.0
    for r in journal_rows():
        o = str(r.get("outcome") or "")
        if (r.get("proxy") == sym and r.get("window") == wname
                and o not in ("", "signal", "halted") and not o.startswith("skip")
                and str(r.get("dollars") or "") != ""):
            try:
                tot += float(r.get("r") or 0); n += 1
            except ValueError:
                pass
    return n, tot


BENCH_TRADES = 10      # v4.10: judge a leg on its last 10 closed live trades
BENCH_R = -4.0         # ... bench it when they sum to <= -4R
BENCH_DAYS = 30        # ... and let it try again after 30 quiet days


def window_bench(sym, wname, today):
    """v4.10: (benched?, n_recent, r_recent, last_date) for a proxy/window
    pair from the merged journal. Benched when the last BENCH_TRADES closed
    trades sum to <= BENCH_R and the latest of them is < BENCH_DAYS old."""
    closed = []
    for r in journal_rows():
        o = str(r.get("outcome") or "")
        if (r.get("proxy") == sym and r.get("window") == wname
                and o not in ("", "signal", "halted") and not o.startswith("skip")
                and str(r.get("dollars") or "") != ""):
            try:
                closed.append((str(r.get("date") or ""), float(r.get("r") or 0)))
            except ValueError:
                pass
    closed.sort(key=lambda x: x[0])
    recent = closed[-BENCH_TRADES:]
    if len(recent) < BENCH_TRADES:
        return False, len(recent), sum(x[1] for x in recent), (recent[-1][0] if recent else "")
    r_recent = sum(x[1] for x in recent)
    last = recent[-1][0]
    try:
        age = (today - date.fromisoformat(last)).days
    except ValueError:
        age = 0
    benched = r_recent <= BENCH_R and age < BENCH_DAYS
    return benched, len(recent), r_recent, last


RTH_FILTER_FROM_WMIN = 540   # v4.5: windows opening at/after 9:00 ET use
                             # 9:30-16:00 bars only (London & pre-market keep
                             # extended-hours bars - they need them)
TREND_FILTER = False    # v4.8 filter, OFF since v4.10 (live replay: it
                        # removed 3 of 6 winners); True re-enables it
TREND_EMA_N = 50
TREND_EXEMPT_SYMS = {"QQQ"}   # NQ/QQQ Midday leg keeps its own record


def ema_last(bars, n=TREND_EMA_N):
    """EMA of 5-min closes over the whole fetched series; value at the last
    completed bar. None if fewer than n bars."""
    if len(bars) < n:
        return None
    k = 2.0 / (n + 1)
    e = bars[0]["c"]
    for b in bars[1:]:
        e = e + (b["c"] - e) * k
    return e


EARN_SIZE_MULT = 0.5   # v4.4: windows with a negative live record trade at
                       # half risk until their cumulative live R is back >= 0


def time_of_day(h, m, s=0):
    return datetime.now(NY).replace(hour=h, minute=m, second=s, microsecond=0).time()


def on_journal(row):
    new = not os.path.exists(ON_JOURNAL)
    with open(ON_JOURNAL, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=ON_COLS)
        if new:
            w.writeheader()
        w.writerow({k: row.get(k, "") for k in ON_COLS})


def on_rows():
    rows, seen = [], set()
    repo = os.path.join(os.path.dirname(HERE), "data", "overnight_journal.csv")
    for p in (ON_JOURNAL, repo):
        if os.path.exists(p):
            with open(p) as f:
                for r in csv.DictReader(f):
                    key = tuple(sorted(r.items()))
                    if key not in seen:
                        seen.add(key); rows.append(r)
    return rows


def on_loss_28d(today):
    cutoff = str(today - timedelta(days=28))
    tot = 0.0
    for r in on_rows():
        if r.get("outcome") == "overnight" and (r.get("date") or "") >= cutoff:
            try:
                tot += float(r.get("dollars") or 0)
            except ValueError:
                pass
    return tot


def on_exposure(ib, contract):
    """exposure = min(max_lev, target_vol / realized 20-day vol of daily
    closes), plus the vol and last close it was computed from."""
    raw = ib.reqHistoricalData(
        contract, endDateTime="", durationStr="3 M", barSizeSetting="1 day",
        whatToShow="TRADES", useRTH=True, formatDate=2)
    closes = [float(b.close) for b in raw if b.close is not None]
    n = OVERNIGHT["vol_n"]
    if len(closes) < n + 2:
        return None, None, (closes[-1] if closes else None)
    rets = [closes[i] / closes[i - 1] - 1 for i in range(1, len(closes))][-n:]
    mu = sum(rets) / n
    rv = (sum((x - mu) ** 2 for x in rets) / n) ** 0.5 * (252 ** 0.5)
    if rv <= 0:
        return None, rv, closes[-1]
    return min(OVERNIGHT["max_lev"], OVERNIGHT["target_vol"] / rv), rv, closes[-1]


def _wait_fill(ib, trade, secs):
    for _ in range(secs):
        ib.sleep(1)
        if trade.orderStatus.status in ("Filled", "Cancelled", "ApiCancelled", "Inactive"):
            break
    if trade.orderStatus.status not in ("Filled", "Cancelled", "ApiCancelled", "Inactive"):
        try:
            ib.cancelOrder(trade.order)
            ib.sleep(2)
        except Exception as e:
            log(f"cancel of unfilled overnight order failed: {e}")
    return trade.orderStatus.avgFillPrice or None, int(trade.orderStatus.filled or 0)


def _last_bar_age(ib, contract):
    """Seconds since VOO's latest 1-min TRADES bar, or None. Large = the
    market is not trading right now (holiday, early close)."""
    try:
        raw = ib.reqHistoricalData(
            contract, endDateTime="", durationStr="600 S",
            barSizeSetting="1 min", whatToShow="TRADES", useRTH=True,
            formatDate=2)
        if not raw:
            return None
        t = raw[-1].date
        if not isinstance(t, datetime):
            return None
        return (datetime.now(t.tzinfo) - t).total_seconds()
    except Exception as e:
        log(f"last-bar check failed: {e}")
        return None


def _cancel_open_orders(ib, sym):
    for tr in list(ib.openTrades()):
        if getattr(tr.contract, "symbol", "") == sym:
            ib.cancelOrder(tr.order)
    ib.sleep(1)


def overnight_step(ib, contract, now, today, block, dry, state):
    """v4.11. EXIT: any run, regular hours after 09:30:05, VOO position
    exists -> sell at market, journal the round trip (entry = IBKR avgCost).
    ENTRY: afternoon run, 15:57-15:59:30, no position -> buy at market,
    sized by on_exposure(). Both idempotent per day."""
    sym = OVERNIGHT["sym"]
    pos = next((p for p in ib.positions()
                if p.contract.symbol == sym and p.position), None)
    t = now.time()
    # v4.11.1: only LAST NIGHT's position is sold (regular hours, before
    # 15:50); after that any VOO position is tonight's and is kept
    if (pos and pos.position > 0 and state["exited"] != today
            and time_of_day(*OVERNIGHT["exit"]) <= t < time_of_day(15, 50)):
        state["exited"] = today
        qty = int(abs(pos.position))
        entry_px = float(pos.avgCost or 0)
        if dry:
            log(f"OVERNIGHT dry-run: would SELL {qty} {sym}")
            return
        _cancel_open_orders(ib, sym)    # v4.12.1: never stack two sells
        o = MarketOrder("SELL", qty)
        tr = ib.placeOrder(contract, o)
        fill, filled = _wait_fill(ib, tr, 90)
        if not fill or filled < qty:
            log(f"OVERNIGHT EXIT NOT FILLED ({filled}/{qty}) - status {tr.orderStatus.status}")
            state["exited"] = None     # try again next poll
            return
        pts = fill - entry_px
        on_journal({"date": str(today), "proxy": sym, "window": "Overnight close->open",
                    "qty": qty, "entry": round(entry_px, 2), "exit": round(fill, 2),
                    "outcome": "overnight", "pts": round(pts, 2),
                    "dollars": round(pts * qty, 2), "exposure": "", "note": ""})
        log(f"OVERNIGHT CLOSED {sym}: {qty} @ {entry_px:.2f} -> {fill:.2f} = "
            f"${pts * qty:+,.0f}")
        return
    if (block == "afternoon" and not pos and state["entered"] != today
            and time_of_day(*OVERNIGHT["entry"]) <= t < time_of_day(*OVERNIGHT["deadline"])):
        state["entered"] = today
        # v4.11.1: a second run the same afternoon must not buy again
        if any(r.get("date") == str(today) and r.get("outcome") == "overnight-open"
               for r in on_rows()):
            log("OVERNIGHT: already bought today per the journal - no second entry")
            return
        loss = on_loss_28d(today)
        if loss <= -OVERNIGHT["halt_28d"]:
            on_journal({"date": str(today), "proxy": sym, "window": "Overnight close->open",
                        "outcome": "overnight-skip-halt",
                        "note": f"28-day overnight P&L ${loss:.0f}"})
            log(f"OVERNIGHT HALT: 28-day P&L ${loss:,.0f} <= -${OVERNIGHT['halt_28d']:,.0f}")
            return
        exp, rv, px = on_exposure(ib, contract)
        live = fresh_px(ib, contract, None) or px
        if not exp or not live:
            on_journal({"date": str(today), "proxy": sym, "window": "Overnight close->open",
                        "outcome": "overnight-skip-nodata", "note": f"exp={exp} px={live}"})
            log("OVERNIGHT skipped: no sizing data")
            return
        qty = int(OVERNIGHT["base"] * exp / live)
        if qty < 1:
            return
        if dry:
            on_journal({"date": str(today), "proxy": sym, "window": "Overnight close->open",
                        "qty": qty, "entry": round(live, 2), "outcome": "overnight-dry",
                        "exposure": round(exp, 2), "note": f"rv20 {rv:.1%}"})
            log(f"OVERNIGHT dry-run: would BUY {qty} {sym} @ ~{live:.2f} ({exp:.2f}x)")
            return
        # v4.12.1: only buy while the market is actually trading (an early
        # close or holiday leaves a DAY order to fill at the next open)
        age = _last_bar_age(ib, contract)
        if age is None or age > 180:
            on_journal({"date": str(today), "proxy": sym, "window": "Overnight close->open",
                        "outcome": "overnight-skip-closed",
                        "note": f"last trade {age if age is None else int(age)}s ago"})
            log(f"OVERNIGHT skipped: market not trading now (last bar {age}s ago)")
            return
        o = MarketOrder("BUY", qty)
        tr = ib.placeOrder(contract, o)
        fill, filled = _wait_fill(ib, tr, 60)
        on_journal({"date": str(today), "proxy": sym, "window": "Overnight close->open",
                    "qty": filled or qty, "entry": round(fill or live, 2),
                    "outcome": "overnight-open" if filled else "overnight-unfilled",
                    "exposure": round(exp, 2), "note": f"rv20 {rv:.1%}"})
        log(f"OVERNIGHT OPEN {sym}: {filled}/{qty} @ {fill or live:.2f} "
            f"(exposure {exp:.2f}x, rv20 {rv:.1%}, ${OVERNIGHT['base'] * exp:,.0f})")


def risk_state(equity, intraday_pnl=0.0):
    """Evaluate the tiered breakers. Returns (halt_reason|None, size_factor)."""
    rows = [r for r in journal_rows() if r.get("outcome") not in
            (None, "", "signal", "halted")]
    today = datetime.now(NY).date()
    iso = today.isocalendar()

    if any(r.get("outcome") == "halted" and str(r.get("window", "")).startswith("PEAK")
           for r in journal_rows()):
        return ("PEAK-DD lock present in journal — manual deletion required "
                "to resume"), 0.0

    day_pnl = sum(_dollars(r) for r in rows if r.get("date") == str(today))
    day_pnl = min(day_pnl, day_pnl + intraday_pnl)  # include live fills if worse
    week_pnl = 0.0
    cum, peak, by_date = 0.0, 0.0, sorted(rows, key=lambda r: r.get("date") or "")
    for r in by_date:
        cum += _dollars(r)
        peak = max(peak, cum)
        d = r.get("date") or ""
        try:
            dt = datetime.strptime(d, "%Y-%m-%d").date()
            if dt.isocalendar()[:2] == iso[:2]:
                week_pnl += _dollars(r)
        except ValueError:
            pass
    peak_dd = (peak - cum) / equity if equity else 0.0
    day_dd = max(0.0, -day_pnl) / equity if equity else 0.0
    week_dd = max(0.0, -week_pnl) / equity if equity else 0.0

    if peak_dd > PEAK_DD_HALT:
        return f"peak drawdown {peak_dd*100:.1f}% > {PEAK_DD_HALT*100:.0f}%", 0.0
    if week_dd > WEEK_DD_HALT:
        return f"weekly drawdown {week_dd*100:.1f}% > {WEEK_DD_HALT*100:.0f}%", 0.0
    if day_dd > DAILY_DD_HALT:
        return f"daily drawdown {day_dd*100:.1f}% > {DAILY_DD_HALT*100:.0f}%", 0.0
    factor = 1.0
    if day_dd > DAILY_DD_REDUCE or week_dd > WEEK_DD_REDUCE:
        factor = 0.5
    return None, factor


def circuit_breaker_reason():
    """Cumulative kill switch: reads the full journal history (local + the
    repo copy that cloud runs commit) and halts on sustained losses. Trips
    without any manual monitoring; resets only by editing the limits or the
    journal, which is deliberate."""
    closed = [r for r in journal_rows()
              if r.get("outcome") not in (None, "", "signal", "halted")]
    total = sum(_dollars(r) for r in closed)
    cutoff = str((datetime.now(NY) - timedelta(days=7)).date())
    recent = sum(_dollars(r) for r in closed if (r.get("date") or "") >= cutoff)
    if recent <= -WEEK_LOSS_HALT:
        # when does the losing stretch roll out of the 7-day window
        # (assuming no new trades)? say so, so the halt isn't a mystery
        resume = ""
        d = datetime.now(NY).date()
        for _ in range(10):
            d += timedelta(days=1)
            c2 = str(d - timedelta(days=7))
            if sum(_dollars(r) for r in closed if (r.get("date") or "") >= c2) > -WEEK_LOSS_HALT:
                while d.weekday() >= 5:
                    d += timedelta(days=1)
                resume = f"; resumes automatically {d:%a %b %-d}"
                break
        return (f"7-day realized PnL ${recent:,.0f} breached "
                f"-${WEEK_LOSS_HALT:,.0f}{resume}")
    if total <= -TOTAL_LOSS_HALT:
        return f"all-time realized PnL ${total:,.0f} breached -${TOTAL_LOSS_HALT:,.0f}"
    return None


def fetch_bars(ib, contract):
    """Completed 5-min bars for today + yesterday, NY timestamps."""
    raw = ib.reqHistoricalData(
        contract, endDateTime="", durationStr="2 D", barSizeSetting="5 mins",
        whatToShow="TRADES", useRTH=False, formatDate=2)
    bars = []
    for b in raw:
        t = b.date if isinstance(b.date, datetime) else None
        if t is None:
            continue
        bars.append({"ny": t.astimezone(NY), "o": float(b.open),
                     "h": float(b.high), "l": float(b.low), "c": float(b.close)})
    # drop the still-forming bar
    now = datetime.now(NY)
    if bars and bars[-1]["ny"] + timedelta(minutes=5) > now:
        bars.pop()
    return bars


def kill_requested():
    return os.path.exists(KILL_FILE)


def flatten_all(ib, tickers=None):
    for tr in list(ib.openTrades()):
        ib.cancelOrder(tr.order)
    ib.sleep(1)
    for pos in ib.positions():
        if pos.position == 0:
            continue
        c = pos.contract
        if c.symbol not in PROXY_OF:
            continue   # v4.11: the overnight VOO position is not ours to flatten
        c.exchange = "SMART"
        action = "SELL" if pos.position > 0 else "BUY"
        ref = fresh_px(ib, c, (tickers or {}).get(c.symbol)) or pos.avgCost
        o = exit_order(action, abs(pos.position), ref)
        ib.placeOrder(c, o)
        log(f"FLATTEN {action} {abs(pos.position)} {c.symbol}")
    ib.sleep(2)


def realized_pnl_today(fills):
    """Realized $ from this bot's fills today (FIFO per symbol)."""
    from collections import deque
    lots, pnl = {}, 0.0
    for f in sorted(fills, key=lambda f: f.time):
        sym = f.contract.symbol
        q = f.execution.shares * (1 if f.execution.side == "BOT" else -1)
        px = f.execution.price
        dq = lots.setdefault(sym, deque())
        while q != 0:
            if not dq or (dq[0][0] > 0) == (q > 0):
                dq.append((q, px)); break
            oq, opx = dq.popleft()
            m = min(abs(q), abs(oq))
            pnl += m * (px - opx) * (1 if oq > 0 else -1)
            oq += m * (1 if q > 0 else -1)
            q -= m * (1 if q > 0 else -1)
            if oq != 0:
                dq.appendleft((oq, opx))
    return pnl


def _fifo_closed(fills):
    """Per symbol: (shares closed, realized $ from prices) by FIFO matching."""
    from collections import deque
    lots, out = {}, {}
    for f in sorted(fills, key=lambda f: f.time):
        sym = f.contract.symbol
        q = f.execution.shares * (1 if f.execution.side == "BOT" else -1)
        px = f.execution.price
        dq = lots.setdefault(sym, deque())
        closed, pnl = out.get(sym, (0, 0.0))
        while q != 0:
            if not dq or (dq[0][0] > 0) == (q > 0):
                dq.append((q, px)); break
            oq, opx = dq.popleft()
            m = min(abs(q), abs(oq))
            pnl += m * (px - opx) * (1 if oq > 0 else -1)
            closed += m
            oq += m * (1 if q > 0 else -1)
            q -= m * (1 if q > 0 else -1)
            if oq != 0:
                dq.appendleft((oq, opx))
        out[sym] = (closed, pnl)
    return out


CLOSED_OUTCOMES = ("stop", "target", "time", "breakeven", "unjournaled")


def reconcile_fills(ib, today):
    """v4.7.3: every dollar the account realized today must be in the
    journal. Compares today's executions (all clients, FIFO per symbol) with
    today's closed journal rows and writes the difference as an
    "unjournaled" row so dashboards, breakers and the tally see it. Never
    raises; never touches orders."""
    try:
        fills = [f for f in ib.fills()
                 if f.time.astimezone(NY).date() == today
                 and f.contract.symbol in PROXY_OF]   # v4.11: VOO has its own journal
        by_sym = _fifo_closed(fills)
        rows = [r for r in journal_rows() if r.get("date") == str(today)
                and str(r.get("outcome")) in CLOSED_OUTCOMES]
        for sym, (closed, pnl) in by_sym.items():
            j = [r for r in rows if r.get("proxy") == sym]
            j_shares = 0
            for r in j:
                try:
                    j_shares += int(float(r.get("qty") or 0))
                except ValueError:
                    pass
            j_dollars = sum(_dollars(r) for r in j)
            d_shares = closed - j_shares
            d_dollars = pnl - j_dollars
            if d_shares <= 0 and abs(d_dollars) < 5.0:
                continue
            if d_shares <= 0:
                # same shares, different money: fill-price slippage vs the
                # journal's rounded prices - log it, don't journal it
                log(f"RECONCILE {sym}: journal ${j_dollars:+.0f} vs fills "
                    f"${pnl:+.0f} on {closed} shares (price rounding)")
                continue
            qty = d_shares
            log(f"UNJOURNALED FILLS {sym}: {closed} shares closed today for "
                f"${pnl:+.2f}, journal has {j_shares} shares / ${j_dollars:+.2f} "
                f"- writing an 'unjournaled' row for the {qty}-share, "
                f"${d_dollars:+.2f} difference. Check this run's log.")
            journal_row({
                "date": str(today), "proxy": sym, "market": PROXY_OF.get(sym, "-"),
                "window": "unreconciled", "bias": "-", "qty": qty,
                "entry": "", "stop": "", "target": "", "exit": "",
                "outcome": "unjournaled", "pts": round(d_dollars / qty, 2),
                "r": "", "dollars": round(d_dollars, 2)})
    except Exception as e:
        log(f"reconcile_fills failed: {e}")


def place_bracket(ib, contract, setup, target_r, equity=1_000_000.0,
                  size_factor=1.0, last_px=None):
    risk = setup["risk"]
    # v4.6: never open a trade whose stop is already breached (10/14: a buy
    # limit at 779.52 filled at 777.29, already below its 778.98 stop)
    if last_px is not None:
        if (setup["bias"] == "bull" and last_px <= setup["stop"]) or \
           (setup["bias"] == "bear" and last_px >= setup["stop"]):
            log(f"SKIP: price {last_px} already through stop {setup['stop']} "
                f"- setup invalidated before entry")
            return "skip-invalidated"
    # ---- v4.2 execution hygiene (does not change which setups are DETECTED,
    # only refuses executions the ETF cannot honestly express) ----
    if risk < MIN_STOP_FRAC * setup["entry"]:
        log(f"SKIP: stop distance {risk:.3f} is tighter than "
            f"{MIN_STOP_FRAC:.2%} of price — inside spread noise")
        return "skip-stop-too-tight"
    now_ny = datetime.now(NY)
    in_rth = (9, 30) <= (now_ny.hour, now_ny.minute) < (16, 0)
    if not in_rth:
        tkr = ib.reqMktData(contract, "", False, False)
        ib.sleep(3)
        bid, ask = tkr.bid, tkr.ask
        ib.cancelMktData(contract)
        bad = (bid is None or ask is None or bid != bid or ask != ask
               or bid <= 0 or ask <= 0 or ask < bid)
        if bad:
            # v4.4.1: no quote is not the same as a wide spread. The paper
            # feed often returns no bid/ask at 8am; refusing on that blocked
            # the pre-market window (the bot's best live window) for days.
            # Proceed with the limit order - a limit cannot fill worse than
            # its price - and log that the spread was unverified.
            log(f"NOTE: no usable off-hours quote (bid={bid}, ask={ask}) - "
                f"spread unverified, proceeding with limit order")
        elif (ask - bid) > max(2 * TICK, SPREAD_MAX_FRAC * risk):
            spread = ask - bid
            log(f"SKIP: off-hours spread {spread:.2f} > "
                f"{SPREAD_MAX_FRAC:.0%} of stop distance {risk:.2f} "
                f"(bid={bid}, ask={ask})")
            return "skip-spread-wide"
    # every position has a stop by construction (bracket); risk is capped at
    # the smaller of RISK_DOLLARS and 1% of account equity, then scaled by
    # any breaker-imposed size reduction
    risk_budget = min(RISK_DOLLARS, MAX_RISK_PCT * equity) * size_factor
    qty = int(risk_budget / risk)
    if size_factor < 1.0:
        log(f"size reduced x{size_factor} by drawdown breaker")
    if qty < 1:
        log("qty < 1 — risk too wide for the risk budget, skipping")
        return "skip-stop-too-wide"
    if qty * setup["entry"] > MAX_POSITION_VALUE:
        qty = int(MAX_POSITION_VALUE / setup["entry"])
        log(f"qty capped by MAX_POSITION_VALUE to {qty}")
    side = "BUY" if setup["bias"] == "bull" else "SELL"
    exit_side = "SELL" if side == "BUY" else "BUY"

    parent = LimitOrder(side, qty, setup["entry"])
    parent.orderId = ib.client.getReqId()
    parent.outsideRth = True
    parent.transmit = False

    tp = LimitOrder(exit_side, qty, setup["target"])
    tp.orderId = ib.client.getReqId()
    tp.parentId = parent.orderId
    tp.outsideRth = True
    tp.transmit = False

    cushion = max(2 * TICK, round(STOP_CUSHION_R * risk, 2))
    if is_rth():
        sl = StopOrder(exit_side, qty, setup["stop"])
    else:
        # v4.6: a plain stop cannot execute before 9:30; a stop-limit can
        lmt = (setup["stop"] - cushion if exit_side == "SELL"
               else setup["stop"] + cushion)
        sl = StopLimitOrder(exit_side, qty, round(lmt, 2), setup["stop"])
    sl.orderId = ib.client.getReqId()
    sl.parentId = parent.orderId
    sl.outsideRth = True
    sl.triggerMethod = 7          # last price, so stops work pre-market
    sl.transmit = True            # transmits the whole chain

    ib.placeOrder(contract, parent)
    ib.placeOrder(contract, tp)
    trade_sl = ib.placeOrder(contract, sl)
    log(f"BRACKET {side} {qty} {contract.symbol} @ {setup['entry']} "
        f"stop {setup['stop']} ({sl.orderType}) target {setup['target']} "
        f"({target_r}R)")
    return {"parent_id": parent.orderId, "qty": qty, "side": side,
            "tp_id": tp.orderId, "sl_id": sl.orderId,
            "risk": risk, "entry_px": setup["entry"],
            "stop_px": setup["stop"], "cushion": cushion}


def main():
    dry = "--dry-run" in sys.argv
    block = os.environ.get("SB_BLOCK", "").strip().lower() or None
    legs = LEGS
    block_end = None
    if block:
        if block not in BLOCKS:
            sys.exit(f"Unknown SB_BLOCK {block!r}; use one of {sorted(BLOCKS)}")
        b0, b1, wnames = BLOCKS[block]
        legs = [l for l in LEGS if l["window"] in wnames]
        now = datetime.now(NY)
        block_end = (datetime(now.year, now.month, now.day, tzinfo=NY)
                     + timedelta(minutes=b1))
        if now >= block_end:
            log(f"Block {block} already over — nothing to do.")
            return
    reason = circuit_breaker_reason()
    if reason:
        write_halt(reason)
        log(f"CIRCUIT BREAKER TRIPPED: {reason}. Trading halted — no orders "
            f"will be placed until the limits in this script are raised or "
            f"the journal is reviewed. This is deliberate.")
        return

    ib = IB()
    # Gateway's port opens before its IBKR login finishes, so keep knocking:
    # up to ~6 minutes of retries before giving up.
    last_err = None
    for attempt in range(24):
        for port in PAPER_PORTS:
            try:
                ib.connect("127.0.0.1", port, clientId=CLIENT_ID, timeout=15)
                break
            except Exception as e:
                last_err = e
        if ib.isConnected():
            break
        if attempt % 3 == 0:
            log(f"waiting for gateway API (attempt {attempt + 1}/24): {last_err}")
        time.sleep(10)
    if not ib.isConnected():
        sys.exit("Could not connect after ~6 min. Is IB Gateway (paper) or TWS "
                 "(paper) running with API enabled on port 4002/7497? "
                 "If this is a cloud run, the gateway login may have failed - "
                 "check credentials/2FA on the paper account.")

    accounts = ib.managedAccounts()
    if not accounts or not all(a.startswith("DU") for a in accounts):
        ib.disconnect()
        sys.exit(f"SAFETY STOP: non-paper account detected ({accounts}). "
                 "This bot only ever runs against DU* paper accounts.")
    log(f"Connected. Paper account(s): {accounts}. "
        f"Mode: {'DRY RUN — no orders' if dry else 'LIVE PAPER'}"
        + (f". Block: {block} (ends {block_end:%H:%M} ET)" if block else ""))
    ib.reqMarketDataType(1)

    # v4.6.1: IBKR's own error/reject messages into the bot log (codes
    # 2100-2199 are routine data-farm notices, skip those)
    def _on_err(reqId, code, msg, *rest):
        if 2100 <= code < 2200:
            return
        log(f"IBKR message {code} (id {reqId}): {msg}")
    ib.errorEvent += _on_err

    equity = 1_000_000.0
    try:
        for row in ib.accountSummary():
            if row.tag == "NetLiquidation":
                equity = float(row.value)
                break
        log(f"Account equity: ${equity:,.0f}")
    except Exception as e:
        log(f"equity fetch failed ({e}) — using ${equity:,.0f}")
    try:
        # picked up by the workflow and shown on the IBKR page
        with open(os.path.join(HERE, "sb_equity.txt"), "w") as f:
            f.write(f"{equity:.2f}")
    except OSError as e:
        log(f"equity file write failed: {e}")

    contracts = {}
    tickers = {}
    for sym in {l["sym"] for l in legs}:
        c = Stock(sym, "SMART", "USD", primaryExchange="ARCA")
        ib.qualifyContracts(c)
        contracts[sym] = c
        tickers[sym] = ib.reqMktData(c, "", False, False)

    on_contract = None
    if OVERNIGHT["on"] and not os.path.exists(ON_KILL):
        try:
            on_contract = Stock(OVERNIGHT["sym"], "SMART", "USD", primaryExchange="ARCA")
            ib.qualifyContracts(on_contract)
        except Exception as e:
            log(f"overnight: could not qualify {OVERNIGHT['sym']}: {e}")
            on_contract = None
    on_state = {"entered": None, "exited": None}

    def px_of(sym):
        # v4.7.2: one price source for every execution decision
        return fresh_px(ib, contracts[sym], tickers.get(sym))

    done = {}       # (date, window name) -> True once traded/attempted
    open_mgmt = []  # [{trade info for time-exit management}]
    halted_day = None

    while True:
        if kill_requested():
            log("Kill switch found — flattening and exiting.")
            if not dry:
                flatten_all(ib, tickers)
            break
        now = datetime.now(NY)
        today = now.date()

        if block_end and now >= block_end:
            log(f"Block {block} over — flattening and exiting.")
            if not dry:
                flatten_all(ib, tickers)
            break

        # risk layer: fixed daily cutoff + tiered drawdown breakers
        intraday = 0.0
        if not dry:
            intraday = realized_pnl_today([f for f in ib.fills()
                                           if f.time.astimezone(NY).date() == today
                                           and f.contract.symbol in PROXY_OF])
            if intraday <= -MAX_DAILY_LOSS and halted_day != today:
                log(f"DAILY LOSS CUTOFF hit ({intraday:.0f}) — flattening, done for today.")
                write_halt(f"daily loss limit hit (${intraday:,.0f}) - done for today")
                flatten_all(ib, tickers)
                halted_day = today
        halt_reason, size_factor = risk_state(equity, intraday)
        if halt_reason:
            write_halt(halt_reason)
            npos = sum(1 for p in ib.positions() if p.position)
            if not dry:
                flatten_all(ib, tickers)
            lower = halt_reason.lower()
            if "peak" in lower:
                log_breaker("PEAK-DD >10% HALT", halt_reason, equity, npos,
                            halt_row=not dry)
                log("Trading halted until the PEAK-DD 'halted' row is manually "
                    "deleted from data/bot_journal.csv.")
                break
            if "week" in lower:
                log_breaker("WEEK-DD HALT", halt_reason, equity, npos)
                log("Halted for the rest of the ISO week.")
                break
            log_breaker("DAY-DD HALT", halt_reason, equity, npos)
            halted_day = today

        # manage open trades: cancel unfilled at window close, time-exit at 2h
        for m in list(open_mgmt):
            tr = next((t for t in ib.trades()
                       if t.order.orderId == m["parent_id"]), None)
            if tr is None:
                open_mgmt.remove(m); continue
            status = tr.orderStatus.status
            if status in ("Cancelled", "ApiCancelled", "Inactive"):
                # v4.6.1: an order that dies before it fills is news, not noise
                if not m.get("fill_time"):
                    log(f"ORDER {status.upper()} BY IBKR before fill: {m['symbol']} "
                        f"{m['window']} {m['side']} @ {m['entry_px']} - see IBKR "
                        f"messages above for the reason")
                    journal_row({
                        "date": str(today), "proxy": m["symbol"],
                        "market": PROXY_OF[m["symbol"]], "window": m["window"],
                        "bias": "bull" if m["side"] == "BUY" else "bear", "qty": "",
                        "entry": m["entry_px"], "stop": m.get("stop_px", ""),
                        "target": "", "exit": "", "outcome": "rejected",
                        "pts": "", "r": "", "dollars": ""})
                open_mgmt.remove(m); continue
            filled = tr.orderStatus.filled or 0
            if filled == 0 and now >= m["wclose"]:
                ib.cancelOrder(tr.order)
                log(f"Window over, entry unfilled — cancelled {m['symbol']} {m['window']}")
                open_mgmt.remove(m); continue
            # v4.7.1 pre-fill invalidation: price already through the stop
            # while the entry is still resting -> the setup failed before we
            # were in; cancel rather than fill into a dead trade
            if filled == 0:
                px_inv = px_of(m["symbol"])
                if px_inv is not None and ((px_inv <= m["stop_px"]) if m["side"] == "BUY"
                                           else (px_inv >= m["stop_px"])):
                    # cancel ONLY the parent: if it fills in the same instant
                    # the bracket children stay live and protect the position;
                    # if it cancels, IBKR drops the children with it
                    ib.cancelOrder(tr.order)
                    ib.sleep(1)
                    tr2 = next((t for t in ib.trades()
                                if t.order.orderId == m["parent_id"]), None)
                    if tr2 is not None and (tr2.orderStatus.filled or 0) > 0:
                        continue   # filled in the same instant; manage it normally
                    log(f"INVALIDATED before fill: {m['symbol']} {m['window']} price "
                        f"{px_inv} through stop {m['stop_px']} - entry cancelled")
                    journal_row({
                        "date": str(today), "proxy": m["symbol"],
                        "market": PROXY_OF[m["symbol"]], "window": m["window"],
                        "bias": "bull" if m["side"] == "BUY" else "bear", "qty": "",
                        "entry": m["entry_px"], "stop": m["stop_px"], "target": "",
                        "exit": "", "outcome": "skip-invalidated",
                        "pts": "", "r": "", "dollars": ""})
                    open_mgmt.remove(m); continue
            # v4.7 chase: unfilled, price already past the entry in our
            # direction, enough window left -> take it at the market
            if (filled == 0 and not m.get("chased")
                    and now >= m["placed_at"] + timedelta(minutes=CHASE_AFTER_MIN)
                    and now < m["wclose"] - timedelta(minutes=2)):
                px_now = px_of(m["symbol"])
                long_ = m["side"] == "BUY"
                if px_now is not None and ((px_now > m["entry_px"]) if long_
                                           else (px_now < m["entry_px"])):
                    new_entry = round(px_now + CHASE_SLIP if long_
                                      else px_now - CHASE_SLIP, 2)
                    new_risk = abs(new_entry - m["stop_px"])
                    cap = CHASE_MAX_STOP_MULT * m["stop_frac"] * new_entry
                    if new_risk <= 0 or new_risk > cap:
                        log(f"CHASE skipped {m['symbol']} {m['window']}: new stop "
                            f"distance {new_risk:.2f} > cap {cap:.2f}")
                        m["chased"] = True
                        continue
                    for t2 in ib.openTrades():
                        if t2.order.orderId in (m["parent_id"], m["tp_id"], m["sl_id"]):
                            ib.cancelOrder(t2.order)
                    ib.sleep(1)
                    tr_r = m["target_r"]
                    setup2 = {"bias": "bull" if long_ else "bear", "entry": new_entry,
                              "stop": m["stop_px"], "risk": new_risk,
                              "target": round(new_entry + tr_r * new_risk if long_
                                              else new_entry - tr_r * new_risk, 2)}
                    log(f"CHASE {m['symbol']} {m['window']}: unfilled {CHASE_AFTER_MIN} min, "
                        f"price {px_now} already past entry {m['entry_px']} -> "
                        f"entering at {new_entry}, stop {m['stop_px']}, target {setup2['target']}")
                    placed2 = place_bracket(ib, contracts[m["symbol"]], setup2, tr_r,
                                            equity=equity, size_factor=m["size_factor"],
                                            last_px=px_now)
                    open_mgmt.remove(m)
                    if isinstance(placed2, dict):
                        journal_row({"date": str(today), "proxy": m["symbol"],
                                     "market": PROXY_OF[m["symbol"]], "window": m["window"],
                                     "bias": setup2["bias"], "qty": "", "entry": new_entry,
                                     "stop": m["stop_px"], "target": setup2["target"],
                                     "exit": "", "outcome": "signal", "pts": "", "r": "",
                                     "dollars": ""})
                        placed2.update({k: m[k] for k in ("symbol", "window", "wclose",
                                                           "max_hold", "breakeven",
                                                           "stop_frac", "target_r",
                                                           "size_factor")})
                        placed2.update({"fill_time": None, "be_armed": False,
                                        "chased": True, "placed_at": now})
                        open_mgmt.append(placed2)
                    else:
                        log(f"CHASE not placed: {placed2}")
                    continue
            if filled > 0 and m.get("fill_time") is None:
                m["fill_time"] = now
                log(f"FILLED {m['symbol']} {m['window']} x{filled}")
                if inverse_shadow:
                    try:
                        inverse_shadow.record_fill(
                            m, tr.orderStatus.avgFillPrice or m["entry_px"],
                            now, block_end)
                    except Exception as e:
                        log(f"inverse log: fill not recorded: {e}")
            if not m.get("fill_time"):
                continue
            entry_px = tr.orderStatus.avgFillPrice or m["entry_px"]
            # time-exit market order resolving?
            ct = m.get("closing")
            if ct is not None:
                if ct.orderStatus.status == "Filled":
                    record_close(m, entry_px, ct.orderStatus.avgFillPrice,
                                 m.get("closing_kind", "time"))
                    open_mgmt.remove(m)
                elif (ct.orderStatus.status in ("Cancelled", "ApiCancelled", "Inactive")
                      or now >= m.get("closing_at", now) + timedelta(minutes=2)):
                    # exit didn't fill (off-hours limit outrun) - re-price it
                    if ct.orderStatus.status not in ("Cancelled", "ApiCancelled", "Inactive"):
                        ib.cancelOrder(ct.order)
                        ib.sleep(1)
                    pos = next((p for p in ib.positions()
                                if p.contract.symbol == m["symbol"] and p.position != 0), None)
                    if pos is None:
                        record_close(m, entry_px, px_of(m["symbol"]) or entry_px,
                                     m.get("closing_kind", "time"))
                        open_mgmt.remove(m)
                    else:
                        o = exit_order("SELL" if pos.position > 0 else "BUY",
                                       abs(pos.position), px_of(m["symbol"]))
                        m["closing"] = ib.placeOrder(contracts[m["symbol"]], o)
                        m["closing_at"] = now
                        log(f"EXIT RE-PRICED {m['symbol']} {m['window']}")
                continue
            # closed by the bracket?
            done_close = False
            for oid, oc in ((m["tp_id"], "target"), (m["sl_id"], "stop")):
                t2 = next((t for t in ib.trades()
                           if t.order.orderId == oid), None)
                if t2 and t2.orderStatus.status == "Filled":
                    record_close(m, entry_px, t2.orderStatus.avgFillPrice, oc)
                    open_mgmt.remove(m)
                    done_close = True
                    break
            if done_close:
                continue
            # v4.6 software stop: if price is past the resting stop's limit
            # (stop-limit outrun, stop not working off-hours, or filled
            # already through the stop), the bracket failed - exit for real
            px_now = px_of(m["symbol"])
            if px_now is not None:
                long_ = m["side"] == "BUY"
                stop_now = m["entry_px"] if m.get("be_armed") else m["stop_px"]
                fail_px = (stop_now - m["cushion"]) if long_ else (stop_now + m["cushion"])
                if (px_now <= fail_px) if long_ else (px_now >= fail_px):
                    for t2 in ib.openTrades():
                        if t2.order.orderId in (m["parent_id"], m["tp_id"], m["sl_id"]):
                            ib.cancelOrder(t2.order)
                    ib.sleep(1)
                    sl_tr = next((t for t in ib.trades()
                                  if t.order.orderId == m["sl_id"]), None)
                    if sl_tr is not None and (sl_tr.orderStatus.filled or 0) > 0:
                        continue   # the real stop got there first; recorded next poll
                    pos = next((p for p in ib.positions()
                                if p.contract.symbol == m["symbol"] and p.position != 0), None)
                    if pos is not None:
                        o = exit_order("SELL" if pos.position > 0 else "BUY",
                                       abs(pos.position), px_now)
                        m["closing"] = ib.placeOrder(contracts[m["symbol"]], o)
                        m["closing_kind"] = "stop"
                        m["closing_at"] = now
                        log(f"SOFTWARE STOP {m['symbol']} {m['window']}: price {px_now} "
                            f"past stop {stop_now} by more than {m['cushion']} - exiting")
                        continue
            # v4 breakeven: once price trades +1R in our favor, move the
            # resting stop to entry (engine arms it and applies from then on)
            if m.get("breakeven") and not m.get("be_armed"):
                px = px_of(m["symbol"])
                if px is not None:
                    up = m["side"] == "BUY"
                    trig = (m["entry_px"] + m["risk"] if up
                            else m["entry_px"] - m["risk"])
                    if (px >= trig) if up else (px <= trig):
                        t2 = next((t for t in ib.openTrades()
                                   if t.order.orderId == m["sl_id"]), None)
                        if t2 is not None:
                            t2.order.auxPrice = round(m["entry_px"], 2)
                            if t2.order.orderType == "STP LMT":
                                t2.order.lmtPrice = round(
                                    m["entry_px"] - m["cushion"] if up
                                    else m["entry_px"] + m["cushion"], 2)
                            ib.placeOrder(contracts[m["symbol"]], t2.order)
                            m["be_armed"] = True
                            log(f"BREAKEVEN {m['symbol']} {m['window']}: "
                                f"stop moved to entry {m['entry_px']}")
            if now >= m["fill_time"] + timedelta(
                    minutes=5 * m.get("max_hold", MAX_HOLD)):
                pos = next((p for p in ib.positions()
                            if p.contract.symbol == m["symbol"] and p.position != 0), None)
                if pos:
                    for t2 in ib.openTrades():
                        if t2.order.orderId in (m["tp_id"], m["sl_id"]):
                            ib.cancelOrder(t2.order)
                    ib.sleep(1)
                    c = contracts[m["symbol"]]
                    o = exit_order("SELL" if pos.position > 0 else "BUY",
                                   abs(pos.position), px_of(m["symbol"]))
                    m["closing"] = ib.placeOrder(c, o)
                    m["closing_at"] = now
                    log(f"TIME EXIT {m['symbol']} {m['window']} after "
                        f"{m.get('max_hold', MAX_HOLD) * 5} min")
                else:
                    open_mgmt.remove(m)

        # v4.11 overnight leg: sell at the open, buy at the close
        if on_contract is not None:
            try:
                overnight_step(ib, on_contract, now, today, block, dry, on_state)
            except Exception as e:
                log(f"overnight step failed: {e}")

        # scan active windows
        if halted_day != today:
            for leg in legs:
                sym, wname = leg["sym"], leg["window"]
                wmin, target_r = leg["wmin"], leg["target_r"]
                key = (str(today), sym, wname)
                if key in done:
                    continue
                wopen = datetime(today.year, today.month, today.day,
                                 tzinfo=NY) + timedelta(minutes=wmin)
                scan_start = wopen - timedelta(minutes=30)
                wclose = wopen + timedelta(hours=1)
                if not (scan_start <= now < wclose) or now.weekday() >= 5:
                    continue
                try:
                    bars = fetch_bars(ib, contracts[sym])
                except Exception as e:
                    log(f"bar fetch failed for {sym}: {e}")
                    continue
                all_bars = bars   # v4.8: EMA is computed on the full series
                # v4.5: regular-session windows detect on regular-session
                # bars ONLY, exactly like the validated replay. Feeding the
                # 2h sweep lookback with pre-market bars produced setups the
                # validation never saw (3 phantom losers, 3 missed winners
                # and 2 mis-placed entries between 10/1 and 10/12).
                if wmin >= RTH_FILTER_FROM_WMIN:
                    bars = [b for b in bars
                            if (9, 30) <= (b["ny"].hour, b["ny"].minute) < (16, 0)]
                sf = leg["stop_frac"]
                setup = detect_setup(bars, today, wmin, target_r,
                                     max_stop_fn=lambda p, _sf=sf: p * _sf,
                                     stop_mode=leg["stop_mode"])
                if not setup:
                    continue
                done[key] = True
                # v4.10: a leg that is losing on its own live record sits out
                benched, n_b, r_b, last_b = window_bench(sym, wname, today)
                if benched:
                    log(f"BENCHED {sym} {wname}: last {n_b} live trades {r_b:+.2f}R "
                        f"(latest {last_b}) - no order until {BENCH_DAYS} quiet days")
                    journal_row({
                        "date": str(today), "proxy": sym, "market": PROXY_OF[sym],
                        "window": wname, "bias": setup["bias"], "qty": "",
                        "entry": setup["entry"], "stop": setup["stop"],
                        "target": setup["target"], "exit": "",
                        "outcome": "skip-leg-benched", "pts": "", "r": "",
                        "dollars": ""})
                    continue
                # v4.8: trend filter - direction must agree with the 50-bar EMA
                if TREND_FILTER and sym not in TREND_EXEMPT_SYMS:
                    ema = ema_last(all_bars)
                    px_ref = all_bars[-1]["c"] if all_bars else None
                    if ema is not None and px_ref is not None:
                        with_trend = (px_ref > ema) if setup["bias"] == "bull" else (px_ref < ema)
                        if not with_trend:
                            log(f"SKIP {sym} {wname}: {setup['bias']} setup against "
                                f"trend (last {px_ref:.2f} vs EMA{TREND_EMA_N} {ema:.2f})")
                            journal_row({
                                "date": str(today), "proxy": sym, "market": PROXY_OF[sym],
                                "window": wname, "bias": setup["bias"], "qty": "",
                                "entry": setup["entry"], "stop": setup["stop"],
                                "target": setup["target"], "exit": "",
                                "outcome": "skip-against-trend", "pts": "", "r": "",
                                "dollars": ""})
                            continue
                # v4.7.1: one trade per symbol at a time (IBKR nets them)
                busy = any(x["symbol"] == sym for x in open_mgmt) or any(
                    p.position for p in ib.positions() if p.contract.symbol == sym)
                if busy:
                    log(f"SKIP {sym} {wname}: a {sym} position/entry is already "
                        f"working - one at a time per symbol")
                    journal_row({
                        "date": str(today), "proxy": sym, "market": PROXY_OF[sym],
                        "window": wname, "bias": setup["bias"], "qty": "",
                        "entry": setup["entry"], "stop": setup["stop"],
                        "target": setup["target"], "exit": "",
                        "outcome": "skip-position-open", "pts": "", "r": "",
                        "dollars": ""})
                    continue
                # v4.3: shade the entry toward easier fills; stop stays on
                # structure, target recomputed from the shaded entry
                if setup["bias"] == "bull":
                    setup["entry"] = round(setup["entry"] + ENTRY_SHADE, 2)
                else:
                    setup["entry"] = round(setup["entry"] - ENTRY_SHADE, 2)
                setup["risk"] = abs(setup["entry"] - setup["stop"])
                setup["target"] = round(
                    setup["entry"] + target_r * setup["risk"]
                    if setup["bias"] == "bull"
                    else setup["entry"] - target_r * setup["risk"], 2)
                log(f"SETUP {sym} {wname}: {setup['bias']} entry {setup['entry']} "
                    f"(shaded {ENTRY_SHADE:+.02f}) stop {setup['stop']} "
                    f"target {setup['target']} "
                    f"(sweep {setup['sweep_time']:%H:%M}, fvg {setup['fvg_time']:%H:%M})")
                # v4.3.1: ONE journal row per setup, written after the
                # execution gate decides: "signal" = order actually placed,
                # "skip-…" = refused (reason in the outcome field).
                sig_row = {
                    "date": str(today), "proxy": sym, "market": PROXY_OF[sym],
                    "window": wname, "bias": setup["bias"], "qty": "",
                    "entry": setup["entry"], "stop": setup["stop"],
                    "target": setup["target"], "exit": "", "outcome": "signal",
                    "pts": "", "r": "", "dollars": ""}
                if dry:
                    journal_row(sig_row)
                    continue
                # v4.4 "earn your size": a window with a negative live
                # record trades at half risk until it earns its way back
                n_live, r_live = window_live_r(sym, wname)
                wmult = 1.0 if r_live >= 0 else EARN_SIZE_MULT
                if wmult < 1.0:
                    log(f"EARN-YOUR-SIZE: {sym} {wname} live {r_live:+.2f}R "
                        f"over {n_live} trades -> risk x{wmult}")
                placed = place_bracket(ib, contracts[sym], setup, target_r,
                                       equity=equity,
                                       size_factor=size_factor * wmult,
                                       last_px=px_of(sym)
                                       or (bars[-1]["c"] if bars else None))
                if isinstance(placed, str):
                    sig_row["outcome"] = placed
                    journal_row(sig_row)
                    placed = None
                elif placed:
                    journal_row(sig_row)
                if placed:
                    placed.update({"symbol": sym, "window": wname,
                                   "wclose": wclose, "fill_time": None,
                                   "max_hold": leg["max_hold"],
                                   "breakeven": leg["breakeven"],
                                   "be_armed": False, "placed_at": now,
                                   "stop_frac": leg["stop_frac"],
                                   "target_r": target_r,
                                   "size_factor": size_factor * wmult,
                                   "chased": False})
                    open_mgmt.append(placed)

        # cloud mode: leave early once every window is closed and nothing is open
        # (v4.11: the afternoon run stays for the 15:57 overnight entry)
        on_wait = (on_contract is not None and block == "afternoon"
                   and now.time() < time_of_day(15, 59, 45))
        if block and not open_mgmt and not on_wait:
            last_close = max(
                datetime(today.year, today.month, today.day, tzinfo=NY)
                + timedelta(minutes=l["wmin"] + 60) for l in legs)
            if now > last_close and not any(
                    p.position for p in ib.positions()
                    if p.contract.symbol in contracts):
                log(f"Block {block}: all windows closed, nothing open — done.")
                break

        ib.sleep(POLL_SECONDS)

    # v4.7.3: the journal must carry every dollar the account realized today
    if not dry:
        reconcile_fills(ib, datetime.now(NY).date())
        if inverse_shadow:
            try:
                inverse_shadow.resolve(
                    ib, lambda s: Stock(s, "SMART", "USD", primaryExchange="ARCA"), log)
            except Exception as e:
                log(f"inverse log: scoring failed: {e}")
    ib.disconnect()


if __name__ == "__main__":
    main()
