import pandas as pd
import pytest

from tradeassist.strategy import zone_model as Z
from tradeassist.strategy.signal import Grade

from test_crt_model import inputs, market


def bars(rows, start="2026-11-02 08:00", freq="15min"):
    idx = pd.date_range(start, periods=len(rows), freq=freq, tz="UTC", name="time")
    o, h, l, c = zip(*rows)
    return pd.DataFrame({"open": o, "high": h, "low": l, "close": c, "tick_volume": 100, "spread": 1}, index=idx)


def test_rejection_pin_bar_and_engulfing():
    pin = bars([(1.0, 1.01, 0.97, 1.008)])                  # long lower wick, close in the top third
    assert Z.rejection(pin, 1, pin.index[0], pin.index[-1]) == "pin bar"
    eng = bars([(1.00, 1.002, 0.990, 0.992), (0.991, 1.004, 0.990, 1.003)])
    assert Z.rejection(eng, 1, eng.index[0], eng.index[-1]) == "engulfing candle"
    assert Z.rejection(eng, -1, eng.index[0], eng.index[-1]) == ""


SWING = [(1.0, 1.01, 1.000, 1.005), (1.0, 1.01, 0.998, 1.005), (1.0, 1.01, 0.990, 1.005),   # 2: swing low 0.990
         (1.0, 1.01, 0.997, 1.005), (1.0, 1.01, 0.999, 1.005), (1.0, 1.01, 1.000, 1.005)]


def test_swing_smt():
    ours = bars(SWING + [(1.0, 1.0, 0.985, 0.99)])          # our run takes the 0.990 swing low
    start = ours.index[-1]
    held = bars(SWING + [(1.0, 1.0, 0.993, 0.995)])         # partner stays above its swing low
    took = bars(SWING + [(1.0, 1.0, 0.980, 0.985)])
    assert Z.smt_run(ours, {"GBPUSD": held}, "EURUSD", 1, start, start) == ["GBPUSD"]
    assert Z.smt_run(ours, {"GBPUSD": took}, "EURUSD", 1, start, start) == []
    # inverse partner (DXY): it should have taken its swing HIGH; failing to = SMT
    dxy_held = bars([(1.0, 1.0 + 0.01 * (k == 2), 0.99, 1.0) for k in range(6)] + [(1.0, 1.005, 0.99, 1.0)])
    assert Z.smt_run(ours, {"DXY": dxy_held}, "EURUSD", 1, start, start) == ["DXY"]


def test_no_smt_without_taking_liquidity():
    ours = bars(SWING + [(1.0, 1.0, 0.993, 0.995)])         # our run stays above our swing low
    start = ours.index[-1]
    held = bars(SWING + [(1.0, 1.0, 0.995, 0.996)])
    assert Z.smt_run(ours, {"GBPUSD": held}, "EURUSD", 1, start, start) == []
    # ...unless it swept the zone's outer edge
    assert Z.smt_run(ours, {"GBPUSD": held}, "EURUSD", 1, start, start, zone_edge=0.994) == ["GBPUSD"]


@pytest.fixture(scope="module")
def run():
    m15 = market(seed=3)
    a, b = pd.Timestamp("2026-04-20", tz="UTC"), pd.Timestamp("2026-06-01", tz="UTC")
    sig, tab = Z.zone_setups(inputs(m15), a, b)
    return m15, a, b, sig, tab


def test_setups_are_at_a_zone(run):
    _, _, _, sig, tab = run
    assert len(sig) > 3
    for s in sig:
        assert s.model in ("S/R", "S&D") and s.grade >= Grade.A
        assert any("zone" in r or "support" in r or "resistance" in r for r in s.reasons)
    g = tab[tab.grade.notna()]
    up = g.direction == 1
    # the run's extreme reached the zone: at or below the top for buys, at or above the bottom for sells
    assert (g.extreme[up] <= g["zone top"][up]).all() and (g.extreme[~up] >= g["zone bottom"][~up]).all()


def test_no_lookahead(run):
    m15, a, b, sig, _ = run
    cut = pd.Timestamp("2026-05-14 09:00", tz="UTC")
    part, _ = Z.zone_setups(inputs(m15, end=cut), a, cut)
    key = lambda s: (s.known_at, s.side, s.model, s.grade, tuple(s.stars), s.alert_only)
    assert [key(s) for s in part] == [key(s) for s in sig if s.known_at < cut]
