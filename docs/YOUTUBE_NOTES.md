# Notes from TTrades videos (TTrades Fractal Model, "TTFM")

Summaries in my own words of free public videos you pointed me to, compared with the
signed-off spec. Nothing here changes the spec until you approve a proposal.
Paid material (his course, mentorship, indicator) is not used.

---

## Video 1: "Using PSP to Confirm Swing Points (TTFM)"
Source: TTrades, youtube.com/watch?v=ZAEgtvsD-qQ (8 min, 1 Aug 2026). Read from the
video's transcript (English, clear). He also links a free blog post with a PDF, not read yet.

### What he teaches
- **Background (SMT):** correlated markets should print the same structure. SMT is when
  one takes a previous candle's high (or low) and its partner does not.
- **PSP:** the structure is the *same* on both markets, but a candle closes a **different
  colour** on one of them (bullish on one, bearish on the other). He calls it a small SMT
  clue: a divergence in the *closes* rather than in the highs and lows.
- **Two kinds:**
  - *Candle 1 PSP:* C1 of the model closes a different colour from the partner's C1.
  - *Candle 2 PSP:* C2 closes a different colour from the partner's C2.
- **Where he uses it:** only inside a **valid fractal model**, i.e. once there is a C2 (or C3)
  closure on the higher-timeframe candles. Never on random small candles, and never as a
  reason to trade on its own. It is extra confluence that the swing will hold.
- **Combining:** PSP and SMT can appear together on the same model; both are confluence.
- **Partners:** for NASDAQ he checks both S&P 500 and the Dow, and a PSP on either counts.
- **After the PSP** he still waits for the normal sequence: a CISD on the lower timeframe
  forms a new protected swing (the stop), then he looks for the C3 expansion.
- **Fractal:** the same idea works on any pair of timeframes (he shows daily/hourly and
  monthly/daily).

### Compared with your spec

| His idea | Your spec | Verdict |
|---|---|---|
| "Candle 2 closure" (sweep and close back inside) | CRT C2, 1.5 | Same |
| Fractal model: higher-TF candles, confirmed on a lower TF | 1.6 linking, 1.7 A timeframe pairs | Same |
| CISD forms the new protected swing, which is the stop | 1.7 A CISD, 1.10 protected swing, 4.1 stop | Same |
| SMT between correlated markets | 1.7 B, partner table | Same; his NASDAQ partners match yours (US500, US30) |
| C3 = the expansion candle you trade | 1.5 / 1.7 D | Same |
| **PSP: different-colour close on C1 or C2** | **not in the spec** | **New: proposal Y1** |

So far your spec follows his model closely. The one new piece is PSP.

### Proposal Y1: add PSP as an edge booster (★)
- **Rule:** on the CRT timeframe, once a valid CRT exists (C2 has closed back inside), check
  C1 and C2 against each SMT partner from the 1.7 B table:
  - positive partner (e.g. GBPUSD for EURUSD): PSP if the candles close **different** colours;
  - inverse partner (DXY for EURUSD, GBPUSD, XAUUSD): they normally move opposite ways,
    so the clue is the reverse, PSP if they close the **same** colour;
  - a candle with close = open has no colour and never makes a PSP.
- **Counts as:** one ★ in 1.7 F (ranks setups within a grade), not a grade change, because
  he presents it as a confluence and never as a requirement. A C1 PSP and a C2 PSP on the
  same setup still give one ★.
- **Never by itself:** checked only after the CRT is valid; it cannot create a setup.
- **Built in:** Phase 2 step 9, with the CRT detector and SMT (the inputs it needs).
- **Caveat:** Deriv's DXY history starts in July 2025, so PSP against DXY can only be
  backtested from then. Phase 4 measures whether PSP setups actually do better.

### Open questions for you
1. Do you use PSP in your own trading, or was it new to you in this video?
2. Should PSP be a ★ (my proposal) or count like SMT towards A+?
3. Is the inverse-partner rule (same colour = PSP against DXY) how you would read it?

---

## Video 2: "Timeframe Alignment: How To Align Timeframes For Expansion"
Source: TTrades, youtube.com/watch?v=ubCe509_JLY (16 min, 11 Jan 2025, 384k views). Read from
the English transcript. A free blog/PDF is linked in the description (not read yet).

### What he teaches
- **Three timeframes:** a higher one for **bias**, a middle one for **structure**, a lower one
  for **entry**. Two timeframes also work if he enters on the structure timeframe directly.
- **His pairs** (structure → entry): W1→H4, D1→H1, H4→M15, H1→M5, M30→M3, M15→M1.
  The chain is built from the entry upwards: entry M5 → structure H1 → bias D1;
  entry M1 → structure M15 → bias H4.
- **The sequence:**
  1. Bias: a higher-TF reason, e.g. a swing point formed, price expanding into an old high
     (he mentions "3 days of expansion into an old high"), a consolidation high swept.
  2. Structure TF must turn in the bias direction: a **CISD** (a close through the run of
     candles that pushed into the level) or a market structure shift.
  3. Then wait for price to **retrace into a structure-TF key level**: an FVG, an old high/low,
     an order block, or the CISD itself. On a retrace he wants the **50% of the CISD move
     respected** (no close beyond it).
  4. Drop to the entry TF and wait for **its own CISD** at that key level, in the same
     direction. Now all three timeframes agree, which is when expansion happens.
  5. Enter, stop on the entry-TF swing, target **2R** on the entry TF; runners aim at
     structure-TF liquidity (short-term lows, the consolidation low).
- **Propulsion block:** an order block that forms off (inside) another order block.
- **SMT as confirmation:** in one example (Dow, M30 → M3) there is no sweep, but an SMT plus a
  close through the candles is used as the lower-TF confirmation.
- **Consolidations:** if price sweeps one side of a range, expect it to reach for the other
  side (accumulation, manipulation, distribution).

### Compared with your spec

| His idea | Your spec | Verdict |
|---|---|---|
| CISD = close through the run of candles into the level | 1.7 A CISD | Same |
| Structure TF must shift before any entry | 1.7 A lower-TF confirmation, 1.4 realignment | Same |
| Bias / structure / entry all in one direction | 1.6 agreement, 1.7 C grading | Same idea; yours is stricter (W1, D1 and H4 for A+) |
| Pairs W1→H4, D1→H1, H4→M15, H1→M5 | W1→D1/H4, D1→H1/M15, H4→M15/M5, H1→M15/M5 | His pairs are all inside yours; yours also allow a step down |
| Enter on a retrace into a key level, stop on the swing | 3.3 retrace entry, 4.1 stop | Same |
| **Second layer: retrace into a structure-TF key level, then a CISD on the entry TF** | Not in the spec: you enter on the confirmation TF itself | **New: proposal Y2** |
| **50% of the CISD must hold on the retrace** | 50% rules exist for candles (1.7 E) and OBs (2.3), not for the CISD | **New: part of Y2** |
| Fixed 2R target | TP1 = C1 midpoint with RR ≥ 1:2 | Different; **proposal Y3** (test only) |
| Range sweep → target the other side of the range | DOL levels 1.9 (session, equal highs/lows) | Fits; range highs/lows will be DOL levels in Phase 2 step 7 |
| Propulsion block | not in spec | Parked: not defined precisely enough in the video |
| SMT instead of a sweep (New York reversal) | CRT needs a C2 sweep; SMT is an A+ confluence | Parked: a different model, not CRT |
| Weekly open as context | not in spec | Parked |

### Proposal Y2: "refined entry" as a fifth entry method (tested in Phase 4)
Your spec already notes that 1:2 to TP1 is strict and will skip many setups (1.9). His refined
entry gives a much tighter stop, which is exactly what that filter needs:
1. After the CRT's lower-TF confirmation (1.7 A), the confirmation TF becomes the *structure TF*.
2. Wait for price to retrace into a key level on it: the confirmation move's FVG or OB, or the
   CISD's 50% level. A body close beyond the CISD's 50% = no trade.
3. On the next pair down (H1 → M5, M15 → M1, H4 → M15), wait for a CISD in the trade direction.
4. Enter on that close (or its FVG retrace); stop beyond the entry-TF swing + buffer (4.1).
- Status: an **extra entry method for the Phase 4 backtest**, compared with the current four.
  It needs M1 data, which we have from 2020 (indices from 2024).

### Proposal Y3: test a fixed 2R target
Add "fixed 2R" to the target methods Phase 4 already compares (1.9: structure, ATR, liquidity
checked against ATR). Test only; no rule change.

### Open questions for you
4. Do you already use a third (entry) timeframe like this, or do you enter on the
   confirmation timeframe?
5. For proposal Y2, is "CISD 50% must hold" how you read his rule?

---

## Video 3: "Protected Swings: Understanding Trend and Invalidations"
Source: TTrades, youtube.com/watch?v=-wr4xATE37g (17 min, 17 May 2025, 255k views). Read from
the English transcript. A free blog/PDF is linked in the description (not read yet).

### What he teaches
- **Protected swing:** a high or low that should hold for as long as the trend continues. It is
  both his trend filter and his invalidation (stop).
- **It has to be confirmed.** A swing low only becomes protected once price **closes through
  the run of down-close candles that made the low** (a CISD at that swing). Until then it is
  only a sweep, and he shows sweeps that fail because the close never comes. The run can be
  a single candle.
- **Three ways one forms** (bullish; bearish is the mirror image):
  1. *Sweep:* a low (often a short-term low) is swept, then the close through the down candles.
  2. *SMT:* our market does not take the low but its partner does (a failure swing); the same
     close through the down candles confirms it.
  3. *FVG:* price reaches into a fair value gap without a sweep; the same close confirms the low.
