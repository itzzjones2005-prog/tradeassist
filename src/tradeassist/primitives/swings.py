"""Swing points (spec 1.10): minor swings as 2-candle fractals with a minimum size.

A swing HIGH at candle i:
  * its high is above the highs of the `left` candles before it, and at least as high
    as the `right` candles after it (so in an equal-high pair only the first counts);
  * price then moves away by >= min_size_atr x ATR(14) (ATR of candle i), i.e. some
    low reaches high - 0.5 ATR, before any candle trades above the swing high.
    If price takes out the high first, the swing never counts.
A swing LOW is the mirror image.

No lookahead: `known_at` is the open time of the candle whose close confirms the
swing (the later of: the last right-hand candle, and the candle that completes the
minimum move). Code using swings must only use a swing at or after that candle closes.

Rollover wicks (optional, `skip_rollover`): around the 17:00 New York rollover and the
daily reopen (16:45-18:30 New York time, daylight saving handled) the market is thin and
wicks are mostly spread, not real orders; such candles can be excluded as swing candles.
Only applies to timeframes below H4 (an H4/D1 candle is far more than its rollover minutes).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .indicators import atr as _atr

ROLLOVER_NY = (16 * 60 + 45, 18 * 60 + 30)    # minutes of the New York day
SWING_COLUMNS = ["kind", "price", "atr", "known_at", "known_pos"]


@dataclass(frozen=True)
class SwingSettings:
    left: int = 2
    right: int = 2
    min_size_atr: float = 0.5
    atr_period: int = 14
    skip_rollover: bool = True


def in_rollover(index: pd.DatetimeIndex) -> np.ndarray:
    """True for candles opening 16:45-18:30 New York time."""
    ny = index.tz_convert("America/New_York")
    m = ny.hour * 60 + ny.minute
    return np.asarray((m >= ROLLOVER_NY[0]) & (m < ROLLOVER_NY[1]))


def _fractal(values: np.ndarray, left: int, right: int, higher: bool) -> np.ndarray:
    n = len(values)
    ok = np.zeros(n, dtype=bool)
    if n < left + right + 1:
        return ok
    v = values if higher else -values
    ok[left:n - right] = True
    for k in range(1, left + 1):            # strictly beyond the left side
        ok[left:n - right] &= v[left:n - right] > v[left - k:n - right - k]
    for k in range(1, right + 1):           # at least as far as the right side
        ok[left:n - right] &= v[left:n - right] >= v[left + k:n - right + k]
    return ok


def swings(df: pd.DataFrame, settings: SwingSettings = SwingSettings(), atr: pd.Series | None = None) -> pd.DataFrame:
    """All confirmed minor swings, indexed by the swing candle's open time.

    Columns: kind ('high'/'low'), price, atr (ATR on the swing candle),
    known_at (open time of the confirming candle), known_pos (its position in df).
    """
    s = settings
    a = (atr if atr is not None else _atr(df, s.atr_period)).to_numpy()
    hi, lo = df.high.to_numpy(), df.low.to_numpy()
    n = len(df)
    allowed = ~in_rollover(df.index) if s.skip_rollover and _intraday(df) else np.ones(n, dtype=bool)
    rows = []
    for kind, ext, cand in (("high", hi, _fractal(hi, s.left, s.right, True)),
                            ("low", lo, _fractal(lo, s.left, s.right, False))):
        for i in np.flatnonzero(cand & allowed & ~np.isnan(a)):
            need = s.min_size_atr * a[i]
            moved = _first_move(i, ext[i], need, hi, lo, kind)
            if moved is None:
                continue
            k = max(i + s.right, moved)
            rows.append((df.index[i], kind, ext[i], a[i], df.index[k], k))
    out = pd.DataFrame(rows, columns=["time", *SWING_COLUMNS])
    out = out.sort_values(["time", "kind"], kind="stable").set_index("time")   # 'high' before 'low' 
    return out


def _first_move(i, level, need, hi, lo, kind):
    """Position of the first candle after i that moves `need` away, or None if the level breaks first."""
    j = i + 1
    n = len(hi)
    step = 256
    while j < n:
        seg = slice(j, min(j + step, n))
        if kind == "high":
            broke, away = hi[seg] > level, lo[seg] <= level - need
        else:
            broke, away = lo[seg] < level, hi[seg] >= level + need
        b = np.flatnonzero(broke)
        w = np.flatnonzero(away)
        b0 = b[0] if len(b) else None
        w0 = w[0] if len(w) else None
        if w0 is not None and (b0 is None or w0 < b0):
            return j + w0
        if b0 is not None:                  # broken first (or on the same candle: ambiguous, so no)
            return None
        j += step
    return None


def _intraday(df: pd.DataFrame) -> bool:
    if len(df) < 2:
        return False
    return (df.index[1:] - df.index[:-1]).min() < pd.Timedelta(hours=4)


def known_swings(sw: pd.DataFrame, at: pd.Timestamp) -> pd.DataFrame:
    """Swings known once the candle opening at `at` has closed."""
    return sw[sw.known_at <= at]
