# Silver Bullet Strategy — Accumulating NQ Backtest

Fully mechanical backtest of the ICT "Silver Bullet" setup on E-mini Nasdaq 100 (NQ) futures, 5-minute bars, updated automatically on a schedule (GitHub Actions pulling delayed Yahoo Finance data, plus optional IBKR pulls). Every run re-tests the entire accumulated history, so the trade sample below grows over time.

**Last updated:** 2026-12-09 07:43 UTC · **Rules:** v1.1 (2026-08-18) · **Data:** NQ202609: 3499 bars, 2026-07-29 → 2026-08-16; NQF-continuous: 35117 bars, 2026-06-08 → 2026-12-09; CL: 34945 bars, 2026-06-09 → 2026-12-09; ES: 34844 bars, 2026-06-09 → 2026-12-09

> ⚠️ **Small-sample warning:** results below are not statistically meaningful until the sample reaches well over 100 trades across different market regimes. Treat everything here as an ongoing experiment, not evidence of an edge. Not financial advice.

## Headline (1 contract, after $10/trade costs)

| Net P&L | Trades | Win rate | Profit factor | Max drawdown | Avg/trade |
|---|---|---|---|---|---|
| **−$7,230** | 46 (9T/33S/4X) | 26.1% | 0.6 | $8,595 | −$157 |

T = target hit, S = stopped, X = 2-hour time exit

## Equity curve

![Cumulative P&L](results/equity.svg)

## By window (New York time)

| Window | Trades | Win rate | Net $ | Profit factor |
|---|---|---|---|---|
| London 3-4am | 26 | 34.6% | −$605 | 0.94 |
| AM 10-11am | 7 | 0.0% | −$1,875 | 0.0 |
| PM 2-3pm | 13 | 23.1% | −$4,750 | 0.28 |

## Cross-market robustness

Same mechanical rules run on other markets (continuous front-month, Yahoo data). Scored in **R-multiples** — profit measured in units of initial risk — so different point values compare fairly. NQ row uses the NQ trades above.

| Market | Trades | Win % | Avg R | Total R | Profit factor (R) | Net $ (1 contract) |
|---|---|---|---|---|---|---|
| NQ | 46 | 26.1% | -0.3 | -13.91 | 0.58 | −$7,230 |
| CL | 10 | 20.0% | -0.4 | -4.0 | 0.5 | −$370 |
| ES | 58 | 29.3% | -0.21 | -11.93 | 0.7 | −$1,918 |

## Old vs New — the retro comparison

**The v2 lesson (read this first):** the Aug-18 'optimized' spec (ES · London+AM · breakeven) showed +0.49R/trade at selection — then lost **−5.4R over its next 7 live trades**. That is selection bias demonstrated with real forward data: the best-looking retro spec is mostly luck. **v3** (selected Sep 19 from the full-history grid: NQ midday·1R, ES NYMEX-open+pre-settle·1R and London·2R, CL not traded — no CL configuration is profitable) carries exactly the same risk. Its retro numbers below are overstated by construction; only its forward record from Sep 19 onward counts, and v2's fate is the base rate for what to expect.

| Spec | Trades | Win % | Avg R | Total R | PF | IS → OOS |
|---|---|---|---|---|---|---|
| OLD — base spec · all markets · all windows | 114 | 27.2% | -0.315 | -35.88 | 0.59 | -0.345 → -0.247 |
| NEW v3 (sel. Sep 19) — NQ midday·1R · ES open+pre-settle·1R & London·2R · CL not traded | 89 | 44.9% | -0.042 | -3.7 | 0.93 | 0.116 → -0.405 |

## System Lab — which variant is most profitable?

Every mechanical variant of the strategy, run on all markets, ranked by total cost-adjusted R (profit in units of risk, after $10/trade costs). **How to read this honestly:** with this many variants, the top row will always look good by luck alone. Trust a variant only if it has a ✅ robust flag — positive overall, positive **out-of-sample** (the last 30% of trades, which it was not selected on), and positive in at least two markets — and only if it KEEPS its flag as data accumulates over the coming months.

