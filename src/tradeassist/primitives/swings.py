"""Swing points, as TTrades draws them (PDF 17 "Swing Points"; spec 1.10 as changed 2026-12-28).

A swing LOW is three candles: the middle candle's low is below the low of the candle before it,
and not above the low of the candle after it (so in an equal-low pair only the first counts).
A swing HIGH is the mirror image. No size rule and no ATR: every such swing counts.

Which swings matter is decided by the rules that use them (sweeps, BOS / CHoCH, major and
protected swings, relevant swings), not by the size of the swing.

No lookahead: a swing is known once the third candle has closed; `known_at` is that candle's
open time and `known_pos` its position. Code using swings must only use a swing at or after
that candle closes.

Rollover wicks (optional, `skip_rollover`): around the 17:00 New York rollover and the daily
reopen (16:45-18:30 New York time, daylight saving handled) the market is thin and wicks are
mostly spread, not real orders; such candles can be excluded as swing candles. Only applies to
timeframes below H4.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

ROLLOVER_NY = (16 * 60 + 45, 18 * 60 + 30)    # minutes of the New York day
SWING_COLUMNS = ["kind", "price", "known_at", "known_pos"]


@dataclass(frozen=True)
class SwingSettings:
    left: int = 1                   # his swing point: 1 candle each side (3 candles)
    right: int = 1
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


def swings(df: pd.DataFrame, settings: SwingSettings = SwingSettings()) -> pd.DataFrame:
    """All swings, indexed by the swing candle's open time.

    Columns: kind ('high'/'low'), price, known_at (open time of the confirming candle),
    known_pos (its position in df).
    """
    s = settings
    hi, lo = df.high.to_numpy(float), df.low.to_numpy(float)
    n = len(df)
    allowed = ~in_rollover(df.index) if s.skip_rollover and _intraday(df) else np.ones(n, dtype=bool)
    rows = []
    for kind, ext, higher in (("high", hi, True), ("low", lo, False)):
        for i in np.flatnonzero(_fractal(ext, s.left, s.right, higher) & allowed):
            k = i + s.right
            rows.append((df.index[i], kind, ext[i], df.index[k], k))
    out = pd.DataFrame(rows, columns=["time", *SWING_COLUMNS])
    return out.sort_values(["time", "kind"], kind="stable").set_index("time")   # 'high' before 'low'


def fractals(df: pd.DataFrame, left: int = 1, right: int = 1) -> pd.DataFrame:
    """Raw fractal highs / lows with no rollover filter, known `right` candles later."""
    return swings(df, SwingSettings(left, right, skip_rollover=False))


def _intraday(df: pd.DataFrame) -> bool:
    if len(df) < 2:
        return False
    return (df.index[1:] - df.index[:-1]).min() < pd.Timedelta(hours=4)


def known_swings(sw: pd.DataFrame, at: pd.Timestamp) -> pd.DataFrame:
    """Swings known once the candle opening at `at` has closed."""
    return sw[sw.known_at <= at]
