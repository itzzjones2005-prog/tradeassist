"""Read-only checks against the real terminal. Skipped by default; run with:  pytest -m live"""
from datetime import datetime, timedelta, timezone

import pytest

from tradeassist.config import load_settings
from tradeassist.data.mt5_connector import MT5Connector
from tradeassist.data.symbols import SymbolMap

pytestmark = pytest.mark.live


@pytest.fixture(scope="module")
def conn():
    s = load_settings()
    c = MT5Connector(SymbolMap.from_settings(s), s["server_utc_offset_hours"])
    c.connect()
    yield c
    c.shutdown()


def test_demo_account(conn):
    assert conn.terminal_info().account_type == "DEMO"


def test_every_symbol_available(conn):
    for std in conn.symbols.all:
        assert conn.symbol_spec(std).digits >= 0


def test_recent_m1_candles(conn):
    end = datetime.now(timezone.utc)
    df = conn.candles("EURUSD", "M1", end - timedelta(days=10), end)
    assert len(df) > 1000
    assert (df["high"] >= df["low"]).all()


def test_server_clock_is_utc(conn):
    # Crypto trades 24/7, so its last tick is near "now" if the server clock is UTC.
    # BTCUSD isn't on our list, so read it straight from the terminal (read-only call).
    t = conn._call("symbol_info_tick", "BTCUSD")
    lag = datetime.now(timezone.utc).timestamp() - t.time
    assert abs(lag) < 15 * 60


def test_live_spread_sample_has_no_failures():
    from datetime import datetime, timezone
    from tradeassist.data.spreads import SpreadRecorder, SpreadStore
    settings = load_settings()
    sm = SymbolMap.from_settings(settings)
    import tempfile
    with MT5Connector(sm, settings["server_utc_offset_hours"]) as conn, tempfile.TemporaryDirectory() as d:
        res = SpreadRecorder(conn, SpreadStore(d), list(sm.all)).sample()
    assert not res.failed
    assert sorted(res.recorded + res.closed) == sorted(sm.all)


def test_built_m5_m15_match_the_brokers_own():
    """M5/M15 built from stored M1 must equal MT5's own candles (one recent stored week)."""
    import numpy as np
    import pandas as pd
    from tradeassist.config import ROOT
    from tradeassist.data.history import HistoryStore
    settings = load_settings()
    sm = SymbolMap.from_settings(settings)
    store = HistoryStore(ROOT / settings["history"]["folder"])
    cols = ["open", "high", "low", "close", "tick_volume", "spread"]
    with MT5Connector(sm, settings["server_utc_offset_hours"]) as conn:
        for sym in sm.all:
            for tf in ("M5", "M15"):
                mine = store.load(sym, tf)
                if mine.empty:
                    pytest.skip(f"{sym} {tf} not built yet: run the history download")
                b = mine.index[-1].normalize() - pd.Timedelta(days=1)
                a = b - pd.Timedelta(days=7)
                mine = mine[(mine.index >= a) & (mine.index < b)]
                ref = conn.candles(sym, tf, a.to_pydatetime(), b.to_pydatetime())
                assert mine.index.equals(ref.index), (sym, tf)
                assert np.allclose(mine[cols].to_numpy(float), ref[cols].to_numpy(float), rtol=1e-7, atol=0), (sym, tf)
