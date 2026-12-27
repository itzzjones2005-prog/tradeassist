# Book notes: what applies to our strategy

Summaries in my own words. Nothing here is in the spec until you approve it.

Books:
- **Wyckoff 2.0** (Villahermosa, 2021): structures, Volume Profile, order flow
- **The Dow Theory** (Rhea, 1932): the original theorems
- **Dow Theory for the 21st Century** (Schannep, 2008): a modern, measured version

---

## 1. What the books confirm in your existing rules

| Your rule | What the books say |
|---|---|
| CRT: C2 sweeps, then price expands the other way | Wyckoff's core idea: favour the direction of the **last shakeout** (Spring at lows → long, Upthrust at highs → short). A CRT C2 is a shakeout on one candle. |
| Breakers / IFVGs (failed zones flip) | Wyckoff's **failed structure**: everything points one way, the test after the breakout fails, and the opposite side takes control. |
| W1 → D1 → H4 hierarchy | Dow's **three movements** (primary, secondary, minor) all run at once; read the bigger one first. |
| SMT divergence | Dow's **confirmation principle**: a signal in one index that the other doesn't confirm is usually misleading. This is the oldest form of SMT. |
| Structure: CHoCH then BOS | Schannep's classic signal: low → bounce → pullback holds a higher low → break above the bounce high. |
| Stops beyond the sweep / zone | Wyckoff puts stops beyond the significant candle and the structure that large players will defend. |
| Not chasing; RR ≥ 1:2 fallback | Wyckoff: if price leaves without you, don't enter out of frustration; wait for the next zone. |

## 2. New ideas worth adding (proposals)

**P1: Shortening of the Thrust (SOT), from Wyckoff.** Booster for reversal setups.
- After 3+ pushes in one direction, each new push extends less than the one before: momentum is fading.
- *Proposed rule:* at a reversal setup (CRT / S&R / S&D against the last leg), if the last 3 pushes on the structure TF show shrinking extensions → ★.
- *Caveat from the book:* ignore an SOT that points against a fresh sweep (shakeout); the shakeout wins.

**P2: Stop-order entry, from Wyckoff (to test, not adopt).**
- The author argues *against* limit entries: a limit on a pullback bets on two moves (the pullback, then the continuation).
- He enters with a **stop order just beyond the trigger candle**, so price has to keep moving his way first.
- This challenges our "retrace = primary entry" decision. *Proposal:* keep the decision, but add the stop-order entry as a 4th method in the Phase 4 backtest. The data decides.

**P3: Recent levels first, from Wyckoff.**
- More recent untaken levels attract price more than old ones.
- *Proposed rule:* when two liquidity targets are equally near, pick the more recent one.

**P4: Minimum swing size, from Schannep.**
- Dow theory only counts a pullback if it exceeds a minimum size (3% on the indices), to filter noise.
- *Proposed rule:* a minor swing only counts if the move away from it is at least 0.5 × ATR(14). Tested in Phase 4 alongside the 1/2/3-candle fractal.

**P5: Pullback depth, from Rhea.**
- Normal pullbacks retrace about one-third to two-thirds of the prior move.
- *Proposed use:* a pullback that body-closes beyond 66% of the last impulse is a **warning flag** (possible reversal, not a pullback). It shows on the alert but doesn't change the grade. Tested in Phase 4.

**P6: No clear context = no trade, from Wyckoff and Rhea.**
- If the picture is unclear, go up a timeframe or move to another asset; Hamilton's famous error was forcing a reading to fit his opinion.
- *Proposed rule:* if the structure TF has no clear bias (no active CRT, no clear BOS/CHoCH), the symbol is marked **"no context"** and skipped. The scanner moves on to the next symbol.

## 3. Parked: interesting, but not now

- **Volume Profile** (value areas, VPOC/HVN as targets, the 80% rule).
  - The ideas are strong, but on Deriv's MT5 the only volume is tick volume. A profile built from it is an approximation.
  - Revisit after Phase 4, as a possible 4th setup model or target method.
- **Order flow / footprint charts.** Needs real exchange volume and order-book data; not available for CFDs.
- **Schannep's capitulation indicators and topping indicators.** Built for multi-month stock-market timing, using breadth and sentiment data. They don't fit intraday forex, gold or indices.

## 4. Overall view

These books mainly **confirm** your approach rather than change it. Wyckoff and Dow are the roots that SMC/ICT grew from: shakeouts, failed structures, confirmation and hierarchy are all there in older language. The most valuable takeaways are discipline (P6, not chasing) and two measurable ideas, SOT (P1) and minimum swing size (P4). The stop-order critique (P2) is the one point that genuinely challenges a decision we made, which is why it should be tested.