- **Trend = a chain of protected swings.** Each pullback that sweeps a short-term high and
  closes back through gives a new protected high, and every one is a fresh place to sell. He
  trades continuations from them, not only the first reversal.
- **Entry close to the invalidation:** if the first protected swing is too far away for good RR,
  he waits for a new one to form nearer price and puts the stop there (target 2R, or the
  liquidity he is aiming for).
- **Anticipated vs formed:** a higher-TF narrative lets him *expect* a protected swing to form,
  then he drops a timeframe to see it confirmed.
- **"Trade towards failure swings, keep protected swings behind you."**
- The trend stays valid while daily candles keep closing beyond the previous day's range.

### Compared with your spec

| His idea | Your spec | Verdict |
|---|---|---|
| Protected swing = the level that must hold, used as the stop | 1.5, 1.10, 4.1 | Same |
| Invalidation by a close, not a wick | 1.5 body close beyond it | Same |
| The confirming close = close through the run of candles into the level | 1.7 A CISD | Same definition, and yours also allows a one-candle run |
| **A swing is only "protected" once that close happens** | 1.10: the sweep or BOS swing *is* the protected swing straight away | **Different: proposal Y4** |
| **SMT failure swing and FVG reaction as ways a protected swing forms** | 1.10 only lists the sweep swing and the BOS swing | **New: part of Y4** |
| Move the stop to each new protected swing as the trend continues | 4.x: breakeven at TP1, then TP1 at TP2 | **Different: proposal Y5** (test only) |
| Wait for a closer protected swing to get good RR | Your 1:2 filter (1.9) | Supports Y2 from video 2 |
| Continuation trades from each new protected swing | 6.7 re-entry covers some of it | Parked until we look at continuation models |
| Daily closes beyond the previous day's range keep the trend | 1.2 bias | Parked for his daily-bias video if you send it |

### Proposal Y4: protected swings have two states
- **Candidate:** the swing that swept liquidity, the BOS swing (as now), or, new, an SMT
  failure swing or a swing that reacted from an FVG.
- **Confirmed:** once a candle closes through the run of opposite-colour candles that made it.
  Only a confirmed swing counts as "protected" for trend tracking (Phase 2 step 4).
- **Effect on CRT grading:** almost none. A CRT's C2 wick is a candidate, and the lower-TF CISD
  that already lifts a setup from B to A (1.7 A) is the very close that confirms it. So in
  his terms, grade B = protected swing *expected*, grade A = protected swing *formed*.
- **For the code:** the run is the consecutive opposite-colour candles ending at the swing
  candle. Where the run is messy (up, down, up), he picks the level by eye; the engine will
  use the last unbroken run, and we check it on the review charts.

### Proposal Y5: trail the stop to new protected swings (test only)
Add to the Phase 4 management tests: after TP1, move the runner's stop to each new confirmed
protected swing in the trade direction, compared with the current breakeven/TP1 scheme.

### Open questions for you
6. Do you wait for the close through the candles before you treat a swing as protected,
   as he does (Y4)?
7. Do you trail your stop to new swings, or keep the TP1/TP2 scheme?

---

## Video 4: "Targets Using Projections: The Fractal Model"
Source: TTrades, youtube.com/watch?v=upHS7SDL9kg (11 min, 1 Nov 2025, 60k views). Read from
the English transcript. A free blog/PDF is linked in the description (not read yet).

### What he teaches
- **Projections are mechanical targets**, and he mainly uses them as **confluence with
  liquidity targets**. Where there is no liquidity (e.g. at all-time highs) he uses them alone.
- **Where they are measured:** always in **C2, at the reversal**, once there is a CISD.
- **The manipulation leg** (bullish): from C2's low back up to *the high that made that low*,
  i.e. the start of the run of down candles that the CISD closed through. Bearish is the
  mirror image.
- **The levels:** draw a Fibonacci from the low (1) to that high (0) and read off
  −1, −2, −2.5, −4 and −4.5. In plain numbers, with leg = high − low:
  target = high + k × leg, for k = 1, 2, 2.5, 4, 4.5.
- **Which level to expect:**
  - a normal-sized leg: **−2 to −2.5**; if price really expands, **−4 to −4.5**;
  - a **large leg** (he shows one about half the size of the whole target range): only **−1**,
    because −2 or more would be "too much range" for the day.
- **He likes it on H1 for the daily range** (D1 → H1 fractal). Examples on W1/H4 (Bitcoin),
  D1/H1 (gold), M5 (Dow).
- **Take profit just before the target** when liquidity sits slightly short of a projection,
  rather than waiting for the last few points.
- Inside a consolidation, −1 often lines up with the liquidity inside the range.

### Compared with your spec

| His idea | Your spec | Verdict |
|---|---|---|
| Targets are liquidity first | 1.9 DOL levels, 4.2 targets | Same |
| C2 sweep + CISD as the starting point | 1.5, 1.7 A | Same |
| **Projection levels from the manipulation leg** | not in the spec | **New: proposal Y6** |
| Lower expectations when the leg is large | 1.9 (c) "liquidity checked against ATR", Phase 4 test | Same idea, measured differently |
| Projections when there is no liquidity left | 1.9: no level within reach = minus one star | **New fallback: part of Y6** |
| Take profit just short of the liquidity | 4.2/4.3 take profit at the level itself | **Proposal Y7** (test only) |

### Proposal Y6: manipulation-leg projections
- **Measure:** once a CRT has its lower-TF CISD (grade A), leg = from C2's extreme to the
  start of the run the CISD closed through. Levels at 1, 2, 2.5, 4 and 4.5 legs beyond it.
- **Booster ★:** the TP2 or runner DOL level sits **within 0.1 × ATR of the −2 to −2.5 band**
  (or of −1 when the leg is large).
- **Fallback runner target:** if there is no untaken DOL level within reach beyond TP2, the
  runner targets −2 (or −1 for a large leg) instead of having no target.
- **"Large leg":** he judges it by eye. My rule: the leg is large when the −2 level lies
  beyond what the day can still deliver, i.e. further than the D1 ATR(14) from the day's
  open. Phase 4 checks the cut-off.
- **Phase 4:** add projections as a fourth target method alongside (a) liquidity, (b) ATR
  multiples, (c) liquidity checked against ATR.
- Built in Phase 2 step 9 with the CRT detector (it needs the CISD).

### Proposal Y7: take profit just short of the level (test only)
Compare in Phase 4 a take-profit placed a small buffer *before* the liquidity level (for
example 0.1 × ATR, or the spread) with one exactly at it.

