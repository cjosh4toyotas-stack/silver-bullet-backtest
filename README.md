# Silver Bullet Strategy — Accumulating NQ Backtest

Fully mechanical backtest of the ICT "Silver Bullet" setup on E-mini Nasdaq 100 (NQ) futures, 5-minute bars, updated automatically on a schedule (GitHub Actions pulling delayed Yahoo Finance data, plus optional IBKR pulls). Every run re-tests the entire accumulated history, so the trade sample below grows over time.

**Last updated:** 2026-12-29 21:12 UTC · **Rules:** v1.1 (2026-08-18) · **Data:** NQ202609: 3499 bars, 2026-07-29 → 2026-08-16; NQF-continuous: 38695 bars, 2026-06-08 → 2026-12-29; CL: 38532 bars, 2026-06-09 → 2026-12-29; ES: 38422 bars, 2026-06-09 → 2026-12-29

> ⚠️ **Small-sample warning:** results below are not statistically meaningful until the sample reaches well over 100 trades across different market regimes. Treat everything here as an ongoing experiment, not evidence of an edge. Not financial advice.

## Headline (1 contract, after $10/trade costs)

| Net P&L | Trades | Win rate | Profit factor | Max drawdown | Avg/trade |
|---|---|---|---|---|---|
| **−$9,875** | 56 (10T/41S/5X) | 25.0% | 0.59 | $10,815 | −$176 |

T = target hit, S = stopped, X = 2-hour time exit

## Equity curve

![Cumulative P&L](results/equity.svg)

## By window (New York time)

| Window | Trades | Win rate | Net $ | Profit factor |
|---|---|---|---|---|
| London 3-4am | 32 | 34.4% | −$15 | 1.0 |
| AM 10-11am | 7 | 0.0% | −$1,875 | 0.0 |
| PM 2-3pm | 17 | 17.6% | −$7,985 | 0.19 |

## Cross-market robustness

Same mechanical rules run on other markets (continuous front-month, Yahoo data). Scored in **R-multiples** — profit measured in units of initial risk — so different point values compare fairly. NQ row uses the NQ trades above.

| Market | Trades | Win % | Avg R | Total R | Profit factor (R) | Net $ (1 contract) |
|---|---|---|---|---|---|---|
| NQ | 56 | 25.0% | -0.33 | -18.55 | 0.55 | −$9,875 |
| CL | 12 | 25.0% | -0.25 | -3.0 | 0.67 | −$280 |
| ES | 66 | 27.3% | -0.28 | -18.17 | 0.61 | −$3,372 |

## Old vs New — the retro comparison

**The v2 lesson (read this first):** the Aug-18 'optimized' spec (ES · London+AM · breakeven) showed +0.49R/trade at selection — then lost **−5.4R over its next 7 live trades**. That is selection bias demonstrated with real forward data: the best-looking retro spec is mostly luck. **v3** (selected Sep 19 from the full-history grid: NQ midday·1R, ES NYMEX-open+pre-settle·1R and London·2R, CL not traded — no CL configuration is profitable) carries exactly the same risk. Its retro numbers below are overstated by construction; only its forward record from Sep 19 onward counts, and v2's fate is the base rate for what to expect.

| Spec | Trades | Win % | Avg R | Total R | PF | IS → OOS |
|---|---|---|---|---|---|---|
| OLD — base spec · all markets · all windows | 134 | 26.1% | -0.349 | -46.75 | 0.55 | -0.393 → -0.248 |
| NEW v3 (sel. Sep 19) — NQ midday·1R · ES open+pre-settle·1R & London·2R · CL not traded | 100 | 41.0% | -0.133 | -13.34 | 0.78 | 0.042 → -0.544 |

## System Lab — which variant is most profitable?

Every mechanical variant of the strategy, run on all markets, ranked by total cost-adjusted R (profit in units of risk, after $10/trade costs). **How to read this honestly:** with this many variants, the top row will always look good by luck alone. Trust a variant only if it has a ✅ robust flag — positive overall, positive **out-of-sample** (the last 30% of trades, which it was not selected on), and positive in at least two markets — and only if it KEEPS its flag as data accumulates over the coming months.

