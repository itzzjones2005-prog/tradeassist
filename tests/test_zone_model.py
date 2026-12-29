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


def test_smt_run_positive_partner():
    ours = bars([(1.0, 1.01, 0.99, 1.0)] * 30 + [(1.0, 1.0, 0.98, 0.99)])     # we take the low
    held = ours.copy()
    held.iloc[-1] = [1.0, 1.0, 0.995, 0.999, 100, 1]                          # partner doesn't
    took = ours.copy()
    start = ours.index[-1]
    assert Z.smt_run(ours, {"GBPUSD": held}, "EURUSD", 1, start, start) == ["GBPUSD"]
    assert Z.smt_run(ours, {"GBPUSD": took}, "EURUSD", 1, start, start) == []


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
