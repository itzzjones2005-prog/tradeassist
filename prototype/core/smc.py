"""Smart Money Concepts: swings, BOS/CHoCH, fair value gaps, order blocks, liquidity, premium/discount."""
from dataclasses import dataclass, field
import numpy as np
import pandas as pd


@dataclass
class Structure:
    trend: str = "range"                 # bullish | bearish | range
    last_event: str = ""                 # e.g. "BOS bullish", "CHoCH bearish"
    last_event_time: object = None
    swing_high: float = np.nan
    swing_low: float = np.nan
    events: list = field(default_factory=list)


def swings(df, length=5):
    """Mark confirmed swing highs/lows (fractal with `length` bars each side)."""
    h, l = df["high"].values, df["low"].values
    n = len(df)
    sh = np.full(n, np.nan)
    sl = np.full(n, np.nan)
    for i in range(length, n - length):
        win_h = h[i - length:i + length + 1]
        win_l = l[i - length:i + length + 1]
        if h[i] == win_h.max():
            sh[i] = h[i]
        if l[i] == win_l.min():
            sl[i] = l[i]
    return pd.Series(sh, df.index), pd.Series(sl, df.index)


def market_structure(df, length=5):
    """Walk the candles; a close beyond the last swing is BOS (with trend) or CHoCH (against)."""
    sh, sl = swings(df, length)
    st = Structure()
    last_h = last_l = np.nan
    broken_h = broken_l = True
    closes = df["close"].values
    for i in range(len(df)):
        # a swing is only known `length` bars after it forms
        j = i - length
        if j >= 0:
            if not np.isnan(sh.iloc[j]):
                last_h, broken_h = sh.iloc[j], False
            if not np.isnan(sl.iloc[j]):
                last_l, broken_l = sl.iloc[j], False
        c = closes[i]
        if not broken_h and not np.isnan(last_h) and c > last_h:
            kind = "BOS" if st.trend == "bullish" else "CHoCH"
            st.trend, broken_h = "bullish", True
            st.events.append((df.index[i], f"{kind} bullish", last_h))
        elif not broken_l and not np.isnan(last_l) and c < last_l:
            kind = "BOS" if st.trend == "bearish" else "CHoCH"
            st.trend, broken_l = "bearish", True
            st.events.append((df.index[i], f"{kind} bearish", last_l))
    if st.events:
        st.last_event_time, st.last_event, _ = st.events[-1]
    st.swing_high, st.swing_low = last_h, last_l
    return st


def fair_value_gaps(df, lookback=100):
    """Unfilled 3-candle imbalances. Returns list of dicts, newest last."""
    out = []
    h, l = df["high"].values, df["low"].values
    start = max(2, len(df) - lookback)
    for i in range(start, len(df)):
        if l[i] > h[i - 2]:
            gap = {"type": "bullish", "top": l[i], "bottom": h[i - 2], "time": df.index[i - 1]}
            if df["low"].iloc[i + 1:].min() > gap["bottom"] if i + 1 < len(df) else True:
                out.append(gap)
        elif h[i] < l[i - 2]:
            gap = {"type": "bearish", "top": l[i - 2], "bottom": h[i], "time": df.index[i - 1]}
            if df["high"].iloc[i + 1:].max() < gap["top"] if i + 1 < len(df) else True:
                out.append(gap)
    return out


def order_blocks(df, structure, lookback=30):
    """Last opposite candle before each structure break, kept if not yet mitigated."""
    obs = []
    for t, label, _lvl in structure.events[-6:]:
        i = df.index.get_loc(t)
        window = df.iloc[max(0, i - lookback):i]
        bullish = "bullish" in label
        opp = window[window["close"] < window["open"]] if bullish else window[window["close"] > window["open"]]
        if opp.empty:
            continue
        c = opp.iloc[-1]
        ob = {"type": "bullish" if bullish else "bearish", "top": c["high"],
              "bottom": c["low"], "time": opp.index[-1], "from": label}
        after = df.loc[t:].iloc[1:]
        mitigated = (after["low"] < ob["bottom"]).any() if bullish else (after["high"] > ob["top"]).any()
        if not mitigated:
            obs.append(ob)
    return obs


def liquidity(df, length=5, tol_atr=0.1, atr_val=None):
    """Equal highs/lows (resting liquidity) among recent swings."""
    sh, sl = swings(df, length)
    tol = (atr_val or (df["high"] - df["low"]).mean()) * tol_atr
    def equal(levels):
        lv = levels.dropna().values[-10:]
        pools = []
        for a in range(len(lv)):
            for b in range(a + 1, len(lv)):
                if abs(lv[a] - lv[b]) <= tol:
                    pools.append(round(float((lv[a] + lv[b]) / 2), 5))
        return sorted(set(pools))
    return {"equal_highs": equal(sh), "equal_lows": equal(sl)}


def premium_discount(price, st):
    """Position inside the current dealing range: <50% discount, >50% premium."""
    if np.isnan(st.swing_high) or np.isnan(st.swing_low) or st.swing_high <= st.swing_low:
        return None
    if not st.swing_low <= price <= st.swing_high:
        return None  # outside the range: price is expanding, not retracing
    return (price - st.swing_low) / (st.swing_high - st.swing_low)
