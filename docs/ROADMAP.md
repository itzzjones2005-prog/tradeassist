# Trading Assistant: Build Roadmap

**Rule:** we don't start a phase until the one before it passes its exit gate.
Every module gets tests before anything is built on top of it.
The scanner already built is a **prototype only**. We will rebuild it properly, phase by phase.

---

## Phase 0: Foundations and strategy spec
**Goal:** know exactly what we are building before we write production code.
- Write down your strategy in plain language: how you set the bias, which setups you take, entry triggers, invalidation, stop and target logic, sessions and killzones, and when you stay out.
- For each concept (BOS, CHoCH, FVG, OB, liquidity sweep, premium/discount), agree on a precise definition you would accept, e.g. "close beyond the swing" vs "wick beyond the swing".
- Project setup: git repo, folder structure, config, logging, test framework (pytest), coding standards.

**Exit gate:** a signed-off `STRATEGY_SPEC.md` with no vague rules, and a clean repo with a passing empty test suite.

**Status (2026-12-27):** ✅ strategy spec Sections 1–5 signed off · ✅ project setup (git, structure, pytest) · **Phase 0 CLOSED** · ✅ Section 6 (news-trading model v2) signed off, built in Phase 5

## Phase 1: Data layer
**Goal:** reliable, clean, reproducible price data.
- MT5 connector (read-only), plus mapping between your broker's symbol names and the standard names.
- Broker server timezone handled, so sessions and killzones line up with real London and New York times.
- Data validation: gaps, weekends, duplicate bars, bad ticks, spread recording.
- Local storage of history (Parquet or SQLite), so backtests don't depend on the live terminal.

**Exit gate:** a year or more of M5/M15/H1/H4 history stored for all symbols, with validation tests passing.

**Progress:**
- ✅ Step 1: read-only MT5 connector, symbol map, UTC time handling.
- ✅ Step 2: resumable history download. 9 symbols, about 16 million candles. M1 from 2020 (indices from Jan 2024, DXY from Jul 2025); H1 to W1 from 2010–2011.
- ✅ Step 3: data validation (`python -m tradeassist.validate_history`). All 45 series PASS. H1, H4, D1 and W1 match candles rebuilt from the lower timeframe exactly. Every gap is explained: weekends, holidays, session breaks, the rollover hour, or a known broker hole listed in `config/data_exceptions.yaml` (the backtester will skip those). Unusual wick candles were reviewed and kept as recorded.
- ✅ Step 4: live spread recorder (`scripts/record_spreads.bat`, or `python -m tradeassist.record_spreads`; `--summary` compares live vs history). Read-only, skips closed markets, saves to `data/spreads/`. History already has MT5's lowest spread per minute; one week of live samples will calibrate the real "normal spread" per hour.
- ✅ Step 5: M5 and M15 built from M1 with MT5's own rules (volume summed, lowest spread), rebuilt automatically after each download. Checked against MT5's own M5/M15 candles: identical in every tested month (Mar 2020, Jun 2024, Nov 2026), about 150,000 candles. Validation: all 63 series (9 symbols × 7 timeframes) PASS.
- **Exit gate: met.** Still running in the background: one week of live spread recording, to calibrate "normal spread" (reviewed when Phase 2 starts).

## Phase 2: Technical primitives
**Goal:** every building block is correct on its own.
- Indicators: EMA, RSI, MACD, ATR, plus any others you use.
- SMC: swings, BOS/CHoCH, FVG (with fill tracking), order blocks (with mitigation), liquidity pools and sweeps, premium/discount, sessions and killzones.
- No lookahead: each value uses only bars that had closed at that point.
- Visual check: plots of each detector on real charts, which you review against how you would mark them.

**Exit gate:** unit tests for each primitive, and you agree with the marked-up charts on sample days.

