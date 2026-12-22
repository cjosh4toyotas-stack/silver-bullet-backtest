# Silver Bullet Strategy — Accumulating NQ Backtest

Fully mechanical backtest of the ICT "Silver Bullet" setup on E-mini Nasdaq 100 (NQ) futures, 5-minute bars, updated automatically on a schedule (GitHub Actions pulling delayed Yahoo Finance data, plus optional IBKR pulls). Every run re-tests the entire accumulated history, so the trade sample below grows over time.

**Last updated:** 2026-12-22 11:12 UTC · **Rules:** v1.1 (2026-08-18) · **Data:** NQ202609: 3499 bars, 2026-07-29 → 2026-08-16; NQF-continuous: 37635 bars, 2026-06-08 → 2026-12-22; CL: 37470 bars, 2026-06-09 → 2026-12-22; ES: 37362 bars, 2026-06-09 → 2026-12-22

> ⚠️ **Small-sample warning:** results below are not statistically meaningful until the sample reaches well over 100 trades across different market regimes. Treat everything here as an ongoing experiment, not evidence of an edge. Not financial advice.

## Headline (1 contract, after $10/trade costs)

| Net P&L | Trades | Win rate | Profit factor | Max drawdown | Avg/trade |
|---|---|---|---|---|---|
| **−$7,615** | 52 (10T/37S/5X) | 26.9% | 0.65 | $8,940 | −$146 |

T = target hit, S = stopped, X = 2-hour time exit

## Equity curve

![Cumulative P&L](results/equity.svg)

## By window (New York time)

| Window | Trades | Win rate | Net $ | Profit factor |
|---|---|---|---|---|
| London 3-4am | 30 | 36.7% | +$1,300 | 1.12 |
| AM 10-11am | 7 | 0.0% | −$1,875 | 0.0 |
| PM 2-3pm | 15 | 20.0% | −$7,040 | 0.21 |

## Cross-market robustness

Same mechanical rules run on other markets (continuous front-month, Yahoo data). Scored in **R-multiples** — profit measured in units of initial risk — so different point values compare fairly. NQ row uses the NQ trades above.

| Market | Trades | Win % | Avg R | Total R | Profit factor (R) | Net $ (1 contract) |
|---|---|---|---|---|---|---|
| NQ | 52 | 26.9% | -0.28 | -14.55 | 0.61 | −$7,615 |
| CL | 11 | 18.2% | -0.45 | -5.0 | 0.44 | −$530 |
| ES | 63 | 27.0% | -0.27 | -16.93 | 0.62 | −$3,368 |

## Old vs New — the retro comparison

**The v2 lesson (read this first):** the Aug-18 'optimized' spec (ES · London+AM · breakeven) showed +0.49R/trade at selection — then lost **−5.4R over its next 7 live trades**. That is selection bias demonstrated with real forward data: the best-looking retro spec is mostly luck. **v3** (selected Sep 19 from the full-history grid: NQ midday·1R, ES NYMEX-open+pre-settle·1R and London·2R, CL not traded — no CL configuration is profitable) carries exactly the same risk. Its retro numbers below are overstated by construction; only its forward record from Sep 19 onward counts, and v2's fate is the base rate for what to expect.

| Spec | Trades | Win % | Avg R | Total R | PF | IS → OOS |
|---|---|---|---|---|---|---|
| OLD — base spec · all markets · all windows | 126 | 26.2% | -0.342 | -43.12 | 0.56 | -0.363 → -0.295 |
| NEW v3 (sel. Sep 19) — NQ midday·1R · ES open+pre-settle·1R & London·2R · CL not traded | 95 | 42.1% | -0.106 | -10.04 | 0.82 | 0.077 → -0.522 |

## System Lab — which variant is most profitable?

Every mechanical variant of the strategy, run on all markets, ranked by total cost-adjusted R (profit in units of risk, after $10/trade costs). **How to read this honestly:** with this many variants, the top row will always look good by luck alone. Trust a variant only if it has a ✅ robust flag — positive overall, positive **out-of-sample** (the last 30% of trades, which it was not selected on), and positive in at least two markets — and only if it KEEPS its flag as data accumulates over the coming months.

