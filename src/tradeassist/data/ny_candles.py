"""New York-aligned H4 / D1 / W1 candles (spec 8.1), built from H1.

The fractal model can read the day from the 18:00 New York open, H4 candles at 18, 22, 02, 06, 10 and 14 New York,
and the week from Sunday 18:00. Deriv's own candles open on GMT, one to two hours away, so the
CRT / fractal model uses these instead. Deriv's candles stay stored for comparison.

Rules:
- Each H1 bar belongs to the New York block it opens in (New York is a whole number of hours from
  UTC, so an H1 bar never straddles two blocks). Daylight saving is handled by the time zone.
- Aggregation as MT5: open first, high max, low min, close last, tick_volume sum, spread min.
- Index = the block's nominal start in UTC (e.g. 18:00 New York the evening before for D1).
- Weekend stubs: bars before Sunday 18:00 New York (the Sunday re-open hour) join Monday's day,
  the Sunday 18:00 H4 block and that week. Bars after Friday 18:00 join Friday's day.
- Built from H1 because H1 reaches back to 2010 and matches candles rebuilt from M1 exactly.
- Files: one per year, like D1; rebuilt in full each run (it takes seconds).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .history import CANDLE_COLUMNS, HistoryStore
from .timeframes import Timeframe

NY = "America/New_York"
NY_TIMEFRAMES = (Timeframe.H4NY, Timeframe.D1NY, Timeframe.W1NY)
_H = pd.Timedelta(hours=1)
_D = pd.Timedelta(days=1)


def _to_utc(naive: pd.DatetimeIndex) -> pd.DatetimeIndex:
    # 02:00 does not exist on the spring-forward day: that block then opens at 03:00 EDT.
    return naive.tz_localize(NY, nonexistent="shift_forward", ambiguous=True).tz_convert("UTC")


def ny_trading_day(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """The New York trading date (midnight, naive) each bar belongs to, weekends folded."""
    naive = index.tz_convert(NY).tz_localize(None)
    day = (naive + 6 * _H).normalize()                       # 18:00 NY rolls into the next date
    wd = np.asarray(day.weekday)
    fix = np.select([wd == 5, wd == 6], [-1, 1], 0)          # Fri evening → Fri; Sun re-open → Mon
    return day + pd.to_timedelta(fix, unit="D")


def block_start(index: pd.DatetimeIndex, tf: Timeframe) -> pd.DatetimeIndex:
    """UTC start of the New York block each bar belongs to."""
    day = ny_trading_day(index)
    if tf is Timeframe.D1NY:
        return _to_utc(day - 6 * _H)
    if tf is Timeframe.W1NY:
        monday = day - pd.to_timedelta(np.asarray(day.weekday), unit="D")
        return _to_utc(monday - 6 * _H)
    if tf is Timeframe.H4NY:
        naive = index.tz_convert(NY).tz_localize(None)
        h = naive.hour
        start = naive.normalize() + pd.to_timedelta(np.asarray(h - ((h - 2) % 4)), unit="h")
        day_open = day - 6 * _H
        start = start.where(start >= day_open, day_open)     # Sunday re-open hour → 18:00 block
        day_close = day + 18 * _H
        start = start.where(start < day_close, day_close - 4 * _H)  # Friday after 18:00 → 14:00 block
        return _to_utc(pd.DatetimeIndex(start))
    raise ValueError(f"{tf} is not a New York timeframe")


def aggregate_ny(h1: pd.DataFrame, tf: Timeframe) -> pd.DataFrame:
    if h1.empty:
        return h1[CANDLE_COLUMNS].copy()
    g = h1.groupby(block_start(h1.index, tf))
    out = pd.DataFrame({
        "open": g.open.first(), "high": g.high.max(), "low": g.low.min(), "close": g.close.last(),
        "tick_volume": g.tick_volume.sum(), "spread": g.spread.min(),
    })
    out.index.name = "time"
    return out.astype(h1[CANDLE_COLUMNS].dtypes.to_dict())


def build_ny(store: HistoryStore, symbol: str, now: pd.Timestamp | None = None) -> dict[str, int]:
    """Rebuild all New York timeframes for one symbol from its stored H1. Returns candle counts."""
    h1 = store.load(symbol, Timeframe.H1)
    now = now or pd.Timestamp.now(tz="UTC")
    counts = {}
    for tf in NY_TIMEFRAMES:
        df = aggregate_ny(h1, tf)
        folder = store.folder / symbol / tf.value
        if folder.exists():
            for f in folder.glob("*.parquet"):
                f.unlink()
        for year, part in df.groupby(df.index.year):
            store.save(symbol, tf, str(year), part, complete=year < now.year)
        counts[tf.value] = len(df)
    return counts
