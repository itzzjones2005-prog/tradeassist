"""Liquidity levels and daily context (spec 1.9, 1.7 F, 7.8, 7.9, 8.6 ADR, 8.7).

Levels (each a row: side 'high'/'low', price, when it became known, when it was taken):
* Previous day / week / month highs and lows (PDH/PDL, PWH/PWL, PMH/PML). Days are Deriv's D1
  candles with the short Sunday candle merged into Monday (so Monday's previous day is Friday).
  Weeks are Deriv's W1 candles; months are calendar months of those days.
* Session highs and lows in New York time: Asia 20:00-00:00, London 02:00-05:00, New York
  07:00-10:00 (daylight saving handled). Known once the session's last candle has closed.
* Equal highs / lows: two or more raw swing points (2-candle fractals) within `tol_atr` x ATR(14)
  of each other, with no candle in between going higher (lower). The level is the higher (lower) of
  the two. Later swings within the tolerance that don't exceed it add to `count` (a list of when
  each touch became known; `liquidity_state` gives `count_so_far`).
* Untaken: a level counts while untaken. `taken_at` = the first candle after it was known that trades
  beyond it (high above a high level, low below a low level).
* Round (psychological) levels: `round_levels` / `near_round`, by market (1.7 F).

Daily context (one row per trading day, known once the day has closed):
* D1 swings: 3-day swing points on the trading days (the middle day's low below both neighbours).
* Failure swing (7.8): a daily low L2 within 0.25 x D1 ATR above an earlier low L1, after price moved
  at least 1 x D1 ATR away from L1, with nothing trading below L1 in between. Highs mirror.
* Relevant swing (7.8): an untaken D1 swing from the last 30 days that is not a failure swing.
* Valid manipulation (7.8): a day that trades below a relevant low and closes back above it, whose
  own low is not just a failure swing (within 0.25 x D1 ATR above) to another daily low on the left.
  Highs mirror. The SMT exception needs the partner market and is applied in step 9.
* Day type (7.9): small-wick reversal (the day trades through a relevant swing within 0.3 x D1 ATR of
  its open and closes the other way), continuation (after a valid manipulation, today stays beyond
  yesterday's 50% measured from its close to its opposing extreme), else not tradable.
* ADR (8.6): the average range of the previous 5 days, known at the day's open.
* Weekly profile (8.7): label only, from the days of the week so far (see `weekly_profile`):
  classic expansion (low Mon/Tue, high Wed or later), midweek reversal (Mon-Tue wrong way, low on
  Wed), intraweek reversal (big wrong-way move, low on Tue, closes at the other extreme),
  consolidation reversal (Mon-Wed range at most half the week, Thu sweeps it and the week closes
  beyond the other side), Thursday counter (Mon-Wed trend, Thu reverses, small body, closes
  mid-range), TGIF (low Mon/Tue, high Thu, Friday retraces 20-35% of the range). Bear mirrors.

ATR here is only a tolerance ("how close is close"), so the same rule works on every market and
timeframe. D1 ATR is the 14-day average range up to the previous day.

No lookahead: every row has `known_at` / `known_pos`; use `liquidity_state(levels, at)`.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .indicators import atr as _atr
from .swings import fractals

NY = "America/New_York"
SESSIONS = {"asia": (20 * 60, 24 * 60), "london": (2 * 60, 5 * 60), "ny": (7 * 60, 10 * 60)}
LEVEL_COLUMNS = ["kind", "side", "price", "start", "known_at", "known_pos", "taken_at", "count"]


@dataclass(frozen=True)
class LiquiditySettings:
    eq_tol_atr: float = 0.1          # equal highs / lows: within this x ATR(14)
    eq_max_gap: int = 500            # candles between two equal swings
    fail_tol_atr: float = 0.25       # failure swing: L2 within this x D1 ATR of L1
    fail_away_atr: float = 1.0       # ...after moving this x D1 ATR away from L1
    relevant_days: int = 30          # relevant swings: from the last 30 days
    swr_run_atr: float = 0.3         # small-wick reversal: run from the open at most this x D1 ATR
    adr_days: int = 5
    d1_swing_side: int = 1           # D1 swings: 3-day swing points (1 day each side)


def _first_beyond(arr: np.ndarray, start: int, price: float, above: bool, step: int = 4096) -> int:
    n = len(arr)
    j = start
    while j < n:
        seg = arr[j:min(n, j + step)]
        hit = np.flatnonzero(seg > price if above else seg < price)
        if len(hit):
            return j + int(hit[0])
        j += step
    return -1


def _frame(rows, df):
    out = pd.DataFrame(rows, columns=LEVEL_COLUMNS)
    for col in ("start", "known_at", "taken_at"):
        out[col] = pd.to_datetime(out[col], utc=True)
    out.index = pd.DatetimeIndex(out.known_at, name="time")
    return out.sort_index(kind="stable")


def _taken(df, known_pos, price, side):
    arr = df.high.to_numpy(float) if side == "high" else df.low.to_numpy(float)
    t = _first_beyond(arr, known_pos, price, side == "high")
    return df.index[t] if t >= 0 else pd.NaT


# ---- periods -----------------------------------------------------------------------------------

def trading_days(d1: pd.DataFrame) -> pd.DataFrame:
    """Deriv D1 candles with the Sunday candle merged into Monday. Index = the day's date (00:00 UTC);
    `start` = when the day's first candle opened, `end` = when the next day starts."""
    lab = d1.index.normalize()
    sunday = np.asarray(d1.index.day_of_week == 6)
    lab = lab + pd.to_timedelta(np.where(sunday, 1, 0), unit="D")
    g = d1.assign(start=d1.index).groupby(lab)
    days = pd.DataFrame({"open": g.open.first(), "high": g.high.max(), "low": g.low.min(),
                         "close": g.close.last(), "start": g.start.first()})
    days.index.name = "day"
    days["end"] = days.start.shift(-1)
    return days


