import pandas as pd
import pytest

from tradeassist.strategy import crt_model as M
from tradeassist.strategy import plan as PL
from tradeassist.strategy import zone_model as Z
from tradeassist.strategy.signal import Grade

from test_crt_model import inputs, market


def test_point_size():
    assert PL.point_size("EURUSD", 1.07) == 1e-5 and PL.point_size("USDJPY", 160) == 0.001
    assert PL.point_size("XAUUSD", 3600) == 0.01 and PL.point_size("NAS100", 25000) == 0.01


@pytest.fixture(scope="module")
def run():
    m15 = market(seed=11)
    a, b = pd.Timestamp("2026-04-20", tz="UTC"), pd.Timestamp("2026-06-01", tz="UTC")
    inp = inputs(m15)
    P = PL.PlanContext.build(inp)
    crt, _ = M.crt_setups(inp, a, b, plan=P)
    zones, _ = Z.zone_setups(inp, a, b, plan=P)
    return m15, a, b, crt + zones


def test_every_graded_signal_has_a_plan(run):
    _, _, _, sigs = run
    planned = [s for s in sigs if s.grade >= Grade.A]
    assert len(planned) > 5
    for s in planned:
        assert s.entry is not None and s.stop is not None
        assert (s.entry - s.stop) * s.side > 0                    # stop on the losing side
        anchor = s.plan["leg_anchor"]
        assert (s.stop - anchor) * s.side < 0                     # beyond the protected swing
        lo, hi = sorted((s.plan["ote"][0.62], s.plan["ote"][0.79]))
        assert lo - 1e-9 <= s.entry <= hi + 1e-9                  # inside the OTE zone
        assert s.known_at >= s.plan["setup_at"]                   # never before the setup was known
        if s.tp1 is not None and not s.alert_only:
            assert s.rr_tp1 >= 2.0                                # the 2R gate


def test_under_2r_is_alert_only(run):
    _, _, _, sigs = run
    for s in sigs:
        if s.rr_tp1 is not None and round(s.rr_tp1, 6) < 2.0:
            assert s.alert_only


def test_no_lookahead(run):
    m15, a, b, sigs = run
    cut = pd.Timestamp("2026-05-15 13:00", tz="UTC")
    inp = inputs(m15, end=cut)
    P = PL.PlanContext.build(inp)
    crt, _ = M.crt_setups(inp, a, cut, plan=P)
    zones, _ = Z.zone_setups(inp, a, cut, plan=P)
    key = lambda s: (s.known_at, s.side, s.model, s.grade, s.entry, s.stop, s.tp1, s.tp2, s.alert_only,
                     tuple(s.stars))
    part = sorted(key(s) for s in crt + zones if s.grade >= Grade.A)
    # signals whose setup was known well before the cut (their leg could fix after it)
    full = sorted(key(s) for s in sigs if s.grade >= Grade.A and s.known_at < cut
                  and s.plan["setup_at"] < cut - pd.Timedelta(hours=12))
    assert set(full) <= set(part)


def test_a_plus_only_with_the_bias(run):
    _, _, _, sigs = run
    for s in sigs:
        if s.grade == Grade.A_PLUS:
            assert not any("against this trade" in r for r in s.reasons)
