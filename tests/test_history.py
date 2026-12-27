from datetime import datetime, timezone

import pytest

from fakes import FakeMT5
from tradeassist.config import load_settings
from tradeassist.data.history import HistoryStore, download, periods
from tradeassist.data.mt5_connector import MT5Connector
from tradeassist.data.symbols import SymbolMap
from tradeassist.data.timeframes import Timeframe

UTC = timezone.utc


def connect(**kw):
    fake = FakeMT5(**kw)
    conn = MT5Connector(SymbolMap.from_settings(load_settings()), 0, mt5_module=fake)
    conn.connect()
    return conn, fake


def at(*a):
    return lambda: datetime(*a, tzinfo=UTC)


# ---- periods --------------------------------------------------------------
def test_m1_periods_are_months_and_cover_year_end():
    ps = list(periods(Timeframe.M1, datetime(2025, 11, 20, tzinfo=UTC), datetime(2026, 2, 3, tzinfo=UTC)))
    assert [p.label for p in ps] == ["2025-11", "2025-12", "2026-01", "2026-02"]
    assert ps[1].end == ps[2].start == datetime(2026, 1, 1, tzinfo=UTC)


def test_higher_tf_periods_are_years():
    ps = list(periods(Timeframe.H1, datetime(2024, 5, 1, tzinfo=UTC), datetime(2026, 1, 1, tzinfo=UTC)))
    assert [p.label for p in ps] == ["2024", "2025"]


# ---- download -------------------------------------------------------------
def test_download_stores_months_without_overlap(tmp_path):
    conn, _ = connect()
    store = HistoryStore(tmp_path)
    rep = download(conn, store, "EURUSD", "M1", datetime(2026, 1, 1, tzinfo=UTC), now=at(2026, 3, 1, 12))
    assert rep.fetched == 3 and rep.skipped == 0
    df = store.load("EURUSD", "M1")
    assert df.index.is_unique and df.index.is_monotonic_increasing
    assert df.index[0] == datetime(2026, 1, 1, tzinfo=UTC)
    assert df.index[-1] < datetime(2026, 3, 1, 12, tzinfo=UTC)
    assert len(df) == (31 + 28) * 1440 + 12 * 60


def test_rerun_skips_complete_periods_and_refreshes_current(tmp_path):
    conn, fake = connect()
    store = HistoryStore(tmp_path)
    download(conn, store, "EURUSD", "M1", datetime(2026, 1, 1, tzinfo=UTC), now=at(2026, 3, 1, 12))
    calls = fake.range_calls
    rep = download(conn, store, "EURUSD", "M1", datetime(2026, 1, 1, tzinfo=UTC), now=at(2026, 3, 2, 12))
    assert rep.skipped == 2 and rep.fetched == 1          # only March again
    assert fake.range_calls == calls + 1
    assert store.load("EURUSD", "M1").index[-1] >= datetime(2026, 3, 2, 11, tzinfo=UTC)


def test_month_that_was_current_is_completed_next_run(tmp_path):
    conn, _ = connect()
    store = HistoryStore(tmp_path)
    download(conn, store, "EURUSD", "M1", datetime(2026, 2, 1, tzinfo=UTC), now=at(2026, 2, 10))
    download(conn, store, "EURUSD", "M1", datetime(2026, 2, 1, tzinfo=UTC), now=at(2026, 3, 5))
    feb = store.load("EURUSD", "M1", datetime(2026, 2, 1, tzinfo=UTC), datetime(2026, 3, 1, tzinfo=UTC))
    assert len(feb) == 28 * 1440


def test_months_before_listing_saved_empty_and_not_refetched(tmp_path):
    conn, fake = connect(listed_from=datetime(2026, 2, 1, tzinfo=UTC))
    store = HistoryStore(tmp_path)
    download(conn, store, "US30", "M1", datetime(2026, 1, 1, tzinfo=UTC), now=at(2026, 3, 1, 1))
    assert store.has("US30", "M1", "2026-01")
    assert store.load("US30", "M1").index[0] == datetime(2026, 2, 1, tzinfo=UTC)
    calls = fake.range_calls
    download(conn, store, "US30", "M1", datetime(2026, 1, 1, tzinfo=UTC), now=at(2026, 3, 1, 2))
    assert fake.range_calls == calls + 1                  # January not asked again


def test_load_range_and_empty(tmp_path):
    conn, _ = connect()
    store = HistoryStore(tmp_path)
    assert store.load("EURUSD", "H1").empty
    download(conn, store, "EURUSD", "H1", datetime(2025, 1, 1, tzinfo=UTC), now=at(2026, 1, 2))
    day = store.load("EURUSD", "H1", datetime(2025, 6, 1, tzinfo=UTC), datetime(2025, 6, 2, tzinfo=UTC))
    assert len(day) == 24


def test_no_half_written_files(tmp_path):
    conn, _ = connect()
    store = HistoryStore(tmp_path)
    download(conn, store, "EURUSD", "D1", datetime(2024, 1, 1, tzinfo=UTC), now=at(2026, 1, 2))
    assert not list(tmp_path.rglob("*.tmp"))


def test_partial_file_replaced_when_period_completes(tmp_path):
    conn, _ = connect()
    store = HistoryStore(tmp_path)
    download(conn, store, "EURUSD", "M1", datetime(2026, 2, 1, tzinfo=UTC), now=at(2026, 2, 10))
    folder = tmp_path / "EURUSD" / "M1"
    assert (folder / "2026-02.partial.parquet").exists() and not store.has("EURUSD", "M1", "2026-02")
    download(conn, store, "EURUSD", "M1", datetime(2026, 2, 1, tzinfo=UTC), now=at(2026, 3, 5))
    assert store.has("EURUSD", "M1", "2026-02")
    assert not (folder / "2026-02.partial.parquet").exists()
    assert store.load("EURUSD", "M1").index.is_unique


def test_refused_requests_are_retried(tmp_path):
    conn, fake = connect()
    real, fails = fake.copy_rates_range, {"n": 2}

    def flaky(*a):
        if fails["n"]:
            fails["n"] -= 1
            return None          # what MT5 does while it's still fetching history
        return real(*a)
    fake.copy_rates_range = flaky
    waits = []
    rep = download(conn, HistoryStore(tmp_path), "EURUSD", "D1", datetime(2025, 1, 1, tzinfo=UTC),
                   now=at(2026, 1, 2), sleep=waits.append)
    assert waits == [2, 5] and rep.fetched == 2


def test_gives_up_after_all_retries(tmp_path):
    from tradeassist.data.mt5_connector import MT5Error
    conn, fake = connect()
    fake.copy_rates_range = lambda *a: None
    with pytest.raises(MT5Error):
        download(conn, HistoryStore(tmp_path), "EURUSD", "D1", datetime(2025, 1, 1, tzinfo=UTC),
                 now=at(2026, 1, 2), sleep=lambda s: None)
