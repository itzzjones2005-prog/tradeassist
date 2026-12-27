"""A fake MetaTrader5 module so connector tests run without a terminal."""
from types import SimpleNamespace

import numpy as np

RATE_DTYPE = [("time", "<i8"), ("open", "<f8"), ("high", "<f8"), ("low", "<f8"), ("close", "<f8"),
              ("tick_volume", "<u8"), ("spread", "<i4"), ("real_volume", "<u8")]


_TF_MINUTES = {1: 1, 5: 5, 15: 15, 30: 30, 16385: 60, 16388: 240, 16408: 1440, 32769: 10080}


class FakeMT5:
    TIMEFRAME_M1, TIMEFRAME_M5, TIMEFRAME_M15, TIMEFRAME_M30 = 1, 5, 15, 30
    TIMEFRAME_H1, TIMEFRAME_H4, TIMEFRAME_D1, TIMEFRAME_W1 = 16385, 16388, 16408, 32769

    def __init__(self, available=("EURUSD", "Wall Street 30"), connected=True, init_ok=True,
                 server_offset_s=0, trade_mode=0, listed_from=None):
        self.available = set(available)
        self._connected, self._init_ok = connected, init_ok
        self.server_offset_s = server_offset_s
        self.trade_mode = trade_mode
        self.calls = []
        self.last_range = None
        self.listed_from = listed_from   # datetime: no candles before this (like a new index)
        self.range_calls = 0

    def _log(self, name):
        self.calls.append(name)

    def initialize(self):
        self._log("initialize"); return self._init_ok

    def shutdown(self):
        self._log("shutdown")

    def last_error(self):
        return (-1, "fake error")

    def terminal_info(self):
        return SimpleNamespace(connected=self._connected)

    def account_info(self):
        return SimpleNamespace(server="Deriv-Demo", trade_mode=self.trade_mode, currency="USD",
                               leverage=1000, login=12345678, name="Should Not Leak")

    def symbol_select(self, name, enable):
        return name in self.available

    def symbol_info(self, name):
        return SimpleNamespace(digits=5, point=1e-5, trade_contract_size=100000.0, volume_min=0.01,
                               volume_step=0.01, volume_max=100.0, trade_tick_size=1e-5, trade_tick_value=1.0)

    def symbol_info_tick(self, name):
        return SimpleNamespace(time=1_700_000_000 + self.server_offset_s, bid=1.1000, ask=1.1002)

    def copy_rates_range(self, name, tf, start, end):
        """One bar per minute on server time, between start and end (inclusive, like MT5)."""
        self.last_range = (start, end)
        self.range_calls += 1
        if self.listed_from is not None and start < self.listed_from:
            start = max(start, self.listed_from)
        step = 60 * _TF_MINUTES[tf]
        a, b = int(start.timestamp()), int(end.timestamp())
        times = np.arange(a - a % step + (step if a % step else 0), b + 1, step) if b >= a else np.array([], dtype="i8")
        out = np.zeros(len(times), dtype=RATE_DTYPE)
        out["time"] = times
        out["open"] = out["close"] = 1.1
        out["high"], out["low"] = 1.1005, 1.0995
        out["spread"] = 12
        return out

    # Order functions exist on the real module; the connector must never reach them.
    def order_send(self, *a, **k):
        raise AssertionError("order_send must never be called")