| Rank | Variant | Trades | Win % | Avg R | Total R | PF | NQ avg R | ES avg R | CL avg R | IS → OOS | Robust |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 2R · breakeven stop after +1R | 134 | 21.6% | -0.226 | -30.3 | 0.62 | -0.225 (56) | -0.229 (66) | -0.217 (12) | -0.241 → -0.193 | — |
| 2 | FADE the setup (take opposite side) | 134 | 28.4% | -0.314 | -42.06 | 0.58 | -0.237 (56) | -0.321 (66) | -0.634 (12) | -0.337 → -0.261 | — |
| 3 | 2R target · stop@sweep (base) | 134 | 26.1% | -0.349 | -46.75 | 0.55 | -0.369 (56) | -0.325 (66) | -0.384 (12) | -0.392 → -0.251 | — |
| 4 | 1R target · stop@sweep | 134 | 34.3% | -0.371 | -49.69 | 0.47 | -0.392 (56) | -0.305 (66) | -0.634 (12) | -0.394 → -0.318 | — |
| 5 | 2R · no time exit (hold 6.5h) | 134 | 21.6% | -0.407 | -54.57 | 0.51 | -0.449 (56) | -0.376 (66) | -0.384 (12) | -0.433 → -0.348 | — |
| 6 | 1.5R target · stop@sweep | 134 | 27.6% | -0.415 | -55.62 | 0.46 | -0.412 (56) | -0.401 (66) | -0.509 (12) | -0.468 → -0.296 | — |
| 7 | 3R target · stop@sweep | 134 | 20.9% | -0.431 | -57.76 | 0.47 | -0.448 (56) | -0.41 (66) | -0.467 (12) | -0.41 → -0.478 | — |
| 8 | 3R target · stop@gap edge | 290 | 18.6% | -0.385 | -111.53 | 0.58 | -0.508 (108) | -0.347 (101) | -0.267 (81) | -0.375 → -0.405 | — |
| 9 | 1.5R target · stop@gap edge | 290 | 26.6% | -0.457 | -132.45 | 0.45 | -0.568 (108) | -0.495 (101) | -0.26 (81) | -0.466 → -0.435 | — |
| 10 | 2R target · stop@gap edge | 290 | 21.7% | -0.469 | -135.95 | 0.47 | -0.573 (108) | -0.431 (101) | -0.378 (81) | -0.499 → -0.401 | — |
| 11 | 1R target · stop@gap edge | 290 | 28.3% | -0.555 | -160.95 | 0.32 | -0.675 (108) | -0.54 (101) | -0.415 (81) | -0.568 → -0.525 | — |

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
| 50 | 28.0% | -0.234 | **-11.72** | 0.61 | -13.56 | 11 distinct specs |

**Reading:** negative or flat walk-forward means the re-optimization process itself has no demonstrated edge — each period's 'best' specs did not stay best. High spec churn reinforces it: a real edge picks the same specs repeatedly; noise picks new ones each time.

## Recent trades

| Date | Window | Dir | Entry | Risk (pts) | Exit | P&L |
|---|---|---|---|---|---|---|
| 2026-12-29 | London 3-4am | bull | 28231.0 | 28.25 | stop | −$575 |
| 2026-12-23 | PM 2-3pm | bear | 28040.0 | 9.0 | stop | −$190 |
| 2026-12-23 | London 3-4am | bear | 27816.75 | 36.5 | stop | −$740 |
| 2026-12-22 | PM 2-3pm | bear | 27765.0 | 37.25 | stop | −$755 |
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

Full log: [trades.csv](trades.csv) · raw stats: [results.json](results.json) · interactive report: [report.html](report.html) (download to view)

## The mechanical rules

Windows 3–4 AM / 10–11 AM / 2–3 PM NY. Liquidity sweep = bar takes out the prior 2-hour extreme and closes back inside (scanned from 30 min before the window). First fair value gap (≥0.5 pt, displacement candle closing in bias direction) forming inside the window after the sweep. Limit entry at the near gap edge, must fill before window close. Stop 1 tick beyond the sweep extreme (skip if risk > 60 pts). Target 2R. 2-hour time exit. Same-bar stop+target counts as a loss. One trade per window. $10 round-trip costs, $20/point, 1 contract.

## Caveats

Data is IBKR's 10-minute-delayed consolidated feed (fine for end-of-day analysis). IBKR serves at most 3,500 bars (~13.5 trading days of 5-min) per pull, which is why this repo accumulates them twice weekly — a missed fortnight of runs would leave a permanent gap. Contract months are kept as separate price series to avoid roll artifacts; trades are deduplicated per (day, window) across contracts. Limit fills are assumed at the touched price with no queue — real fills would be somewhat worse.
