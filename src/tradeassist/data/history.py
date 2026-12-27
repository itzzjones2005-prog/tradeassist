"""Download price history from MT5 and store it on disk, one Parquet file per period.

Layout:  <folder>/<SYMBOL>/<TF>/<period>.parquet
  - M1 is stored per month (2024-06.parquet); other timeframes per year (2024.parquet).
  - A period that ended before the download started is complete: it's never fetched again.
  - The current (still-running) period is saved as <period>.partial.parquet and re-fetched
    every run until it has ended; then it's saved complete and the partial file is removed.
  - A complete period with no candles (e.g. before an index was listed) is saved as an empty
    file, so it's recorded as checked and not requested again.

All times are UTC; periods are [start, end), so no candle is ever stored twice.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterator

import pandas as pd

import time

from .mt5_connector import CANDLE_COLUMNS, MT5Connector, MT5Error
from .timeframes import Timeframe

UTC = timezone.utc


@dataclass(frozen=True)
class Period:
    label: str
    start: datetime
    end: datetime


def periods(tf: Timeframe, start: datetime, until: datetime) -> Iterator[Period]:
    """Calendar periods covering [start, until): months for M1, years otherwise."""
    monthly = tf == Timeframe.M1
    y, m = start.year, (start.month if monthly else 1)
    while True:
        a = datetime(y, m, 1, tzinfo=UTC)
        if a >= until:
            return
        if monthly:
            b = datetime(y + (m == 12), m % 12 + 1, 1, tzinfo=UTC)
            label = f"{y}-{m:02d}"
        else:
            b = datetime(y + 1, 1, 1, tzinfo=UTC)
            label = f"{y}"
        yield Period(label, a, b)
        y, m = b.year, b.month


@dataclass
class DownloadReport:
    symbol: str
    tf: str
    fetched: int = 0          # periods requested from the terminal
    skipped: int = 0          # complete periods already on disk
    candles: int = 0          # candles written this run
    first: object = None      # first candle time on disk after the run
    last: object = None


class HistoryStore:
    def __init__(self, folder: Path):
        self.folder = Path(folder)

    def path(self, symbol: str, tf, label: str, complete: bool = True) -> Path:
        name = f"{label}.parquet" if complete else f"{label}.partial.parquet"
        return self.folder / symbol / Timeframe.parse(tf).value / name

    def has(self, symbol: str, tf, label: str) -> bool:
        """True only if the period is stored *complete*."""
        return self.path(symbol, tf, label).exists()

    def save(self, symbol: str, tf, label: str, df: pd.DataFrame, complete: bool = True):
        p = self.path(symbol, tf, label, complete)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        df[CANDLE_COLUMNS].to_parquet(tmp)
        tmp.replace(p)  # write-then-rename: an interrupted run never leaves a half-written file
        if complete:
            self.path(symbol, tf, label, complete=False).unlink(missing_ok=True)

    def load(self, symbol: str, tf, start: datetime | None = None, end: datetime | None = None) -> pd.DataFrame:
        """All stored candles for symbol/tf, optionally limited to [start, end)."""
        files = sorted((self.folder / symbol / Timeframe.parse(tf).value).glob("*.parquet"))
        parts = [pd.read_parquet(f) for f in files]
        parts = [p for p in parts if not p.empty]
        if not parts:
            return pd.DataFrame(columns=CANDLE_COLUMNS, index=pd.DatetimeIndex([], tz="UTC", name="time"))
        df = pd.concat(parts).sort_index()
        if start is not None:
            df = df[df.index >= start]
        if end is not None:
            df = df[df.index < end]
        return df


RETRY_WAITS = (2, 5, 10, 20, 40)   # seconds; MT5 often refuses while it fetches new history


def _fetch(conn, symbol, tf, a, b, sleep):
    for wait in RETRY_WAITS:
        try:
            return conn.candles(symbol, tf, a, b)
        except MT5Error:
            sleep(wait)
    return conn.candles(symbol, tf, a, b)  # last try: let the error surface


def download(conn: MT5Connector, store: HistoryStore, symbol: str, tf, start: datetime,
             now: Callable[[], datetime] = lambda: datetime.now(UTC),
             progress: Callable[[str], None] | None = None,
             sleep: Callable[[float], None] = time.sleep) -> DownloadReport:
    tf = Timeframe.parse(tf)
    t_now = now()
    rep = DownloadReport(symbol, tf.value)
    for p in periods(tf, start, t_now):
        complete = p.end <= t_now
        if complete and store.has(symbol, tf, p.label):
            rep.skipped += 1
            continue
        df = _fetch(conn, symbol, tf, p.start, p.end if complete else t_now, sleep)
        store.save(symbol, tf, p.label, df, complete=complete)
        rep.fetched += 1
        rep.candles += len(df)
        if progress:
            progress(f"{symbol} {tf.value} {p.label}: {len(df)} candles")
    stored = store.load(symbol, tf)
    if not stored.empty:
        rep.first, rep.last = stored.index[0], stored.index[-1]
    return rep
