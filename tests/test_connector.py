from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from fakes import FakeMT5
from tradeassist.config import load_settings
from tradeassist.data.mt5_connector import ALLOWED_CALLS, MT5Connector, MT5Error
from tradeassist.data.symbols import SymbolMap, UnknownSymbolError
from tradeassist.data.timeframes import Timeframe

UTC = timezone.utc
SRC = Path(__file__).resolve().parents[1] / "src" / "tradeassist" / "data" / "mt5_connector.py"


@pytest.fixture
def symbols():
    return SymbolMap.from_settings(load_settings())


def make(symbol_map, **kw):
    offset = kw.pop("offset_h", 0)
    fake = FakeMT5(server_offset_s=offset * 3600, **kw)
    return MT5Connector(symbol_map, server_utc_offset_hours=offset, mt5_module=fake), fake


# ---- symbol map -----------------------------------------------------------
def test_symbol_map_matches_confirmed_list(symbols):
    assert symbols.traded == ("EURUSD", "GBPUSD", "USDJPY", "XAUUSD", "US30", "NAS100")
    assert symbols.partners == ("XAGUSD", "US500", "DXY")
    assert symbols.to_broker("US30") == "Wall Street 30"
    assert symbols.to_broker("NAS100") == "US Tech 100"
    assert symbols.to_broker("EURUSD") == "EURUSD"
    assert symbols.to_standard("DXYUSD") == "DXY"
    assert not symbols.is_traded("DXY")


def test_unknown_symbol_rejected(symbols):
    with pytest.raises(UnknownSymbolError):
        symbols.to_broker("BTCUSD")


def test_symbol_map_rejects_overlap_and_duplicates():
    with pytest.raises(ValueError):
        SymbolMap(traded=("EURUSD",), partners=("EURUSD",))
    with pytest.raises(ValueError):
        SymbolMap(traded=("A", "B"), broker_names={"A": "X", "B": "X"})


def test_timeframes():
    assert Timeframe.parse("H4").minutes == 240
    with pytest.raises(ValueError):
        Timeframe.parse("H2")


# ---- read-only safety -----------------------------------------------------
def test_order_functions_not_allowed():
    for bad in ["order_send", "order_check", "positions_get", "orders_get", "history_deals_get"]:
        assert bad not in ALLOWED_CALLS


def test_disallowed_call_raises(symbols):
    conn, fake = make(symbols)
    with pytest.raises(PermissionError):
        conn._call("order_send", {})
    assert "order_send" not in fake.calls


def test_source_never_mentions_order_functions():
    text = SRC.read_text(encoding="utf-8")
    code = text.split('"""', 2)[2]  # skip the module docstring, which explains the rule
    for bad in ["order_send", "order_check", "positions_get"]:
        assert bad not in code


# ---- connection -----------------------------------------------------------
def test_connect_reports_account_without_login(symbols):
    conn, _ = make(symbols)
    info = conn.connect()
    assert info.server == "Deriv-Demo" and info.account_type == "DEMO"
    assert "12345678" not in repr(info) and "Should Not Leak" not in repr(info)


def test_connect_fails_cleanly(symbols):
    with pytest.raises(MT5Error):
        make(symbols, init_ok=False)[0].connect()
    conn, fake = make(symbols, connected=False)
    with pytest.raises(MT5Error, match="not connected"):
        conn.connect()
    assert "shutdown" in fake.calls


def test_calls_need_connection(symbols):
    conn, _ = make(symbols)
    with pytest.raises(MT5Error):
        conn.candles("EURUSD", "M1", datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 1, 2, tzinfo=UTC))


def test_context_manager_shuts_down(symbols):
    conn, fake = make(symbols)
    with conn:
        pass
    assert fake.calls[-1] == "shutdown"


# ---- candles and time -----------------------------------------------------
def test_candles_are_utc_and_end_exclusive(symbols):
    conn, _ = make(symbols)
    conn.connect()
    start, end = datetime(2026, 1, 5, 10, tzinfo=UTC), datetime(2026, 1, 5, 11, tzinfo=UTC)
    df = conn.candles("EURUSD", "M1", start, end)
    assert str(df.index.tz) == "UTC"
    assert df.index[0] == start and df.index[-1] == end - timedelta(minutes=1)
    assert len(df) == 60
    assert list(df.columns) == ["open", "high", "low", "close", "tick_volume", "spread"]


@pytest.mark.parametrize("offset_h", [2, -5])
def test_server_offset_converted_to_utc(symbols, offset_h):
    conn, fake = make(symbols, offset_h=offset_h)
    conn.connect()
    start, end = datetime(2026, 1, 5, 10, tzinfo=UTC), datetime(2026, 1, 5, 11, tzinfo=UTC)
    df = conn.candles("EURUSD", "M1", start, end)
    assert fake.last_range[0] == start + timedelta(hours=offset_h)  # asked in server time
    assert df.index[0] == start and len(df) == 60                   # returned in UTC
    assert conn.tick("EURUSD").time == datetime.fromtimestamp(1_700_000_000, UTC)


def test_naive_datetimes_rejected(symbols):
    conn, _ = make(symbols)
    conn.connect()
    with pytest.raises(ValueError, match="timezone-aware"):
        conn.candles("EURUSD", "M1", datetime(2026, 1, 5), datetime(2026, 1, 6))


def test_mapped_name_used_and_missing_symbol_errors(symbols):
    conn, _ = make(symbols, available=("EURUSD", "Wall Street 30"))
    conn.connect()
    assert conn.symbol_spec("US30").broker_name == "Wall Street 30"
    with pytest.raises(MT5Error, match="not available"):
        conn.symbol_spec("NAS100")


def test_tick_spread(symbols):
    conn, _ = make(symbols)
    conn.connect()
    assert conn.tick("EURUSD").spread == pytest.approx(0.0002)
