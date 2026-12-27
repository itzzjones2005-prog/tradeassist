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