def period_levels(df: pd.DataFrame, d1: pd.DataFrame, w1: pd.DataFrame) -> pd.DataFrame:
    """PDH/PDL, PWH/PWL, PMH/PML as levels on the candles of `df`."""
    days = trading_days(d1)
    weeks = w1[["high", "low"]].assign(start=w1.index, end=list(w1.index[1:]) + [pd.NaT])
    m = days.assign(month=days.index.tz_localize(None).to_period("M"))
    months = m.groupby("month").agg(high=("high", "max"), low=("low", "min"), start=("start", "first"))
    months["end"] = months.start.shift(-1)
    rows = []
    for (hk, lk), per in ((("PDH", "PDL"), days), (("PWH", "PWL"), weeks), (("PMH", "PML"), months)):
        for r in per.itertuples(index=False):
            if pd.isna(r.end):
                continue
            kp = int(df.index.searchsorted(r.end))
            if kp >= len(df):
                continue
            for kind, side, price in ((hk, "high", r.high), (lk, "low", r.low)):
                rows.append([kind, side, float(price), r.start, df.index[kp], kp, _taken(df, kp, price, side), 1])
    return _frame(rows, df)


def session_levels(df: pd.DataFrame, sessions: dict | None = None) -> pd.DataFrame:
    """Asia / London / New York session highs and lows (New York time). Intraday candles only.
    `sessions` = {name: (start, end) in New York minutes}; the killzones (step 8) pass their own."""
    ny = df.index.tz_convert(NY)
    mins = np.asarray(ny.hour * 60 + ny.minute)
    date = np.asarray(ny.normalize().tz_localize(None))
    h, l = df.high.to_numpy(float), df.low.to_numpy(float)
    rows = []
    for name, (a, b) in (SESSIONS if sessions is None else sessions).items():
        inside = (mins >= a) & (mins < b)
        pos = np.flatnonzero(inside)
        if not len(pos):
            continue
        split = np.flatnonzero((np.diff(pos) > 1) | (date[pos[1:]] != date[pos[:-1]])) + 1
        for grp in np.split(pos, split):
            kp = int(grp[-1]) + 1
            if kp >= len(df):
                continue
            hi, lo = h[grp].max(), l[grp].min()
            for side, price in (("high", hi), ("low", lo)):
                rows.append([f"{name} {side}", side, float(price), df.index[grp[0]], df.index[kp], kp,
                             _taken(df, kp, price, side), 1])
    return _frame(rows, df)