**Steps** (each builds only on the ones before it; spec section in brackets):
0. New York-aligned D1 / H4 / W1 candles (D1 18:00 NY, H4 18/22/02/06/10/14, W1 Sun 18:00), built from H1 after every download (`data/ny_candles.py`) for the Phase 4 comparison only; the engine reads Deriv's own candles, as on MT5 [8.1]. **Done.**
1. Indicators: ATR(14), RSI(14), MFI(14), computed exactly as MT5 does [1.8, 1.11]. **Done.**
2. Swing points: 2-candle fractals, swing size 2.0 × the 100-candle average ATR, the moment each swing becomes known; plus the chart-review tool [1.10]. **Done.**
3. Displacement (single and multi-candle) and FVG / IFVG / volume imbalance / opening gap with their lifecycle; review chart `--show fvg` [1.11, 2.4]. **Done** (charts approved 28 Dec 2026).
4. Structure: liquidity sweeps, BOS / CHoCH (body close with displacement), major swings, CISD, protected highs / lows confirmed by CISD; review chart `--show structure` [1.3, 1.7, 1.10, 7.1]. The CISD-inside-the-HTF-candle timing (8.4) moves to step 9, where the HTF candles are read. **Done** (charts approved 28 Dec 2026).
5. Order blocks, breaker, mitigation and propulsion blocks, unicorn; review chart `--show blocks` [2.3, 2.5, 8.2]. **Done** (charts approved 28 Dec 2026; no ATR in blocks, breakers as in your reference pictures).
6. Support & resistance zones and supply & demand zones [2.1, 2.2]; review chart `--show zones`. **Done** (charts approved 28 Dec 2026; S/R as lines, S&D from a brief consolidation, no ATR).
7. Liquidity levels: previous day / week / month highs and lows, session highs and lows, equal highs / lows, psychological levels, untaken tracking; D1 relevant / failure swings and day types, ADR, weekly profiles [1.9, 1.7 F, 7.8, 7.9, 8.5, 8.6, 8.7]; review chart `--show liquidity`. **Done** (approved 29 Dec; 8.5 filters are applied in step 9).
8. Sessions and per-market killzones in New York time, premium / discount and OTE, 7-hour candles and daily profile, midnight open; M3 / M30 / 7h candles built from M1 time-level opens, dealing range, yesterday's 50% bias line [5.1, 7.4, 7.10, 7.11, 7.12, 8.3, 8.5]; review chart `--show sessions`. **Done** (approved 29 Dec; OTE drawn as one plain fib on the latest leg; the Asia filter and London-reversal label moved to step 9).
9. CRT detector (C1–C4, C2 and C3 closures), AMD range CRT, SMT divergence and PSP, manipulation-leg projections, stronger asset, C2 entries, candle EQ, early / late entry, continuation blockers [1.5, 1.7 B, 7.2, 7.3, 7.6, 7.7, 7.12, 8.4, 8.5, 8.6]; plus the Asia rule and London-reversal label from step 8. Review charts `--show crt` (H4 / H1) and `--show amd` (M15). **Done** (approved 29 Dec; AMD = consolidation only, day open = ★; grading, stars, the 2R signal check and time exits are Phase 3).

Every primitive gets a "no lookahead" test: its values on a series cut at any candle must equal its values on the full series up to that candle.

## Phase 3: Strategy and rules engine
**Goal:** encode *your* hybrid rules exactly, not generic ones.
- Rules as composable, configurable conditions built from the Phase 2 primitives.
- A standard `Signal` object: symbol, side, entry, SL, TP, reasons, score, timestamp.
- The multi-timeframe flow (HTF bias, then LTF trigger) as spelled out in the spec.

**Exit gate:** on chosen historical dates, the engine fires the same signals you would have taken by hand.