| Rank | Variant | Trades | Win % | Avg R | Total R | PF | NQ avg R | ES avg R | CL avg R | IS → OOS | Robust |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 2R · breakeven stop after +1R | 114 | 22.8% | -0.197 | -22.42 | 0.67 | -0.256 (46) | -0.158 (58) | -0.146 (10) | -0.191 → -0.21 | — |
| 2 | 2R target · stop@sweep (base) | 114 | 27.2% | -0.315 | -35.88 | 0.59 | -0.345 (46) | -0.251 (58) | -0.546 (10) | -0.344 → -0.249 | — |
| 3 | 2R · no time exit (hold 6.5h) | 114 | 22.8% | -0.363 | -41.33 | 0.55 | -0.391 (46) | -0.309 (58) | -0.546 (10) | -0.373 → -0.339 | — |
| 4 | 1R target · stop@sweep | 114 | 34.2% | -0.374 | -42.69 | 0.46 | -0.43 (46) | -0.266 (58) | -0.746 (10) | -0.364 → -0.398 | — |
| 5 | FADE the setup (take opposite side) | 114 | 26.3% | -0.383 | -43.68 | 0.5 | -0.298 (46) | -0.371 (58) | -0.846 (10) | -0.409 → -0.325 | — |
| 6 | 1.5R target · stop@sweep | 114 | 28.1% | -0.407 | -46.38 | 0.46 | -0.443 (46) | -0.337 (58) | -0.646 (10) | -0.426 → -0.364 | — |
| 7 | 3R target · stop@sweep | 114 | 21.1% | -0.429 | -48.89 | 0.47 | -0.463 (46) | -0.347 (58) | -0.746 (10) | -0.327 → -0.659 | — |
| 8 | 3R target · stop@gap edge | 253 | 18.2% | -0.405 | -102.42 | 0.56 | -0.492 (91) | -0.331 (89) | -0.386 (73) | -0.382 → -0.457 | — |
| 9 | 1.5R target · stop@gap edge | 253 | 25.3% | -0.489 | -123.84 | 0.42 | -0.613 (91) | -0.493 (89) | -0.332 (73) | -0.486 → -0.497 | — |
| 10 | 2R target · stop@gap edge | 253 | 20.6% | -0.505 | -127.84 | 0.44 | -0.613 (91) | -0.403 (89) | -0.496 (73) | -0.529 → -0.452 | — |
| 11 | 1R target · stop@gap edge | 253 | 26.9% | -0.584 | -147.84 | 0.3 | -0.712 (91) | -0.549 (89) | -0.469 (73) | -0.58 → -0.594 | — |

## Oil Lab — a Silver Bullet restructured for CL

Crude oil's liquidity clock differs from equity indices, so the same sweep→FVG mechanics are scanned across oil-native windows: Brent/London flow, the NYMEX open, the 10:30 EIA report hour, midday, and pre-settlement. Same honesty rules as the System Lab — trust ✅ rows only, and only if they persist as data grows.

| Rank | CL window · target | Trades | Win % | Avg R | Total R | PF | IS → OOS | Robust |
|---|---|---|---|---|---|---|---|---|
| 1 | EIA 10:30-11:30a · 1R | 3 | 100.0% | 0.927 | 2.78 | ∞ | 0.935 → 0.909 | — |
| 2 | EIA 10:30-11:30a · 2R | 3 | 66.7% | 0.927 | 2.78 | 3.55 | 1.935 → -1.091 | — |
| 3 | Pre-settle 1:30-2:30p · 1R | 5 | 40.0% | -0.301 | -1.5 | 0.54 | -0.444 → -0.087 | — |
| 4 | Midday 12-1p · 1R | 3 | 33.3% | -0.514 | -1.54 | 0.37 | -1.225 → 0.909 | — |
| 5 | NYMEX open 9-10a · 1R | 2 | 0.0% | -1.083 | -2.17 | 0.0 | -1.083 → -1.083 | — |
| 6 | NYMEX open 9-10a · 2R | 2 | 0.0% | -1.083 | -2.17 | 0.0 | -1.083 → -1.083 | — |
| 7 | Pre-settle 1:30-2:30p · 2R | 5 | 20.0% | -0.501 | -2.5 | 0.43 | -1.11 → 0.413 | — |
| 8 | Midday 12-1p · 2R | 3 | 0.0% | -1.18 | -3.54 | 0.0 | -1.225 → -1.091 | — |
| 9 | Brent/London 3-4a · 1R | 3 | 0.0% | -1.207 | -3.62 | 0.0 | -1.281 → -1.059 | — |
| 10 | Brent/London 3-4a · 2R | 3 | 0.0% | -1.207 | -3.62 | 0.0 | -1.281 → -1.059 | — |

