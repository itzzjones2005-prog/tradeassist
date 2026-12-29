import pandas as pd
import pytest

from tradeassist.backtest.simulator import SimSettings, simulate
from tradeassist.strategy.signal import Grade, Signal

T0 = pd.Timestamp("2026-12-08 10:00", tz="UTC")          # a Tuesday


def m1(path, spread=0):
    """Minute candles from a list of (low, high) pairs; open / close at the middle."""
    idx = pd.date_range(T0, periods=len(path), freq="1min")
    lo, hi = [p[0] for p in path], [p[1] for p in path]
    mid = [(a + b) / 2 for a, b in path]
    return pd.DataFrame({"open": mid, "high": hi, "low": lo, "close": mid, "spread": spread}, index=idx)


def buy(**kw):
    p = kw.pop("plan", {})
    s = Signal(symbol="EURUSD", side=1, model=kw.pop("model", "S&D"), structure_tf="H4", confirm_tf="M15",
               known_at=T0, grade=Grade.A, entry=1.1000, stop=1.0990, tp1=kw.pop("tp1", 1.1030),
               tp2=kw.pop("tp2", 1.1040), runner=kw.pop("runner", 1.1050), **kw)
    s.plan = p
    return s


def sell(**kw):
    s = Signal(symbol="EURUSD", side=-1, model="S&D", structure_tf="H4", confirm_tf="M15", known_at=T0,
               grade=Grade.A, entry=1.1000, stop=1.1010, tp1=1.0970, tp2=1.0960, runner=1.0950, **kw)
    s.plan = {}
    return s


def test_all_targets():
    path = [(1.1005, 1.1010), (1.0998, 1.1004), (1.1001, 1.1031), (1.1020, 1.1041), (1.1035, 1.1052)]
    t = simulate(buy(), m1(path))
    assert t.status == "filled"
    assert t.r == pytest.approx(0.5 * 3 + 0.3 * 4 + 0.2 * 5)
    assert [x[3] for x in t.exits] == ["TP1", "TP2", "runner"]


def test_breakeven_after_tp1():
    path = [(1.0998, 1.1004), (1.1001, 1.1031), (1.0995, 1.1010)]
    t = simulate(buy(), m1(path))
    assert t.r == pytest.approx(0.5 * 3) and t.exits[-1][3] == "stop at breakeven"


def test_stop_with_slippage_and_same_candle_rule():
    path = [(1.0998, 1.1004), (1.0985, 1.1035)]                     # touches stop and TP1 together
    t = simulate(buy(), m1(path), s=SimSettings(slippage_points=5))  # 5 points = 0.00005
    assert t.exits[0][3] == "stop" and t.r == pytest.approx(-1.05)


def test_no_target_on_the_fill_candle():
    t = simulate(buy(), m1([(1.0998, 1.1035), (1.1010, 1.1020)] + [(1.1010, 1.1020)] * 3))
    assert t.status == "filled" and not t.exits[0][3].startswith("TP")   # ends by max hold / data, not TP1


def test_not_filled_when_tp1_comes_first():
    t = simulate(buy(), m1([(1.1005, 1.1031), (1.0995, 1.1000)]))
    assert t.status == "not filled: price reached TP1 first"


def test_cancelled_when_the_leg_ends():
    t = simulate(buy(plan={"leg_ended": T0 + pd.Timedelta(minutes=1)}), m1([(1.1005, 1.1010), (1.0995, 1.1000)]))
    assert t.status.startswith("not filled: order cancelled (leg ended")


def test_sell_pays_the_spread():
    # spread 10 points = 0.0001: the sell fills on the bid, its stop triggers on the ask
    path = [(1.0995, 1.1001), (1.0995, 1.10095)]                    # bid stays under the stop, the ask (+0.0001) reaches it
    t = simulate(sell(), m1(path, spread=10))
    assert t.status == "filled" and t.exits[0][3] == "stop"
    path2 = [(1.0995, 1.1001), (1.0975, 1.0995), (1.0955, 1.0980)]  # TP1 1.0970 needs ask <= it
    t2 = simulate(sell(), m1(path2, spread=10))
    assert [x[3] for x in t2.exits][:2] == ["TP1", "TP2"]


def test_fixed_2r_target():
    path = [(1.0998, 1.1004), (1.1001, 1.1021)]
    t = simulate(buy(), m1(path), s=SimSettings(targets="2R"))
    assert t.r == pytest.approx(2.0) and t.exits[0][3] == "2R"


def test_crt_time_exit():
    exp = T0 + pd.Timedelta(minutes=2)
    step = pd.Timedelta(minutes=2)
    stf = pd.DataFrame({"open": [1.1, 1.1], "high": [1.1015, 1.1015], "low": [1.0995, 1.0995], "close": [1.1005, 1.1005]},
                       index=[exp, exp + step])                     # closes mid-range: no expansion
    path = [(1.0998, 1.1004)] + [(1.1004, 1.1010)] * 8
    t = simulate(buy(model="CRT", plan={"exp_time": exp, "htf_step": step}), m1(path), stf)
    assert t.exits[-1][3] == "time exit" and t.exits[-1][0] == exp + step + pd.Timedelta(minutes=1)


def test_commission_in_r():
    path = [(1.0998, 1.1004), (1.1001, 1.1021)]
    t = simulate(buy(), m1(path), s=SimSettings(targets="2R", commission=0.0001))
    assert t.r == pytest.approx(2.0 - 0.1)


def test_leg_re_anchors_on_a_new_extreme():
    # anchor low 1.0990, first extreme 1.1010, then a new extreme 1.1025 before the retrace (TP1 1.1030 not
    # touched); the order moves to the new leg's 0.705 = 1.1025 - 0.705 * 0.0035
    path = [(1.0990, 1.1000), (1.0995, 1.1010), (1.1003, 1.1008),   # anchor, extreme, close back = fixed
            (1.1005, 1.1025), (1.1018, 1.1024), (1.1001, 1.1008),   # new extreme, then fixed again
            (1.0998, 1.1010), (1.1005, 1.1031), (1.1020, 1.1041), (1.1035, 1.1052)]
    bars = m1(path)
    s = buy(plan={"leg_from": T0, "leg_ended": T0 + pd.Timedelta(minutes=3), "leg_end_reason": "new extreme first"})
    s.known_at = T0 + pd.Timedelta(minutes=3)
    s.entry = 1.10031                                                # first leg 0.705 (never reached)
    from tradeassist.backtest.simulator import order_windows
    w = order_windows(s, bars)
    assert len(w) >= 2 and w[1][3] == "re-anchored leg" and w[1][2] == pytest.approx(1.1025 - 0.705 * 0.0035)
    t = simulate(s, bars, ltf=bars)
    assert t.status == "filled" and t.entry == pytest.approx(w[1][2])
    no = simulate(s, bars)                                           # without the confirmation TF
    assert no.status.startswith("not filled: order cancelled (leg ended")
