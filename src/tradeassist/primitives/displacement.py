"""Displacement (spec 1.11 as changed 2026-12-28): no ATR.

A displacement candle is a candle that leaves a fair value gap behind it in its own direction:
the middle candle of a 3-candle FVG (2.4) that closes the way the gap points (bullish: an up
candle with candle 3's low above candle 1's high; bearish: the mirror). This is the ICT /
TTrades meaning of displacement: the move was strong enough to leave an imbalance.

No lookahead: known once candle 3 has closed (`known_at`, `known_pos`).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

DISPLACEMENT_COLUMNS = ["direction", "kind", "start", "candles", "known_at", "known_pos", "start_pos"]


def displacement(df: pd.DataFrame) -> pd.DataFrame:
    """All displacement candles, indexed by the open time of the candle that completes the FVG."""
    o, h, l, c = (df[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    rows = []
    for i in range(2, len(df)):
        m = i - 1
        if l[i] > h[i - 2] and c[m] > o[m]:
            rows.append((1, "fvg", df.index[m], 1, df.index[i], i, m))
        elif h[i] < l[i - 2] and c[m] < o[m]:
            rows.append((-1, "fvg", df.index[m], 1, df.index[i], i, m))
    out = pd.DataFrame(rows, columns=DISPLACEMENT_COLUMNS)
    out.index = pd.DatetimeIndex(out.known_at, name="time")
    return out


def displacement_candles(df: pd.DataFrame, moves: pd.DataFrame) -> np.ndarray:
    """Per candle: +1 / -1 if it is a displacement candle in that direction, else 0."""
    mark = np.zeros(len(df), dtype=int)
    for r in moves.itertuples():
        mark[r.start_pos] = r.direction
    return mark