## Walk-Forward Verdict — the honest number

Simulation of adaptive re-optimization with **zero hindsight**: every 14 days, the top specs (up to 4) are re-selected using only data available before that date, then traded blind for the next period. This is what 'keep tuning and trade the winner' — the v2/v3 approach — would actually have earned.

| Trades | Win % | Avg R | **Total R** | PF | At 2× costs | Specs churned |
|---|---|---|---|---|---|---|
| 38 | 26.3% | -0.257 | **-9.77** | 0.57 | -11.28 | 10 distinct specs |

**Reading:** negative or flat walk-forward means the re-optimization process itself has no demonstrated edge — each period's 'best' specs did not stay best. High spec churn reinforces it: a real edge picks the same specs repeatedly; noise picks new ones each time.

## Recent trades

| Date | Window | Dir | Entry | Risk (pts) | Exit | P&L |
|---|---|---|---|---|---|---|
| 2026-12-08 | PM 2-3pm | bear | 26710.0 | 29.5 | stop | −$600 |
| 2026-12-02 | London 3-4am | bear | 27325.75 | 31.75 | stop | −$645 |
| 2026-11-13 | PM 2-3pm | bear | 27980.5 | 1.5 | stop | −$40 |
| 2026-11-11 | London 3-4am | bear | 28271.75 | 11.0 | stop | −$230 |
| 2026-11-10 | London 3-4am | bear | 27995.75 | 48.75 | target | +$1,940 |
| 2026-11-09 | PM 2-3pm | bear | 27950.0 | 50.5 | stop | −$1,020 |
| 2026-10-28 | London 3-4am | bear | 29953.25 | 8.0 | stop | −$170 |
| 2026-10-16 | AM 10-11am | bull | 29871.5 | 18.0 | stop | −$370 |
| 2026-10-16 | London 3-4am | bull | 30184.0 | 57.25 | time | −$450 |
| 2026-10-12 | London 3-4am | bull | 31186.25 | 30.5 | stop | −$620 |
| 2026-10-09 | PM 2-3pm | bear | 31108.25 | 24.25 | stop | −$495 |
| 2026-10-07 | London 3-4am | bull | 31470.0 | 20.25 | stop | −$415 |
| 2026-10-06 | AM 10-11am | bear | 31541.75 | 25.5 | stop | −$520 |
| 2026-10-06 | London 3-4am | bear | 31384.25 | 15.0 | target | +$590 |
| 2026-10-05 | AM 10-11am | bear | 31220.0 | 9.75 | stop | −$205 |

Full log: [trades.csv](trades.csv) · raw stats: [results.json](results.json) · interactive report: [report.html](report.html) (download to view)

## The mechanical rules

Windows 3–4 AM / 10–11 AM / 2–3 PM NY. Liquidity sweep = bar takes out the prior 2-hour extreme and closes back inside (scanned from 30 min before the window). First fair value gap (≥0.5 pt, displacement candle closing in bias direction) forming inside the window after the sweep. Limit entry at the near gap edge, must fill before window close. Stop 1 tick beyond the sweep extreme (skip if risk > 60 pts). Target 2R. 2-hour time exit. Same-bar stop+target counts as a loss. One trade per window. $10 round-trip costs, $20/point, 1 contract.

## Caveats

Data is IBKR's 10-minute-delayed consolidated feed (fine for end-of-day analysis). IBKR serves at most 3,500 bars (~13.5 trading days of 5-min) per pull, which is why this repo accumulates them twice weekly — a missed fortnight of runs would leave a permanent gap. Contract months are kept as separate price series to avoid roll artifacts; trades are deduplicated per (day, window) across contracts. Limit fills are assumed at the touched price with no queue — real fills would be somewhat worse.
