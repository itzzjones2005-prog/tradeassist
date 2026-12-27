"""Phase 1 step 4: spread recording.

The M1 history already carries a spread per minute, but MT5 stores the *lowest*
spread of each minute, which understates real costs around news and the rollover.
The recorder samples the live bid/ask every few seconds while a market is open
and stores it, so we learn the real "normal spread" per symbol and hour:

* the news filter (spec 6.3): no trade if the spread is over 2x normal
* backtest costs: fills use realistic spreads, not the best minute of each bar

Layout: <folder>/<SYMBOL>/<YYYY-MM-DD>.parquet, one row per sample:
time (UTC), bid, ask, spread_points. Read-only: only ticks are requested.
"""
from __future__ import annotations

import time as _time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from .mt5_connector import MT5Connector, MT5Error

UTC = timezone.utc
STALE_AFTER = timedelta(minutes=2)   # no new tick for 2 minutes = market closed or paused
COLUMNS = ["bid", "ask", "spread_points"]


@dataclass
class SampleResult:
    recorded: list[str]
    closed: list[str]
    failed: list[str]


class SpreadStore:
    def __init__(self, folder: Path):
        self.folder = Path(folder)

    def path(self, symbol: str, day) -> Path:
        return self.folder / symbol / f"{day:%Y-%m-%d}.parquet"

    def append(self, symbol: str, rows: pd.DataFrame) -> None:
        """Add samples, one file per UTC day; written to .tmp first, then renamed."""
        for day, part in rows.groupby(rows.index.normalize()):
            p = self.path(symbol, day)
            p.parent.mkdir(parents=True, exist_ok=True)
            if p.exists():
                part = pd.concat([pd.read_parquet(p), part])
            part = part[~part.index.duplicated(keep="last")].sort_index()
            tmp = p.with_suffix(".tmp")
            part.to_parquet(tmp)
            tmp.replace(p)

    def load(self, symbol: str, start=None, end=None) -> pd.DataFrame:
        files = sorted((self.folder / symbol).glob("*.parquet"))
        if not files:
            return pd.DataFrame(columns=COLUMNS, index=pd.DatetimeIndex([], tz="UTC", name="time"))
        df = pd.concat([pd.read_parquet(f) for f in files]).sort_index()
        if start is not None:
            df = df[df.index >= start]
        if end is not None:
            df = df[df.index < end]
        return df

    def symbols(self) -> list[str]:
        return sorted(p.name for p in self.folder.glob("*") if p.is_dir()) if self.folder.exists() else []


class SpreadRecorder:
    def __init__(self, conn: MT5Connector, store: SpreadStore, symbols: list[str],
                 now=lambda: datetime.now(UTC)):
        self.conn, self.store, self.symbols, self.now = conn, store, list(symbols), now
        self._points: dict[str, float] = {}
        self._last_tick: dict[str, datetime] = {}
        self._buffer: dict[str, list] = {s: [] for s in self.symbols}

    def _point(self, sym: str) -> float:
        if sym not in self._points:
            self._points[sym] = self.conn.symbol_spec(sym).point
        return self._points[sym]

    def sample(self) -> SampleResult:
        """Read one tick per symbol. Stale ticks (market closed) and repeats are not stored."""
        res = SampleResult([], [], [])
        now = self.now()
        for sym in self.symbols:
            try:
                t = self.conn.tick(sym)
                point = self._point(sym)
            except MT5Error:
                res.failed.append(sym)
                continue
            if now - t.time > STALE_AFTER or t.bid <= 0 or t.ask < t.bid:
                res.closed.append(sym)
                continue
            if self._last_tick.get(sym) == t.time:      # same tick as last sample: nothing new
                res.recorded.append(sym)
                continue
            self._last_tick[sym] = t.time
            self._buffer[sym].append((t.time, t.bid, t.ask, round((t.ask - t.bid) / point, 1)))
            res.recorded.append(sym)
        return res

    def flush(self) -> int:
        n = 0
        for sym, rows in self._buffer.items():
            if rows:
                df = pd.DataFrame(rows, columns=["time", *COLUMNS]).set_index("time")
                df.index = pd.to_datetime(df.index, utc=True)
                self.store.append(sym, df)
                n += len(rows)
                rows.clear()
        return n

    def run(self, interval_s: float = 5, flush_every_s: float = 300, until: datetime | None = None,
            sleep=None, on_status=None) -> int:
        """Sample until `until` (or forever). Flushes to disk every few minutes and at the end."""
        sleep = sleep or _time.sleep
        total, last_flush = 0, self.now()
        try:
            while until is None or self.now() < until:
                res = self.sample()
                if on_status:
                    on_status(res)
                if (self.now() - last_flush).total_seconds() >= flush_every_s:
                    total += self.flush()
                    last_flush = self.now()
                # nothing open: check again in a minute rather than every few seconds
                sleep(interval_s if res.recorded else 60)
        finally:
            total += self.flush()
        return total


def spread_profile(spreads: pd.Series) -> pd.DataFrame:
    """Typical spread (points) per UTC hour: median, 90th percentile, max, samples."""
    if spreads.empty:
        return pd.DataFrame(columns=["median", "p90", "max", "samples"])
    g = spreads.groupby(spreads.index.hour)
    out = pd.DataFrame({"median": g.median(), "p90": g.quantile(0.9), "max": g.max(), "samples": g.size()})
    out.index.name = "hour_utc"
    return out


def normal_spread(profile: pd.DataFrame, hour: int) -> float | None:
    """The 'normal' spread for an hour: its median, used by the 2x-normal filter."""
    return float(profile.loc[hour, "median"]) if hour in profile.index else None
