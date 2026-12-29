"""New York-aligned H4 / D1 / W1 candles (spec 8.1)."""
import numpy as np
import pandas as pd

from tradeassist.data.history import HistoryStore
from tradeassist.data.ny_candles import aggregate_ny, block_start, build_ny
from tradeassist.data.timeframes import Timeframe as T


def h1(start, hours, seed=0):
    idx = pd.date_range(start, periods=hours, freq="1h", tz="UTC", name="time")
    r = np.random.default_rng(seed)
    c = 1.1 + np.cumsum(r.normal(0, 1e-3, hours))
    o = np.r_[c[0], c[:-1]]
    return pd.DataFrame({"open": o, "high": np.maximum(o, c) + 1e-4, "low": np.minimum(o, c) - 1e-4,
                         "close": c, "tick_volume": r.integers(1, 500, hours),
                         "spread": r.integers(1, 9, hours).astype("int32")}, index=idx)


def ny(ts):
    return pd.Timestamp(ts, tz="America/New_York").tz_convert("UTC")


def weekdays_only(df):
    """Drop the weekend: Friday 17:00 New York to Sunday 17:00 New York (forex hours)."""
    t = df.index.tz_convert("America/New_York")
    closed = ((t.weekday == 4) & (t.hour >= 17)) | (t.weekday == 5) | ((t.weekday == 6) & (t.hour < 17))
    return df[~closed]


def test_d1_opens_at_18_new_york_in_winter_and_summer():
    for start in ("2026-01-12", "2026-07-13"):           # EST and EDT weeks
        d = aggregate_ny(h1(start, 24 * 4), T.D1NY)
        opens = d.index.tz_convert("America/New_York")
        assert all(t.hour == 18 for t in opens[1:])
    assert block_start(pd.DatetimeIndex([ny("2026-01-13 17:59")]), T.D1NY)[0] == ny("2026-01-12 18:00")
    assert block_start(pd.DatetimeIndex([ny("2026-01-13 18:00")]), T.D1NY)[0] == ny("2026-01-13 18:00")
    assert ny("2026-01-12 18:00").hour == 23 and ny("2026-07-13 18:00").hour == 22


def test_h4_blocks_are_18_22_02_06_10_14_new_york():
    d = aggregate_ny(h1("2026-03-02 00:00", 24 * 3), T.H4NY)
    hours = {t.hour for t in d.index.tz_convert("America/New_York")}
    assert hours == {18, 22, 2, 6, 10, 14}


def test_ohlc_follow_mt5_rules():
    df = h1("2026-01-12 23:00", 24)                      # exactly one EST day, 18:00 → 18:00 NY
    d = aggregate_ny(df, T.D1NY)
    assert len(d) == 1
    row = d.iloc[0]
    assert row.open == df.open.iloc[0] and row.close == df.close.iloc[-1]
    assert row.high == df.high.max() and row.low == df.low.min()
    assert row.tick_volume == df.tick_volume.sum() and row.spread == df.spread.min()
    assert list(d.dtypes) == list(df.dtypes)


def test_week_has_five_days_and_starts_sunday_18_new_york():
    df = weekdays_only(h1("2026-01-09 00:00", 24 * 14))  # Fri 9 Jan .. Thu 22 Jan
    d = aggregate_ny(df, T.D1NY)
    days = d.index.tz_convert("America/New_York")
    assert all(t.weekday() in (6, 0, 1, 2, 3) for t in days)     # opens Sun..Thu evening
    w = aggregate_ny(df, T.W1NY)
    assert ny("2026-01-11 18:00") in w.index and ny("2026-01-18 18:00") in w.index


def test_sunday_reopen_hour_joins_monday_and_friday_evening_joins_friday():
    stamps = pd.DatetimeIndex([ny("2026-01-11 17:00"), ny("2026-01-16 18:00")])
    assert list(block_start(stamps, T.D1NY)) == [ny("2026-01-11 18:00"), ny("2026-01-15 18:00")]
    assert list(block_start(stamps, T.H4NY)) == [ny("2026-01-11 18:00"), ny("2026-01-16 14:00")]
    assert list(block_start(stamps, T.W1NY)) == [ny("2026-01-11 18:00"), ny("2026-01-11 18:00")]


def test_dst_change_days_do_not_split_or_merge_wrongly():
    for start in ("2026-03-06", "2026-10-30"):           # around spring forward / fall back
        df = weekdays_only(h1(start, 24 * 7))
        d = aggregate_ny(df, T.D1NY)
        assert d.tick_volume.sum() == df.tick_volume.sum()
        assert all(t.hour == 18 for t in d.index.tz_convert("America/New_York"))
        h4 = aggregate_ny(df, T.H4NY)
        assert h4.index.is_unique and h4.tick_volume.sum() == df.tick_volume.sum()
        assert set(h4.index.tz_convert("America/New_York").hour) <= {18, 22, 2, 3, 6, 10, 14}


def test_no_lookahead_each_candle_only_uses_its_own_bars():
    df = h1("2026-01-12 00:00", 24 * 5)
    full = aggregate_ny(df, T.H4NY)
    cut = aggregate_ny(df.iloc[:50], T.H4NY)
    pd.testing.assert_frame_equal(full.loc[cut.index[:-1]], cut.iloc[:-1])


def test_build_ny_writes_yearly_files(tmp_path):
    store = HistoryStore(tmp_path)
    store.save("EURUSD", T.H1, "2025", h1("2025-12-20", 24 * 20))
    counts = build_ny(store, "EURUSD", now=pd.Timestamp("2026-06-01", tz="UTC"))
    assert counts["D1NY"] > 0
    assert (tmp_path / "EURUSD" / "D1NY" / "2025.parquet").exists()
    assert (tmp_path / "EURUSD" / "D1NY" / "2026.partial.parquet").exists()
    assert len(store.load("EURUSD", T.D1NY)) == counts["D1NY"]