# ---- equal highs / lows -------------------------------------------------------------------------

def equal_levels(df: pd.DataFrame, settings: LiquiditySettings = LiquiditySettings(),
                 atr: pd.Series | None = None) -> pd.DataFrame:
    s = settings
    a = (_atr(df) if atr is None else atr).to_numpy(float)
    h, l = df.high.to_numpy(float), df.low.to_numpy(float)
    fr = fractals(df)
    pos = df.index.get_indexer(fr.index)
    rows = []
    for side in ("high", "low"):
        hi = side == "high"
        ext = h if hi else l
        sel = np.flatnonzero(fr.kind.to_numpy() == side)
        order = sel[np.argsort(fr.known_pos.to_numpy()[sel], kind="stable")]
        cands = []                       # dicts: level, first, last, members (known positions), known
        for r in order:
            p, x, kp = int(pos[r]), float(fr.price.iat[r]), int(fr.known_pos.iat[r])
            if not np.isfinite(a[p]):
                continue
            tol = s.eq_tol_atr * a[p]
            hit = None
            for cd in reversed(cands):
                if p - cd["last"] > s.eq_max_gap or abs(x - cd["level"]) > tol:
                    continue
                top = max(cd["level"], x) if hi else min(cd["level"], x)
                between = ext[cd["last"] + 1:p]
                if len(between) and ((between.max() > top) if hi else (between.min() < top)):
                    continue                              # something went beyond in between: taken
                if cd["known"] >= 0 and ((x > cd["level"]) if hi else (x < cd["level"])):
                    continue                              # beyond an equal level: that takes it
                hit = cd
                break
            if hit is None:
                cands.append({"level": x, "first": p, "last": p, "members": [kp], "known": -1})
                continue
            if hit["known"] < 0:
                hit["level"], hit["known"] = (max(hit["level"], x) if hi else min(hit["level"], x)), kp
            hit["last"] = p
            hit["members"].append(kp)
        for cd in cands:
            if cd["known"] < 0:
                continue
            kp = cd["known"]
            taken = _taken(df, kp, cd["level"], side)
            tpos = df.index.get_loc(taken) if pd.notna(taken) else len(df)
            members = [df.index[m] for m in cd["members"] if m < tpos]
            rows.append(["EQH" if hi else "EQL", side, cd["level"], df.index[cd["first"]], df.index[kp], kp,
                         taken, members])
    return _frame(rows, df)


# ---- round numbers ------------------------------------------------------------------------------

def round_step(symbol: str) -> tuple[float, float]:
    """(step, major step) of round levels for a market (1.7 F; XAG and DXY are estimates)."""
    s = symbol.upper()
    if s.startswith("XAU"):
        return 10.0, 50.0
    if s.startswith("XAG") or s.startswith("DXY") or "JPY" in s:
        return 0.5, 1.0
    if s.startswith(("NAS", "US30", "US500", "SPX", "GER", "UK100")):
        return 100.0, 500.0
    return 0.005, 0.01


def round_levels(symbol: str, lo: float, hi: float) -> pd.DataFrame:
    step, major = round_step(symbol)
    k0, k1 = int(np.floor(lo / step)), int(np.ceil(hi / step))
    prices = np.round(np.arange(k0, k1 + 1) * step, 6)
    is_major = np.isclose(np.mod(prices + major / 2, major) - major / 2, 0, atol=step / 100)
    return pd.DataFrame({"price": prices, "major": is_major})


