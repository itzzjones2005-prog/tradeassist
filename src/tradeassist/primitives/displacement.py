"""Displacement (spec 1.11): a strong, one-directional move.

Single candle: body >= 1.0 x ATR(14) and body >= 60% of the candle's range (small wicks).
Multi candle: 2 or 3 consecutive candles in the same direction (no opposite candle in between),
each with body >= 50% of its own range, and a net move (open of the first to close of the last)
>= 1.5 x ATR(14).

ATR(14) is taken on the last candle of the move, on the same timeframe. All thresholds are
settings (Phase 4 tests 0.8 / 1.0 / 1.5 x ATR).

No lookahead: a move is known once its last candle has closed. `known_at` is that candle's
open time.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .indicators import atr as _atr

DISPLACEMENT_COLUMNS = ["direction", "kind", "start", "candles", "size_atr", "known_at", "known_pos", "start_pos"]


@dataclass(frozen=True)
class DisplacementSettings:
    single_body_atr: float = 1.0
    single_body_ratio: float = 0.6
    multi_min: int = 2
    multi_max: int = 3
    multi_body_ratio: float = 0.5
    multi_net_atr: float = 1.5
    atr_period: int = 14


def displacement(df: pd.DataFrame, settings: DisplacementSettings = DisplacementSettings(),
                 atr: pd.Series | None = None) -> pd.DataFrame:
    """All displacement moves, indexed by the open time of the move's last candle.

    Columns: direction (+1 up / -1 down), kind ('single' / 'multi'), start (open time of the
    first candle), candles (1-3), size_atr (net move / ATR), known_at, known_pos, start_pos.
    When a single strong candle is also the end of a qualifying 2-3 candle run, the longest
    run is reported (kind 'multi'), so each end candle appears once.
    """
    s = settings
    a = (_atr(df, s.atr_period) if atr is None else atr).to_numpy()
    o, h, l, c = (df[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    body = c - o
    rng = h - l
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = np.where(rng > 0, np.abs(body) / rng, 0.0)
    sign = np.sign(body)
    n = len(df)
    rows = []
    for i in range(n):
        if not np.isfinite(a[i]) or a[i] <= 0 or sign[i] == 0:
            continue
        best = None
        if ratio[i] >= s.single_body_ratio and abs(body[i]) >= s.single_body_atr * a[i]:
            best = (1, abs(body[i]))
        for k in range(s.multi_min, s.multi_max + 1):
            j = i - k + 1
            if j < 0:
                break
            if not (np.all(sign[j:i + 1] == sign[i]) and np.all(ratio[j:i + 1] >= s.multi_body_ratio)):
                break                                   # a longer run can't qualify either
            net = abs(c[i] - o[j])
            if net >= s.multi_net_atr * a[i]:
                best = (k, net)
        if best is None:
            continue
        k, net = best
        j = i - k + 1
        rows.append((int(sign[i]), "single" if k == 1 else "multi", df.index[j], k, net / a[i],
                     df.index[i], i, j))
    out = pd.DataFrame(rows, columns=DISPLACEMENT_COLUMNS,
                       index=pd.DatetimeIndex([r[5] for r in rows], name="time"))
    if out.index.tz is None and df.index.tz is not None:
        out.index = out.index.tz_localize(df.index.tz)
    return out


def displacement_candles(df: pd.DataFrame, moves: pd.DataFrame) -> np.ndarray:
    """Per candle: +1 / -1 if it is part of a displacement move in that direction, else 0."""
    mark = np.zeros(len(df), dtype=int)
    for r in moves.itertuples():
        mark[r.start_pos:r.known_pos + 1] = r.direction
    return mark
