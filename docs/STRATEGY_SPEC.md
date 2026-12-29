# Strategy Specification: Sections 1–7 SIGNED OFF 2026-12-27 · Section 8 SIGNED OFF 2026-12-28

Status markers: **[CONFIRMED]** = agreed · **[OPEN]** = needs your answer · **[PROPOSED]** = my suggested precise rule, awaiting your OK

> **ATR scope** [CONFIRMED 2026-12-28, your instruction]: swing points (1.10), structure (1.3), displacement
> (1.11) and FVGs (2.4) stay **as approved**. Everything from the order-block family on uses **no ATR**:
> zones are marked by clear candle rules (no size measure). ATR stays in the risk part only: the stop buffer
> (4.1, 6.6), stop-width caps (6.5) and stop / target sizing. The 50% levels of blocks (mean threshold)
> are used by the engine but **not drawn**.
> **Updated 2026-12-28:** ATR is used where it is genuinely needed for accuracy, mainly as a "how close is
> close" tolerance that has to work on every market and timeframe (1.7 F round numbers, 1.9 equal
> highs/lows, 7.8 failure swings, 7.9 day types). It is never a zone-size filter (2.1, 2.2 have none).
> Still to decide when built: 1.9 target tie-break, 7.6 large leg and ★ distance, 8.5 consolidation,
> 8.6 body stop.

---

## 1. Directional bias — SIGNED OFF 2026-12-25

### 1.1 Timeframe hierarchy [CONFIRMED]
| Layer | Timeframe | Role |
|---|---|---|
| Weekly context | W1 | Which side the week is likely to favour as the days unfold |
| Primary bias | D1 | Daily direction |
| Intraday bias | H4 | Refines the daily bias for the session |
| Entries | lower TFs | (defined in topic 3) |

### 1.2 Bias inputs [CONFIRMED]
1. **Candle Range Theory (CRT)** on W1 / D1 / H4: candle-sequence reading, including candle 3 and candle 4 closures and whether the next candle is likely to be an expansion candle.
2. **Market structure** (BOS / CHoCH).
3. **Draw on liquidity**: where price is likely heading next.
4. **RSI**: supporting confirmation.
5. **MFI**: optional extra confirmation ("to close the deal"), never required.
6. **Relevant / failure swings on D1** (7.8), with the day type (7.9) and, for New York, the 7-hour profile (7.10).

### 1.3 Structure break rule [CONFIRMED in principle]
A BOS/CHoCH requires a **candle body close beyond the swing point, made with displacement**.
A wick beyond the swing without a qualifying close = **liquidity sweep**, not a break.

- **Displacement:** defined in 1.11 [CONFIRMED].
- **Swing points:** defined in 1.10 [CONFIRMED].

### 1.4 Timeframe conflict [CONFIRMED]
Default: when W1/D1/H4 disagree, **wait for the lower timeframe to realign** with the higher one before looking for trades.
- **Exceptions** [CONFIRMED]:
  - *Weekly neutral:* W1 has no active CRT or clear direction while D1 and H4 agree → allowed (normal grading, 1.7 C).
  - *Counter-trend setups* (lower TF against the higher TF): **alert only**. Shown for information, never counted as a signal, never traded by the system.
- **Changed 2026-12-29 (your call):** W1 against D1 and H4 no longer means "wait": the setup is sent
  as an **alert with its entries**, for you to judge, since intraday trades often run against the week.
- **Built 2026-12-29 (Phase 3 step 2, `strategy/bias.py`):** each timeframe's direction = its most
  recent active CRT (not failed, TP2 not reached), else its last BOS / CHoCH while it holds (a body
  close back beyond the swing the break came from cancels it), else neutral; used only once its
  candle has closed. D1 neutral = no context; H4 neutral = wait; H4 against D1 = counter-trend
  (alert only). Review chart `--show bias`.
- **Changed 2026-12-29 (your call):** an H4 CRT against D1 flips H4 only once an H4 BOS / CHoCH in its
  direction holds. Until then H4 keeps D1's direction and that CRT is a pullback (counter-trend alert).
- **No clear context = no trade** [CONFIRMED, from book review P6]: if the structure TF has no clear bias (no active CRT, no clear BOS / CHoCH), the symbol is marked **"no context"** and skipped; the scanner moves on. Don't force a reading.

### 1.5 Candle Range Theory (CRT)

**Model:** classic 3-candle [CONFIRMED]

| Candle | Role | Precise rule |
|---|---|---|
| C1 | Range candle | Range = C1 high to C1 low. Midpoint = 50% of that range. |
| C2 | Sweep candle | **Bullish CRT:** wick trades below C1 low, body closes back inside C1's range. **Bearish CRT:** wick trades above C1 high, body closes back inside. [CONFIRMED] |
| C3 | Expansion candle | Expected to deliver toward C1's opposite extreme (C1 high for bullish, C1 low for bearish). |

**Protected swing** [CONFIRMED in principle]: C2's sweep extreme (its low in a bullish CRT, its high in a bearish one) becomes the protected swing: the level that must hold for the setup to stay valid.
- **[CONFIRMED]** Invalidation: a candle *body close* beyond the protected swing kills the setup (a wick alone does not).

**What raises confidence that C3 will expand** [CONFIRMED]
1. Sweep and reclaim (the C2 rule above).
2. The sweep happens into a higher-timeframe key level / PD array (order block, FVG, IFVG, volume imbalance or opening gap (2.4), breaker, or premium/discount extreme).
3. A protected swing is in place.

**[CONFIRMED] Outcomes for C3**
- *Target 1:* C1 midpoint. *Target 2:* C1 opposite extreme. *Extension:* the next draw on liquidity beyond it.
- *Expansion confirmed:* C3 trades to C1's opposite extreme.
- *Failed:* C3 closes beyond the protected swing.

**[CONFIRMED] Edge cases**
- C2 sweeps *both* C1 high and low (outside bar): no valid CRT.
- C2 closes *outside* C1's range: not a sweep but a break; no CRT on that side. **But** it can start a **candle 3 closure** (7.2).

**Built 2026-12-29 (Phase 2 step 9, `primitives/crt.py`):** every pair of Deriv candles is checked.
A formation is known when C2 closes (C3 for a C3 closure). Outcomes are tracked for 60 candles: TP1 /
TP2 hit times, and "failed" = a body close beyond the protected swing **before TP2** (a later close
doesn't undo a hit target). The plain rule fires about 1.5 times a day on H4 (EURUSD, NAS100, XAUUSD,
Sep–Dec 2026); about 3 in 4 get an in-time lower-timeframe CISD. The key-level, alignment and grade
filters that make it selective are applied in Phase 3.

### 1.6 Timeframe linking for CRT [CONFIRMED: mix of nesting and agreement]
**[CONFIRMED] rule**
- **Nesting:** an active weekly CRT sets the direction, and we look for daily candles forming a CRT the same way. An active daily CRT does the same for H4.
- **Agreement check:** no timeframe may have an active CRT pointing the opposite way.
- Any conflict = wait for realignment (see 1.4). Alignment feeds into the grade in 1.7.

### 1.7 CRT confluence

**Chosen confluences** [CONFIRMED]: SMT divergence and lower-timeframe confirmation (BOS / CHoCH / CISD).
**How they count** [CONFIRMED]: grade upgrades. The CRT is the core rule; confluence raises the grade, and you choose the minimum grade you trade.

**A. Lower-timeframe confirmation** [CONFIRMED]
After the C2 sweep, the lower timeframe must show a shift in the CRT's direction:
- **CHoCH / BOS:** a body close with displacement beyond the last lower-TF swing (rule 1.3).
- **CISD (change in state of delivery):** in a bullish CRT, price falls into the sweep as a run of consecutive down candles; CISD happens when a candle *closes above the open of the first candle in that run*. The mirror image applies for bearish.
- Timeframe pairs (structure → confirmation) [CONFIRMED]: W1 → D1/H4 · D1 → H1/M15 · H4 → M15/M5 · H1 → M15/M5. Added in 7.12: 7h → M15, H1 → M5, M30 → M3, M15 → M1.
- Stepping down [CONFIRMED]: if the move isn't clear on the first confirmation TF, the lower TF of the pair may be used (e.g. D1 → M15 instead of H1).
- Must form *after* the sweep and *before* the protected swing is broken.

**B. SMT divergence** [CONFIRMED] (broker: Deriv; check in Phase 1 which partners, especially DXY, exist on Deriv MT5; any missing partner is skipped)
At the C2 sweep, the traded symbol sweeps C1's extreme, but its correlated partner, over the *same* candles, fails to take its own C1 extreme (or the reverse).

| Symbol | Partner(s) | Relationship |
|---|---|---|
| EURUSD | GBPUSD; DXY | positive; inverse |
| GBPUSD | EURUSD; DXY | positive; inverse |
| USDJPY | DXY | positive |
| XAUUSD | XAGUSD; DXY | positive; inverse |
| NAS100 | US30, US500 | positive |
| US30 | NAS100, US500 | positive |

