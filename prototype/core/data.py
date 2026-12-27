"""Market data: MT5 terminal (read-only) with a synthetic fallback for offline testing."""
import numpy as np
import pandas as pd

TF_MAP = {"M1": 1, "M5": 5, "M15": 15, "M30": 30, "H1": 60, "H4": 240, "D1": 1440}


class MT5Data:
    """Read-only price feed from a locally running, logged-in MT5 terminal."""

    def __init__(self):
        import MetaTrader5 as mt5  # imported lazily so the rest works without it
        self.mt5 = mt5
        if not mt5.initialize():
            raise RuntimeError(f"MT5 initialize failed: {mt5.last_error()}")

    def _tf(self, tf):
        m = self.mt5
        return {
            "M1": m.TIMEFRAME_M1, "M5": m.TIMEFRAME_M5, "M15": m.TIMEFRAME_M15,
            "M30": m.TIMEFRAME_M30, "H1": m.TIMEFRAME_H1, "H4": m.TIMEFRAME_H4,
            "D1": m.TIMEFRAME_D1,
        }[tf]

    def candles(self, symbol, tf, bars=500):
        self.mt5.symbol_select(symbol, True)
        rates = self.mt5.copy_rates_from_pos(symbol, self._tf(tf), 0, bars)
        if rates is None or len(rates) == 0:
            raise RuntimeError(f"No data for {symbol} {tf}: {self.mt5.last_error()}")
        df = pd.DataFrame(rates)
        df["time"] = pd.to_datetime(df["time"], unit="s")
        return df.set_index("time")[["open", "high", "low", "close", "tick_volume"]]

    def shutdown(self):
        self.mt5.shutdown()


class SyntheticData:
    """Random-walk candles so the engine can be tested without MT5."""

    def __init__(self, seed=7):
        self.rng = np.random.default_rng(seed)

    def candles(self, symbol, tf, bars=500):
        """Build one M1 series per symbol, then resample so all timeframes agree."""
        base = self._base(symbol, bars * TF_MAP[tf] // 1 if TF_MAP[tf] > 1 else bars)
        if TF_MAP[tf] == 1:
            return base.tail(bars)
        agg = {"open": "first", "high": "max", "low": "min", "close": "last", "tick_volume": "sum"}
        return base.resample(f"{TF_MAP[tf]}min").agg(agg).dropna().tail(bars)

    def _base(self, symbol, need):
        cache = self.__dict__.setdefault("_cache", {})
        if symbol in cache and len(cache[symbol]) >= need:
            return cache[symbol]
        bars = max(need, 60 * 24 * 30)
        rng = np.random.default_rng(abs(hash(symbol)) % 2**32)
        self.rng = rng
        start = 1.10 if "USD" in symbol and not symbol.startswith("XAU") else 2000.0
        rets = self.rng.normal(0, 0.0003, bars) + 0.00005 * np.sin(np.arange(bars) / 2000)
        close = start * np.exp(np.cumsum(rets))
        open_ = np.r_[close[0], close[:-1]]
        spread = np.abs(self.rng.normal(0, 0.0002, bars)) * close
        high = np.maximum(open_, close) + spread
        low = np.minimum(open_, close) - spread
        idx = pd.date_range(end=pd.Timestamp.now().floor("min"), periods=bars,
                            freq="1min")
        cache[symbol] = pd.DataFrame({"open": open_, "high": high, "low": low, "close": close,
                             "tick_volume": self.rng.integers(100, 1000, bars)}, index=idx)
        return cache[symbol]

    def shutdown(self):
        pass
