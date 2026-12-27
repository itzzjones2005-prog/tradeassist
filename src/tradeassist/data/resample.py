"""Build M5 and M15 from stored M1, the way MT5 does.

Rules (checked against the broker's own H1 candles: 100% match):
open = first, high = max, low = min, close = last, tick_volume = sum,
spread = the lowest spread of the minutes inside.

Building from M1 (instead of downloading) guarantees that every timeframe
lines up exactly with the M1 candles used for entries.

Files mirror M1: one per month. A month is rebuilt when its M1 file is newer,
or when M1 is still a .partial (current month); a finished M1 month produces a
finished M5/M15 file and removes the old .partial.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from .history import CANDLE_COLUMNS, HistoryStore
from .timeframes import Timeframe

DERIVED = (Timeframe.M5, Timeframe.M15)


def aggregate(m1: pd.DataFrame, tf: Timeframe) -> pd.DataFrame:
    if m1.empty:
        return m1[CANDLE_COLUMNS].copy()
    g = m1.groupby(m1.index.floor(pd.Timedelta(minutes=tf.minutes)))
    out = pd.DataFrame({
        "open": g.open.first(), "high": g.high.max(), "low": g.low.min(), "close": g.close.last(),
        "tick_volume": g.tick_volume.sum(), "spread": g.spread.min(),
    })
    out.index.name = "time"
    return out.astype(m1[CANDLE_COLUMNS].dtypes.to_dict())


@dataclass
class BuildReport:
    symbol: str
    tf: str
    built: int
    skipped: int
    candles: int


def build_derived(store: HistoryStore, symbol: str, tf: Timeframe) -> BuildReport:
    src = store.folder / symbol / Timeframe.M1.value
    built = skipped = candles = 0
    for f in sorted(src.glob("*.parquet")):
        complete = not f.name.endswith(".partial.parquet")
        label = f.name.removesuffix(".partial.parquet").removesuffix(".parquet")
        target = store.path(symbol, tf, label, complete)
        if complete and target.exists() and target.stat().st_mtime >= f.stat().st_mtime:
            skipped += 1
            continue
        df = aggregate(pd.read_parquet(f), tf)
        store.save(symbol, tf, label, df, complete=complete)
        built += 1
        candles += len(df)
    return BuildReport(symbol, tf.value, built, skipped, candles)