def near_round(price: float, symbol: str, tol: float) -> tuple[float, bool] | None:
    """The round level within `tol` of `price` (and whether it is major), or None."""
    step, major = round_step(symbol)
    lvl = round(price / step) * step
    if abs(price - lvl) > tol:
        return None
    return float(round(lvl, 6)), bool(abs(round(lvl / major) * major - lvl) < step / 100)


# ---- daily context ------------------------------------------------------------------------------

def daily_context(d1: pd.DataFrame, settings: LiquiditySettings = LiquiditySettings()) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(days, swings). days: one row per trading day with atr, adr, manipulation, day type, weekly
    profile so far. swings: D1 swings with failure flags and when they were taken."""
    s = settings
    days = trading_days(d1)
    n = len(days)
    o, h, l, c = (days[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    a_all = _atr(days).to_numpy(float)
    a = np.r_[np.nan, a_all[:-1]]                     # up to the previous day
    rng = h - l
    adr = pd.Series(rng).shift(1).rolling(s.adr_days, min_periods=s.adr_days).mean().to_numpy()

    fr = fractals(days, s.d1_swing_side, s.d1_swing_side)
    sw = fr.assign(pos=days.index.get_indexer(fr.index)).reset_index()
    failure, failure_of, taken_pos = [False] * len(sw), [pd.NaT] * len(sw), [-1] * len(sw)
    for side in ("low", "high"):
        lo_side = side == "low"
        idxs = np.flatnonzero(sw.kind.to_numpy() == side)
        for jj, r2 in enumerate(idxs):
            j, x2 = int(sw.pos.iat[r2]), float(sw.price.iat[r2])
            tol, away = s.fail_tol_atr * a_all[j], s.fail_away_atr * a_all[j]
            if not np.isfinite(tol):
                continue
            for r1 in idxs[:jj][::-1]:
                i, x1 = int(sw.pos.iat[r1]), float(sw.price.iat[r1])
                if j - i > s.relevant_days:
                    break
                if lo_side:
                    ok = x1 <= x2 <= x1 + tol and l[i + 1:j + 1].min() >= x1 and h[i + 1:j].max() - x1 >= away
                else:
                    ok = x1 - tol <= x2 <= x1 and h[i + 1:j + 1].max() <= x1 and x1 - l[i + 1:j].min() >= away
                if ok:
                    failure[r2], failure_of[r2] = True, sw.time.iat[r1]
                    break
        for r in idxs:
            i, x = int(sw.pos.iat[r]), float(sw.price.iat[r])
            t = _first_beyond(l if lo_side else h, i + 1, x, not lo_side)
            taken_pos[r] = t
    sw["failure"], sw["taken_pos"] = failure, taken_pos
    sw["failure_of"] = pd.to_datetime(pd.Series(failure_of, dtype="object"), utc=True)
    sw["taken_day"] = [days.index[t] if t >= 0 else pd.NaT for t in sw.taken_pos]

    def relevant(k, side):
        """Prices of relevant swings of `side` usable on day k (known before it opened)."""
        m = ((sw.kind == side) & (sw.known_pos < k) & (sw.pos >= k - s.relevant_days) & ~sw.failure
             & ((sw.taken_pos < 0) | (sw.taken_pos >= k)))
        return sw.price[m].to_numpy(float)

    def lows_left(k, side):
        m = (sw.kind == side) & (sw.known_pos < k) & (sw.pos >= k - s.relevant_days)
        return sw.price[m].to_numpy(float)

    manip = np.zeros(n, int)
    dtype, ddir = ["not tradable"] * n, np.zeros(n, int)
    for k in range(1, n):
        if not np.isfinite(a[k]):
            continue
        rl, rh = relevant(k, "low"), relevant(k, "high")
        # valid manipulation
        if len(rl) and ((l[k] < rl) & (c[k] > rl)).any():
            left = lows_left(k, "low")
            if not ((l[k] >= left) & (l[k] - left <= s.fail_tol_atr * a[k])).any():
                manip[k] = 1
        if len(rh) and ((h[k] > rh) & (c[k] < rh)).any():
            left = lows_left(k, "high")
            if not ((h[k] <= left) & (left - h[k] <= s.fail_tol_atr * a[k])).any():
                manip[k] = -1 if manip[k] == 0 else 0
        # day type
        run = s.swr_run_atr * a[k]
        if len(rl) and c[k] > o[k] and o[k] - l[k] <= run and ((l[k] < rl) & (rl <= o[k])).any():
            dtype[k], ddir[k] = "small-wick reversal", 1
        elif len(rh) and c[k] < o[k] and h[k] - o[k] <= run and ((h[k] > rh) & (rh >= o[k])).any():
            dtype[k], ddir[k] = "small-wick reversal", -1
        elif manip[k - 1] == 1 and l[k] > (c[k - 1] + l[k - 1]) / 2:
            dtype[k], ddir[k] = "continuation", 1
        elif manip[k - 1] == -1 and h[k] < (c[k - 1] + h[k - 1]) / 2:
            dtype[k], ddir[k] = "continuation", -1

    days = days.assign(atr=a, adr=adr, manipulation=manip, day_type=dtype, day_dir=ddir,
                       known_at=days.end)
    wk = days.index - pd.to_timedelta(days.index.day_of_week, unit="D")
    prof = []
    for _, g in days.groupby(wk, sort=False):
        for m in range(1, len(g) + 1):
            prof.append(weekly_profile(g.iloc[:m]))
    days["weekly_profile"] = prof
    sw = sw.set_index("time")
    return days, sw


def weekly_profile(week: pd.DataFrame, consol: float = 0.5, tgif=(0.2, 0.35)) -> str:
    """Label of the week so far from its days (Mon first). Thresholds are estimates (label only)."""
    m = len(week)
    if m < 3:
        return "forming"
    o, h, l, c = (week[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    O, C, H, L = o[0], c[-1], h.max(), l.min()
    R = H - L
    if R <= 0:
        return "none"
    dh, dl = int(np.argmax(h)), int(np.argmin(l))
    body = abs(C - O) / R
    middle = L + 0.3 * R <= C <= H - 0.3 * R
    if m >= 4 and body <= 0.35 and middle:                        # mostly wick, closes mid-range
        if dh in (2, 3) and c[3] < c[2]:
            return "Thursday counter (bear)"
        if dl in (2, 3) and c[3] > c[2]:
            return "Thursday counter (bull)"
    bull = C >= O
    if not bull:                                                    # mirror the bear week
        o, h, l, c = -o, -l, -h, -c
        O, C, H, L = -O, -C, -L, -H
        dh, dl = dl, dh
    tag = " (bull)" if bull else " (bear)"
    mw_h, mw_l = h[:3].max(), l[:3].min()
    if m >= 4 and (mw_h - mw_l) <= consol * R and dl == 3 and C > mw_h:
        return "consolidation reversal" + tag
    if dl == 1 and (O - L) >= 0.5 * R and C >= H - 0.2 * R:
        return "intraweek reversal" + tag
    if dl == 2 and c[1] < o[0]:
        return "midweek reversal" + tag
    if m == 5 and dl <= 1 and dh == 3 and tgif[0] <= (H - l[4]) / R <= tgif[1]:
        return "TGIF" + tag
    if dl <= 1 and dh >= 2:
        return "classic expansion" + tag
    return "none"


def liquidity_state(levels: pd.DataFrame, at: pd.Timestamp) -> pd.DataFrame:
    """Levels known at `at`, with `untaken` (not traded beyond yet at `at`)."""
    k = levels[levels.known_at <= at].copy()
    k["untaken"] = (k.taken_at.isna() | (k.taken_at > at)).to_numpy()
    k["count_so_far"] = [sum(t <= at for t in m) if isinstance(m, list) else m for m in k["count"]]
    return k
