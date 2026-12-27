"""Phase 1 step 4: live spread recording."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pandas as pd
import pytest

from tradeassist.data.mt5_connector import MT5Error, Tick
from tradeassist.data.spreads import SpreadRecorder, SpreadStore, normal_spread, spread_profile

UTC = timezone.utc
T0 = datetime(2026, 11, 4, 9, 0, tzinfo=UTC)


class Clock:
    def __init__(self, t=T0):
        self.t = t

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += timedelta(seconds=s)


class StubConn:
    """Ticks per symbol: a function of the current time returning (tick_time, bid, ask) or an error."""
    def __init__(self, clock, quotes, points=None):
        self.clock, self.quotes, self.points = clock, quotes, points or {}
        self.calls = []

    def symbol_spec(self, sym):
        return SimpleNamespace(point=self.points.get(sym, 1e-5))

    def tick(self, sym):
        self.calls.append(sym)
        q = self.quotes[sym](self.clock())
        if isinstance(q, Exception):
            raise q
        t, bid, ask = q
        return Tick(sym, t, bid, ask)


def live(spread=0.0002):
    return lambda now: (now - timedelta(seconds=1), 1.1, 1.1 + spread)


def frozen(at):
    return lambda now: (at, 1.1, 1.1002)


def make(tmp_path, quotes, **kw):
    clock = Clock()
    conn = StubConn(clock, quotes, **kw)
    store = SpreadStore(tmp_path)
    return SpreadRecorder(conn, store, list(quotes), now=clock), store, clock, conn


def test_open_market_is_recorded_in_points(tmp_path):
    rec, store, clock, _ = make(tmp_path, {"EURUSD": live(0.00012), "XAUUSD": live(0.15)},
                                points={"XAUUSD": 0.01})
    res = rec.sample()
    assert res.recorded == ["EURUSD", "XAUUSD"] and not res.closed
    rec.flush()
    assert store.load("EURUSD").spread_points.tolist() == [12.0]
    assert store.load("XAUUSD").spread_points.tolist() == [15.0]
    assert str(store.load("EURUSD").index.tz) == "UTC"


def test_closed_market_is_not_recorded(tmp_path):
    rec, store, clock, _ = make(tmp_path, {"EURUSD": frozen(T0 - timedelta(hours=40)), "US30": live()})
    res = rec.sample()
    assert res.closed == ["EURUSD"] and res.recorded == ["US30"]
    rec.flush()
    assert store.load("EURUSD").empty


def test_bad_quotes_are_skipped_and_errors_do_not_stop_the_others(tmp_path):
    rec, store, clock, _ = make(tmp_path, {
        "EURUSD": lambda now: (now, 1.1002, 1.1000),          # ask below bid
        "GBPUSD": lambda now: MT5Error("Terminal: Call failed"),
        "USDJPY": live(),
    })
    res = rec.sample()
    assert res.closed == ["EURUSD"] and res.failed == ["GBPUSD"] and res.recorded == ["USDJPY"]


def test_same_tick_is_stored_once(tmp_path):
    at = T0 - timedelta(seconds=5)
    rec, store, clock, _ = make(tmp_path, {"EURUSD": frozen(at)})
    rec.sample(); rec.sample(); rec.sample()
    assert rec.flush() == 1


def test_run_stops_at_until_flushes_and_backs_off_when_all_closed(tmp_path):
    state = {"open": True}
    quotes = {"EURUSD": lambda now: (now, 1.1, 1.1002) if state["open"] else (T0, 1.1, 1.1002)}
    rec, store, clock, conn = make(tmp_path, quotes)
    n = rec.run(interval_s=5, flush_every_s=60, until=T0 + timedelta(minutes=10), sleep=clock.sleep)
    assert n == 10 * 60 // 5
    assert len(store.load("EURUSD")) == n
    # closed: one check a minute, nothing stored
    state["open"] = False
    calls = len(conn.calls)
    clock.t = T0 + timedelta(hours=1)
    rec.run(interval_s=5, until=clock.t + timedelta(minutes=10), sleep=clock.sleep)
    assert len(conn.calls) - calls == 10
    assert len(store.load("EURUSD")) == n


def test_flush_happens_even_when_stopped_by_ctrl_c(tmp_path):
    rec, store, clock, _ = make(tmp_path, {"EURUSD": live()})

    def sleep(s):
        clock.sleep(s)
        if clock.t > T0 + timedelta(seconds=20):
            raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        rec.run(interval_s=5, sleep=sleep)
    assert len(store.load("EURUSD")) == 5


def test_files_are_split_by_utc_day_and_append(tmp_path):
    store = SpreadStore(tmp_path)
    idx = pd.DatetimeIndex(["2026-11-04 23:59:58", "2026-11-05 00:00:03"], tz="UTC", name="time")
    store.append("EURUSD", pd.DataFrame({"bid": 1.1, "ask": 1.1002, "spread_points": [2.0, 3.0]}, index=idx))
    store.append("EURUSD", pd.DataFrame({"bid": 1.1, "ask": 1.1002, "spread_points": [4.0]},
                                        index=pd.DatetimeIndex(["2026-11-05 00:00:08"], tz="UTC", name="time")))
    assert sorted(p.name for p in (tmp_path / "EURUSD").iterdir()) == ["2026-11-04.parquet", "2026-11-05.parquet"]
    assert store.load("EURUSD").spread_points.tolist() == [2.0, 3.0, 4.0]
    assert not list(tmp_path.rglob("*.tmp"))


def test_profile_and_normal_spread():
    idx = pd.date_range("2026-11-04 08:00", periods=120, freq="1min", tz="UTC")
    s = pd.Series([2.0] * 50 + [4.0] * 10 + [3.0] * 60, index=idx)
    p = spread_profile(s)
    assert list(p.index) == [8, 9]
    assert normal_spread(p, 8) == 2.0 and normal_spread(p, 9) == 3.0
    assert p.loc[8, "max"] == 4.0 and p.loc[9, "samples"] == 60
    assert normal_spread(p, 21) is None
    assert spread_profile(pd.Series(dtype=float)).empty


def test_recorder_only_reads_prices():
    import inspect
    from tradeassist.data import spreads
    src = inspect.getsource(spreads)
    for word in ("order_send", "order_check", "positions_get", "Position"):
        assert word not in src


def test_command_runs_end_to_end(tmp_path, monkeypatch, capsys):
    """The real command, with a fake terminal whose markets are closed."""
    import time
    from fakes import FakeMT5
    from tradeassist import record_spreads
    from tradeassist.data.mt5_connector import MT5Connector

    avail = ("EURUSD", "GBPUSD", "USDJPY", "XAUUSD", "Wall Street 30", "US Tech 100",
             "XAGUSD", "US SP 500", "DXYUSD")
    monkeypatch.setattr(record_spreads, "MT5Connector",
                        lambda sm, off: MT5Connector(sm, off, mt5_module=FakeMT5(available=avail)))
    monkeypatch.setattr(record_spreads, "ROOT", tmp_path)
    monkeypatch.setattr(time, "sleep", lambda s: None)
    assert record_spreads.main(["--hours", "0.0001"]) == 0
    out = capsys.readouterr().out
    assert "Connected: Deriv-Demo (DEMO)" in out and "closed: EURUSD" in out and "0 samples" in out
    assert record_spreads.main(["--summary"]) == 0