| Rank | Variant | Trades | Win % | Avg R | Total R | PF | NQ avg R | ES avg R | CL avg R | IS → OOS | Robust |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 2R · breakeven stop after +1R | 126 | 22.2% | -0.22 | -27.67 | 0.64 | -0.221 (52) | -0.217 (63) | -0.23 (11) | -0.205 → -0.253 | — |
| 2 | FADE the setup (take opposite side) | 126 | 28.6% | -0.315 | -39.66 | 0.58 | -0.234 (52) | -0.333 (63) | -0.593 (11) | -0.34 → -0.259 | — |
| 3 | 2R target · stop@sweep (base) | 126 | 26.2% | -0.342 | -43.12 | 0.56 | -0.319 (52) | -0.318 (63) | -0.593 (11) | -0.355 → -0.313 | — |
| 4 | 1R target · stop@sweep | 126 | 33.3% | -0.391 | -49.29 | 0.45 | -0.42 (52) | -0.3 (63) | -0.775 (11) | -0.357 → -0.467 | — |
| 5 | 2R · no time exit (hold 6.5h) | 126 | 21.4% | -0.404 | -50.94 | 0.51 | -0.404 (52) | -0.371 (63) | -0.593 (11) | -0.392 → -0.432 | — |
| 6 | 1.5R target · stop@sweep | 126 | 27.0% | -0.428 | -53.98 | 0.44 | -0.412 (52) | -0.397 (63) | -0.684 (11) | -0.436 → -0.412 | — |
| 7 | 3R target · stop@sweep | 126 | 20.6% | -0.438 | -55.13 | 0.47 | -0.404 (52) | -0.407 (63) | -0.775 (11) | -0.374 → -0.578 | — |
| 8 | 3R target · stop@gap edge | 274 | 18.6% | -0.383 | -105.06 | 0.58 | -0.506 (101) | -0.312 (97) | -0.312 (76) | -0.353 → -0.452 | — |
| 9 | 1.5R target · stop@gap edge | 274 | 27.0% | -0.443 | -121.48 | 0.46 | -0.555 (101) | -0.466 (97) | -0.266 (76) | -0.468 → -0.388 | — |
| 10 | 2R target · stop@gap edge | 274 | 21.9% | -0.462 | -126.48 | 0.48 | -0.565 (101) | -0.399 (97) | -0.404 (76) | -0.494 → -0.388 | — |
| 11 | 1R target · stop@gap edge | 274 | 28.8% | -0.542 | -148.48 | 0.33 | -0.664 (101) | -0.512 (97) | -0.417 (76) | -0.568 → -0.483 | — |

## Oil Lab — a Silver Bullet restructured for CL

Crude oil's liquidity clock differs from equity indices, so the same sweep→FVG mechanics are scanned across oil-native windows: Brent/London flow, the NYMEX open, the 10:30 EIA report hour, midday, and pre-settlement. Same honesty rules as the System Lab — trust ✅ rows only, and only if they persist as data grows.

| Rank | CL window · target | Trades | Win % | Avg R | Total R | PF | IS → OOS | Robust |
|---|---|---|---|---|---|---|---|---|
| 1 | EIA 10:30-11:30a · 1R | 3 | 100.0% | 0.927 | 2.78 | ∞ | 0.935 → 0.909 | — |
| 2 | EIA 10:30-11:30a · 2R | 3 | 66.7% | 0.927 | 2.78 | 3.55 | 1.935 → -1.091 | — |
| 3 | Pre-settle 1:30-2:30p · 1R | 5 | 40.0% | -0.301 | -1.5 | 0.54 | -0.444 → -0.087 | — |
| 4 | NYMEX open 9-10a · 1R | 2 | 0.0% | -1.083 | -2.17 | 0.0 | -1.083 → -1.083 | — |
| 5 | NYMEX open 9-10a · 2R | 2 | 0.0% | -1.083 | -2.17 | 0.0 | -1.083 → -1.083 | — |
| 6 | Pre-settle 1:30-2:30p · 2R | 5 | 20.0% | -0.501 | -2.5 | 0.43 | -1.11 → 0.413 | — |
| 7 | Midday 12-1p · 1R | 4 | 25.0% | -0.651 | -2.6 | 0.26 | -1.225 → -0.077 | — |
| 8 | Midday 12-1p · 2R | 4 | 0.0% | -1.151 | -4.6 | 0.0 | -1.225 → -1.077 | — |
| 9 | Brent/London 3-4a · 1R | 4 | 0.0% | -1.172 | -4.69 | 0.0 | -1.281 → -1.063 | — |
| 10 | Brent/London 3-4a · 2R | 4 | 0.0% | -1.172 | -4.69 | 0.0 | -1.281 → -1.063 | — |