### Open questions for you
8. Do you already use Fibonacci projections for targets? If so, which levels?
9. Does my "large leg" rule (−2 beyond the day's ATR) match how you'd judge it?

---

## Video 5: "Optimal Trade Entry (OTE): ICT Concepts"
Source: TTrades, youtube.com/watch?v=1YRs4Z1lMws (13 min, 12 Sep 2023, 527k views). Read from
the English transcript. A free blog/PDF is linked in the description (not read yet).
**You told me you use this a lot for entries and that it is an essential part of your strategy.**

### What he teaches
- **The leg:** take a swing high and a swing low (a range made by displacement) and draw a
  Fibonacci retracement over it: for a sell from the high to the low, for a buy from the low
  to the high.
- **Levels:** 0 and 1 (the ends), **0.5** (the premium/discount line), and the **OTE zone from
  0.62 to 0.79**, with **0.705** as its middle.
- **Use:** after the leg, wait for price to retrace into the OTE zone, then sell (or buy) there,
  or use it as the place to look for a lower-timeframe entry. The target is the liquidity
  beyond the leg (e.g. sell-side liquidity under the low).
- **Tracking the leg:** while the move is still running he keeps re-anchoring to each new
  extreme. The leg is only set once price starts to retrace.
- **Best when a PD array lines up inside the zone:** an FVG, an order block (if the OB's open
  isn't inside the OTE, he uses the OB's **mean threshold**, 50% of its body), a breaker, a
  volume imbalance. Overlapping confluences = the point of interest.
- **Nesting:** an OTE on the higher timeframe (e.g. D1 leg), then on the lower timeframe the
  move out of it makes a new leg with its own OTE (H1), and so on down (H1 → M5 → M1 in his
  gold example, ending in an M1 order block inside an M5 FVG).
- **Entry level:** ideally a limit at **0.705**; "if I really want to be in" at **0.62**.
- **Stop:** beyond the leg's swing (the 1 level). **Target:** liquidity; his examples were 3R
  and 3.4R.
- **Killzone:** in the gold example he ignored a tap into the OTE outside his killzone and only
  took the one inside it.
- Example 2 also uses the projections from video 4: the −2 to −2.5 band lined up with
  failure swings, giving him confidence in the target.

### Compared with your spec

| His idea | Your spec | Verdict |
|---|---|---|
| **OTE zone 0.62 to 0.79, entry at 0.705** | not in the spec | **New: proposal Y8** |
| Retrace entry after the displacement move | 3.3 retrace entry: limit at the near edge of the FVG (or OB) left by the confirmation move | Same idea, different location |
| PD array inside the zone (FVG, OB mean threshold, breaker) | 2.3 OB 50% = key level; 2.4 FVG; 2.5 breakers | Same building blocks |
| 0.5 = premium/discount | 1.5 booster "premium/discount extreme"; Phase 2 step 8 | Same |
| Stop beyond the leg's swing | 4.1: protected swing, and the retrace stop is never further than it | Same |
| Only within the killzone | 5.x: any time, killzone = ★ | Yours is looser; fine for alerts |
| Nested OTEs down the timeframes | close to Y2 (refined entry, video 2) | Fits Y2 |
| Daily open as a level; "TGIF" Friday setup | not in spec | Parked |

### Proposal Y8: OTE as part of the entry
- **The leg:** for a CRT, from the protected swing (C2's sweep extreme) to the extreme of the
  confirmation move (1.7 A). It is re-anchored while that move makes new extremes, and fixed
  once a candle closes back against it (the retrace has begun). S/R and S&D setups use the
  same rule with the sweep or zone extreme as the start.
- **Zone:** 0.62 to 0.79 of that leg; 0.5 is the premium/discount line.
- **Entry location, in order:**
  1. a PD array **inside** the OTE zone (the confirmation move's FVG, an OB's mean threshold,
     a breaker): limit at the part of it that sits in the zone;
  2. no PD array in the zone: limit at **0.705**.
- **Stop:** beyond the leg's start (the protected swing) + buffer, as in 4.1 today. With entry
  at 0.705 and the stop at 1, the risk is about 0.3 of the leg, so the leg's own extreme is
  already about 2.4R away. That helps your strict 1:2 filter.
- **Grading:** an OTE + PD array overlap = ★ ("OTE confluence").
- **Status:** you called it essential, so I'd make it the **primary retrace entry** in 3.3,
  replacing "near edge of the FVG". The current FVG-edge entry stays as a Phase 4 comparison,
  along with entering at 0.62 vs 0.705.
- **Built in:** Phase 2 step 8 (with premium/discount), using the swing and FVG primitives.

### Open questions for you
10. Which leg do you draw the OTE on: the confirmation move after the sweep (my proposal), or a
    bigger higher-timeframe leg?
11. Do you enter with a limit at 0.705 (or 0.62), or wait for a lower-timeframe confirmation
    inside the zone first?

### Your answers (27 Dec 2026)
- **Leg:** the confirmation move, from the protected swing to the confirmation move's extreme
  (as proposed).
- **Entry:** mostly a **limit at 0.705**, sometimes you wait for a lower-TF confirmation inside
  the zone first.
- So Y8 becomes: primary = limit at 0.705 (or the PD array inside the zone); Phase 4 also tests
  "wait for a lower-TF CISD inside the OTE" against it (that is proposal Y2 started from the
  OTE zone), plus 0.62 and the old FVG-edge entry.

---

## Video 6: "ICT Power of 3: AMD"
Source: TTrades, youtube.com/watch?v=TCFvsZeYvV8 (16 min, 31 Oct 2023, 708k views). Read from
the English transcript. A free blog/PDF is linked (not read yet). He refers to his "Box setup"
video for one of the entries.
**You told me you use this principle a lot and want it in the system.**

### What he teaches
- **Narrative first:** without a higher-TF draw on liquidity "you are just trading patterns".
- **OHLC / OLHC:** a bearish day usually opens, makes its high, then its low, then closes
  (open-high-low-close); a bullish day opens, makes its low, then its high, then closes.
  The aim is to catch the expansion, the bulk of the day's range.
- **AMD (Power of 3):**
  - *Accumulation:* a range / consolidation. It builds buy stops above and sell stops below.
  - *Manipulation:* a **false breakout** of the range, which stops out traders inside it and
    lures in breakout traders. It must be followed by an **aggressive move back into the range**;
    if price does not displace back in, the breakout is probably real.
  - *Distribution:* the expansion the other way, to the opposite side and beyond.
- **The daily candle:** Asia = accumulation, **London = manipulation** (forms the daily wick and
  often the high or low of the day), **New York = distribution** (the body). A manipulation
  above the **midnight (New York) open** in a bearish day forms the wick above the open.
- **Two entries:** (1) a reversal entry inside the manipulation; (2) if missed, a continuation
  entry during the distribution.
- **Reversal entry without waiting for structure:** a market structure shift would need the
  range high broken, which is too late, so he enters on an **inversion FVG** (or the Box setup)
  formed by the move back into the range; stop beyond the manipulation extreme; 2R or the
  liquidity target.
- **Targets:** project the manipulation leg (video 4): −2 to −2.5, then −4 to −4.5, matched to
  liquidity such as equal lows or the London low.
- **Finding ranges:** if you can't see the consolidation, look for the aggressive move out and
  back in first, then look left for the range it manipulated.
- **Fractal:** works on M1 to D1; one AMD's move back into a range can start a new AMD.

### Compared with your spec

| His idea | Your spec | Verdict |
|---|---|---|
| Range, sweep beyond it, close back inside, expand the other way | 1.5 CRT (C1 range, C2 sweep, C3 expansion) | **The same logic**, but CRT uses one candle as the range |
| Range = a consolidation or a session (Asia) | Asia / London / NY ranges exist only as DOL levels (1.9) | **New: proposal Y9** |
| Move back into the range must be aggressive | 1.11 displacement | Same building block |
| Entry on an IFVG after the return | 2.4 IFVG exists, but not as an entry trigger | **New: part of Y9** |
| London forms the daily high/low, NY expands | 5.1 killzones (★), no daily-profile rule | **New: proposal Y10** |
| Midnight open as a reference | not in spec | **Part of Y10** |
| Manipulation-leg projections as targets | Y6 | Same as Y6 |
| Continuation entry in the distribution | 3.3 retrace / Y8 OTE | Covered by OTE on the distribution leg |
| Box setup | not seen yet | Waiting for that video |

### Proposal Y9: AMD as a model ("range CRT")
CRT treats one candle as the range. AMD is the same idea with the range made of many candles,
so it fits your framework as **a CRT where C1 is a range instead of a candle**:
- **Accumulation (C1):** either
  - a **session range**: the Asia range (20:00 to 00:00 New York) for the London/NY day, or
  - a **detected consolidation**: a stretch of at least 8 candles whose high-to-low width is at
    most 1.5 × the size unit (the 100-candle average ATR used for swings), bounded by raw
    fractals. Phase 4 tunes both numbers.
- **Manipulation (C2):** price trades beyond one side of the range and then **displaces back
  inside** (a candle meeting the 1.11 displacement rule closes back inside the range). No
  displacement back = no setup (he treats that as a real breakout).
- **Distribution (C3):** target 1 = the range midpoint, target 2 = the opposite side, runner =
  liquidity beyond, checked against the Y6 projections of the manipulation leg.
- **Protected swing:** the manipulation extreme (with Y4: confirmed by the close back through).
- **Entries:** the IFVG formed by the move back in (new trigger), the OTE of the return leg
  (Y8), or a lower-TF CISD (1.7 A). Same grading, stars and filters as CRT.
- **Built in:** Phase 2 step 9 with the CRT detector (sessions come in step 8).

### Proposal Y10: daily Power of 3 as a bias input
- Each day, after London: if London swept one side of the Asia range and displaced back in,
  the day is expected to be **OLHC (bullish)** after a low sweep, or **OHLC (bearish)** after a
  high sweep. This becomes one more bias input in 1.2 and a ★ for New York setups in that
  direction.
- **Midnight open (00:00 New York):** for longs, entries below it (in the day's discount) get a
  ★; for shorts, above it. Mirrors his "manipulation forms the wick beyond the open".
- Shown on the alert as the day's expected profile; never a requirement.

### Open questions for you
12. For the accumulation range, do you mostly use the Asia session, or any consolidation you
    see?
13. Do you enter on the IFVG straight after the return into the range, or wait for OTE/CISD?

### Your answers (27 Dec 2026)
- **Accumulation range:** both: the Asia session range and any clear intraday consolidation
  (as proposed in Y9).
- **Entries after the return into the range:** all three: the IFVG straight away, the OTE of the
  return leg, and a lower-TF CISD. So Y9 keeps all three as entry triggers; the alert says which
  one fired, and Phase 4 measures each one separately. Box setup: not used.

---

## Video 7: "ICT Killzones & Indicator Settings"
Source: TTrades, youtube.com/watch?v=MPeeE55rNOw (14 min, 10 Oct 2023, 721k views). Read from
the English transcript. Free blog/PDF linked (not read yet); the TradingView indicator he
shows is a free third-party one (we build our own, no need for it).

### What he teaches
- **All times are New York time** (daylight saving included). Killzones are the windows with
  higher volatility, where the larger ranges are made.
- **Forex killzones:** Asia 20:00–00:00, London 02:00–05:00, New York AM 07:00–10:00,
  London close 10:00–12:00.
- **Indices killzones:** Asia and London the same; **New York AM 08:30–11:00**, **New York PM
  13:30–16:00**. A large part of the index day's range is made in the NY AM session.
- **Session highs and lows** are important liquidity, like daily and weekly highs/lows.
- **Reference lines:** the **true day open (midnight New York)** and the **08:30 open**.
- **Use with Power of 3:** Asia accumulates, London manipulates, New York distributes; the
  killzones help predict the day's OHLC / OLHC (video 6).
- **Silver Bullet:** a narrower one-hour window inside a killzone; he shows **10:00–11:00**,
  looking for price to draw to a liquidity pool.
- His example ties videos 4–6 together: London sweeps the Asia low and comes back, an FVG
  and order block form, the London manipulation is projected (−2 to −2.5, then −4) and the
  OTE of the range overlaps the FVG for the entry.

### Compared with your spec

| His idea | Your spec | Verdict |
|---|---|---|
| Times in New York time, DST handled | 5.1 and 1.9, converted from server time (Phase 1) | Same |
| Asia 20–00, London 02–05 | 1.9 / 5.1 | Same |
| Forex NY AM 07–10 | 5.1 New York 07:00–10:00 | Same |
| **Indices NY AM 08:30–11:00** | 07:00–10:00 for every symbol | **Different: proposal Y11** |
| **NY PM 13:30–16:00 (indices)** | not in the spec | **New: part of Y11** |
| **London close 10:00–12:00 (forex)** | not in the spec | **New: part of Y11** |
| Session highs/lows as liquidity | 1.9 DOL | Same |
| True day open (midnight), 08:30 open | not in spec | Midnight open is in Y10; 08:30 open part of Y11 |
| Silver Bullet 10:00–11:00 | not in spec | **Part of Y11** |
| Killzones guide the day's PO3 | Y10 | Same as Y10 |

### Proposal Y11: killzones per market
| Window (New York time) | Forex (EURUSD, GBPUSD, USDJPY) | Gold (XAUUSD) | Indices (US30, NAS100) |
|---|---|---|---|
| Asia (range only) | 20:00–00:00 | 20:00–00:00 | 20:00–00:00 |
| London | 02:00–05:00 ★ | 02:00–05:00 ★ | 02:00–05:00 ★ |
| New York AM | 07:00–10:00 ★ | 07:00–10:00 ★ | **08:30–11:00** ★ |
| London close | 10:00–12:00 ★ | 10:00–12:00 ★ | — |
| New York PM | — | — | **13:30–16:00** ★ |
| Silver Bullet | 10:00–11:00 ★ | same | same |
- Valid setups still trigger at any time (your 5.1 rule); the ★ simply follows the right
  window for the market. Gold uses the forex times (it trades round the clock like FX);
  Phase 4 checks whether 08:30–11:00 suits it better.
- **08:30 open** drawn as a reference level on index charts (it is also the US data time).
- Session highs/lows of every window above become DOL levels (1.9).
- Built in Phase 2 step 8 (sessions).

### Open question for you
14. Do you trade the New York PM session on indices, and do you use the Silver Bullet hour?

### Your answer (27 Dec 2026)
You use **all four** extra windows: indices NY AM 08:30–11:00, NY PM 13:30–16:00, London
close 10:00–12:00 and the Silver Bullet 10:00–11:00. So in Y11 all of them become ★ windows
(London close and Silver Bullet included), not just labels. Phase 4 reports results per window.

---

## Video 8: "Candle 3 Closure: TTrades Fractal Model"
Source: TTrades, youtube.com/watch?v=MsuEQQl7L6s (12 min, 3 Dec 2025, 128k views). Read from
the English transcript. Free blog/PDF linked (not read yet). He refers to his "Candle 2
closure" and "Equilibrium" videos.

### What he teaches
- **Two kinds of close** relative to the previous candle's high/low:
  - *continuation closure:* the candle takes the level and **closes beyond** it, so expect
    the next candle to keep going;
  - *reversal closure:* the candle sweeps the level and **closes back inside**, so expect a
    reversal.
- **Candle 2 closure** (your CRT): at a key level, C2 sweeps C1's low and closes back inside,
  so trade C3 (and C4).
- **Candle 3 closure** (new): at a key level, C2 runs C1's low and **closes below it** (no C2
  closure, so no reversal can be assumed yet). Let C3 print: if C3 **does not take C2's low**
  and **closes above C2's body**, that is the reversal, and **C4** is the expansion candle.
  Bearish is the mirror image.
- **These are the only two formations in his model.** Swings that are neither a C2 nor a C3
  closure are ignored.
- **A higher-TF key level / point of interest is always required.** A mechanically valid
  closure that just misses the FVG is thrown out. So is one that leaves a high too close by,
  or one that trades straight into equal lows/failure swings.
- **Equilibrium:** after a C3 closure, mark C3's whole range; for a bullish move he wants C4's
  wick to form in the **upper half** of C3 (lower half for bearish). Entries go there.
- **Entry:** drop to the lower timeframe (H4 → M15). The C3 closure shows up as a CISD there;
  enter on a protected swing in the open or upper half of C3, stop on the protected swing,
  2R or the liquidity.
- If neither closure forms, he doesn't trade even if he expects the move; he can wait for a
  new protected swing instead.
- C2 or C3 closure + equilibrium + lower-TF CISD or continuation OB = "essentially my entire
  model".

### Compared with your spec

| His idea | Your spec | Verdict |
|---|---|---|
| Candle 2 closure | 1.5 CRT | Same |
| **Candle 3 closure** | 1.5 edge case: C2 closing beyond C1 = "a break, no CRT on that side" | **Different: proposal Y12** |
| **HTF key level always required** | 1.5 / 1.7 F2: a key level raises confidence and gives a ★ | **Different: proposal Y13** |
| Leaves a nearby opposing high / trades into failure swings = skip | 1.9 1:2 RR filter, DOL star | Mostly covered by the RR filter |
| C4 wick should form in the trade-direction half of C3 | 1.7 E 50% hold: body close on the wrong side = grade −1; wick through is fine | Similar; his is stricter about the wick. Part of Y12 |
| Continuation = close beyond the previous candle's high | 1.7 D: C4 closes beyond C3's *close* | Slightly different; Phase 4 can compare |
| Lower-TF CISD, protected swing as the stop | 1.7 A, Y4 | Same |

### Proposal Y12: candle 3 closure as a second CRT formation
- **Setup (bullish):** C2 trades below C1's low and **closes below it** (today: "no CRT").
  Then C3: low **≥ C2's low** (no new low) **and** close **> the top of C2's body**
  (max of C2's open and close). The setup is then active and **C4 is the expansion candle**.
  Bearish is the mirror image.
- **If C3 takes C2's low instead,** the sequence restarts with C3 as the new C2.
- **Protected swing:** C2's low (confirmed by C3's close, as in Y4).
- **Targets:** TP1 = C3's high, TP2 = C1's high, runner = the next DOL level, checked against
  projections (Y6). The 1:2 RR filter applies as usual.
- **Entry:** in C4, on the lower timeframe of the pair (1.7 A): CISD / OTE (Y8) inside the upper
  half of C3. A C4 trade below C3's 50% is not taken.
- **Grading, stars, filters:** the same as a C2 closure, so both formations compete on equal
  terms; the alert names which one it is. Phase 4 reports them separately.

### Proposal Y13: higher-TF key level required (test both ways)
He says a closure without a point of interest is not a setup. Your spec counts the key level
as a ★. Proposal: in Phase 4 run both versions (key level *required* vs *booster*); whichever
does better becomes the rule. Until then, the alert shows "no key level" clearly.

### Open questions for you
15. Do you already trade the candle 3 closure, or only the candle 2 closure?
16. Do you skip a setup that has no higher-TF key level (as he does)?

### Your answers (27 Dec 2026)
- **Candle 3 closure:** you trade **both** C2 and C3 closures, so Y12 adds the C3 closure as a
  full second CRT formation, not just an alert.
- **Key level:** test both ways in Phase 4 (Y13 as proposed); the better version becomes the rule.

---

## Video 9: "A Simple 3-Step Trading Model (Full Breakdown)"
Source: TTrades with AM Trades, youtube.com/watch?v=5Be2jPftFFw (62 min, 20 Jun 2026, 247k
views). Read from the full English transcript. Free blog/PDF linked (not read yet).
The three steps: **daily bias from relevant swings → confirmation by the 7-hour daily profile
→ fractal-model entry in the New York session.**

### Step 1: daily bias from relevant and failure swings (D1)
- **Failure swing:** price forms a low, moves away, then makes a **deep run back** into that low
  **without taking it** and turns again. That is an *unestablished* reversal.
  **Rule: never trade away from failure swings.** They are targets, not support.
- **Relevant swing:** the extreme of the current range, i.e. the original low that the failure
  swing ran into (or any daily low that is not a failure swing to one further left). Only the
  **last ~30 daily candles** count.
- **Valid manipulation:** price runs a relevant swing and closes back into the range. It must
  have **valid separation**: its own low must not just make a failure swing to another daily
  low on the left.
- **SMT exception:** if it looks like failure swings on NQ but ES made a lower low (or the
  reverse), it is a divergence, so the manipulation is valid.
- **Only two kinds of day to trade:**
  1. *Small-wick reversal:* the day opens near a relevant swing, makes only a shallow run into
     it, and reverses. Big expansion days have small wicks; a deep run from the open is skipped.
  2. *Continuation day* after a valid manipulation. **Invalidation:** 50% of the previous day,
     measured from its close to its opposing extreme (its low when bullish). Today's low must
     stay above that 50%; otherwise the day is no longer a clean continuation.

### Step 2: confirm with the 7-hour daily profile
- **Three 7-hour candles a day (New York time):** 18:00 (Asia), 01:00 (London), 08:00 (New York).
  Only the **New York (08:00) candle is traded**; the other two give the context.
- **Three profiles** (bullish shown; bearish is the mirror image):
  - *18:00 reversal:* Asia makes the low of day and London expands away from it, so New York
    is a **continuation**.
  - *01:00 reversal:* Asia fails to reverse, London runs Asia's low and closes back up, so
    New York is a **continuation**.
  - *08:00 reversal:* neither session establishes the low, so New York must **run the intraday
    low and reverse**.
- **Session invalidation** (for the two continuation profiles): 50% of the 01:00 candle from its
  close to its opposing extreme; New York's low should stay above it.
- The profile is only checked on the two tradable day types (small-wick reversal and
  continuation day).

### Step 3: entries in New York
- **"Let the wick of the 08:00 candle form, then trade its body."**
- **Two ways in:**
  - *M15 inside the 7-hour candle:* a CISD / new protected swing on M15 at a point of interest
    (FVG, sweep of a low, inside London's equilibrium), enter on the close or the retest, stop
    on the protected swing, 2R. Preferred **before 09:30** (pre-market), since M15 stops survive the open.
  - *Lower fractal pair:* a C2 or C3 closure on **H1 (→ M5)** or **M30 (→ M3)**, then a
    continuation on the lower one. Preferred **after 09:30**, when volatility gives clean closes.
- **SMT gives a protected swing without a sweep:** if the partner took the low and ours didn't,
  our low is protected once we close through the candles (matches Y4).
- **Trade the stronger asset:** if the C2 closure printed on NQ but not ES, it is treated as
  valid and he trades the stronger one.
- If the first entry is missed, take the next continuation as long as there is range left in
  the day. A single-candle CISD needs the stop at least 50% (he prefers 75%) of that candle.

### Compared with your spec

| His idea | Your spec | Verdict |
|---|---|---|
| Bias from D1 swings and reactions | 1.2 bias inputs: CRT, BOS/CHoCH, DOL, RSI, MFI | **New method: proposal Y14** |
| Never trade away from failure swings | 1.9 equal highs/lows = DOL targets | Fits; **the filter is new (Y14)** |
| Relevant swings within 30 days | not in spec | Part of Y14 |
| Only small-wick reversal or continuation days | not in spec | **Proposal Y15** |
| Previous-day 50% invalidation | 1.7 E 50% hold (C3 vs C2 closes) | Similar idea; **part of Y15** |
| 7-hour profiles 18/01/08 | Y10 (London sweep of Asia → day's direction) | **Y16 replaces Y10's profile part** |
| Trade only New York | 5.1: any time, killzones ★; you also trade London (video 7) | Keep yours; profile ★ applies to NY |
| M15 inside the 7-hour candle; H1→M5; M30→M3 | 1.7 A pairs W1→D1/H4, D1→H1/M15, H4→M15/M5, H1→M15/M5 | **New pairs: proposal Y17** |
| Trade the stronger of the correlated pair | 1.7 B SMT | **Part of Y17** |
| SMT makes a protected swing | Y4 | Same |
| C2 / C3 closures, CISD, protected swing stop, 2R | 1.5, Y12, 1.7 A, Y3 | Same |

### Proposal Y14: relevant swings and failure swings (D1 bias)
- **Failure swing (D1):** a daily low L2 that comes back to within **0.25 × D1 ATR** of an earlier
  daily low L1 *without trading below it*, after price had moved away from L1 by at least
  **1 × D1 ATR**. L1 is then the **relevant low**; the pair is a failure swing.
- **Relevant swing:** an untaken D1 swing in the last 30 days that is not itself the second leg
  of a failure swing.
- **Filter:** no setup trades *away* from a failure swing (bullish off failure-swing lows,
  bearish off failure-swing highs). Exception: an SMT partner broke its level (divergence).
- **Valid manipulation:** a sweep of a relevant swing with a close back into the range, whose
  new extreme is **not** within 0.25 × D1 ATR of another daily low to the left.
- **Use:** becomes the main D1 bias input in 1.2 alongside CRT; failure swings are also DOL
  targets. All numbers are tuned in Phase 4 and checked on the review charts first.

### Proposal Y15: tradable day types
- Each day is labelled on the alert as **small-wick reversal**, **continuation**, or
  **not tradable** (deep run from the open, or the previous-day 50% invalidation broken).
- *Small wick:* the run from the day's open to the relevant swing is at most **0.3 × D1 ATR**.
- *Continuation invalidation:* 50% between yesterday's close and its opposing extreme.
- "Not tradable" days: setups are **alert only** (like counter-trend ones); Phase 4 measures
  whether skipping them helps.

### Proposal Y16: 7-hour daily profile (replaces the profile part of Y10)
- Build 7-hour candles at **18:00, 01:00, 08:00 New York** (from H1/M1 data, daylight saving
  handled; MT5 has no 7-hour chart, so we build them like M5/M15).
- After 08:00, classify the day: **18 reversal / 01 reversal / 08 reversal / no profile**, plus
  the 50% session invalidation for the continuation profiles.
- **Use:** New York setups in the profile's direction get a ★; setups against an active profile
  are alert only. Phase 4 also tests the profile as a requirement for New York trades.
- Y10's midnight-open ★ stays. Y10's London-sweeps-Asia rule is now the "01 reversal".

### Proposal Y17: extra timeframe pairs and the stronger asset
- **New pairs:** 7-hour → M15 (the 08:00 candle, pre-09:30), **M30 → M3**, and H1 → M5
  (already in your list). M3 and M30 are built from M1 like M5/M15.
- **Stronger asset:** for NAS100/US30 (and EURUSD/GBPUSD), if a C2/C3 closure or sweep printed on
  one of the pair only, the setup is valid on the one showing strength; the alert says so.

---

## Video 10: "Understanding Fair Value Gaps (FVG): ICT Concepts"
Source: TTrades, youtube.com/watch?v=ZVUDpCyvxfQ (10 min, 19 May 2023, 660k views). Read from
the full English transcript. Sent on 28 Dec 2026, just before Phase 2 step 3 (which builds FVGs).

### What he teaches
- **Definition:** a 3-candle pattern where candle 1's wick and candle 3's wick don't overlap.
  Bearish = **SIBI** (sell-side imbalance, buy-side inefficiency); bullish = **BISI**.
- **Three reference points:** the start (near edge), the **consequent encroachment** (CE, the
  50%), and the full fill.
- **How a respected gap reacts:** price wicks into it and closes back out; or reaches the CE and
  closes back out; or builds a small opposite FVG inside it. In each case he wants the closes to
  stay on the right side of the CE.
- **Invalidation:** a **close beyond the CE** (or through the gap) means price is not respecting
  it, and a reversal from it usually fails.
- **Premium/discount:** in one bullish example he prefers the return to also reach the discount
  of the dealing range, not just the gap.
- **Inversion:** when a gap fails (a close through it), it flips into support/resistance. It
  **doesn't need to be immediate**: the retest can come after a consolidation, and the old gap
  (often its CE) can be **used more than once**. Liquidity can be taken around it while it is
  still respected.
- **Volume imbalance vs gap:** a *volume imbalance* is a space between one candle's close and the
  next one's open, with the wicks overlapping (price did trade there). A *gap* is a complete
  absence of trading between two candles (the wicks don't overlap either). Price often reacts
  when it returns to a volume imbalance.

### Compared with your spec (2.4)
| His idea | Your spec | Verdict |
|---|---|---|
| 3-candle wick definition | Same | Same |
| Start / CE / fill | Lifecycle states Open / Tapped / CE / Filled | Same |
| Close beyond the CE = not respected | Entry use: a body close beyond 50% = failed. Key level/booster use: still counts until filled | **Tighten for key levels: proposal Y18** |
| Inversion = close through it | IFVG = body close beyond the far edge | Same |
| IFVG retest can be later and repeated | IFVG tradable on the **first retest** only | **Proposal Y19** |
| Return into discount as well | Premium/discount, OTE (7.4) | Same |
| Volume imbalances and gaps | Not in the spec | **Proposal Y20** |

### PDF for video 10 (Fair_Value_Gaps_and_More_TTrades_PDF.pdf, read 28 Dec 2026)
Stored as `data/ttrades_pdfs/10_fair_value_gaps.pdf` (git-ignored). It adds two things the video
only implies:
- **Three entries into a gap:** *IOFED* (limit at the start, first touch), *CE* (the 50%), and
  *fill* (the far edge).
- **Three stops:** *FVG end* (beyond the gap's middle candle), *order block* (beyond the OB the
  move came from), *swing* (beyond the swing low/high that started the move).
- It also draws the FVG, volume imbalance and opening gap side by side, and the inversion as "a
  SIBI used as support on the buy side of the curve, a BISI as resistance on the sell side".

### Inversion PDFs (Inversions-TTrades-PDF.pdf and TTrades-IVFG-PDF.pdf, read 28 Dec 2026)
Stored as `data/ttrades_pdfs/11_inversions.pdf` and `12_ifvg_trading.pdf` (git-ignored).
- **One candle can invert several gaps:** the drawing has two stacked SIBIs at a low, and one strong
  up-close flips both; price then holds on the upper one and continues.
- **Old SIBI / BISI:** higher up, older SIBIs from the earlier down-leg are used as support one after
  another as price climbs back through them.
- **CE sequence:** a retrace that wicks to the CE but closes above it continues; a body close below
  the CE followed by a close below the whole gap is the failure (inversion).
- **How to trade IFVG with the fractal model:** a bullish IFVG formed right under an HTF key level
  fails. The fix: look at the HTF candle. Once its C2 wicks above the key level, take the **bearish**
  IFVG in its direction, with the stop above the sweep. So IFVGs are traded only with the HTF candle,
  never into an untouched HTF key level.

### Your decision (28 Dec 2026)
**Use his FVG model instead of the old one.** Spec 2.4 is rewritten as his model and includes
Y18–Y20 below plus the PDF's entries and stops. The engine's own filters (0.1 × ATR minimum,
displacement tag, which timeframes) are kept as settings.

### Proposal Y18: a body close past the CE ends a gap's use as a key level
- Today an FVG counts as a key level / booster while open, tapped or at CE, until filled or
  inverted (2.4). New: once a candle **body closes beyond the CE** (against the gap), the FVG is
  marked *not respected*. It stops counting as a key level and booster, and as an entry. It still
  counts as a liquidity target until filled, and it can still invert into an IFVG.
- A wick past the CE is fine, as now.

### Proposal Y19: IFVG retests: any retest until invalidated
- An IFVG stays tradable on **every** retest until a body closes back through it (or beyond its
  CE, as in Y18), not just the first. It doesn't need to form right after the gap failed.
- The **first retest gets a ★**. Phase 4 compares "first retest only" with "any retest".

### Proposal Y20: volume imbalances and gaps as PD arrays
- **Volume imbalance (VI):** between two consecutive candles, the bodies don't overlap (candle 2
  opens beyond candle 1's close) while the wicks do. The zone is close-to-open.
- **Gap:** the wicks don't overlap either (no trading between them). Common on index session
  opens and Monday opens.
- **Use:** both join the PD array list. They act as a ★ key level (1.7 F), a target (1.9) while
  untaken, and an entry location inside the OTE zone (7.4), with the same CE rule as FVGs
  (Y18). Minimum size 0.1 × ATR, as for FVGs.
- Built in Phase 2 step 3 with the FVGs. Phase 4 measures whether they add anything.

---

## Blog PDF sweep, round 2 (38 PDFs, read 28 Dec 2026)
Files: `data/ttrades_pdfs/13_…` to `50_…` (git-ignored). Summaries are in my own words. Proposals
continue from Y20. None of these is in the spec until you sign it off.

### Group B: zones, sessions, timing, ranges, weekly profiles

**The big one: his candles open on New York time, Deriv's don't (PDFs 37 Trading London, 39 Time
Levels, 38 Asia).** He reads the daily candle from the **18:00 New York open**, and H4 candles at
**18:00, 22:00, 02:00, 06:00, 10:00, 14:00 New York**. His London model is built on exactly that:
the 22:00 or 02:00 H4 candle forms the low/high of day, the 02:00 or 06:00 H4 candle is candle 3.
Deriv's server is GMT+0, so its D1 opens at 00:00 GMT (19:00 NY in winter, 20:00 in summer) and its
H4 opens at 00/04/08/12/16/20 GMT, one to two hours off his. Same market, different candles: a C2
sweep on his chart can be a plain candle on Deriv's.

#### Proposal Y21: New York-aligned D1 and H4 for all CRT / fractal-model reading
- Build D1 (open 18:00 NY) and H4 (18/22/02/06/10/14 NY) ourselves from M1, the same way M5/M15 are
  built now, with daylight saving handled. Use them for CRT, C2/C3/C4 closures, PDH/PDL, OTE anchors
  and the fractal model.
- Keep Deriv's own D1/H4 stored too, for comparison on the review charts.
- Weekly candle: opens Sunday 18:00 NY (his weekly profiles assume it).
- **Why it matters:** without this, the engine reads different candles from the ones you and he
  read, and the whole candle-sequence part of the model is off. This is a Phase 1 data change, so I'd
  do it first, before step 3.

#### Proposal Y22: mitigation and propulsion blocks (PDFs 32–35)
His order-block family, in his drawings:
- **Order block (OB):** the last opposite candle before the move away from an important level. He
  marks the OB line at the **open** of that candle (the spec uses the full candle with 50% as key
  level; both stay, the open is added as the entry line).
- **Breaker block:** low, then a high, then a **lower low that sweeps the first low**, then a move
  that breaks the high. The zone is the up-candles that made the high. Matches spec 2.5.
- **Mitigation block (new):** the same shape, but the second low is **higher** (no sweep, a failure
  swing). Zone = the same up-candles. Often paired with SMT at the low or after an HTF level sweep.
  Several stacked mitigation blocks are used one after another as price climbs.
- **Propulsion block (new):** a candle that trades into an OB and then pushes away. Its line is at its
  open; its **mean threshold is the 50% of its body**, and price should not close back below it.
- **Unicorn:** breaker overlapping an FVG gets a ★ (confluence).
- **Stops (breaker PDF):** two choices drawn, tight (beyond the block) and wide (beyond the sweep low).
  Spec 4.1 already has both; nothing changes.
Proposal: add mitigation and propulsion blocks to the PD array list (1.2 item 2), same first-touch
rule and mean-threshold rule as OBs; unicorn = ★.

#### Proposal Y23: time levels as reference lines (PDF 39)
His lines, New York time: **18:00** (daily open), **00:00** (midnight open), **02:00 and 10:00** (H4
opens), **08:30** (news), **09:30** (NYSE open, indices). Uses: OHLC/OLHC reading of D1 and H4,
premium/discount from 00:00 and 08:30, Judas swing from 00:00, 08:30, 09:30.
Proposal: draw these opens; a long below the 00:00 open (or the 08:30 for indices) = in discount ★,
short above = in premium ★. 09:30 only for US30/NAS100.

#### Proposal Y24: early vs late entry in candle 3 (PDF 40)
His timeframe pairs, confirmed: H4→W1, H1→D1, M15→H4, M5→H1, M3→M30, M1→M15. An entry taken in the
**first half** of the HTF candle 3's time is "early" and can run the full C3. One in the **second
half** is "late": expect a smaller move in C3, the rest comes in candle 4.
Proposal: tag every signal early/late; on a late entry, the first target is capped at the C3 close and
the rest is held for C4.

#### Proposal Y25: time-based exits (PDF 41)
Candle types: expansion (big body, small wicks), reversal (long wick), consolidation (small body).
He holds the trade **until the HTF candle 3 closes**. If C3 closes as an expansion candle (close near
the extreme, small wick on the open side), he holds into C4 and exits at C4's close.
Proposal: add a time exit: close at the end of C3 unless C3 closes as an expansion candle, then at the
end of C4. It runs alongside the price targets; whichever comes first.

#### Proposal Y26: dealing range filter (PDF 42)
Dealing range = the HTF swing high to swing low of the current candle-1/2/3 leg; 50% splits premium
and discount. He takes **longs only in discount, shorts only in premium** (both "wrong side" examples
are crossed out), target the opposite extreme, at least 2R. For C3/C4 entries he uses the candle EQ
(50% of the previous candle) instead.
Proposal: long above the range 50% or short below it = blocked (warning only), target = range extreme;
OTE (7.4) already covers most of this, so this mainly adds the block.

#### Proposal Y27: ADR check for continuation (PDF 43)
ADR = average daily range (he shows 3 days; I'd use 5). Continuation is expected only if a full ADR
measured from today's low (bull) / high (bear) still reaches an **open target** (an untaken PDH/PDL or
swing). If the target is already taken or out of ADR reach, "don't expect continuation".
Proposal: target beyond today's ADR reach → no ★ and a note "target outside ADR"; inside → ★.

#### Proposal Y28: weekly profiles as context labels (PDFs 44–49)
Six weekly shapes, all from daily candles inside the week:
- **Classic expansion:** Mon/Tue makes the week's low (bull), Tue–Thu expand, Fri small.
- **Midweek reversal:** Mon–Tue run the wrong way, Wed sweeps and makes the low, Thu–Fri expand.
- **Consolidation reversal:** Mon–Wed range, Thu sweeps one side and reverses, Fri expands.
- **Intraweek reversal:** a big wrong-way move early in the week, a small pause, then a full reversal
  that closes the week at the other extreme.
- **Thursday counter:** Mon–Wed trend, Thursday reverses, Friday follows; the weekly candle is mostly wick.
- **TGIF:** week's low on Mon/Tue (bull), expansion into a key level by Thursday, weekly objective met;
  Friday retraces **20–30% of the week's range** back into it.
Proposal: label the likely profile each day (label only, no blocking). On Friday after a met weekly
objective, the TGIF retrace becomes a valid counter-trend target zone.

#### Proposal Y29: trading Asia and London with the fractal model (PDFs 36–38)
- **London reversal:** London sweeps an HTF key level, CISD, New York continues; the day forms its
  low (bull) or high (bear) in London. Killzones match spec 7.11.
- **Asia:** only when D1 has a C2 closure and C3 is expected; Asia can make the low/high of day.
  Entry on H1 (positional) or the H4→M15 model during Asia.
Proposal: allow Asia-session signals only when D1 is at C3 after a valid C2 closure; otherwise Asia
signals are alert-only (today they're simply unstarred).

#### SMT with the fractal model (PDF 50)
SMT is read **at candle 2**: one asset's C2 takes C1's high, the correlated one doesn't (single SMT).
Double SMT = it diverges on both the HTF candle and the LTF swing. Spec 7.7 (PSP) and 1.7 already cover
this; double SMT gets the A+ grade as now. No new proposal.

### Group A: candle sequence, swings, CISD, bias, stops, targets

**Candle 2, Candle 2 closure, Candle 3, Candle 4 (PDFs 13–16)**
- Two kinds of candle 2 at a sweep: a **large-wick reversal candle** (C2 pokes past C1, leaves a long
  wick, small body back inside; the move comes in C3), and a **small-wick reversal expansion candle**
  (C2 takes C1's extreme with only a small wick and then runs the other way in the same candle).
- **Trading candle 2:** when C2 is of the second kind, he enters inside C2 on the lower timeframe after
  the sweep and a CISD; C2 itself becomes the expansion.
- **Continuation vs reversal closure:** C2 closing beyond C1's extreme = continuation closure; C2
  sweeping C1's extreme and closing back inside C1's range = reversal closure. Both drawn into an HTF
  key level. Matches spec 1.7 / 7.2.
- **Candle EQ:** for an entry in C3 he uses the 50% of C2; for an entry in C4, the 50% of C3. Price
  retraces into that 50% and holds.
- **Trading candle 3:** first LTF CISD early in C3 = entry; a second CISD later in C3 = re-entry.
- **Candle 4 / swing formation:** a D1 swing low is three candles; the third closes back above the
  middle candle's range. The 4th day is the continuation day. Top-down: D1 bias → H1 structure (CISD) →
  M5 entry (OB).

#### Proposal Y30: entries inside candle 2
If C2 has swept C1's extreme and the LTF prints a CISD while C2 is still open, with the C2 wick still
small (under ~25% of its range so far), allow the entry in C2 (graded one step lower than a C3 entry,
since C2 can still turn into a large-wick candle). Otherwise wait for C3 as now.

#### Proposal Y31: candle EQ as a C3 / C4 entry level
For C3 entries, the 50% of C2 is an entry level; for C4 entries (7.2), the 50% of C3. When it lines up
with the OTE band (7.4) → ★. Spec 1.7 D's C4 rule already uses C3's 50% as the "move done" line, so
this is the same level used for the entry side.

**Relevant swings, Ideal formation, CISD, IC-CISD (PDFs 17–21)**
- **His swing point is a 3-candle swing** (a low with a higher low on each side; C3 closes back above
  C2). Ours is a 2-candle fractal plus the 2.0 ATR size rule, so ours is stricter on size, his on
  closure. No change: our size filter does the "valid separation" job.
- **Valid separation:** a relevant swing low only counts if the move after it clears the last swing
  high's range by a clear gap (his blue box). An overlapping, choppy move away = invalid separation.
  Our 2.0 ATR "move out" rule is the same idea.
- **Lookback:** relevant swings are taken from the **last 3 HTF candles** of the pair (e.g. for M5
  entries, the last 3 H1 candles).
- **Breakout vs manipulation:** a sweep with a close beyond the level and follow-through = breakout;
  a sweep that closes back inside = manipulation (the model's C2).
- **Ideal formations:** the best setups have the C2 wick sweep **and** a CISD inside an FVG/PD array,
  with C3 (or C4) the expansion.
- **CISD confirms the swing:** an HTF C2 swing is valid only if the LTF prints a CISD **before the HTF
  candle closes**. If the CISD comes late, or C2 closes with no LTF CISD, the swing is invalid.
  For C3 swings: valid when the CISD appears and C3 closes past it; invalid when price chops sideways
  around the CISD line, or C3 closes back the other way.
- **CISD vs MSS:** MSS breaks the last swing low/high; CISD is the close past the **open of the series
  of candles that made the last leg**. CISD comes earlier (closer to the turn) than MSS. Matches 1.3.
- **IC-CISD (intracandle CISD):** for an entry inside a forming HTF candle, the CISD is read on the LTF
  inside that one HTF candle; the protected swing is the low made inside that same candle.

#### Proposal Y32: CISD must happen inside the HTF candle
A C2 swing counts only if the LTF CISD prints **before C2 closes**; a C3 swing only if C3 closes beyond
the CISD line. A late or missing CISD = no setup. Today the spec only says "CISD after the sweep".

#### Proposal Y33: lookback for relevant swings = 3 HTF candles
When picking the relevant swing for a fractal-model entry, only look back over the last 3 candles of
the higher timeframe of the pair (7.12). Older swings are context, not the entry swing.

**Daily bias, Easy daily bias, Next day model, Invalidation of bias (PDFs 22–25)**
- **Draws:** PDH/PDL, PWH/PWL and swing points are the draws on liquidity. A **failure to displace**
  past one of them (wick through, no close beyond) frames a reversal.
- **Easy daily bias (one rule):** look at yesterday's candle and its 50%.
  - Price takes yesterday's high and **closes back below** it → expect a reversal (bearish).
  - Price takes yesterday's high and **closes above** it → expect continuation; the retrace should
    hold **above yesterday's 50%**.
- **Next day model:** a day that closes back inside (failure to displace) or respects a PD array tells
  you the next day's direction; a later close past yesterday's EQ, or a CISD the other way, flips it.
- **Two ways the bias is invalidated:**
  1. *Opposing setup:* price takes yesterday's high (bull bias) and forms a full reversal (CISD down)
     off it.
  2. *Invalidation of EQ:* price closes below yesterday's 50% (bull bias).
  After either, he takes "invalidation trades" the other way, down to the opposite draw.

#### Proposal Y34: yesterday's 50% as the bias line
- Bull bias holds while H1 closes stay above yesterday's 50%; a close below = bias invalidated (all
  longs that day are cancelled or alert-only).
- After an invalidation, short setups that day are allowed with the normal grade, target PDL. Mirror
  for bear bias.
- Spec 7.8 already reads relevant/failure swings on D1; this adds the intraday "is the bias still on"
  check.

**Stop losses (two PDFs), Trailing stops, Targets (PDFs 26–29)**
- **Two stop invalidations:** *full* (below the protected swing's wick) and *body* (below the body of
  the opposing candle / OB). He says each trader has to test which works for their PD array; same
  as our [PHASE 4 TEST] in 2.4 and 4.1.
- **Valid stop refinement:** a body stop is fine **only when the swing wick is small**, so both stops
  are close. When the swing has a long wick far below the body, the body stop is "not valid
  refinement": he uses the swing stop.
- **Trailing:** trail to each new **protected swing** as the LTF makes higher lows (matches our 7.13
  test). Combined with the fractal model: trail to below C2's low, then to below C3's swing on the LTF.
- **Trail or take profit:** hold when the HTF candle is still early and has room to its target; take
  profit when the HTF candle is already near its expected range (already expanded).
- **Targets:** the HTF candle-1 extreme (the swing the C2 sweep came from) is the first target; the
  next HTF swing beyond it is the second. Aligning targets: a W1/D1/H4 target that lines up with the
  LTF one is preferred.

#### Proposal Y35: body stop only when the wick is small
Allow the tighter body stop only if the gap between body stop and swing stop is under about 0.5 ×
ATR on the entry timeframe; otherwise force the swing stop. This stops the engine from picking a tight
stop that sits inside a long sweep wick.

#### Proposal Y36: first target = candle 1's opposite extreme
For fractal-model entries, TP1 = the far extreme of HTF candle 1 (bull: C1's high after the C2 low
sweep), TP2 = the next HTF swing beyond it. Fits 4.3; only replaces how TP1 is picked for this model.

**A+ entry checklist, Why continuations fail (PDFs 30–31)**
- **His 5-step checklist** (H1 → M5 example):
  1. C2 closure on the HTF (better: inside a point of interest, e.g. an H1 FVG).
  2. CISD on the LTF (better: displacement away).
  3. A new protected swing on the continuation (better: **2R available into the first target**).
  4. Entry. 5. Trade management.
  This is our spec 1.7 A + 7.1 + 7.4 almost word for word. New detail: the entry comes **after** the
  new protected swing forms on the continuation, not on the first CISD.
- **Three reasons continuations fail:**
  1. *Consolidation:* the CISD forms inside a sideways range; the "break" is just the range top.
     Fix: wait for price to leave the range, or for a sweep of the range's other side, then CISD.
  2. *Short-term target already taken:* the nearby swing high was already swept before the
     continuation entry, so there is no fresh draw. Fix: wait for a retrace and a new swing.
  3. *HTF target already taken:* the HTF draw has been reached. Avoid continuation trades after that.

#### Proposal Y37: entry only after the new protected swing, with 2R to the first target
For the fractal model: the signal fires when the LTF makes a new protected swing after the CISD (not
on the CISD itself), and only if TP1 is at least 2R away. Under 2R = no signal (today it's a grade
penalty only).

#### Proposal Y38: three continuation blockers
- CISD formed inside a consolidation (the last ~8 LTF candles inside a range under 1.5 × ATR) → wait.
- The nearest LTF draw was already taken before entry → no continuation signal.
- The HTF target (DOL) already reached today → no continuation signals in that direction.

## PDF findings (the free PDFs from his blog, read 27 Dec 2026)
The nine PDFs are mostly diagrams, so they settle *where things are anchored* more than they
add new ideas. Stored in the git-ignored `data/ttrades_pdfs/` (never pushed). Summaries below
are my own words. What changed in each proposal is marked **Tightened**.

**PDF 1, PSP.** Confirms Y1: C1 PSP, C2 PSP, and "C2 PSP + SMT" (ours takes C1's high, the
partner's C2 doesn't). Looked for only inside a closure sequence. *No change.*

**PDF 2, timeframe alignment.** Pairs listed exactly: W1→H4, D1→H1, H4→M15, H1→M5, M30→M3,
M15→M1. Top-down flow: bias candle (HTF) → CISD on the structure TF → an **order block forming**
on the entry TF (the last opposite candle broken), entry on its retest.
**Tightened Y17:** the M15→M1 pair is added to the list (M1 we already store). **Tightened Y2:**
the lower-TF trigger may be either a CISD or an order block forming; both count.

**PDF 3, protected swings.** Two cases drawn:
- *Normal:* the protected low is the **wick that swept** the previous low, confirmed once a candle
  closes above the open of the down-run (the blue CISD line).
- *SMT:* our low did **not** sweep (the partner did); our higher low becomes protected on the
  same close-through.
- If price keeps rising, the next protected swing is the low of the next run that gets closed
  through (trailing, Y5).
*Confirms Y4 exactly. No change.*

**PDF 4, projections.** Fib levels are 1, 0, −1, −2, −2.5, −4, −4.5. Anchors as drawn:
**1 = the wick extreme of the manipulation (C2's low for buys); 0 = the high (wick) of the first
candle of the opposing run** that the CISD closed through, *not* its open. A liquidity target
inside the −2/−2.5 band is the textbook case; for a large manipulation leg only −1 is used.
**Tightened Y6:** the 0 anchor is the wick high of the run's first candle (bullish), the wick
low (bearish).

**PDF 5, OTE.** Levels 0, 0.5, 0.62, 0.705, 0.79, 1, anchored on **wicks** (swing high wick →
swing low wick). The "PD array alignment" page shows old candle wicks/bodies from the leg sitting
inside 0.62–0.79. The "extra" pages show a **nested OTE**: if the first retrace stalls, a new OTE
is drawn on the smaller leg (that retrace's high → the next minor low) for a second entry.
**Tightened Y8:** anchors are wicks; 0.5 is drawn as the equilibrium line (no entries on the
wrong side of it); a nested OTE is allowed as the re-entry when the first is missed (Phase 4
measures it).

**PDF 6, AMD / Power of 3.** Bullish candle = open → low → high → close (OLHC). The drawing
puts accumulation **at the HTF candle's open**, manipulation **below the open**, distribution
above. Entry: on the lower TF, inside the manipulation box once structure shifts up.
**Tightened Y9:** a valid AMD manipulation must trade **beyond the HTF candle's open** in the
opposite direction (below the open for buys, above it for sells). This also ties Y10 (midnight
open) into the same rule.

**PDF 7, killzones** (New York time, which he labels EST; we follow New York daylight saving):
- Forex: Asia 20:00–00:00, London 02:00–05:00, NY AM 07:00–10:00, London close 10:00–12:00.
- Indices: Asia 20:00–00:00, London 02:00–05:00, NY AM 08:30–11:00, NY PM 13:30–16:00.
- **Silver Bullet: three windows**: London 03:00–04:00, NY AM 10:00–11:00, NY PM 14:00–15:00.
**Tightened Y11:** the alert labels all three Silver Bullet windows. Because killzone ★ does
not stack, only one thing changes: on **forex and gold, 14:00–15:00** would be a new ★ window.
Open question below.

**PDF 8, candle 3 closure.** Two C2 types are drawn: a **continuation closure** (C2's *body*
closes beyond C1's extreme) and a **reversal closure** (C2 only *wicks* beyond and closes back
inside). C2's wick taps the HTF key level. C3 closes beyond **C2's open** (the body edge), and
C4 is the expansion. **Equilibrium:** C4's entry is in the half of C3 nearest the expansion (above
C3's 50% for buys); the "compare" page shows that when C2 and C3 are both small, the 50% is taken
of C2 + C3 together.
**Tightened Y12:** the C4 entry zone is between C3's extreme and its 50% (or the 50% of C2+C3 when
C3 is smaller than C2); no C4 entry past that 50%.

**PDF 9, 3-step model** (35 pages, by his co-host's site; drawn, not written):
- *Failure swing:* drawn as a second low that comes back near the first and holds slightly
  higher; the first low is labelled the "extreme". A failure swing on highs is shaded as a
  target, never as resistance to sell from. *Confirms Y14.*
- *Small-wick reversal:* the day's open sits just above the relevant swing; the low **pokes
  slightly through it** (a small sweep) and the rest of the day is a big body away from it.
  **Tightened Y15:** "small wick" means the run from the open includes a small sweep of the
  relevant swing; the 0.3 × D1 ATR cap stays as the size limit.
- *Daily continuation:* yesterday swept the relevant swing and closed back; today continues.
  Invalidation is drawn as "opposing swing → closing price" (its 50%). *Confirms Y15.*
- *Activity bars:* the drawn peaks are at **03:00, 08:30 and 09:30** New York, which supports
  the London Silver Bullet hour and the 08:30 / 09:30 split in Y16/Y17.
- *Profiles (18 / 01 / 08 reversal):* drawn exactly as the video describes. The 50% line of the
  01:00 candle (close → opposing extreme) is drawn in red as the session invalidation, and the
  08:00 candle's wick forms above it. *Confirms Y16.*
- *Stacked fractals:* the 08:00 seven-hour candle's wick is the **C2 of an H1/M30 sequence**,
  and that C2 itself is built from a **C1-C2-C3 on M5/M3**, with entry on the lowest one (an FVG
  after the C3 close is drawn as the entry zone).
  **Tightened Y17:** a New York setup is graded higher when all three layers line up
  (7h profile → H1/M30 closure → M5/M3 closure). That is the existing 1.7 A alignment applied
  to the new pairs, not a new rule.

### Open question from the PDFs
- **Silver Bullet NY PM 14:00–15:00 on forex and gold:** give it a ★ (like the other killzones),
  or label only? My recommendation: **label only**. It sits outside every forex killzone, and you
  didn't mention trading the afternoon on forex.

---

## Sign-off list: every proposal from the nine videos
(Rows already include the PDF tightenings above.)

| # | Proposal | Type | Where in the spec |
|---|---|---|---|
| Y1 | PSP: different-colour close vs SMT partner on C1/C2 → ★ | New ★ | 1.7 F |
| Y2 | Refined entry: retrace into a key level, then a CISD one timeframe lower | Phase 4 entry method | 3.3 |
| Y3 | Fixed 2R target | Phase 4 target method | 1.9 / 4.2 |
| Y4 | Protected swings: *candidate* → *confirmed* by the close through; SMT and FVG as sources | Rule change | 1.10 |
| Y5 | Trail the stop to each new confirmed protected swing | Phase 4 management test | 4.3 |
| Y6 | Manipulation-leg projections (−1, −2/−2.5, −4/−4.5): ★, runner fallback, Phase 4 | New ★ + fallback | 1.9 / 4.2 |
| Y7 | Take profit a buffer before the level | Phase 4 test | 4.2 |
| Y8 | **OTE (0.62–0.79, limit at 0.705)** on the confirmation leg = primary retrace entry; ★ when a PD array overlaps | Rule change | 3.3 / 4.1 |
| Y9 | **AMD = range CRT** (Asia range or consolidation; IFVG / OTE / CISD entries) | New model | 1.5–1.7 |
| Y10 | Midnight open ★ (profile part moved to Y16) | New ★ | 1.2 / 5.1 |
| Y11 | Killzones per market (indices NY AM 08:30–11:00, NY PM, London close, Silver Bullet) | Rule change | 5.1 |
| Y12 | **Candle 3 closure** as a second CRT formation | New formation | 1.5 |
| Y13 | HTF key level required vs ★: test both | Phase 4 test | 1.5 / 1.7 F |
| Y14 | **Relevant swings / failure swings** as D1 bias + "never trade away from failure swings" | New bias input + filter | 1.2 / 1.9 |
| Y15 | Tradable day types (small-wick reversal / continuation / not tradable) | New label + filter | 1.2 |
| Y16 | **7-hour daily profile** (18 / 01 / 08 reversal) for New York setups | New ★ / filter | 1.2 / 5.1 |
| Y17 | New timeframe pairs (7h→M15, M30→M3) + trade the stronger asset | Rule change | 1.7 A / B |
| Y18 | FVG: a body close past the CE ends its use as key level / booster / entry (video 10) | Rule change | 2.4 |
| Y19 | IFVG: tradable on any retest until invalidated; first retest ★ (video 10) | Rule change + Phase 4 test | 2.4 |
| Y20 | Volume imbalances and gaps as PD arrays (video 10) | New PD array | 2.4 / 1.7 F |
| Y21 | **New York-aligned D1 (18:00) and H4 (18/22/02/06/10/14) candles**, weekly from Sun 18:00 | Data change (do first) | 1.7 / Phase 1 |
| Y22 | Mitigation and propulsion blocks as PD arrays; unicorn (breaker + FVG) ★ | New PD arrays | 2.3 / 2.5 |
| Y23 | Time-level opens (18:00, 00:00, 02:00, 08:30, 09:30, 10:00): discount/premium ★ | New ★ | 1.7 F / 7.10 |
| Y24 | Early vs late entry in candle 3; late entry caps TP1 at the C3 close | New tag + target rule | 7.12 / 4.3 |
| Y25 | Time exit at the C3 close, or the C4 close if C3 is an expansion candle | New exit | 4.3 |
| Y26 | Dealing range: long only in discount, short only in premium | New filter (warning) | 1.9 / 7.4 |
| Y27 | ADR reach check for continuation targets | New ★ / note | 1.9 |
| Y28 | Six weekly profiles as labels; TGIF Friday retrace 20–30% of the week | New label | 7.9 |
| Y29 | Asia signals only when D1 is at C3 after a C2 closure; London reversal | Rule change | 7.11 |
| Y30 | Entry inside candle 2 (small-wick C2 + LTF CISD), graded one step lower | New entry | 1.7 A |
| Y31 | Candle EQ (50% of C2 for C3 entries, of C3 for C4 entries) as entry level | New entry level | 7.2 / 7.4 |
| Y32 | The LTF CISD must print before the HTF candle closes | Rule change | 1.7 A |
| Y33 | Relevant swing lookback = last 3 HTF candles | Rule change | 7.8 / 7.12 |
| Y34 | Yesterday's 50% as the intraday bias line; invalidation trades after it breaks | New filter | 7.8 |
| Y35 | Body stop allowed only when it's within 0.5 ATR of the swing stop | Rule change | 4.1 |
| Y36 | Fractal-model TP1 = candle 1's far extreme, TP2 = next HTF swing | Target rule | 4.3 |
| Y37 | Entry after the new protected swing, and only with ≥ 2R to TP1 | Rule change | 1.7 A / 4.3 |
| Y38 | Three continuation blockers (consolidation, draw already taken, HTF target reached) | New filters | 1.7 |

Y1–Y17 were signed off on 27 Dec 2026 and are spec Section 7. Y18–Y20 were signed off on 28 Dec 2026
as part of his FVG model, which replaced spec 2.4.
Y21–Y38 (blog PDF sweep, round 2) were signed off on 28 Dec 2026 and are spec Section 8. Y21 was
changed the same day at your request: the engine reads Deriv's own candles (as on MT5); New York
candles are only a Phase 4 comparison.

Everything marked "Phase 4" is tested, not assumed. The detectors are built in Phase 2 steps
4 (structure, Y4), 7 (liquidity, Y14), 8 (sessions, OTE, profiles: Y8, Y10, Y11, Y16) and 9
(CRT, AMD, SMT, PSP, projections: Y1, Y6, Y9, Y12, Y17).
