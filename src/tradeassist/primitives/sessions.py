"""Phase 2 step 8: sessions and killzones, time-level opens, time candles, the 7-hour daily profile,
premium / discount and OTE, dealing range, yesterday's 50% bias line
(spec 5.1, 7.4, 7.10, 7.11, 7.12, 8.3, 8.5).

All clock times are New York time (daylight saving handled by the time zone); candles stay Deriv's (8.1).

* Killzones (7.11): windows per market. A candle is in a window if it OPENS inside it. At most one
  ★ window per candle (the most specific: Silver Bullet first). Window highs / lows are liquidity
  levels (1.9) via `killzone_levels`.
* Time-level opens (8.3, 7.10): 18:00, 00:00 (midnight open), 02:00, 08:30, 10:00, and 09:30 for
  indices. The price is the open of the candle that opens at that minute (M1 used when the chart's
  candles don't open there). A line lasts until the New York day ends (17:00).
* Time candles (7.12): M3 and M30 built from M1; 7-hour candles at 18:00, 01:00, 08:00 built from H1.
* Daily profile (7.10), labelled with the 18:00 and 01:00 candles once the 01:00 candle closes (08:00):
  - 18 reversal (bull): the 18:00 candle holds the low, the 01:00 candle closes above the 18:00
    candle's body (est.).
  - 01 reversal (bull): the 01:00 candle trades below the 18:00 low and closes up, above the 18:00
    candle's 50% (est.).
  - Invalidation line = 50% of the 01:00 candle (close to its low for bull); New York's low
    (08:00-15:00) must stay above it.
  - 08 reversal (bull), labelled at 15:00: neither earlier candle qualified, the 08:00 candle makes
    the day's low and closes up, above the 01:00 close (est.).
  - Bear profiles mirror. Otherwise "no profile".
* OTE (7.4): leg from the anchor wick to the move's extreme; it follows new extremes and is fixed once
  a candle closes beyond the low (bull) of the candle that made the extreme (est.). Levels counted
  from the extreme: 0, 0.5, 0.62, 0.705, 0.79, 1. Zone = 0.62-0.79. The leg ends when the anchor is
  closed through (stop side) or price makes a new extreme before reaching the zone.
* Dealing range (8.5): the latest known swing high and swing low; above the 50% = premium, below =
  discount. The C1-C3 leg version is wired in step 9.
* Bias line (8.5): yesterday's 50% (Deriv D1, Sunday merged into Monday), with the first H1 close
  above and below it each day. Which side the bias needs is decided in step 9.

ATR: none of the rules here needs a tolerance, so none uses ATR.
No lookahead: every row has `known_at` (the candle opening when it became known) and `known_pos`.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..data.ny_candles import ny_trading_day
from .liquidity import session_levels, trading_days

NY = "America/New_York"
INDICES = ("US30", "NAS100", "US500")
OTE_LEVELS = (0.0, 0.5, 0.62, 0.705, 0.79, 1.0)
_M = 60


def is_index(symbol: str) -> bool:
    return symbol.upper() in INDICES


def killzone_windows(symbol: str) -> dict[str, tuple[int, int, bool]]:
    """{name: (start, end, star)} in New York minutes; ordered most specific first."""
    common = {"silver bullet": (10 * _M, 11 * _M, True), "london": (2 * _M, 5 * _M, True)}
    if is_index(symbol):
        own = {"ny am": (8 * _M + 30, 11 * _M, True), "ny pm": (13 * _M + 30, 16 * _M, True)}
    else:
        own = {"ny am": (7 * _M, 10 * _M, True), "london close": (10 * _M, 12 * _M, True)}
    labels = {"london silver bullet": (3 * _M, 4 * _M, False), "pm silver bullet": (14 * _M, 15 * _M, False),
              "asia": (20 * _M, 24 * _M, False)}
    return {**common, **own, **labels}


def _ny_minutes(index: pd.DatetimeIndex) -> np.ndarray:
    ny = index.tz_convert(NY)
    return np.asarray(ny.hour * 60 + ny.minute)


def killzones(index: pd.DatetimeIndex, symbol: str) -> pd.DataFrame:
    """Per candle: `killzone` = the one ★ window it opens in ('' if none); `windows` = every window."""
    mins = _ny_minutes(index)
    star = np.full(len(index), "", dtype=object)
    every = [[] for _ in range(len(index))]
    for name, (a, b, st) in killzone_windows(symbol).items():
        inside = np.flatnonzero((mins >= a) & (mins < b))
        for i in inside:
            every[i].append(name)
            if st and not star[i]:
                star[i] = name
    return pd.DataFrame({"killzone": star, "windows": [", ".join(w) for w in every]}, index=index)


def killzone_levels(df: pd.DataFrame, symbol: str) -> pd.DataFrame:
    """High / low of each ★ killzone window and Asia, as liquidity levels (1.9)."""
    wins = {k: (a, b) for k, (a, b, st) in killzone_windows(symbol).items() if st or k == "asia"}
    return session_levels(df, wins)


# ---- time-level opens ---------------------------------------------------------------------------

def open_times(symbol: str) -> dict[str, int]:
    t = {"18:00 open": 18 * _M, "midnight open": 0, "02:00 open": 2 * _M, "08:30 open": 8 * _M + 30,
         "10:00 open": 10 * _M}
    if is_index(symbol):
        t["09:30 open"] = 9 * _M + 30
    return t


def time_opens(df: pd.DataFrame, symbol: str, m1: pd.DataFrame | None = None) -> pd.DataFrame:
    """One row per open per New York day: kind, price, time (the moment), known_at, known_pos, end."""
    src = df
    rows = []
    for kind, minute in open_times(symbol).items():
        for source in (df, m1):
            if source is None or source.empty:
                continue
            hit = np.flatnonzero(_ny_minutes(source.index) == minute)
            if len(hit) or source is m1:
                src = source
                break
        else:
            continue
        for i in hit:
            t = src.index[i]
            kp = int(df.index.searchsorted(t))
            if kp >= len(df):
                continue
            day = ny_trading_day(pd.DatetimeIndex([t]))[0]
            end = (day + pd.Timedelta(hours=17)).tz_localize(NY).tz_convert("UTC")
            rows.append([kind, float(src.open.iat[i]), t, df.index[kp], kp, end])
    out = pd.DataFrame(rows, columns=["kind", "price", "time", "known_at", "known_pos", "end"])
    for c in ("time", "known_at", "end"):
        out[c] = pd.to_datetime(out[c], utc=True)
    out.index = pd.DatetimeIndex(out.known_at, name="known")
    return out.sort_index(kind="stable")


def opens_state(opens: pd.DataFrame, at: pd.Timestamp) -> pd.DataFrame:
    """The opens of the current New York day known at `at` (one per kind)."""
    o = opens[(opens.known_at <= at) & (opens.end > at)]
    return o.drop_duplicates("kind", keep="last")


# ---- time candles ------------------------------------------------------------------------------

def _agg(df: pd.DataFrame, key) -> pd.DataFrame:
    g = df.groupby(key)
    out = pd.DataFrame({"open": g.open.first(), "high": g.high.max(), "low": g.low.min(),
                        "close": g.close.last()})
    if "tick_volume" in df:
        out["tick_volume"] = g.tick_volume.sum()
    out.index.name = "time"
    return out


def resample_minutes(m1: pd.DataFrame, minutes: int) -> pd.DataFrame:
    """M3 / M30 candles from M1 (UTC-aligned, like MT5)."""
    key = m1.index.floor(f"{minutes}min")
    return _agg(m1, key)


SEVEN_H = {18: "18", 1: "01", 8: "08"}


def seven_hour(h1: pd.DataFrame) -> pd.DataFrame:
    """7-hour candles at 18:00, 01:00 and 08:00 New York, from H1. Columns add `block` and `day`
    (New York trading date). Hours 15:00-18:00 belong to no candle."""
    ny = h1.index.tz_convert(NY).tz_localize(None)
    h = np.asarray(ny.hour)
    start_h = np.select([h >= 18, h < 1, h < 8, h < 15], [18, 18, 1, 8], -1)
    keep = start_h >= 0
    base = ny.normalize() - pd.to_timedelta(np.where(h < 1, 1, 0), unit="D")
    start = (base + pd.to_timedelta(start_h, unit="h"))[keep]
    key = start.tz_localize(NY, nonexistent="shift_forward", ambiguous=True).tz_convert("UTC")
    out = _agg(h1[keep], key)
    sny = out.index.tz_convert(NY)
    out["block"] = [SEVEN_H[x] for x in sny.hour]
    out["day"] = ny_trading_day(out.index)
    out["end"] = out.index + pd.Timedelta(hours=7)
    return out


def daily_profile(c7: pd.DataFrame, df: pd.DataFrame) -> pd.DataFrame:
    """One row per New York day: profile, direction, known_at, line (session invalidation),
    invalidated_at. `df` = the chart candles used for known_at and invalidation."""
    rows = []
    lo_, hi_ = df.low.to_numpy(float), df.high.to_numpy(float)
    for day, g in c7.groupby("day"):
        b = {r.block: r for r in g.itertuples()}
        if "18" not in b or "01" not in b:
            continue
        a, l = b["18"], b["01"]
        mid18 = (a.high + a.low) / 2
        bull18 = a.low < l.low and l.close > max(a.open, a.close)
        bear18 = a.high > l.high and l.close < min(a.open, a.close)
        bull01 = l.low < a.low and l.close > l.open and l.close > mid18
        bear01 = l.high > a.high and l.close < l.open and l.close < mid18
        hits = [(n, d) for n, d, ok in (("18 reversal", 1, bull18), ("18 reversal", -1, bear18),
                                        ("01 reversal", 1, bull01), ("01 reversal", -1, bear01)) if ok]
        t08 = l.Index + pd.Timedelta(hours=7)
        end = t08 + pd.Timedelta(hours=7)
        name, d, known, line, inv = "no profile", 0, t08, np.nan, pd.NaT
        if len(hits) == 1:
            name, d = hits[0]
            line = (l.close + (l.low if d == 1 else l.high)) / 2
            a_, b_ = df.index.searchsorted(t08), df.index.searchsorted(end)
            seg = lo_[a_:b_] < line if d == 1 else hi_[a_:b_] > line
            bad = np.flatnonzero(seg)
            inv = df.index[a_ + bad[0]] if len(bad) else pd.NaT
        elif not hits and "08" in b:
            n8 = b["08"]
            if n8.low < min(a.low, l.low) and n8.close > n8.open and n8.close > l.close:
                name, d, known = "08 reversal", 1, end
            elif n8.high > max(a.high, l.high) and n8.close < n8.open and n8.close < l.close:
                name, d, known = "08 reversal", -1, end
        kp = int(df.index.searchsorted(known))
        if kp >= len(df):
            continue
        rows.append([day, name, d, df.index[kp], kp, line, inv])
    out = pd.DataFrame(rows, columns=["day", "profile", "direction", "known_at", "known_pos", "line",
                                      "invalidated_at"])
    for c in ("known_at", "invalidated_at"):
        out[c] = pd.to_datetime(out[c], utc=True)
    return out.set_index("day")


# ---- OTE and premium / discount ----------------------------------------------------------------

def fib_price(anchor: float, extreme: float, r: float) -> float:
    """Price at retrace `r`, counted from the extreme (0) back to the anchor (1)."""
    return extreme - r * (extreme - anchor)


def ote_leg(df: pd.DataFrame, anchor_pos: int, direction: int, start_pos: int | None = None,
            max_len: int = 500) -> dict | None:
    """Track one OTE leg from the anchor wick at `anchor_pos` (a low for a bull leg).
    Returns anchor, extreme, extreme_time, fixed_at / fixed_pos, levels {ratio: price}, and the first
    times price reached the zone (0.62), 0.705, 0.79, plus ended_at / end_reason."""
    o, h, l, c = (df[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    n = len(df)
    up = direction == 1
    anchor = l[anchor_pos] if up else h[anchor_pos]
    i = anchor_pos + 1 if start_pos is None else start_pos
    if i >= n:
        return None
    ep = i
    for j in range(i, min(n, anchor_pos + max_len)):
        if (h[j] >= h[ep]) if up else (l[j] <= l[ep]):
            ep = j
        if (c[j] < anchor) if up else (c[j] > anchor):
            return None                                   # anchor broken before the leg was fixed
        if j > ep and ((c[j] < l[ep]) if up else (c[j] > h[ep])):
            fixed = j
            break
    else:
        return None
    ext = h[ep] if up else l[ep]
    lv = {r: fib_price(anchor, ext, r) for r in OTE_LEVELS}
    out = {"direction": direction, "anchor": anchor, "anchor_time": df.index[anchor_pos],
           "extreme": ext, "extreme_time": df.index[ep], "fixed_at": df.index[fixed], "fixed_pos": fixed,
           "levels": lv, "zone_at": pd.NaT, "ote_705_at": pd.NaT, "ote_79_at": pd.NaT,
           "ended_at": pd.NaT, "end_reason": ""}
    for j in range(fixed, min(n, fixed + max_len)):
        reach = l[j] if up else h[j]
        for r, key in ((0.62, "zone_at"), (0.705, "ote_705_at"), (0.79, "ote_79_at")):
            if pd.isna(out[key]) and ((reach <= lv[r]) if up else (reach >= lv[r])):
                out[key] = df.index[j]
        if (c[j] < anchor) if up else (c[j] > anchor):
            out["ended_at"], out["end_reason"] = df.index[j], "anchor broken"
            break
        if j > fixed and pd.isna(out["zone_at"]) and ((h[j] > ext) if up else (l[j] < ext)):
            out["ended_at"], out["end_reason"] = df.index[j], "new extreme first"
            break
    return out


def premium_discount(price: float, high: float, low: float) -> float:
    """Position in the range: 0 = low, 0.5 = equilibrium, 1 = high (> 0.5 premium, < 0.5 discount)."""
    return (price - low) / (high - low) if high > low else np.nan


def dealing_range(index: pd.DatetimeIndex, sw: pd.DataFrame) -> pd.DataFrame:
    """Per candle of `index`: the latest swing high and low known by then (swings from step 1, possibly
    from a higher timeframe), and the 50% between them."""
    out = pd.DataFrame(index=index)
    for kind in ("high", "low"):
        s = sw[sw.kind == kind]
        known = pd.Series(s.price.to_numpy(float), index=pd.DatetimeIndex(s.known_at)).sort_index()
        known = known[~known.index.duplicated(keep="last")]
        out[kind] = known.reindex(index.union(known.index)).ffill().reindex(index).to_numpy()
    out["equilibrium"] = (out.high + out.low) / 2
    return out


# ---- yesterday's 50% bias line ------------------------------------------------------------------

def bias_line(h1: pd.DataFrame, d1: pd.DataFrame) -> pd.DataFrame:
    """Per trading day: level = yesterday's 50% ((H + L) / 2), known_at, and the first H1 candle that
    closed above / below it that day (its open time; known once it closes, an hour later)."""
    days = trading_days(d1)
    c = h1.close.to_numpy(float)
    rows = []
    for k in range(1, len(days)):
        prev, d = days.iloc[k - 1], days.iloc[k]
        level = (prev.high + prev.low) / 2
        a = int(h1.index.searchsorted(d.start))
        b = int(h1.index.searchsorted(d.end)) if pd.notna(d.end) else len(h1)
        if a >= len(h1) or a >= b:
            continue
        seg = c[a:b]
        up, dn = np.flatnonzero(seg > level), np.flatnonzero(seg < level)
        rows.append([days.index[k], level, h1.index[a], a,
                     h1.index[a + up[0]] if len(up) else pd.NaT, h1.index[a + dn[0]] if len(dn) else pd.NaT,
                     d.end])
    out = pd.DataFrame(rows, columns=["day", "level", "known_at", "known_pos", "first_close_above",
                                      "first_close_below", "end"])
    for col in ("known_at", "first_close_above", "first_close_below", "end"):
        out[col] = pd.to_datetime(out[col], utc=True)
    return out.set_index("day")