## Walk-Forward Verdict — the honest number

Simulation of adaptive re-optimization with **zero hindsight**: every 14 days, the top specs (up to 4) are re-selected using only data available before that date, then traded blind for the next period. This is what 'keep tuning and trade the winner' — the v2/v3 approach — would actually have earned.

| Trades | Win % | Avg R | **Total R** | PF | At 2× costs | Specs churned |
|---|---|---|---|---|---|---|
| 44 | 29.5% | -0.193 | **-8.5** | 0.67 | -10.11 | 11 distinct specs |

**Reading:** negative or flat walk-forward means the re-optimization process itself has no demonstrated edge — each period's 'best' specs did not stay best. High spec churn reinforces it: a real edge picks the same specs repeatedly; noise picks new ones each time.

## Recent trades

| Date | Window | Dir | Entry | Risk (pts) | Exit | P&L |
|---|---|---|---|---|---|---|
| 2026-12-21 | London 3-4am | bear | 28285.5 | 41.0 | stop | −$830 |
| 2026-12-17 | PM 2-3pm | bear | 27571.5 | 57.25 | stop | −$1,155 |
| 2026-12-17 | London 3-4am | bull | 26862.5 | 59.5 | target | +$2,370 |
| 2026-12-15 | London 3-4am | bull | 26454.75 | 43.0 | stop | −$870 |
| 2026-12-10 | PM 2-3pm | bull | 26123.5 | 56.25 | stop | −$1,135 |
| 2026-12-09 | London 3-4am | bear | 26482.5 | 45.75 | time | +$1,235 |
| 2026-12-08 | PM 2-3pm | bear | 26710.0 | 29.5 | stop | −$600 |
| 2026-12-02 | London 3-4am | bear | 27325.75 | 31.75 | stop | −$645 |
| 2026-11-13 | PM 2-3pm | bear | 27980.5 | 1.5 | stop | −$40 |
| 2026-11-11 | London 3-4am | bear | 28271.75 | 11.0 | stop | −$230 |
| 2026-11-10 | London 3-4am | bear | 27995.75 | 48.75 | target | +$1,940 |
| 2026-11-09 | PM 2-3pm | bear | 27950.0 | 50.5 | stop | −$1,020 |
| 2026-10-28 | London 3-4am | bear | 29953.25 | 8.0 | stop | −$170 |
| 2026-10-16 | AM 10-11am | bull | 29871.5 | 18.0 | stop | −$370 |
| 2026-10-16 | London 3-4am | bull | 30184.0 | 57.25 | time | −$450 |

Full log: [trades.csv](trades.csv) · raw stats: [results.json](results.json) · interactive report: [report.html](report.html) (download to view)

## The mechanical rules

Windows 3–4 AM / 10–11 AM / 2–3 PM NY. Liquidity sweep = bar takes out the prior 2-hour extreme and closes back inside (scanned from 30 min before the window). First fair value gap (≥0.5 pt, displacement candle closing in bias direction) forming inside the window after the sweep. Limit entry at the near gap edge, must fill before window close. Stop 1 tick beyond the sweep extreme (skip if risk > 60 pts). Target 2R. 2-hour time exit. Same-bar stop+target counts as a loss. One trade per window. $10 round-trip costs, $20/point, 1 contract.

## Caveats

Data is IBKR's 10-minute-delayed consolidated feed (fine for end-of-day analysis). IBKR serves at most 3,500 bars (~13.5 trading days of 5-min) per pull, which is why this repo accumulates them twice weekly — a missed fortnight of runs would leave a permanent gap. Contract months are kept as separate price series to avoid roll artifacts; trades are deduplicated per (day, window) across contracts. Limit fills are assumed at the touched price with no queue — real fills would be somewhat worse.
