# Phase 4 report: does the model have an edge?

**Date:** 1 January 2027 · **Verdict: FAIL.** On 2020–2023, the model as written breaks even after costs. It doesn't come close to the bar. Nothing here justifies automatic trading (Phase 8) or trading it with real money.

The out-of-sample years (2024 to Aug 2026) have **not been looked at (0 looks)**. They are still a clean test for any future version.

---

## 1. What was tested

| Item | Setting |
|---|---|
| Markets | EURUSD, GBPUSD, USDJPY, XAUUSD (US30 and NAS100 have no data before 2024, so they are out-of-sample only) |
| Structure timeframes | D1 (confirmed on H1), H4 (on M15), H1 (on M5) |
| Period | In-sample 2020-01 to 2023-12 |
| Fills | Candle by candle on M1: limit entries, stops, partials, breakeven, time exits, Friday close |
| Costs | The spread from the candles, 2 points of slippage on stop and market fills (est.), no commission (confirmed from your MT5 history) |
| Account rules (5.4) | 1% risk; at most 3 trades a day; stop after 2 losses in a row; −2% daily and −5% weekly limits; one open trade per symbol |
| Engine runs | 4,274 signals from month-by-month runs, each month with its own warm-up, as the live scanner will do |

**The bar, fixed before any result was seen:**
- at least 200 out-of-sample trades;
- at least +0.2R per trade after costs;
- profit factor at least 1.3;
- max drawdown at most 15R;
- at least 2 of 3 walk-forward windows positive;
- still positive without the best symbol.

---

## 2. Results

| Version (2020–2023) | Trades | Win rate | Avg R | Profit factor | Max DD | Against the bar |
|---|---|---|---|---|---|---|
| **Core**: sweep → CISD → entry, protected-swing stop, fixed 2R | 2,723 | 33% | −0.03R | 0.95 | 162R | Fail |
| **Full model as written**: filters, own entries, liquidity targets, 50/30/20, breakeven, time exits | 904 | 27% | **+0.01R** | **1.02** | 88R | Fail |
| Full model on **New York candles** | 928 | 27% | −0.01R | 0.99 | 73R | Fail |
| Core on New York candles | 2,669 | 33% | −0.04R | 0.94 | 142R | Fail |
| *Bar* | *≥200* | — | *≥+0.2R* | *≥1.3* | *≤15R* | |

**Full model, how trades end:** 70% of fills hit the full stop. 20% reached TP1, 12% TP2 and 6.5% the runner. The average win is +2.7R, so the targets are fine. **The losses come from trades stopped before the move starts.**

### What was tried to improve it (all in-sample, all fills)
| Change | Result |
|---|---|
| Entry level (market / 0.62 / 0.705 / 0.79) | Market worst (about −0.05R); the model's own entry and 0.705 about 0; **0.79 best, about +0.06R**, positive every year |
| Wider stops (+0.1 / 0.25 / 0.5 × structure-TF ATR) | All worse |
| Key level required (instead of a warning) | Small effect |
| RSI/MFI divergence at the sweep required, with 0.79 | +0.19R at the data's near-zero spreads, **+0.10R, PF 1.16 at 2026 spreads**: below the bar. You decided divergence stays a star (confluence only) |
| New York candles instead of the broker's | No better (see the table) |

---

## 3. What the numbers say

1. **The bare pattern has no edge after costs.** A C2 sweep into a key level followed by an LTF CISD breaks even at best.
2. **The setups are too loose.** About 23 raw setups a day across 4 markets. Real A+ setups are rare, and the engine is calling too many things a setup.
3. **The stop is the weak point.** The median forex stop is about 3–5 pips. At 2026 spreads (about 0.3 pips on the majors), that alone costs about 0.1R a trade. Most trades get knocked out by ordinary noise.
4. **There is some signal, but it's not enough:**
   - more stars means better trades (0–2 stars −0.04R up to 7+ stars +0.10R at 0.79);
   - a deeper entry (0.79) helps;
   - signals that pass your full rules beat the raw core.

   Your rules point in the right direction. They just don't make enough of a difference.
5. **Breakdowns by market and model are noise.** They swap places between the two candle sets. For example, EURUSD goes from −0.05R to +0.10R, and GBPUSD from +0.15R to 0.00R.
6. **One lead: the timeframe.** H4 and D1 were positive on both candle sets (New York candles: H4 +0.15R on 198 fills, D1 +0.84R on 33). H1 is about 80% of the trades and earns about 0. This was found by slicing the same years, so it is a **lead to test, not a result**.

### Limits of this test
- **Forex spreads in the 2020–2024 data are mostly 0**, so in-sample costs are too low. Real results would be a bit *worse* than shown.
- Slippage (2 points) and "one open trade per symbol" are estimates.
- The news filter (Phase 5) isn't in yet. It would remove some trades but can't add an edge.
- One known quirk: while an order is re-anchored, the check for "price reached TP1 before the fill" still uses the original target. The effect is small.

---

## 4. Decision (the exit gate)

The roadmap says we only go on if the results justify it, **or we refine the model (Phase 3) first.** They don't justify it. So:

- **No Phase 8** (automatic execution), and no live money on this version.
- **The model is yours. Changing it is your call.** If you want a version 2, the evidence points to these changes:
  1. **H4 and D1 only** (drop H1 as a structure timeframe);
  2. **a deeper entry** (0.79) or a stop that isn't so tight;
  3. **fewer, stricter setups**, for example a minimum number of stars.

  Each must be written into the spec **before** testing. Then version 2 gets **one** look at 2024–2026 against the same bar. If it fails there, we don't keep adjusting it against those years.
- **Phases 5–7 can still be built** as a scanner, alert and journal tool for hand trading on demo, so you only see setups that follow your rules. That's useful for discipline even without a proven edge. It doesn't make the model profitable.

---

## 5. Where everything is
- Reports: `data/backtest/reports/`
  - `full_in_sample.html`
  - `ny_full_in_sample.html`
  - `ny_core_in_sample.html`
  - plus the trade CSVs
- Exploration tables: `data/backtest/explore/`
- Setup review charts: `data/backtest/explore/setup_review.html`
- Commands:
  - `python -m tradeassist.backtest.portfolio --period in_sample [--core]`
  - New York candles: set `TA_HISTORY=data/history_ny` and `TA_SIGNALS=data/backtest/signals_ny`