**Steps** (each with tests and, where there's something to see, a review chart; spec section in brackets):
1. The `Signal` object and engine settings: grade (B / A / A+, with a one-level downgrade), stars, reasons, warnings, alert-only flag, entry / stop / targets / RR; minimum grade A and minimum 2R from config [1.7 C, 1.9, 3.3]. Tests only, no chart.
2. Higher-timeframe bias: W1 / D1 / H4 direction from CRT, structure and the draw on liquidity; timeframe conflict, weekly-neutral exception, counter-trend = alert only, "no context"; D1 relevant / failure swings and day type [1.1-1.4, 1.6, 7.8, 7.9]. Review chart `--show bias`. **Done** (approved 29 Dec; W1 against = alert with entries; an H4 CRT against D1 needs an H4 BOS / CHoCH to flip H4; relevant / failure swings and day type join the reasons in step 3).
3. CRT model (M1, C3 closure, AMD): a setup = a CRT on the structure TF, with the bias and a key level; graded B / A / A+, 50% hold downgrade, stars from the boosters (C2 past 50%, key level, SOT, RSI / MFI, PSP, OTE, projections, killzone, 7-hour profile, time-level opens, FVG) [1.5-1.8, 7.2-7.7, 7.10, 7.11, 8.3, 8.4]. Review chart `--show setups`. **Done** (approved 29 Dec; OTE, projections, candle EQ, displacement FVG and SOT stars move to step 5, as they need the entry).
4. S/R (M2) and S&D (M3) models: zone + lower-TF CHoCH / CISD in the zone; sweep and rejection-candle stars [2.1, 2.2, 3.2]. Same chart. **Done** (approved 29 Dec; swing SMT for zones; zone models run slowly on H1, about 50 s for 4 months: to be sped up before Phase 4).
5. Entry, stop and targets: OTE retrace entry (PD array in 0.62-0.79, else 0.705), confirmation-close fallback, aggressive entry alert-only; stop beyond the protected swing + 0.1 x ATR (+ spread on sells); TP1 / TP2 / runner to the next DOL; the 2R check and its timing; time exit [3.3, 4.1, 4.2, 1.9, 8.4, 8.6]. Review chart `--show signals`. **Done** (approved 29 Dec; body stop, fractal-model targets, nested OTE, refined / aggressive / stop-order entries stay Phase 4 comparisons).
6. Filters and limits: Friday afternoon, bank holidays, continuation blockers, Asia rule, dealing-range half, one signal per setup; the news blackout as a hook for Phase 5; daily / weekly limits as counters for the backtest [5.1-5.4, 8.5]. **Done** (approved 29 Dec; the intraday bias line 8.5 Y34 was added too).
7. The scanner over history and the hand check: run the engine over chosen dates, list every signal with its reasons, and compare with the trades you took or skipped on those days (the exit gate). **Changed 29 Dec:** old trades didn't follow the model, so the hand check is a blind review instead (`python -m tradeassist.blind_review build`, then `compare answers.txt`): 20 moments on EURUSD H4, XAUUSD H1 and NAS100 H4 (signals, alerts / filtered setups and quiet times), judged without seeing the engine's answer. **Done** (approved 29 Dec; you matched the model on 6 of 17, and the misses were trading with no setup, taking counter-trend or under-2R setups, and going against the bias; one code bug found and fixed (A+ needed the bias in the trade's direction); the model was held as the standard. Note for Phase 4: 6 of 8 filled signals hit their tight stop.)

**Phase 3 status: Done (29 Dec 2026).**

## Phase 4: Backtesting and validation
**Goal:** prove or disprove the edge before trusting it.
- Event-driven backtester with spread, slippage and commission.
- Metrics: win rate, average R, expectancy, profit factor, max drawdown, losing streaks, results by session and by symbol.
- Out-of-sample and walk-forward testing to avoid curve-fitting.

**How we test (agreed 2026-12-28):**
1. **Core first.** Test the bare model before any filter: C2 sweep into an HTF key level → LTF CISD → entry with a protected-swing stop, 2R target, costs included. If the core has no edge after costs, filters will not create one.
2. **One filter at a time.** Add each star / filter / blocker separately (Sections 1.7 F, 7, 8) and keep it only if it improves results on **out-of-sample** data (the years the rule was not tuned on). Expect about half not to survive.
3. **Estimated numbers** (marked "est." in the spec) are tuned on the in-sample years only, then frozen.
4. **Pass / fail bar, fixed before any results are seen:**
   - at least **200 trades** in the out-of-sample period (all symbols together);
   - expectancy **≥ +0.2R per trade after spread, slippage and commission**;
   - profit factor ≥ 1.3; maximum drawdown ≤ 15R; longest losing streak noted;
   - positive in at least 2 of the 3 walk-forward windows, and not carried by a single symbol.
   Fail = refine Phase 3 or drop the rule. We do not move the bar after seeing the results.
5. **Candle comparison (8.1):** the model is also run on New York-aligned candles; you see both results and decide.
6. Demo trading (Phase 7) only after a pass; live only after demo matches the backtest.

**Exit gate:** a written performance report. We only go on if the results justify it, or we refine Phase 3 first.

**Data available:** forex and gold have M1-M15 from 2020 (H1 / H4 from 2010-11); US30 and NAS100 only from
22 Jan 2024. The backtest needs the lower timeframe, so it runs 2020-2026 (indices 2024-2026).

**Steps** (each with tests and a review chart or report; spec section in brackets):
1. Trade simulator: one signal in, one trade out, candle by candle on the confirmation TF. Limit fill (and
   expiry when the leg ends), stop, partials 50 / 30 / 20 at TP1 / TP2 / runner, breakeven at TP1, stop to
   TP1 at TP2, the C4 runner exit, the time exit, Friday close; costs: spread from the candles, slippage on
   stop and market fills, commission per lot. Result in R and as a trade log [4.1-4.3, 7.13, 8.6]. **Done** (approved 29 Dec;
   runs on M1; Deriv charges no commission, confirmed from your MT5 history).
2. Speed: make the engine fast enough to run 7 years on 6 markets (cached primitives, faster zone model,
   signals saved to disk per market and month). **Done** (approved 29 Dec): three slow spots fixed (the SMT
   swing points were rebuilt on every call by a bug; holidays and zone states are now computed once),
   results identical; the engine then runs one month at a time on 6 cores, each month with its own warm-up
   like the live scanner (`python -m tradeassist.backtest.runner SYMBOL TF 2020-01 2026-12`). Gold H1
   2020-2026 takes about 15 minutes, EURUSD H4 about 6.
3. Portfolio run and metrics: all signals through the simulator with the 5.4 limits; win rate, average R,
   expectancy, profit factor, max drawdown, losing streaks, by symbol / model / session / grade; equity
   curve chart. **Done** (approved 29 Dec; `python -m tradeassist.backtest.portfolio FIRST LAST`):
   one open trade per symbol at a time (est.), New York days for the limits, 1% risk. Fixed on the way: the
   OTE leg now re-anchors when price makes a new extreme before the zone (7.4); the limit moves to the new
   leg's 0.705 (est.) if TP1 is still 2R from it. Checked only on Jan-Jun 2020 (in-sample under any split).
4. Data split, fixed before any result is seen: in-sample, out-of-sample and 3 walk-forward windows
   written into config; the pass / fail bar from "How we test" as code. **Done** (approved 29 Dec;
   `backtest.split` and `backtest.bar` in config/settings.yaml; `backtest/split.py`):
   - in-sample (tuning) 2020-01 to 2023-12: forex and gold only (no index data before 2024);
   - out-of-sample (the test) 2024-01 to 2026-08, all six markets; walk-forward windows 2024, 2025, Jan-Aug 2026;
   - Sep-Dec 2026 excluded: already seen in Phase 3 (blind review, filter counts);
   - "not carried by a single symbol" read as: still positive in total R without the best symbol (est.);
   - every run touching out-of-sample months is logged in data/backtest/oos_log.csv with its look number
     (`python -m tradeassist.backtest.portfolio --period out_of_sample` prints PASS / FAIL against the bar).
5. Core test: the bare model (C2 sweep into an HTF key level, LTF CISD, protected-swing stop, fixed 2R
   target, costs) on in-sample, then out-of-sample. Pass / fail against the bar.
   **Result (30 Dec 2026 - 1 Jan 2027), in-sample only, out-of-sample not looked at (0 looks):** FAIL.
   - Core, 2020-2023: 2,723 trades, 33% wins, -0.03R, PF 0.95 (all 14,465 fills -0.02R).
   - Refinements tried in-sample: entries (0.62 / 0.705 / 0.79 / market): 0.79 best, about +0.06R; divergence
     at the sweep required + 0.79: +0.19R at the data's near-zero spreads, +0.10R at 2026 spreads; wider
     stops worse. You decided divergence stays a star (confluence only).
   - Full model as written (filters, own entries, liquidity targets, 50/30/20, breakeven, time exits, 5.4
     limits), 2020-2023: 904 trades, 27% wins, +0.01R, PF 1.02, max DD 88R; 70% of fills stopped at a full
     loss, 20% reached TP1.
   - Data note: forex spreads in the 2020-2024 M1 data are mostly 0, so in-sample costs are understated.
6. One change at a time: each filter, star, entry, stop, target and management option queued in the spec
   as [PHASE 4 TEST], kept only if it improves out-of-sample results.
   **Not run as planned:** with no edge in the core or the full model, there was nothing to add filters to one by one.
   The in-sample refinements tried instead are under step 5.
7. New York candles (8.1) compared with the broker's candles.
   **Done (1 Jan 2027), in-sample 2020-2023:** no better. Full model 928 trades, -0.01R,
   PF 0.99, DD 73R (broker candles +0.01R, PF 1.02); core 2,669 trades, -0.04R, PF 0.94 (broker -0.03R).
   Per-market results swap places between the two candle sets (EURUSD -0.05 -> +0.10, GBPUSD +0.15 -> 0.00),
   so those splits are noise. H4 and D1 were positive on both sets (NY: H4 +0.15R on 198 fills, D1 +0.84R on 33);
   H1, most of the trades, about 0 or below. Lead only, found by slicing in-sample.
8. The written performance report (the exit gate).
   **Done (1 Jan 2027):** `docs/PHASE4_REPORT.md`. **Phase 4 verdict: FAIL.** No Phase 8 on this version. Next is your
   call: a version 2 of the model (written into the spec first, then one out-of-sample look), or Phases 5-7 as a
   scanner for hand trading on demo.

## Phase 5: Fundamental layer
**Goal:** context and protection from news.
- Economic calendar feed, plus a high-impact news blackout window around events.
- Currency strength meter.
- News and sentiment summary (optionally AI-assisted).
- Tie-in to signals: block or flag setups that conflict with the fundamentals.

**Exit gate:** backtests re-run with the news filter, and its impact measured.

## Phase 6: Risk management module
**Goal:** risk rules that cannot be bypassed.
- Position sizing from account balance, risk % and stop distance (per instrument contract specs).
- Max open trades, correlation limits (e.g. EURUSD and GBPUSD together), daily and weekly loss caps.

**Exit gate:** tests cover every limit, including edge cases.

## Phase 7: Signal delivery and journal
**Goal:** use it day to day alongside your own analysis.
- Telegram alerts.
- Local web dashboard: charts with zones, the signal feed, the calendar and the journal.
- Journal: log your trades and the assistant's signals side by side, then compare them.

**Exit gate:** 4+ weeks of live forward-testing (signals only, no execution) logged.

## Phase 8: Execution (MT5)
**Goal:** safe order handling, introduced gradually.
- Stage 1: one-click execution from the dashboard, on a demo account.
- Stage 2: optional automation on demo, with a kill switch and full audit logging.
- Stage 3: live, small size, only after demo results match the backtest.

**Exit gate (each stage):** no execution errors, and fills and results consistent with expectations.

## Phase 9: Operations
Monitoring, error alerts, auto-restart, backups, optional VPS deployment.
