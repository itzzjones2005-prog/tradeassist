import pandas as pd
import pytest

from tradeassist.backtest import portfolio as pf
from tradeassist.backtest.simulator import Trade

T = lambda s: pd.Timestamp(s, tz="UTC")


def trade(fill, exit_, r, sym="EURUSD", tf="H4"):
    t = Trade(sym, "CRT", 1, "A", 3, T(fill) - pd.Timedelta(minutes=30), 1.1, 1.09, status="filled",
              filled_at=T(fill), exit_at=T(exit_), r=r, structure_tf=tf)
    return t


def test_metrics():
    tr = [trade("2026-12-01 14:00", "2026-12-01 15:00", 2.0), trade("2026-12-02 14:00", "2026-12-02 15:00", -1.0),
          trade("2026-12-03 14:00", "2026-12-03 15:00", -1.0), trade("2026-12-04 14:00", "2026-12-04 15:00", 3.0)]
    m = pf.metrics(tr)
    assert m["trades"] == 4 and m["win rate"] == 0.5 and m["total R"] == 3.0
    assert m["average R"] == 0.75 and m["profit factor"] == 2.5
    assert m["max drawdown R"] == 2.0 and m["longest losing streak"] == 2


def test_one_trade_per_symbol():
    a = trade("2026-12-01 14:00", "2026-12-01 18:00", 1.0, tf="H4")
    b = trade("2026-12-01 15:00", "2026-12-01 16:00", 1.0, tf="H1")          # same symbol, still open
    c = trade("2026-12-01 15:00", "2026-12-01 16:00", 1.0, sym="XAUUSD")
    taken, skipped = pf.apply_portfolio([a, b, c])
    assert taken == [a, c] and skipped[0][0] is b and "already in a trade" in skipped[0][1]


def test_daily_limits():
    day = [trade(f"2026-12-01 {h}:00", f"2026-12-01 {h}:30", r, sym=s)
           for h, r, s in ((13, -1.0, "EURUSD"), (14, -1.0, "GBPUSD"), (15, 2.0, "XAUUSD"))]
    taken, skipped = pf.apply_portfolio(day)
    assert len(taken) == 2 and "losses in a row" in skipped[0][1]
    many = [trade(f"2026-12-02 {h}:00", f"2026-12-02 {h}:30", 1.0, sym=s)
            for h, s in ((13, "EURUSD"), (14, "GBPUSD"), (15, "XAUUSD"), (16, "USDJPY"))]
    taken, skipped = pf.apply_portfolio(many)
    assert len(taken) == 3 and "3 trades today" in skipped[0][1]


def test_session():
    assert pf.session(T("2026-12-01 14:30")) == "New York AM"      # 09:30 NY
    assert pf.session(T("2026-12-01 08:00")) == "London"           # 03:00 NY
    assert pf.session(T("2026-12-02 02:00")) == "Asia"             # 21:00 NY
    assert pf.session(T("2026-12-01 19:00")) == "New York PM"
