# Silver Bullet Strategy — Accumulating NQ Backtest

Fully mechanical backtest of the ICT "Silver Bullet" setup on E-mini Nasdaq 100 (NQ) futures, 5-minute bars, updated automatically on a schedule (GitHub Actions pulling delayed Yahoo Finance data, plus optional IBKR pulls). Every run re-tests the entire accumulated history, so the trade sample below grows over time.

**Last updated:** 2026-12-10 19:40 UTC · **Rules:** v1.1 (2026-08-18) · **Data:** NQ202609: 3499 bars, 2026-07-29 → 2026-08-16; NQF-continuous: 35536 bars, 2026-06-08 → 2026-12-10; CL: 35365 bars, 2026-06-09 → 2026-12-10; ES: 35263 bars, 2026-06-09 → 2026-12-10

> ⚠️ **Small-sample warning:** results below are not statistically meaningful until the sample reaches well over 100 trades across different market regimes. Treat everything here as an ongoing experiment, not evidence of an edge. Not financial advice.

## Headline (1 contract, after $10/trade costs)

| Net P&L | Trades | Win rate | Profit factor | Max drawdown | Avg/trade |
|---|---|---|---|---|---|
| **−$5,865** | 48 (9T/33S/6X) | 29.2% | 0.67 | $8,595 | −$122 |

T = target hit, S = stopped, X = 2-hour time exit

## Equity curve

![Cumulative P&L](results/equity.svg)

## By window (New York time)

| Window | Trades | Win rate | Net $ | Profit factor |
|---|---|---|---|---|
| London 3-4am | 27 | 37.0% | +$630 | 1.07 |
| AM 10-11am | 7 | 0.0% | −$1,875 | 0.0 |
| PM 2-3pm | 14 | 28.6% | −$4,620 | 0.3 |

## Cross-market robustness

Same mechanical rules run on other markets (continuous front-month, Yahoo data). Scored in **R-multiples** — profit measured in units of initial risk — so different point values compare fairly. NQ row uses the NQ trades above.

| Market | Trades | Win % | Avg R | Total R | Profit factor (R) | Net $ (1 contract) |
|---|---|---|---|---|---|---|
| NQ | 48 | 29.2% | -0.26 | -12.43 | 0.63 | −$5,865 |
| CL | 11 | 18.2% | -0.45 | -5.0 | 0.44 | −$530 |
| ES | 59 | 28.8% | -0.22 | -12.93 | 0.68 | −$2,202 |

## Old vs New — the retro comparison

**The v2 lesson (read this first):** the Aug-18 'optimized' spec (ES · London+AM · breakeven) showed +0.49R/trade at selection — then lost **−5.4R over its next 7 live trades**. That is selection bias demonstrated with real forward data: the best-looking retro spec is mostly luck. **v3** (selected Sep 19 from the full-history grid: NQ midday·1R, ES NYMEX-open+pre-settle·1R and London·2R, CL not traded — no CL configuration is profitable) carries exactly the same risk. Its retro numbers below are overstated by construction; only its forward record from Sep 19 onward counts, and v2's fate is the base rate for what to expect.

| Spec | Trades | Win % | Avg R | Total R | PF | IS → OOS |
|---|---|---|---|---|---|---|
| OLD — base spec · all markets · all windows | 118 | 28.0% | -0.309 | -36.51 | 0.59 | -0.334 → -0.254 |
| NEW v3 (sel. Sep 19) — NQ midday·1R · ES open+pre-settle·1R & London·2R · CL not traded | 91 | 44.0% | -0.063 | -5.77 | 0.89 | 0.099 → -0.428 |

## System Lab — which variant is most profitable?

Every mechanical variant of the strategy, run on all markets, ranked by total cost-adjusted R (profit in units of risk, after $10/trade costs). **How to read this honestly:** with this many variants, the top row will always look good by luck alone. Trust a variant only if it has a ✅ robust flag — positive overall, positive **out-of-sample** (the last 30% of trades, which it was not selected on), and positive in at least two markets — and only if it KEEPS its flag as data accumulates over the coming months.

