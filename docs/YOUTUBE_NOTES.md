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
