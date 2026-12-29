import numpy as np
import pandas as pd
import pytest

from tradeassist.strategy import crt_model as M
from tradeassist.strategy.signal import Grade


def agg(df, rule):
    return df.resample(rule, label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "tick_volume": "sum", "spread": "max"}).dropna()


def market(n=12000, seed=7):
    r = np.random.default_rng(seed)
    c = 1.10 + np.cumsum(r.normal(0, 0.0004, n))
    o = np.r_[c[0], c[:-1]]
    h = np.maximum(o, c) + r.exponential(0.00015, n)
    l = np.minimum(o, c) - r.exponential(0.00015, n)
    idx = pd.date_range("2026-03-02", periods=n, freq="15min", tz="UTC", name="time")
    m15 = pd.DataFrame({"open": o, "high": h, "low": l, "close": c, "tick_volume": 100, "spread": 1}, index=idx)
    return m15


def inputs(m15, end=None):
    if end is not None:
        m15 = m15[m15.index < end]
    h1, h4 = agg(m15, "1h"), agg(m15, "4h")
    return M.Inputs("EURUSD", "H4", h4, m15, agg(m15, "7D"), agg(m15, "1D"), h4, h1, {})


@pytest.fixture(scope="module")
def run():
    m15 = market()
    a, b = pd.Timestamp("2026-04-20", tz="UTC"), pd.Timestamp("2026-06-01", tz="UTC")
    sig, tab = M.crt_setups(inputs(m15), a, b)
    return m15, a, b, sig, tab


@pytest.mark.parametrize("d,state,direction,pull,keep,alert", [
    (1, "full alignment", 1, False, True, False),
    (1, "weekly neutral", 1, False, True, False),
    (1, "weekly against", 1, False, True, True),
    (-1, "full alignment", 1, True, True, True),       # against D1 (pullback CRT)
    (-1, "counter-trend", -1, False, True, True),      # with H4, against D1
    (1, "counter-trend", -1, False, False, False),     # D1 way while H4 broke against it: wait
    (1, "no context", 0, False, False, False),
    (1, "waiting for H4", 0, False, False, False),
])
def test_bias_gate(d, state, direction, pull, keep, alert):
    b = pd.Series({"state": state, "direction": direction, "h4_pullback_crt": pull})
    k, a, _ = M._bias_gate(d, b)
    assert (k, a) == (keep, alert)


def test_grades_follow_the_rules(run):
    _, _, _, sig, tab = run
    assert len(sig) > 10
    graded = tab[tab.grade.notna()]                      # skipped formations have no grade
    # A needs the CISD; A+ also SMT (none here: no partners), so no A+
    assert (graded.grade[graded["LTF CISD"].isna()] == "B").all()
    assert (graded.grade[graded["LTF CISD"].notna()] == "A").all()
    for s in sig:
        if s.grade is Grade.B:
            assert s.alert_only
        assert s.label.startswith(str(s.grade))


def test_no_lookahead(run):
    m15, a, b, sig, _ = run
    cut = pd.Timestamp("2026-05-12 10:00", tz="UTC")
    part, _ = M.crt_setups(inputs(m15, end=cut), a, cut)
    full = [s for s in sig if s.known_at < cut]
    # the most recent formations may still be waiting for their CISD window in the cut data
    full = [s for s in full if s.known_at < cut - pd.Timedelta(hours=8)]
    part = {(s.known_at, s.side, s.model): s for s in part}
    for s in full:
        p = part[(s.known_at, s.side, s.model)]
        assert (p.grade, p.stars, p.alert_only) == (s.grade, s.stars, s.alert_only), s.known_at