| Rank | Variant | Trades | Win % | Avg R | Total R | PF | NQ avg R | ES avg R | CL avg R | IS → OOS | Robust |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 2R · breakeven stop after +1R | 118 | 23.7% | -0.187 | -22.06 | 0.68 | -0.215 (48) | -0.156 (59) | -0.23 (11) | -0.162 → -0.242 | — |
| 2 | 2R target · stop@sweep (base) | 118 | 28.0% | -0.309 | -36.51 | 0.59 | -0.3 (48) | -0.264 (59) | -0.593 (11) | -0.324 → -0.279 | — |
| 3 | 1R target · stop@sweep | 118 | 35.6% | -0.353 | -41.69 | 0.48 | -0.389 (48) | -0.245 (59) | -0.775 (11) | -0.331 → -0.402 | — |
| 4 | FADE the setup (take opposite side) | 118 | 26.3% | -0.372 | -43.92 | 0.51 | -0.31 (48) | -0.382 (59) | -0.593 (11) | -0.424 → -0.259 | — |
| 5 | 2R · no time exit (hold 6.5h) | 118 | 22.9% | -0.376 | -44.33 | 0.54 | -0.393 (48) | -0.321 (59) | -0.593 (11) | -0.352 → -0.427 | — |
| 6 | 1.5R target · stop@sweep | 118 | 28.8% | -0.397 | -46.88 | 0.47 | -0.391 (48) | -0.349 (59) | -0.684 (11) | -0.41 → -0.369 | — |
| 7 | 3R target · stop@sweep | 118 | 22.0% | -0.42 | -49.52 | 0.48 | -0.413 (48) | -0.359 (59) | -0.775 (11) | -0.344 → -0.585 | — |
| 8 | 3R target · stop@gap edge | 258 | 18.6% | -0.408 | -105.3 | 0.56 | -0.495 (94) | -0.336 (91) | -0.386 (73) | -0.394 → -0.44 | — |
| 9 | 1.5R target · stop@gap edge | 258 | 26.0% | -0.481 | -124.22 | 0.43 | -0.586 (94) | -0.494 (91) | -0.332 (73) | -0.496 → -0.448 | — |
| 10 | 2R target · stop@gap edge | 258 | 21.3% | -0.495 | -127.72 | 0.44 | -0.58 (94) | -0.406 (91) | -0.496 (73) | -0.538 → -0.397 | — |
| 11 | 1R target · stop@gap edge | 258 | 27.5% | -0.576 | -148.72 | 0.3 | -0.687 (94) | -0.549 (91) | -0.469 (73) | -0.589 → -0.549 | — |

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
| 40 | 27.5% | -0.236 | **-9.45** | 0.6 | -11.01 | 11 distinct specs |

**Reading:** negative or flat walk-forward means the re-optimization process itself has no demonstrated edge — each period's 'best' specs did not stay best. High spec churn reinforces it: a real edge picks the same specs repeatedly; noise picks new ones each time.

## Recent trades

| Date | Window | Dir | Entry | Risk (pts) | Exit | P&L |
|---|---|---|---|---|---|---|
| 2026-12-10 | PM 2-3pm | bull | 26123.5 | 56.25 | time | +$130 |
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
| 2026-10-12 | London 3-4am | bull | 31186.25 | 30.5 | stop | −$620 |
| 2026-10-09 | PM 2-3pm | bear | 31108.25 | 24.25 | stop | −$495 |
| 2026-10-07 | London 3-4am | bull | 31470.0 | 20.25 | stop | −$415 |
| 2026-10-06 | AM 10-11am | bear | 31541.75 | 25.5 | stop | −$520 |

Full log: [trades.csv](trades.csv) · raw stats: [results.json](results.json) · interactive report: [report.html](report.html) (download to view)

## The mechanical rules

Windows 3–4 AM / 10–11 AM / 2–3 PM NY. Liquidity sweep = bar takes out the prior 2-hour extreme and closes back inside (scanned from 30 min before the window). First fair value gap (≥0.5 pt, displacement candle closing in bias direction) forming inside the window after the sweep. Limit entry at the near gap edge, must fill before window close. Stop 1 tick beyond the sweep extreme (skip if risk > 60 pts). Target 2R. 2-hour time exit. Same-bar stop+target counts as a loss. One trade per window. $10 round-trip costs, $20/point, 1 contract.

## Caveats

Data is IBKR's 10-minute-delayed consolidated feed (fine for end-of-day analysis). IBKR serves at most 3,500 bars (~13.5 trading days of 5-min) per pull, which is why this repo accumulates them twice weekly — a missed fortnight of runs would leave a permanent gap. Contract months are kept as separate price series to avoid roll artifacts; trades are deduplicated per (day, window) across contracts. Limit fills are assumed at the touched price with no queue — real fills would be somewhat worse.