For an inverse partner, a bullish SMT means the partner fails to make a *higher high* while the symbol makes a lower low, and vice versa.
**Built 2026-12-29 (step 9):** compared on the same C1 and C2 candles (Deriv's times); a partner with no
candle there is skipped. US500 is used as an index partner where listed.

**C. Grading** [CONFIRMED]; **minimum grade to trade: A**: one grade combining 1.6 and the confluences

| Grade | Requires |
|---|---|
| **B** | Valid CRT with protected swing, and no timeframe conflict |
| **A** | B + lower-TF confirmation |
| **A+** | A + SMT divergence + full W1 → D1 → H4 alignment |

**Built 2026-12-29 (Phase 3 step 3, `strategy/crt_model.py`):** a formation is graded when it is known
(C2's close; C3's for a C3 closure), with the bias of that moment. In the bias = setup; weekly against,
against D1 or with H4 against D1 = alert; no context / waiting / the D1 way while H4 broke against it
= skipped. A = a lower-TF CISD in time (8.4). AMD: the displacement close back inside counts as its
confirmation (grade A); no SMT for a range yet, so AMD can't reach A+. The 50% hold check (E) is
recorded when the next candle closes (`downgraded at`); the grade sent is the one known at the time.
On Sep–Dec 2026 about 2 A / A+ setups a week on EURUSD H4 (31 of 177 formations; TP2 reached 71% vs
56% for the alerts: early counts, not a backtest).

**D. Candle 4: continuation check** [CONFIRMED]
C4 tells us whether the expansion continues or the move is done.
- *Continuation:* C4 closes beyond C3's close in the trade direction.
- *Move done:* C4 closes back past C3's 50% level against the trade direction.
- *In between:* neutral; manage by lower-TF structure.

**E. 50% hold rule** [CONFIRMED]
For extra edge, each candle in the sequence should close on the correct side of the previous candle's 50% level (above it in bullish, below it in bearish). A wick through 50% is fine.
- A body close on the wrong side of 50% **lowers the grade by one level** (A+ → A, A → B), **unless** lower-TF structure is still intact in the trade direction (no opposing CHoCH or CISD).
- Applies to: C3 vs C2, C4 vs C3. For C2 vs C1 it is a bonus, not a penalty (see F).

**F. Edge boosters** [CONFIRMED as bonuses, not requirements]
They never change the grade; they rank setups *within* a grade, shown as stars (e.g. **A ★★**).
**Built 2026-12-29 (step 3):** stars applied now: C2 past 50%, key level (FVG / IFVG / OB family /
breaker / S&D / S/R on the structure TF, known before C2 opened, that C2's sweep wick traded into),
round number, RSI then MFI at the sweep (confirmation TF; divergence vs the lowest low / highest high of
the 30 candles before C2), PSP, killzone and 7-hour profile at the CISD, and the CISD level vs the
midnight open (indices also 08:30). OTE, projection band, candle EQ, the displacement FVG and SOT need
the entry: step 5. Premium / discount extreme isn't used as a key level yet.
1. **C2 closes beyond C1's midpoint**: above it in bullish, below it in bearish.
2. **Sweep into a key level / PD array** on the higher timeframe: order block, FVG, IFVG, volume imbalance or opening gap (2.4), breaker, premium/discount extreme, S/R level or S&D zone (pending 1.12).
3. **Sweep at a psychological level** [CONFIRMED]: within 0.1 × ATR(14) of a round number.

| Market | Round levels |
|---|---|
| Forex (non-JPY) | every 0.0050 (the 00 and 50 levels, e.g. 1.0800, 1.0850) |
| USDJPY | every 0.50 (e.g. 150.00, 150.50) |
| XAUUSD | every 10.00, with every 50.00 counted as major |
| Indices | every 100 points, with every 500 counted as major |
4. **Shortening of the Thrust (SOT)** [CONFIRMED, from book review P1]: for reversal setups (against the last leg), if the last 3+ pushes on the structure TF each extend less than the one before → ★. Ignored if it points against a fresh sweep: the sweep wins.
5. **More boosters from Section 7:** PSP (7.7), OTE confluence (7.4), projection band (7.6), 7-hour profile direction and midnight open (7.10), killzones per market (7.11).
**Broker:** Deriv. Server time to be verified from the terminal in Phase 1 (believed to be GMT+0); it sets where H4/D1 candles start.

### 1.8 RSI and MFI [CONFIRMED: edge boosters only]
Never required and never blocks a setup; they add stars like the boosters in 1.7 F.

**RSI** [CONFIRMED]: period 14, read on the **confirmation timeframe** (H1 / M15 / M5 from the pairs in 1.7 A).
Two signals count:
1. **Divergence at the sweep** [CONFIRMED]: in a bullish CRT, the C2 sweep makes a lower low on the confirmation TF while RSI makes a higher low compared with the previous swing low, within the last 30 confirmation-TF candles. The mirror image applies for bearish.
2. **Overbought / oversold at the sweep** [CONFIRMED]: RSI ≤ 30 during the sweep (bullish) or ≥ 70 (bearish).

**MFI** [CONFIRMED]: confirms RSI. Period 14, same timeframe; it counts when it shows the same signal as RSI: the same divergence, or ≤ 20 / ≥ 80.
- Note: on MT5, MFI uses tick volume (number of price updates), not real traded volume.

**Stars** [CONFIRMED]: an RSI signal = ★; MFI agreeing with it = one more ★.

### 1.9 Draw on liquidity (DOL)

**Levels that count** [CONFIRMED]
- Previous day / week / month high and low (PDH/PDL, PWH/PWL, PMH/PML)
- Equal highs / lows. [CONFIRMED] two or more swing points within 0.1 × ATR(14) of each other.
- Session highs / lows: Asia, London, New York. [CONFIRMED] session times in New York time: Asia 20:00–00:00, London 02:00–05:00, New York 07:00–10:00 (converted from Deriv server time in Phase 1, daylight saving handled).
- Unfilled FVGs and untaken swing highs/lows on higher timeframes.
- A level counts only while it is **untaken** (price hasn't traded through it since it formed).
- **Built 2026-12-28 (step 7):** days are Deriv's D1 candles with the short **Sunday candle merged into Monday** (so Monday's previous day is Friday); weeks are Deriv's W1; months are calendar months. Equal highs / lows use raw 2-candle swing points with nothing beyond them in between; the level is the higher high (lower low). Sessions are known once their last candle closes.

**Choosing the target** [CONFIRMED: CRT target first, then the nearest level]
1. TP1 = C1 midpoint, TP2 = C1 opposite extreme (from 1.5).
2. Runner = the **nearest untaken DOL level beyond C1's extreme** in the bias direction.
3. **Tie-break** [CONFIRMED, P3]: if two targets are about equally near (within 0.25 × ATR), pick the **more recent** one.
4. **Pullback depth flag** [CONFIRMED, P5]: a pullback that body-closes beyond **66%** of the last impulse raises a **warning flag** on the alert (possible reversal, not a pullback). It doesn't change the grade. Tested in Phase 4.

**Uses** [CONFIRMED]
- **Take profit:** as above.
- **Confirms bias:** the bias should point toward obvious untaken liquidity. [CONFIRMED] if there is no untaken level within reach on the bias side, the setup loses one star.
- **Filter** [CONFIRMED]: minimum **1:2 risk:reward to TP1**; skip the setup otherwise.
  - Note: TP1 is C1's midpoint, which is often close to entry, so this is a strict filter that will skip many setups or need tight stops. The Phase 4 backtest will show how many setups it removes and whether 1:2 to TP1 or to TP2 performs better.
- **ATR-based targets** [TO TEST in Phase 4]: not part of the rules yet. The backtest will compare three ways of setting targets: (a) structure / liquidity (above), (b) ATR multiples, (c) liquidity targets checked against ATR, i.e. skip or reduce targets the market is unlikely to reach given its average range.
- **Swept liquidity = fuel** [CONFIRMED]: both.
  - *Required:* the C2 sweep must take liquidity. C1's extreme always counts.
  - *Booster (★):* the sweep also takes a higher-order level: PDH/PDL, PWH/PWL, a session high/low, or equal highs/lows.

### 1.10 Swing points

**Two levels** [CONFIRMED]
| Level | Definition | Used for |
|---|---|---|
| **Minor swing** | Fractal: a high with 2 lower highs on each side (a low with 2 higher lows on each side). | Lower-TF confirmation (CHoCH / BOS / CISD context), equal highs/lows |
| **Major swing** | A minor swing that **also** took liquidity *or* led to a BOS / CHoCH. | Bias on D1 / H4 / H1, protected highs/lows, DOL targets |

- [CONFIRMED] Why 2 each side: 1 gives too many small, noisy swings, and 3 confirms swings late. 2 is the standard balance. It will be a setting, and the Phase 4 backtest will compare 1, 2 and 3.
- **No lookahead:** a fractal swing only exists once its right-hand candles have closed (2 candles later). The engine will never treat a swing as known earlier than that.
- ~~Minimum swing size 0.5 × ATR(14)~~ [REPLACED 2026-12-27 by the rule below, after the chart review].
- **Swing size** [CONFIRMED 2026-12-27, from the chart review: you chose 2.0 ATR over 1.5 and 2.5]: on real charts the 0.5 × ATR rule still marked every wiggle inside a consolidation (it removed under 1% of fractals). A swing must now **stand out on both sides**:
  - *move in:* from the swing back to the lowest low (for a high) since the last higher high is ≥ **2 × ATR**;
  - *move out:* price moves ≥ **2 × ATR** away before the level breaks;
  - *ATR* here = the average ATR(14) of the last 100 candles, because ATR(14) itself shrinks inside a consolidation and would let the wiggles back in.
  - Result: about 9 swings a day on M15 and 2.4 on H1 (was 23 and 5.8). Small tops and bottoms inside a range are no longer swings; the range edges become swings once price leaves the range.
  - Raw fractals are still kept for equal highs / lows and range liquidity (1.9). Phase 4 tests 1.5 / 2.0 / 2.5 × ATR.
- **Rollover candles** [PROPOSED 2026-12-27]: on M1–H1, candles opening 16:45–18:30 New York time are not used as swing points (their wicks are mostly spread). H4 and above are unaffected.

**Protected high / low** [CONFIRMED: either, whichever is more recent]
- In a bullish setup the protected low is the more recent of: the swing that swept liquidity (e.g. C2's wick) **or** the swing that led to the BOS. Bearish is the mirror image.
- In a CRT, C2's sweep extreme is always a candidate (1.5).
- Invalidation stays as in 1.5: a body close beyond it.
- **Candidate → confirmed** states, and SMT / FVG swings as sources: see 7.1.

### 1.11 Displacement [CONFIRMED]
A break of structure (1.3) or lower-TF confirmation (1.7 A) only counts if the breaking move has displacement. ATR = ATR(14) on the same timeframe.

**Single-candle displacement**
- Body ≥ **1.0 × ATR** [CONFIRMED]
- Body ≥ **60% of the candle's full range** (small wicks) [CONFIRMED]

**Multi-candle displacement** (a run of 2–3 candles) [CONFIRMED]
- 2 or 3 consecutive candles in the same direction, no opposite candle in between
- Each candle's body ≥ 50% of its own range
- Net move (open of the first to close of the last) ≥ **1.5 × ATR**

**FVG** [CONFIRMED: preferred, not required]: if the displacement leaves an FVG, the setup gets a ★.

All thresholds are settings; Phase 4 will test 0.8 / 1.0 / 1.5 × ATR.

### 1.12 Setup models [CONFIRMED]
CRT is **one of three** setup models. Each is a setup in its own right:

| Model | Trigger | Status |
|---|---|---|
| **M1: CRT** | 3-candle sweep and reclaim (1.5–1.11), or a candle 3 closure (7.2) | defined |
| **M1b: AMD (range CRT)** | a multi-candle range swept and reclaimed (7.3) | defined |
| **M2: Support & resistance** | reaction at an S/R level, own entry rules | to define in Sections 2–3 |
| **M3: Supply & demand** | reaction at an S&D zone, own entry rules | to define in Sections 2–3 |

**Shared by all three models:** timeframe hierarchy and conflict rules (1.1, 1.4), structure and displacement (1.3, 1.10, 1.11), draw on liquidity and the RR filter (1.9), RSI/MFI boosters (1.8), and the grading idea: B / A / A+, minimum A, stars within a grade.
**Overlap:** a CRT forming inside an S/R level or S&D zone is an M1 setup with a key-level star (1.7 F).

---

## 2. Concept definitions — SIGNED OFF 2026-12-27

### 2.1 Support & resistance (for M2) [CONFIRMED]
**Timeframes** [CONFIRMED]: H4 and H1. When an H4 and an H1 zone overlap, they merge into one zone, labelled H4.

**What it is** [your words, 2026-12-28]: a **level price hasn't been able to break through**. Charts draw it as **one line** at the outer edge (resistance: the highest wick of the touches; support: the lowest). The engine keeps the zone edges below for entries and stops.

**A level is valid when it is any of these** [CONFIRMED]
1. **Multiple touches:** price reacted at it at least 2 times.
2. **Role reversal (flip):** an old resistance broken and now acting as support, or the reverse.
3. **Major swing:** a major swing high/low from 1.10 (one touch is enough, because it already took liquidity or broke structure).

**What counts as a touch**
- A candle's wick enters the zone, but the candle closes back outside it on the reaction side.
- [CHANGED 2026-12-28, no ATR] The touch candle becomes a **small swing** (2-candle fractal: the 2 candles on each side don't go past it), so price clearly turned there. Replaces "moves away 1 × ATR".
- Touches at least 5 candles apart, so one messy cluster isn't counted as several touches.

**Zone boundaries**
- Outer edge: the most extreme wick among the touches.
- Inner edge: the nearest candle body (open or close) among the touches.
- [CHANGED 2026-12-28, no ATR] No fixed width cap. A touch whose wick goes further past the outer edge than the zone is tall is a **sweep** of the zone: it counts as a touch but does not move the edge.
- The first touch starts a candidate; it must become valid within 500 candles (setting).
- H4 / H1 merging is done in step 9, where both timeframes are used.

**Invalidation and flip** [CONFIRMED]
- A **body close through** the zone breaks it.
- A broken zone **flips** to the opposite role straight away and counts as source 2. It is removed for good if price body-closes back through it again.

### 2.2 Supply & demand zones (for M3) [CONFIRMED]
**Timeframes** [CONFIRMED]: D1, H4, H1, M15.
- D1 / H4 / H1 zones are setup zones. M15 zones are used to **refine** the entry inside a higher-TF zone, not as setups on their own.

**Two ways a zone forms** [CONFIRMED: both count]
**What it is** [your words, 2026-12-28]: a **price range identified by a sharp move away from a brief consolidation**. Drawn as a box.

1. **Base + departure:** a base of **2–6** candles (a brief consolidation; one candle is not a consolidation) followed by a departure [CHANGED 2026-12-28, no ATR]: up to 3 candles in the move's direction right after the base, one of which leaves an **FVG** (2.4) and closes beyond the base's far wick.
   - Base candle: body ≤ 50% of its own range. No size limit on the whole base.
   - RBR / DBR (and DBD / RBD) is read from the 3 candles before the base.
2. ~~**Last opposite candle before the move**~~ [DROPPED 2026-12-28: not a consolidation, and order blocks (2.3) already cover it. Kept in the engine as an off setting.]

**Patterns** [CONFIRMED: all four]
| Type | Demand | Supply |
|---|---|---|
| Reversal | Drop-Base-Rally (DBR) | Rally-Base-Drop (RBD) |
| Continuation | Rally-Base-Rally (RBR) | Drop-Base-Drop (DBD) |

**Zone edges**
- Demand: *proximal* (near) edge = highest candle body in the base; *distal* (far) edge = lowest wick.
- Supply: proximal = lowest body; distal = highest wick.
- For a single-candle zone: that candle's full range, wick to wick.

**Tests and invalidation**
- [CONFIRMED] Tradable on the **1st and 2nd test**, then dropped.
- A test = price trades into the proximal edge after having left the zone.
- Broken = a body close beyond the distal edge.

### 2.3 Order blocks [CONFIRMED; CHANGED 2026-12-28 after the chart review]
**Definition** (bullish; bearish is the mirror image): a **down candle that a later candle closes above
the open of**, within 3 candles (est.). It is the last down candle before that close, and no candle in
between closes below its low. It counts as an OB when:
- **at a sweep**: the OB candle (or its run of down candles, or the candles up to the confirming
  close) traded below a recent, untaken **small swing low: a plain 2-candle fractal with no size rule**
  (sweeps of the step-1 swings count too). The candles after it may go
  lower before the confirming close. Whether it also sits at an HTF "important level" is checked in
  step 9 (confluence); or
- **continuation**: no sweep, but in the direction of the current structure (last BOS / CHoCH). Shown
  separately; Phase 4 tests whether they earn a place.
(Replaces the earlier "last opposite candle before a displacement move that breaks structure".)

**Lines**: **entry line = the OB candle's open**; **mean threshold = 50% of its body**
(open to close); far end = its low (the OB stop).

**Use and invalidation**
- Only the **first touch** after the OB is confirmed is tradable. After that it is mitigated and removed.
- From that touch on, a **body close below the mean threshold** = the OB failed (no trade, or exit).
- A body close below its low = the OB is broken. It becomes a **breaker block** only if the conditions
  in 2.5 are met.
- S&D "last opposite candle" zones (2.2) are kept as S&D zones; they are not also tagged OB.

### 2.4 Fair value gaps (FVG) [CONFIRMED 2026-12-28, replaces the earlier 2.4]
Research notes: `docs/YOUTUBE_NOTES.md`, video 10. Engine filters (size, timeframes) are at the end.

**Definition:** a 3-candle pattern where candle 1's wick and candle 3's wick don't overlap. The
space between them (at candle 2) is the FVG.
- **BISI** (buy-side imbalance, sell-side inefficiency) = bullish FVG: candle 3's low is above
  candle 1's high.
- **SIBI** (sell-side imbalance, buy-side inefficiency) = bearish FVG: candle 3's high is below
  candle 1's low.

**Three reference points:** the **start** (near edge, reached first on a return), the
**consequent encroachment (CE)** = the 50% level, and the **fill** (far edge).

**Respected or not** (the CE rule)
- On a return, a respected FVG shows one of three reactions: a wick into it that closes back
  out; a reach to the CE that closes back out; or a small opposite FVG built inside it. In every
  case the **closes stay on the right side of the CE**. A wick past the CE is fine.
- **Not respected:** a candle **body closes beyond the CE** (against the gap). From then on it no
  longer counts as a key level, booster or entry. It stays a liquidity target until filled.
- **Confirmed 2026-12-28:** a touched gap stays usable; it is **not** used up on its
  first touch. Review charts still end each box at the first touch, for readability only.

**Lifecycle**
| State | Happens when | Counts as key level / entry | Counts as target |
|---|---|---|---|
| Open | Formed, not yet revisited | Yes | Yes |
| Tapped | Price enters the gap, closes stay outside the CE | Yes | Yes |
| CE reached | Price trades to the CE, closes stay outside it | Yes (the key test) | Yes |
| Not respected | A body close beyond the CE | No | Yes, until filled |
| Filled | Price trades through the far edge | No | No |
| Inverted | A body close beyond the far edge | Becomes an inversion (below) | No |

**Inversion (IFVG)**
- A failed FVG (body close beyond its far edge) flips: an old SIBI becomes **support** on the
  buy side of the curve, an old BISI becomes **resistance** on the sell side.
- The retest **doesn't need to be immediate**: it can come after a consolidation, and the
  inversion can be used **more than once**. It is valid on every retest until a body closes back
  beyond its CE. The **first retest gets a ★**. **[PHASE 4 TEST]:** first retest only vs any retest.
- **Several at once:** one candle closing through two or more stacked FVGs inverts all of them.
- **Old SIBI / BISI:** older gaps further back count too. When price later closes back through an
  old SIBI on its way up, that SIBI becomes support (and an old BISI resistance on the way down).
- **The CE warning:** a body close past an FVG's CE (not respected) is often the first sign; the
  inversion itself only happens on the close beyond the far edge.
- **Trading an IFVG (fractal-model filter):** an IFVG is only
  traded **in the direction of the higher-timeframe candle**, i.e. after the HTF candle has swept
  an HTF key level (its C2 wick) and the IFVG points away from that level. An IFVG that points
  **into** an HTF key level price has not yet reacted to is a "failed setup" and is not taken.
  Stop beyond the sweep's swing (the protected swing).

**Volume imbalance (VI) and opening gap** (also PD arrays)
- **Volume imbalance:** two consecutive candles whose bodies don't overlap (candle 2 opens beyond
  candle 1's close) while the wicks do. Zone = candle 1's close to candle 2's open.
- **Opening gap:** the wicks don't overlap either (no trading at all between the two candles),
  e.g. index session opens and Monday opens. Zone = candle 1's extreme to candle 2's extreme.
- Both use the same start / CE / fill points and the same CE rule as an FVG.

**Entries into an FVG (or VI / gap)**
| Entry | Limit at | Note |
|---|---|---|
| **IOFED** | the start (near edge): first touch | most fills, widest stop |
| **CE** | the 50% level | the usual reference |
| **Fill** | the far edge | fewest fills, best RR |
- Inside an OTE setup (7.4) the default is the **first of these three levels that lies in the
  0.62–0.79 zone**. Outside OTE, the default is the CE. **[PHASE 4 TEST]:** all three compared.

**Stops for an FVG entry** (plus the 0.1 × ATR buffer and the spread on sells, 4.1)
| Stop | Placed beyond |
|---|---|
| **Swing** (default) | the protected swing that started the move (as in 4.1 / 7.4) |
| **Order block** | the extreme of the order block the move came from (2.3) |
| **FVG end** | the extreme of the gap's middle candle (candle 2) |
- **[PHASE 4 TEST]:** the three stops compared. The safety cap in 4.1 still applies: a stop is never
  further away than the protected swing.

**Uses**
- **Key level / ★ booster (1.7 F) and OTE PD array (7.4):** while open, tapped or at CE.
- **Target / draw on liquidity (1.9):** TP at the **start** (near edge), since it is reached first;
  removed once filled.

**Engine filters** (ours, settings)
- **Minimum size:** 0.1 × ATR(14) of its timeframe. Smaller gaps are noise.
- **Quality tag:** an FVG created by a displacement move (1.11) is tagged *displacement FVG*.
- **Timeframes:** D1 / H4 / H1 as key levels, boosters and targets (displacement FVGs only, to keep
  the higher-timeframe map clean); M15 / M5 / M3 / M1 for entries and confirmation (any FVG above
  the minimum size).

### 2.5 Breaker blocks [CONFIRMED]
**Definition:** a failed order block, after a liquidity sweep, broken with displacement and a BOS.

**Bullish breaker** (bearish is the mirror image):
1. A **bearish OB** forms: the last up candle before a down move.
2. That down move **sweeps a prior swing low** (takes sell-side liquidity).
3. Price reverses and a candle **closes above the High** [changed 2026-12-28 after the chart review: the Low / High / lower low are small swings (2-candle fractals, no size rule), and no ATR displacement test].
4. The old bearish OB is now a **bullish breaker**: support.

All four steps are required. A plain body close through an OB, without the sweep or without displacement + BOS, is just a broken OB (2.3), not a breaker.

**Zone** [changed again 2026-12-28 after the chart review]: the **up candle just before the High candle** (bearish: the down candle just before the Low candle), **wick to wick**; the box starts at that candle and runs right. Its 50% level must hold (engine only, not drawn).
**Use:** tradable on the **first retest only**, then removed. On that retest, a body close beyond the 50% level = failed.
**Timeframes:** the same as order blocks (2.3).

## 3. Entry triggers — SIGNED OFF 2026-12-27

### 3.1 One entry framework for all three models
CRT, S/R and S&D use the **same entry mechanics**. Only the confirmation that the level is holding differs (3.2). Fewer special cases means fewer bugs, and a cleaner comparison in the backtest.

### 3.2 Confirmation by model
- **CRT:** lower-TF confirmation as in 1.7 A (CHoCH / BOS / CISD after the C2 sweep).
- **S/R and S&D**:
  - *Required:* lower-TF **CHoCH or CISD** at or inside the zone, so these setups can reach grade A on the same terms as CRT.
  - *Booster ★:* a **sweep at the zone**: price takes a level into the zone, then reclaims.
  - *Booster ★:* a **rejection candle** on the confirmation TF: a pin bar (wick ≥ 2 × body, closing in the outer third of its range) or an engulfing candle.
  - RSI / MFI: boosters as in 1.8.

**Built 2026-12-29 (Phase 3 step 4, `strategy/zone_model.py`):** an S/R or S&D setup = a lower-TF CISD
(H4 -> M15, H1 -> M5, D1 -> H1) whose run went into a live zone that existed before the run started
(S/R: valid, not broken; S&D: not broken, 1st or 2nd test). The run may poke past the outer edge by up to
one zone height (a sweep ★); further = not a reaction at that zone. One setup per visit (price must
trade fully clear of the zone before the next). Grade A (the CISD is the required confirmation); A+
with **swing SMT** (changed 2026-12-29, your call: our run took the last confirmed swing before it, or
the zone's outer edge, while a partner failed to take its own matching swing over the same candles;
the other side for DXY) and full alignment. A touch without a CISD isn't listed. S&D wins when both fit. Stars:
sweep at the zone, pin bar (wick ≥ 2 x body, close in the outer third) or engulfing, RSI / MFI, round
number, killzone, 7-hour profile, midnight / 08:30 open. Sep–Dec 2026: 8 setups on EURUSD H4, 7 on
NAS100 H4, 38 on XAUUSD H1 (H1 levels are many). M15 S&D refinement comes with entries (step 5).

### 3.3 Entry methods
| Method | How | Role |
|---|---|---|
| **Retrace entry** | **Replaced by the OTE entry (7.4):** limit at a PD array inside 0.62–0.79, else at 0.705. The old FVG-near-edge entry stays as a Phase 4 comparison | **Primary**: better RR |
| **Confirmation-close entry** | Market order when the confirmation candle closes | **Fallback**: if price doesn't retrace and RR is still ≥ 1:2 to TP1 |
| **Aggressive entry** | Limit at the zone / C2 sweep area **before** confirmation | **Alert only** at first, since without confirmation it is grade B; Phase 4 decides whether it earns a place |
| **Stop-order entry** [CONFIRMED to test, P2] | Stop order just beyond the confirmation candle's extreme, so price must keep moving your way to fill | **Backtest only** in Phase 4, compared against the other three |

**Built 2026-12-29 (Phase 3 step 5, `strategy/plan.py`):** every A / A+ setup gets a plan. OTE leg on the
confirmation TF from the protected swing's wick, tracked from the CISD candle; no leg (anchor broken
first) = no signal. The signal fires when the leg is fixed (est. reading of 8.4 Y37), or when the setup
is known if later. Entry = a limit at the confirmation move's FVG / VI / gap (start, CE or fill) or an
order block's mean threshold inside 0.62–0.79, else 0.705; the confirmation close is recorded as the
fallback with its RR. Stop = the leg's anchor ± 0.1 × ATR(14) of the confirmation TF, + spread on sells
(spread points × point size, est.: forex 0.00001, JPY 0.001, gold and indices 0.01). S/R and S&D targets
= the nearest untaken DOL or opposing zone edge beyond the entry, then the next; none = alert only.
Runner = the next untaken DOL beyond TP2, else −2 (−1 large leg). TP1 under 2R = alert only. Stars added
here: OTE confluence, candle EQ, displacement FVG, projection band, ADR reach, the sweep took a
higher-order level, SOT; no liquidity beyond the entry = one star off. Fill, early / late and the time
exit are recorded for review and Phase 4 only. Not built (Phase 4 comparisons): body stop (Y35),
fractal-model targets (Y36), the TP1 cap on late entries (Y24), nested OTE re-entry, refined entry (7.5),
aggressive and stop-order entries.
Sep–Dec 2026: EURUSD H4 26 signals (7 more under 2R), NAS100 H4 11 (10 under 2R), XAUUSD H1 37 (28
under 2R); median 3–4R to TP1; about 6 in 10 limits filled.

## 4. Stop loss, take profit and trade management — SIGNED OFF 2026-12-27

### 4.1 Stop loss [CONFIRMED: depends on entry type, with an ATR buffer]
| Entry type | Stop goes beyond |
|---|---|
| Aggressive, confirmation-close, stop-order | The **protected swing**: C2's wick, the sweep wick, or the zone's far edge |
| OTE retrace (7.4) | The **protected swing** (the leg's start) |
| Retrace into LTF FVG / OB (Phase 4 comparison only) | Swing (default), order block or FVG end, as in 2.4 |

- **Safety cap:** a retrace stop is never placed further away than the protected swing; if the FVG / OB lies beyond it, the stop goes at the protected swing.
- **Buffer** [CONFIRMED: small ATR buffer]: 0.1 × ATR(14) of the confirmation TF, **plus the current spread on sell trades** (a sell is stopped out by the ask price, which sits above the chart's bid price).

### 4.2 Targets [CONFIRMED]
- **CRT (M1):** TP1 = C1 midpoint, TP2 = C1 opposite extreme (1.5).
- **S/R and S&D (M2, M3):** TP1 = the nearest of: an untaken DOL level (1.9) or the near edge of an opposing zone. TP2 = the next one beyond TP1.
- **Candle 3 closure and AMD:** see 7.2 and 7.3. Projection levels as ★ and runner fallback: 7.6.
- All models: minimum 1:2 RR to TP1 (1.9).

### 4.3 Trade management [CONFIRMED]
**Partials: 50 / 30 / 20**
| Portion | Closed at |
|---|---|
| 50% | **TP1** |
| 30% | **TP2** |
| 20% (runner) | The **next untaken DOL level** beyond TP2 (1.9), or earlier by the C4 rule below |

**Stop management**
- **At TP1:** stop to **breakeven** (entry), at the same time as the 50% partial. Phase 4 also compares breakeven at 1R, for reference.
- **At TP2:** the runner's stop moves to **TP1**, so the runner's worst case is a profit.

**Runner exit by candle 4** (1.7 D, on the CRT / structure TF)
- C4 closes beyond C3's close in the trade direction → **hold** the runner.
- C4 closes back past C3's 50% against the trade → **close** the runner (the move is done).
- In between → hold, managed by the stop at TP1.
- For S/R and S&D trades, the same check uses the last two candles of the move on the structure TF.

**Small positions**
- Deriv's minimum is 0.01 lots. If the position can't be split into 50 / 30 / 20 in whole 0.01 steps (roughly below 0.05 lots), use **50 / 50 at TP1 / TP2** with no runner.

**To test in Phase 4:** 50 / 50 vs 50 / 30 / 20, and breakeven at TP1 vs at 1R.

## 5. Sessions and no-trade conditions — SIGNED OFF 2026-12-27

### 5.1 Sessions
**[CONFIRMED]** London and New York killzones, and also any time if the setup is valid.
- Valid setups can trigger at **any time**. Entries inside the **London (02:00–05:00 NY)** or **New York (07:00–10:00 NY)** killzone get a ★.
- **Replaced by 7.11:** killzone ★ windows now differ per market (indices NY AM 08:30–11:00, NY PM 13:30–16:00; forex/gold London close 10:00–12:00; Silver Bullet 10:00–11:00), at most one ★.

### 5.2 News [CONFIRMED: blackout window]
- No new entries from **30 minutes before to 30 minutes after** a high-impact event for either currency of the pair (USD events for gold and US indices).
- **Open trades are closed before the release** [CONFIRMED]: every open position on an affected symbol is closed **30 minutes before** a high-impact event. If a close fails (e.g. a requote), it is retried until **20 minutes before**, the hard deadline.
  - This overrides TP1 / TP2 / runner management: the trade is closed at market, whatever its profit or loss.
  - Affected = the event's currency is part of the pair (USD events for gold and US indices).
  - Doesn't apply to trades opened by the news-trading model (6), once it exists.
- Calendar source chosen in Phase 5. Until then, the blackout can't be applied in the scanner.
- A separate **news-trading model** is planned: see 6.

### 5.3 Days to avoid [CONFIRMED]
- **Friday afternoon:** no new entries after 12:00 NY time on Fridays.
- **Bank holidays:** no new entries on a bank holiday for either currency of the pair (US holidays for gold and US indices).

### 5.4 Daily and weekly limits [CONFIRMED]
| Limit | Value |
|---|---|
| Max new trades per day | 3 |
| Stop after losses | 2 losses in a row → no new trades for the rest of the day |
| Daily loss cap | −2% of the account |
| Weekly loss cap | −5% of the account |
- Risk per trade: 1% (from config). With 1% risk, two full losses = −2%, so the daily cap and the 2-losses rule line up.

**Built 2026-12-29 (Phase 3 step 6, `strategy/filters.py`, `strategy/engine.py`):** filters turn a
signal into an alert with the reason, in this order: Friday after 12:00 NY; a bank holiday of either
currency of the pair in that currency's own time zone (USD = US federal + Good Friday; EUR = TARGET2 days;
GBP = England bank holidays with weekend days moved; JPY = main national holidays without substitute
days, est.); the news blackout (a hook: skipped until the Phase 5 calendar); the Asia rule; the
dealing-range half; continuation blockers; one signal per setup (same side and protected swing: the best
grade and stars stays). A continuation = the signal goes the same way as the structure TF's last BOS /
CHoCH (est.). Blocker (c) counts only from the sweep, not the whole day (est.). Daily / weekly limits are
counters (`Limits`) for the Phase 4 backtest. Intraday bias line (8.5 Y34), added the same day: once
an H1 candle closes below yesterday's 50% (known at its close), that day's longs become alerts, unless a
later H1 close goes back above (the latest close through counts, est.); mirror for shorts. A short that
was an alert only for the bias (counter-trend / weekly against) is promoted when the line was lost
downwards today and its TP2 reaches PDL (est.); it then goes through the grade, 2R and every filter.
Mirror for longs and PDH.
Sep–Dec 2026, with the bias line: EURUSD H4 26 → 7 signals, NAS100 H4 11 → 7, XAUUSD H1 37 → 30 (18 of
them promoted counter-trend trades to PDL / PDH).

## 6. News-trading model (M4) — v2 SIGNED OFF 2026-12-27
A short-hold **scalp in the direction of a clear news surprise**, built in Phase 5. It is a lower-priority model than M1–M3 and must prove itself on demo before it is used live (6.9).
Your base method is kept: wait for the spike, enter right after or on the FVG retrace, stop beyond the spike's start, hold 5–10 minutes, re-enter if a good entry forms. v2 adds the filters an experienced news trader uses to skip the bad releases.

### 6.1 Events: two tiers
| Tier | Events | Traded? |
|---|---|---|
| **1** | NFP, US CPI, FOMC rate decision | Yes |
| **2** | US PPI, retail sales, ISM; ECB / BoE / BoJ rate decisions; UK, EZ, JP GDP and employment | Yes, but only with a **large** surprise (6.2) |
| Alert only | Central-bank statements and press conferences, speeches, unscheduled headlines | Never traded automatically: no number to score |

### 6.2 Surprise score
- **Surprise = (actual − forecast) ÷ the event's typical surprise size** (its standard deviation of past surprises). This makes NFP, CPI and GDP comparable.
- Each event has a direction rule (e.g. a lower unemployment rate = currency bullish).

| Surprise | Tier 1 | Tier 2 |
|---|---|---|
| ≥ 1.5 (large) | Entries A and B | Entry B only |
| 1.0 – 1.5 (medium) | Entry B only | No trade |
| < 1.0 (in line) | No trade | No trade |

- **Mixed releases = no trade.** For multi-part releases, all key parts must point the same way:
  - NFP: headline jobs, unemployment rate, average hourly earnings, and no large opposite revision to the prior month
  - CPI: headline and core

### 6.3 Filters before any entry
1. **Bias alignment:** the surprise direction must agree with the D1 / H4 bias (Section 1). Against the bias → alert only. News moves against the higher-timeframe trend are the ones most often faded.
2. **Spread gate:** no entry while the spread is above **2× its normal level** for that symbol and hour. Spreads usually normalise within 30–90 seconds of the release.
3. **Stop-width cap:** skip if the stop (6.5) is wider than **1 × ATR(14) of H1**: the spike was too big to scalp with sane risk.
4. **Clashing events:** skip a symbol if both of its currencies have high-impact events within 15 minutes of each other (e.g. USD and CAD at the same time).
5. **One instrument per event:** trade only the most direct instrument (e.g. USD data → EURUSD *or* XAUUSD, not both), so one release doesn't become stacked, correlated risk.

### 6.4 Entries [CONFIRMED]
**Wait for the first spike**: the first M1 candle after the release that moves in the surprise direction.
| Entry | When | Allowed |
|---|---|---|
| **B: FVG retrace (primary)** | Limit at the M1 FVG the spike left | All tradable surprises |
| **A: right after the spike** | Market order once the spike candle has closed **and** the spread gate passes | Large Tier 1 surprises only |

- Pre-news range: the high / low of the last 15 minutes before the release. A spike that first sweeps the opposite side (stop hunt) and then turns gets a ★.

### 6.5 Stop [CONFIRMED]
Beyond the start of the first spike (its low for a bullish spike), plus 0.1 × ATR(14) M1 and the spread on sells (as in 4.1).

### 6.6 Exits [CONFIRMED]
- **1R:** close 50% and move the stop to breakeven. News moves whipsaw, so taking half early protects the trade.
- **2R:** close the rest, or at the far side of the pre-news range if that's reached first.
- **Failed move:** an M1 body close back **inside the pre-news range** → exit immediately; the market has rejected the news.
- **Time stop:** close everything **10 minutes** after entry.

### 6.7 Re-entry [CONFIRMED]
A new entry is allowed if a fresh M1 FVG retrace forms in the surprise direction, with these limits:
- at most 2 entries per event
- only within 30 minutes of the release
- none after a losing trade on that event

### 6.8 Risk and limits
- **Risk: 0.5% per news trade**, because slippage at releases can make a loss larger than planned.
- News trades **count toward** the daily and weekly limits in 5.4 (max trades, 2-loss stop, −2% / −5% caps).
- News trades are exempt from the 5.2 blackout and the pre-news close.

### 6.9 Proving it before going live
- **Demo first:** at least **30 news trades** on demo, logged in the journal with the real fills, spreads and slippage.
- **Go live** only if, after costs, average result per trade is positive *and* the worst losing streak fits within the 5.4 limits.
- **Switch off** if the live results later fall below the demo results by a wide margin (reviewed monthly).

### 6.9a Release data: semi-manual [CONFIRMED 2026-12-27]
Forex Factory's free weekly calendar file has event, time, impact, forecast and previous, but **no actual figure**, and scraping the website is ruled out. So the model works semi-manually:
1. **Ahead of each traded event** (e.g. the day before, and again 1 hour and 15 minutes before), an alert with:
   - the event, time, forecast and previous
   - affected symbols, and which one would be traded (6.3, one instrument per event)
   - the **beat / miss playbook**: what the surprise thresholds are, and what direction each outcome means for each symbol
   - whether a beat or a miss would align with the current D1 / H4 bias (aligned = tradable; against = alert only)
   - the key levels to watch: pre-news range, nearest liquidity on both sides
   - for multi-part releases, which parts must agree (e.g. NFP jobs, unemployment, wages)
2. **At the release**, you enter the actual figure(s), or confirm beat / miss / mixed, with one click.
3. The engine then scores the surprise (6.2), applies the filters (6.3) and shows the M1 setup (6.4).

### 6.10 Building notes for Phase 5
- **Speed:** a retail system can't win the first-second race; this model trades the first minutes, after the spike candle closes.
- **Data:** Forex Factory has no official API and scraping may breach its terms; Phase 5 chooses a proper calendar / release feed, with history to set the surprise sizes in 6.2.
- **Costs:** the backtest must use realistic release-time spreads and slippage; MT5 bar history alone isn't enough for this.
- **Execution:** until Phase 8 the engine shows the surprise score, the filters and the M1 setup instantly; you execute manually.

---

## 7. Fractal model additions (Y1–Y17) — SIGNED OFF 2026-12-27
Research notes: `docs/YOUTUBE_NOTES.md`. These rules
add to Sections 1–5; where one **replaces** an earlier rule, the earlier section says so. Every
threshold is a setting. Items marked **[PHASE 4 TEST]** are measured, not assumed.

### 7.1 Protected swings: candidate → confirmed (Y4) [CONFIRMED]
- **Candidate:** the swing that swept liquidity, the BOS swing (1.10), an **SMT failure swing**
  (our low held while the partner swept), or a swing that reacted from an FVG.
- **Confirmed:** once a candle **closes beyond the open of the run** of opposite-colour candles
  that made the swing (the CISD close, 1.7 A). Only confirmed swings count for trend tracking.
- The run = the consecutive opposite-colour candles ending at the swing candle; if it is
  broken up, the last unbroken run is used.
- In CRT terms: grade B = protected swing *expected*, grade A = protected swing *formed*.
- Invalidation unchanged (1.5): a body close beyond it.

### 7.2 Candle 3 closure: a second CRT formation (Y12) [CONFIRMED]
- **C2 types:** *reversal closure* = C2 wicks beyond C1's extreme and closes back inside
  (the 1.5 CRT); *continuation closure* = C2's body closes beyond C1's extreme.
- **C3 closure (bullish; bearish is the mirror):** after a continuation closure, C3's low ≥ C2's
  low **and** C3 closes above the top of C2's body (max of C2 open/close). C4 is the expansion.
- If C3 takes C2's low instead, restart with C3 as the new C2.
- **Protected swing:** C2's low. **Targets:** TP1 = C3's high, TP2 = C1's high, runner = next DOL
  (checked against 7.6). The 1:2 RR filter applies.
- **Entry:** in C4 on the lower TF of the pair: CISD or OTE (7.4) between C3's high and C3's 50%
  (or the 50% of C2+C3 together when C3 is smaller than C2). No entry past that 50%.
- Grading, stars and filters as for a C2 closure; the alert names the formation.
- **[PHASE 4 TEST] (Y13):** higher-TF key level *required* vs *★ only*, for both formations. The
  better version becomes the rule; until then the alert shows "no key level" clearly.

### 7.3 AMD: the range CRT (Y9) [CONFIRMED]
A CRT whose C1 is a multi-candle range. Listed as model **M1b** in 1.12.
- **Accumulation (range):** ~~either the **Asia range** (20:00–00:00 NY) for the London/NY day, or~~
  **changed 2026-12-29 (your chart review): consolidation only**, a **detected consolidation**: ≥ 8 candles with high-to-low width ≤ 1.5 × the size unit
  (1.10), bounded by raw fractals.
- **Manipulation:** price trades beyond one side of the range ~~**beyond the higher-TF candle's
  open** in the opposite direction (below it for buys)~~ (**changed 2026-12-29:** going beyond the
  day's open is now a ★, not a requirement; Phase 4 compares), then a candle meeting the 1.11
  displacement rule closes back inside. No displacement back = breakout, no setup.
- **Distribution:** TP1 = range midpoint, TP2 = opposite side, runner = liquidity beyond
  (checked against 7.6).
- **Protected swing:** the manipulation extreme (confirmed as in 7.1).
- **Entry triggers (all three):** the IFVG formed by the move back in; the OTE of the return
  leg (7.4); a lower-TF CISD (1.7 A). The alert says which fired; Phase 4 measures each.
- **Built 2026-12-29 (step 9):** distribution = the move after the close back inside, to the furthest
  price reached before a close back beyond the manipulation extreme (48 candles at most). Drawn as
  three shaded boxes labelled Accumulation, Manipulation, Distribution. The day's open = the first
  candle of the Deriv (UTC) day. A
  consolidation's high and low must not sit on its first or last two candles (so both are swing
  points, est.). The move back in = the first displacement move (1.11) closing back inside within 24
  candles of the sweep; closing out of the other side first = no setup. The three entry triggers are
  wired in Phase 3.

### 7.4 OTE: primary retrace entry (Y8) [CONFIRMED]
- **Leg:** from the protected swing (wick) to the extreme (wick) of the confirmation move. It
  re-anchors while the move makes new extremes and is fixed once a candle closes back against it.
  S/R and S&D setups start from the sweep or zone extreme.
- **Levels:** 0, 0.5, 0.62, 0.705, 0.79, 1. Zone = 0.62–0.79; 0.5 = equilibrium, no entry on the
  wrong side of it.
- **Entry:** limit at a PD array **inside** the zone (the confirmation move's FVG / VI / gap at the
  first of its start, CE or fill that lies in the zone (2.4), an OB's mean threshold, a breaker);
  with none, limit at **0.705**.
- **Stop:** beyond the protected swing + buffer (4.1).
- **★ OTE confluence:** a PD array overlaps the zone.
- **Re-entry:** if the first retrace is missed, a **nested OTE** on the next smaller leg (that
  retrace's extreme → the next minor extreme) is allowed.
- **[PHASE 4 TEST]:** 0.705 vs 0.62 vs the old FVG-near-edge entry vs "wait for a lower-TF CISD
  inside the zone" (7.5).
- **Built 2026-12-29 (step 8):** "fixed once a candle closes back against it" = a candle closes
  beyond the low (bull leg) of the candle that made the extreme (est.). The leg ends if the anchor is
  closed through, or price makes a new extreme before reaching the zone (a new leg then starts in
  step 9). Which swing anchors a setup's leg is chosen in step 9.

- **Changed 2026-12-29 (Phase 4 step 3):** the re-anchoring is now built in the simulator. When price
  makes a new extreme before reaching the zone, the order is pulled; the leg keeps the same protected
  swing, takes the new extreme, and once fixed the limit comes back at its 0.705 (est.: no new PD-array
  search), only if TP1 is still at least 2R from it; at most 5 re-anchors (est.).

### 7.5 Refined entry (Y2) [PHASE 4 TEST]
After the lower-TF confirmation, the confirmation TF becomes the structure TF. Wait for a retrace
into its key level (the confirmation move's FVG/OB, the OTE zone, or the CISD's 50%; a body close
beyond that 50% = no trade). Then, one pair lower, wait for a CISD **or an order block forming**
in the trade direction; enter on that close or its FVG retrace, stop beyond the entry-TF swing +
buffer. A fifth entry method, compared with the others in Phase 4.

### 7.6 Manipulation-leg projections (Y6) [CONFIRMED]
- **Anchors:** 1 = the manipulation's wick extreme (C2's low for buys); 0 = the wick extreme of
  the **first candle of the opposing run** the CISD closed through (its high for buys).
- **Levels:** −1, −2, −2.5, −4, −4.5 legs beyond 0.
- **Large leg:** the −2 level lies further than the D1 ATR(14) from the day's open. Then only −1
  is used.
- **★:** TP2 or the runner's DOL level is within 0.1 × ATR of the −2/−2.5 band (−1 for a large leg).
- **Runner fallback:** with no untaken DOL beyond TP2, the runner targets −2 (−1 for a large leg).
- **Built 2026-12-29 (step 9):** anchors come from the confirming lower-timeframe CISD: 1 = its run's
  extreme (the sweep), 0 = the wick of the run's first candle. Drawn as one plain fib on the most
  recent confirmed CRT.
- **[PHASE 4 TEST]:** projections as a fourth target method; also a fixed 2R target (Y3) and a
  take-profit a small buffer short of the level (Y7).

### 7.7 PSP (Y1) [CONFIRMED as ★]
Only after a valid CRT/closure exists, on its timeframe, compare C1 and C2 with each SMT partner
(1.7 B): PSP = **different** colour closes with a positive partner, **same** colour with an
inverse one (DXY). A doji (close = open) never counts. One ★ per setup, however many PSPs.
DXY history starts July 2025, so DXY PSP is backtested from then.

### 7.8 Daily bias from relevant and failure swings (Y14) [CONFIRMED]
- **Failure swing (D1):** a daily low L2 within 0.25 × D1 ATR of an earlier low L1, not trading
  below it, after price moved ≥ 1 × D1 ATR away from L1. Highs mirror.
- **Relevant swing:** an untaken D1 swing in the last 30 days that is not the second leg of a
  failure swing.
- **Filter:** no setup trades *away* from a failure swing (no buys off failure-swing lows, no sells
  off failure-swing highs). Exception: an SMT partner broke its level. Failure swings are DOL targets.
- **Valid manipulation:** a sweep of a relevant swing closing back inside, whose new extreme is not
  itself within 0.25 × D1 ATR of another daily low to the left.
- Becomes a D1 bias input in 1.2 next to CRT.
- **Built 2026-12-28 (step 7):** D1 swings are **3-day swing points** (one day each side), so they are
  known one day later; 2-candle fractals gave only one swing every 4 days. D1 ATR = 14-day average up
  to the previous day. The SMT exception is applied in step 9.

### 7.9 Tradable day types (Y15) [CONFIRMED]
Each day is labelled on the alert:
- **Small-wick reversal:** the day opens near a relevant swing, makes a small sweep of it, and the
  run from the open is ≤ 0.3 × D1 ATR.
- **Continuation:** after a valid manipulation the day before; today's low stays above the 50% of
  yesterday measured from its close to its opposing extreme (highs mirror).
- **Not tradable:** a deep run from the open, or yesterday's 50% broken. Setups are **alert only**;
  Phase 4 measures whether skipping them helps.
- **Built 2026-12-28 (step 7), labels on completed days:** small-wick reversal = the day trades through a
  relevant swing that lies between its open and its extreme, the run from the open is ≤ 0.3 × D1 ATR,
  and the day closes the other way. On 2 years of EURUSD / XAUUSD / NAS100 only **4–5% of days** get a
  tradable label (about 1 a month small-wick reversal, 1–2 a month continuation): the rest would be
  alert only. Phase 4 must show whether that filter earns its cost. The live (intraday) label is step 9.

### 7.10 Seven-hour daily profile (Y16) and midnight open (Y10) [CONFIRMED]
- 7-hour candles at **18:00, 01:00, 08:00 NY**, built from H1/M1 (daylight saving handled).
- **Profiles (bullish shown):** *18 reversal* (Asia makes the low, London expands → NY continues);
  *01 reversal* (London runs Asia's low and closes back up → NY continues); *08 reversal* (neither
  sets the low → NY must run the intraday low and reverse); *no profile*.
- **Session invalidation** for continuation profiles: 50% of the 01:00 candle (close → opposing
  extreme); New York's low must stay above it.
- "Let the 08:00 candle's wick form, then trade its body."
- **★:** New York setups in the profile's direction. Setups against an active profile are **alert
  only**. **[PHASE 4 TEST]:** the profile as a requirement for NY trades.
- **Midnight open (00:00 NY) ★:** longs entered below it, shorts above it.
- **Built 2026-12-29 (step 8), thresholds est.:** profiles are labelled once the 01:00 candle closes
  (08:00). Bull 18 reversal = the 18:00 candle holds the low and the 01:00 candle closes above the
  18:00 candle's body; bull 01 reversal = the 01:00 candle trades below the 18:00 low and closes up,
  above the 18:00 candle's 50%; bull 08 reversal (labelled at 15:00) = the 08:00 candle makes the
  day's low and closes up, above the 01:00 close. Bear mirrors. New York for the invalidation check =
  08:00-15:00. On Nov-Dec 2026 about 2 days in 3 get an 18 or 01 profile.

### 7.11 Killzones per market (Y11) [CONFIRMED] — replaces the ★ windows in 5.1
| Window (NY time) | Forex and gold | Indices (US30, NAS100) |
|---|---|---|
| Asia (range only, no ★) | 20:00–00:00 | 20:00–00:00 |
| London ★ | 02:00–05:00 | 02:00–05:00 |
| New York AM ★ | 07:00–10:00 | **08:30–11:00** |
| London close ★ | 10:00–12:00 | — |
| New York PM ★ | — | **13:30–16:00** |
| Silver Bullet ★ | 10:00–11:00 | 10:00–11:00 |
| Silver Bullet, label only | London 03:00–04:00; NY PM 14:00–15:00 | London 03:00–04:00; NY PM 14:00–15:00 (already ★ via NY PM) |
- At most **one** killzone ★ per setup (windows don't stack). Valid setups still trigger at any time.
- The 08:30 open is drawn on index charts. Every window's high/low is a DOL level (1.9).
- Gold uses the forex times; **[PHASE 4 TEST]** 08:30–11:00 for gold. Results reported per window.
- **Built 2026-12-29 (step 8):** a candle is in a window if it opens inside it. Where windows overlap
  the ★ goes to the most specific: Silver Bullet, then the others. US500 is treated as an index;
  DXY and silver use the forex times.

### 7.12 Timeframe pairs and the stronger asset (Y17) [CONFIRMED]
- **Added pairs** (to 1.7 A): 7h → M15 (the 08:00 candle, before 09:30), H1 → M5, M30 → M3,
  M15 → M1. M3, M30 and 7h are built from M1.
- **Stacked fractals:** a New York setup where the 7h profile, an H1/M30 closure and an M5/M3
  closure all line up counts as full alignment for the A+ grade (1.7 C), in place of W1→D1→H4.
- **Stronger asset:** for NAS100/US30 and EURUSD/GBPUSD, if the closure or sweep printed on only
  one of the pair, the setup is valid on the one showing strength; the alert says so.
- **Built 2026-12-29 (step 9):** "stronger" = the pair partner that held its C1 extreme (an SMT with
  it). Stacked fractals (A+ alignment) are combined in Phase 3.

### 7.13 Management test (Y5) [PHASE 4 TEST]
After TP1, trail the runner's stop to each new confirmed protected swing (7.1), compared with the
breakeven/TP1 scheme in 4.3.

### 7.14 Where each rule is built
| Phase 2 step | Rules |
|---|---|
| 4 Structure | 7.1 |
| 7 Liquidity | 7.8, 7.9 |
| 8 Sessions & zones | 7.4, 7.10, 7.11, 7.12 (7h / M3 / M30 candles) |
| 9 CRT & confluence | 7.2, 7.3, 7.6, 7.7, 7.12 (stronger asset) |
| Phase 4 | 7.2 key-level test, 7.4 entry variants, 7.5, 7.6 target tests, 7.10 requirement test, 7.11 gold, 7.13 |

## 8. Additions, round 2 (Y21–Y38) — SIGNED OFF 2026-12-28
Research notes: `docs/YOUTUBE_NOTES.md`, "round 2". Where a rule here conflicts
with an earlier section, **Section 8 wins**. Numbers marked (est.) are our estimates, checked on the
review charts and in Phase 4.

### 8.1 Which candles the engine reads (Y21) [CONFIRMED 2026-12-28, changed the same day]
- **Default: Deriv's own candles**, exactly as they appear on your MT5 chart (server time GMT+0). Every
  candle the engine talks about (C1–C4, C2/C3 closures, PDH/PDL, PWH/PWL, OTE anchors, day types,
  weekly profiles) is a candle you can find on MT5. Chosen so signals never disagree with your screen.
- **Clock-time rules stay in New York time** as signed off: sessions, killzones (7.11), time-level
  opens (8.3), midnight open and the 7-hour profile (7.10). These are times of day, not MT5 candles.
- **New York-aligned candles** (D1 18:00 NY, H4 18/22/02/06/10/14 NY, W1 Sunday 18:00) are built and stored (`data/ny_candles.py`) but used **only as a Phase 4 comparison**: the model
  is backtested on both, and you are shown the result. Nothing changes unless you decide so then.

### 8.2 Order-block family (Y22) [CONFIRMED]
- **OB entry line** = the open of the OB candle; mean threshold = 50% of its body (2.3, changed 2026-12-28).
- **Mitigation block:** low → high → **higher** low (no sweep, a failure swing) → break of the high;
  zone = the up-candles that made the high (bear: mirror). Same first-touch and 50% rules as an OB.
- **Propulsion block** [changed 2026-12-28, PDF 35]: a **new order block that forms inside an earlier,
  untouched OB** (bullish: a down candle trading into the OB, then a close above its open); line at
  its open, mean threshold = 50% of its body; a body close back past it = failed.
- Both join the PD-array list (1.2 item 2 / 1.7 A). **Unicorn** = breaker overlapping an FVG → ★.

### 8.3 Time-level opens (Y23) [CONFIRMED as ★]
Lines at 18:00, 00:00, 02:00, 08:30, 10:00 NY, plus 09:30 for US30/NAS100. Long below the 00:00 open
(indices: or the 08:30 open) = discount ★; short above = premium ★. At most one ★ from this rule.
**Built 2026-12-29 (step 8):** the price is the open of the candle opening at that minute (from M1
when the chart's candles don't open there); a line lasts until 17:00 NY. The ★ is applied in step 9.

### 8.4 Candle sequence entries (Y30, Y31, Y32, Y37) [CONFIRMED]
- **CISD inside the HTF candle (Y32):** a C2 swing counts only if the LTF CISD prints before C2
  closes; a C3 swing only if C3 closes beyond the CISD line. Late or missing = no setup.
- **Entry in candle 2 (Y30):** allowed when C2 has swept C1's extreme with a small wick (under 25% of
  its range so far, est.) and the LTF CISD prints while C2 is open; graded **one step lower** than a
  C3 entry.
- **Candle EQ (Y31):** C3 entries may use the 50% of C2; C4 entries the 50% of C3. ★ when it lines
  up with the OTE band (7.4).
- **Signal timing (Y37):** the signal fires when the LTF forms the **new protected swing** after the
  CISD (7.1), not on the CISD itself, and only if TP1 is **at least 2R** away. Under 2R = no signal.

### 8.5 Filters (Y26, Y29, Y33, Y34, Y38) [CONFIRMED]
- **Dealing range (Y26):** HTF swing high to swing low of the current C1–C3 leg; a long above its 50%
  or a short below it gets a warning and no signal (alert only).
- **Built 2026-12-29 (step 8):** the dealing range primitive = the latest known swing high and low
  (H4 swings on intraday charts) and their 50%; the C1-C3 leg version is wired in step 9. The bias
  line = yesterday's (H + L) / 2 from Deriv's D1 with the Sunday candle merged into Monday, with the
  first H1 close above and below it each day. The Asia rule and the London-reversal label need the CRT
  candles and CISD, so they move to step 9.
- **Built 2026-12-29 (step 9):** dealing range = C1's candle to the last formation candle, high to
  low, and its 50%. Blocker (b) = the nearest liquidity level beyond price in the trade's direction,
  known when the setup started, was taken before entry; blocker (c) = the target was already reached
  that (UTC) day. Asia rule = the day is the D1 C3 of a D1 C2 closure in the same direction. London
  reversal (est.) = London (02:00–05:00 NY) took the previous day's high or low, a CISD the other way
  printed inside London, and New York's 16:00 close is beyond London's close; labelled after the day.
- **Asia (Y29):** Asia-session signals only when D1 is in C3 after a valid C2 closure; otherwise
  alert only. London-reversal days (London sweeps an HTF level, CISD, NY continues) are labelled.
- **Relevant swing lookback (Y33):** the entry swing is picked from the last **3 candles** of the HTF
  of the pair (7.12).
- **Intraday bias line (Y34):** bull bias holds while H1 closes stay above yesterday's 50% (8.1
  D1); a close below = bias invalidated, longs that day become alert only, and shorts to PDL are
  allowed at normal grade. Bear: mirror.
- **Continuation blockers (Y38):** no continuation signal when (a) the CISD formed inside a
  consolidation (last 8 LTF candles inside a range under 1.5 × ATR, est.), (b) the nearest LTF draw
  was already taken before entry, or (c) the HTF target (DOL) was already reached today.

### 8.6 Stops, targets and exits (Y24, Y25, Y27, Y35, Y36) [CONFIRMED]
- **Body stop (Y35):** the body/OB stop is allowed only when it is within 0.5 × ATR (est.) of the
  swing stop; otherwise the swing stop is used.
- **Fractal-model targets (Y36):** TP1 = HTF candle 1's far extreme; TP2 = the next HTF swing beyond.
  Replaces how TP1 is picked for this model only; partials as in 4.3.
- **Early / late entry (Y24):** entry in the first half of the HTF C3's time = early; second half =
  late. On a late entry, TP1 is capped at the expected C3 close; the rest is held for C4.
- **Time exit (Y25):** close at the end of HTF C3, unless C3 closes as an expansion candle (close in
  its top/bottom 25%, est.), then at the end of C4. Whichever of time exit or price target comes first.
- **ADR reach (Y27):** 5-day ADR (est.). Target within one ADR from today's low (bull) / high (bear)
  → ★; outside → no ★ and the note "target outside ADR".

### 8.7 Weekly profiles (Y28) [CONFIRMED as label]
Classic expansion, midweek reversal, consolidation reversal, intraweek reversal, Thursday counter,
TGIF; labelled daily from the 8.1 D1 candles, never blocking.
**Built 2026-12-28 (step 7), thresholds est.:** classic = low Mon/Tue, high Wed or later; midweek =
Mon–Tue wrong way, low Wed; intraweek = low Tue after a wrong-way run of ≥ half the range, closes in the
top 20%; consolidation = Mon–Wed range ≤ half the week, Thu sweeps it, closes beyond the other side;
Thursday counter = body ≤ 35% of the range, closes mid-range, Thu reverses a Mon–Wed trend; TGIF = low
Mon/Tue, high Thu, Friday retraces 20–35%. Bear weeks mirror. "forming" until Wednesday. On Friday after a met weekly objective,
a retrace of 20–30% of the week's range is a valid counter-trend target zone.

### 8.8 Where each rule is built
| Step | Rules |
|---|---|
| Phase 2 step 0 (data) | 8.1 (NY candles for the Phase 4 comparison) |
| 4 Structure | 8.4 (CISD timing, new protected swing) |
| 5 Order blocks | 8.2 |
| 7 Liquidity | 8.5 lookback, 8.6 ADR, 8.7 |
| 8 Sessions & zones | 8.3, 8.5 dealing range / Asia / bias line |
| 9 CRT & confluence | 8.4 C2 entry / candle EQ, 8.6 early/late, 8.5 blockers |
| Phase 3 / 4 | 8.6 stops, targets and time exit; every (est.) number |
