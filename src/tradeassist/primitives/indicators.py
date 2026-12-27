"""Indicators used by the strategy, computed the way MetaTrader 5's built-in ones are,
so the numbers match what you see on your MT5 chart.

* ATR(14): simple average of the true range over 14 candles (MT5's iATR)          [1.11]
* RSI(14): Wilder smoothing, seeded with a simple average of the first 14 changes  [1.8]
* MFI(14): typical price x tick volume, 14-candle sums (MT5's iMFI with tick volume) [1.8]

No lookahead: the value on a candle uses that candle and earlier ones only, so it
is known once that candle has closed. The first `period` values are NaN (not enough data), as in MT5.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def true_range(df: pd.DataFrame) -> pd.Series:
    """NaN on the first candle (no previous close), as in MT5, so ATR starts on candle `period`."""
    prev_close = df.close.shift(1)
    return (np.maximum(df.high, prev_close) - np.minimum(df.low, prev_close)).rename("tr")


def atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    return true_range(df).rolling(period, min_periods=period).mean().rename(f"atr{period}")


def rsi(close: pd.Series, period: int = 14) -> pd.Series:
    change = close.diff().to_numpy()
    out = np.full(len(close), np.nan)
    if len(close) > period:
        gain, loss = np.clip(change, 0, None), np.clip(-change, 0, None)
        avg_g, avg_l = gain[1:period + 1].mean(), loss[1:period + 1].mean()
        for i in range(period, len(close)):
            if i > period:
                avg_g = (avg_g * (period - 1) + gain[i]) / period
                avg_l = (avg_l * (period - 1) + loss[i]) / period
            out[i] = 100.0 if avg_l == 0 and avg_g > 0 else 50.0 if avg_l == 0 else \
                100.0 - 100.0 / (1.0 + avg_g / avg_l)
    return pd.Series(out, index=close.index, name=f"rsi{period}")


def mfi(df: pd.DataFrame, period: int = 14) -> pd.Series:
    tp = (df.high + df.low + df.close) / 3
    flow = tp * df.tick_volume.astype(float)
    up, down = tp > tp.shift(1), tp < tp.shift(1)
    pos = flow.where(up, 0.0).rolling(period, min_periods=period).sum()
    neg = flow.where(down, 0.0).rolling(period, min_periods=period).sum()
    out = 100.0 - 100.0 / (1.0 + pos / neg)
    out = out.where(neg != 0, np.where(pos > 0, 100.0, 50.0))
    out.iloc[:period] = np.nan                     # MT5: first value once `period` changes exist
    return out.rename(f"mfi{period}")
