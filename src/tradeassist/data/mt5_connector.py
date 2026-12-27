"""Read-only connection to a running, logged-in MT5 terminal.

Safety: this module can only call the read functions in ALLOWED_CALLS. Order functions
(order_send, order_check, positions_*, ...) are not reachable from here. Execution is
Phase 8 and will live in its own module.

Time: MT5 returns bar times on the broker's server clock. Everything leaving this module is
timezone-aware UTC, using `server_utc_offset_hours` from settings (Deriv = 0).
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import pandas as pd

from .symbols import SymbolMap
from .timeframes import Timeframe

ALLOWED_CALLS = frozenset({
    "initialize", "shutdown", "last_error", "terminal_info", "account_info",
    "symbol_info", "symbol_info_tick", "symbol_select", "copy_rates_range",
})

CANDLE_COLUMNS = ["open", "high", "low", "close", "tick_volume", "spread"]
_ACCOUNT_TYPES = {0: "DEMO", 1: "CONTEST", 2: "REAL"}


class MT5Error(RuntimeError):
    """The terminal refused a request or isn't available."""


@dataclass(frozen=True)
class TerminalInfo:
    server: str
    account_type: str        # DEMO / CONTEST / REAL. No login number or name is kept.
    currency: str
    leverage: int
    connected: bool


@dataclass(frozen=True)
class SymbolSpec:
    symbol: str              # standard name
    broker_name: str
    digits: int
    point: float
    contract_size: float
    volume_min: float
    volume_step: float
    volume_max: float
    tick_size: float
    tick_value: float


@dataclass(frozen=True)
class Tick:
    symbol: str
    time: datetime           # UTC
    bid: float
    ask: float

    @property
    def spread(self) -> float:
        return self.ask - self.bid


class MT5Connector:
    def __init__(self, symbols: SymbolMap, server_utc_offset_hours: float = 0, mt5_module=None):
        if mt5_module is None:
            import MetaTrader5 as mt5_module  # Windows-only package, imported lazily
        self._mt5 = mt5_module
        self.symbols = symbols
        self.offset = timedelta(hours=server_utc_offset_hours)
        self._connected = False

    # ---- plumbing -------------------------------------------------------
    def _call(self, name: str, *args, **kwargs):
        if name not in ALLOWED_CALLS:
            raise PermissionError(f"MT5 call {name!r} is not allowed: the connector is read-only")
        return getattr(self._mt5, name)(*args, **kwargs)

    def _error(self, what: str) -> MT5Error:
        return MT5Error(f"{what}: {self._call('last_error')}")

    def _require(self):
        if not self._connected:
            raise MT5Error("not connected: call connect() first")

    def _tf(self, tf) -> int:
        return getattr(self._mt5, f"TIMEFRAME_{Timeframe.parse(tf).value}")

    def _to_server(self, t: datetime) -> datetime:
        if t.tzinfo is None:
            raise ValueError("pass timezone-aware UTC datetimes, e.g. datetime(..., tzinfo=timezone.utc)")
        return t.astimezone(timezone.utc) + self.offset

    def _from_server(self, seconds) -> datetime:
        return datetime.fromtimestamp(int(seconds), timezone.utc) - self.offset

    # ---- connection -----------------------------------------------------
    def connect(self) -> TerminalInfo:
        if not self._call("initialize"):
            raise self._error("MT5 initialize failed (is the terminal running and logged in?)")
        self._connected = True
        info = self.terminal_info()
        if not info.connected:
            self.shutdown()
            raise MT5Error("terminal is running but not connected to the broker server")
        return info

    def shutdown(self):
        if self._connected:
            self._call("shutdown")
            self._connected = False

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, *exc):
        self.shutdown()

    def terminal_info(self) -> TerminalInfo:
        self._require()
        t, a = self._call("terminal_info"), self._call("account_info")
        if t is None or a is None:
            raise self._error("could not read terminal/account info")
        return TerminalInfo(server=a.server, account_type=_ACCOUNT_TYPES.get(a.trade_mode, str(a.trade_mode)),
                            currency=a.currency, leverage=a.leverage, connected=bool(t.connected))

    # ---- market data ----------------------------------------------------
    def _select(self, std: str) -> str:
        name = self.symbols.to_broker(std)
        if not self._call("symbol_select", name, True):
            raise self._error(f"symbol {name!r} ({std}) not available on this broker")
        return name

    def symbol_spec(self, std: str) -> SymbolSpec:
        self._require()
        name = self._select(std)
        i = self._call("symbol_info", name)
        if i is None:
            raise self._error(f"no symbol info for {name!r}")
        return SymbolSpec(std, name, i.digits, i.point, i.trade_contract_size, i.volume_min,
                          i.volume_step, i.volume_max, i.trade_tick_size, i.trade_tick_value)

    def tick(self, std: str) -> Tick:
        self._require()
        name = self._select(std)
        t = self._call("symbol_info_tick", name)
        if t is None:
            raise self._error(f"no tick for {name!r}")
        return Tick(std, self._from_server(t.time), t.bid, t.ask)

    def candles(self, std: str, tf, start: datetime, end: datetime) -> pd.DataFrame:
        """Candles whose open time is in [start, end), indexed by UTC open time.

        Keep requests modest (e.g. one month of M1); the history module splits big ranges.
        """
        self._require()
        if end <= start:
            raise ValueError("end must be after start")
        name = self._select(std)
        rates = self._call("copy_rates_range", name, self._tf(tf), self._to_server(start), self._to_server(end))
        if rates is None:
            raise self._error(f"copy_rates_range failed for {name!r} {tf}")
        df = pd.DataFrame(rates)
        if df.empty:
            return pd.DataFrame(columns=CANDLE_COLUMNS, index=pd.DatetimeIndex([], tz="UTC", name="time"))
        df["time"] = pd.to_datetime(df["time"].astype("int64"), unit="s", utc=True) - self.offset
        df = df.set_index("time")[CANDLE_COLUMNS]
        start_utc, end_utc = start.astimezone(timezone.utc), end.astimezone(timezone.utc)
        return df[(df.index >= start_utc) & (df.index < end_utc)]
