from datetime import date

import pandas as pd
import pytest

from tradeassist.strategy import crt_model as M
from tradeassist.strategy import engine
from tradeassist.strategy import filters as fl
from tradeassist.strategy import plan as PL
from tradeassist.strategy.signal import Grade, Signal

from test_crt_model import inputs, market

T = lambda s: pd.Timestamp(s, tz="UTC")


def sig(t, side=1, entry=1.10, stop=1.09, tp1=1.13, **kw):
    s = Signal(symbol="EURUSD", side=side, model=kw.pop("model", "S&D"), structure_tf="H4", confirm_tf="M15",
               known_at=T(t), grade=kw.pop("grade", Grade.A), entry=entry, stop=stop, tp1=tp1, **kw)
    return s


def test_currencies_and_holidays():
    assert fl.currencies("EURUSD") == ("EUR", "USD") and fl.currencies("XAUUSD") == ("USD",)
    assert fl.currencies("NAS100") == ("USD",)
    assert date(2026, 8, 31) in fl.bank_holidays("GBP", 2026)          # UK summer bank holiday
    assert date(2026, 12, 28) in fl.bank_holidays("GBP", 2026)         # Boxing Day moved to Monday
    assert date(2026, 7, 3) in fl.bank_holidays("USD", 2026)           # 4 July observed on Friday
    assert date(2026, 5, 1) in fl.bank_holidays("EUR", 2026)
    assert fl.holiday_for("GBPUSD", T("2026-08-31 10:00")) == "GBP bank holiday"
    assert fl.holiday_for("EURUSD", T("2026-08-31 10:00")) == ""
    assert fl.holiday_for("XAUUSD", T("2026-11-26 15:00")) == "USD bank holiday"   # Thanksgiving


def test_friday_afternoon():
    assert fl.friday_afternoon(sig("2026-12-18 17:30"), None)           # 12:30 NY
    assert not fl.friday_afternoon(sig("2026-12-18 16:30"), None)       # 11:30 NY
    assert not fl.friday_afternoon(sig("2026-12-17 18:00"), None)       # Thursday


def test_news_blackout():
    F = fl.FilterContext.__new__(fl.FilterContext)
    F.symbol, F.events = "EURUSD", None
    s = sig("2026-12-10 13:20")
    assert fl.news_blackout(s, F) == ""                                  # no calendar yet: skipped
    F.events = pd.DataFrame({"time": [T("2026-12-10 13:30")], "currency": ["USD"], "impact": ["high"]})
    assert "blackout" in fl.news_blackout(s, F)
    assert fl.news_blackout(sig("2026-12-10 14:10"), F) == ""
    F.events["currency"] = "JPY"
    assert fl.news_blackout(s, F) == ""


def test_one_signal_per_setup():
    a = sig("2026-12-10 10:00", stars=["x"], model="CRT")
    b = sig("2026-12-10 10:15", stars=["x", "y"], model="S&D")
    c = sig("2026-12-10 10:15", side=-1, entry=1.10, stop=1.11, tp1=1.07)
    for s, frm, anc in ((a, T("2026-12-10 08:00"), 1.0895), (b, T("2026-12-10 08:00"), 1.0895),
                        (c, T("2026-12-10 08:00"), 1.1105)):
        s.plan = {"leg_from": frm, "leg_anchor": anc}
    fl.one_per_setup([a, b, c])
    assert not b.alert_only and a.alert_only and "duplicate" in a.alert_reason
    assert not c.alert_only


def test_limits():
    L = fl.Limits()
    t = T("2026-12-14 14:00")
    for k in range(3):
        assert L.blocked(t) == ""
        L.opened(t)
    assert "3 trades" in L.blocked(t)
    t2 = T("2026-12-15 14:00")                                           # new day
    assert L.blocked(t2) == ""
    L.opened(t2); L.closed(t2, -1.0); L.opened(t2); L.closed(t2, -1.0)
    assert "losses in a row" in L.blocked(t2)
    t3 = T("2026-12-16 14:00")
    assert L.blocked(t3) == ""
    L.closed(t3, -1.0); L.closed(T("2026-12-17 14:00"), -1.5); L.closed(T("2026-12-17 15:00"), 0.5)
    L.closed(T("2026-12-18 14:00"), -1.0)
    assert "weekly loss cap" in L.blocked(T("2026-12-18 15:00"))
    assert L.blocked(T("2026-12-21 14:00")) == ""                        # new week


@pytest.fixture(scope="module")
def run():
    m15 = market(seed=11)
    a, b = T("2026-04-20"), T("2026-06-01")
    return m15, a, b, engine.signals(None, "EURUSD", "H4", a, b, inp=inputs(m15))


def test_filters_turn_signals_into_alerts(run):
    _, _, _, sigs = run
    assert len(sigs) > 5
    for s in sigs:
        assert "filters" in s.plan
        if s.plan["filters"] and s.grade >= Grade.A:
            assert s.alert_only
        ny = s.known_at.tz_convert("America/New_York")
        if not s.alert_only:
            assert not (ny.weekday() == 4 and ny.hour >= 12)


def test_no_lookahead(run):
    m15, a, b, sigs = run
    cut = T("2026-05-15 13:00")
    part = engine.signals(None, "EURUSD", "H4", a, cut, inp=inputs(m15, end=cut))
    key = lambda s: (s.known_at, s.side, s.model, s.entry, s.alert_only, s.alert_reason)
    full = {key(s) for s in sigs if s.plan["setup_at"] < cut - pd.Timedelta(hours=12) and s.known_at < cut
            and "duplicate" not in s.alert_reason}
    have = {key(s) for s in part}
    assert full <= have


def _line_ctx(above=None, below=None, pdl=1.0950, pdh=1.1100):
    F = fl.FilterContext.__new__(fl.FilterContext)
    F.line = pd.DataFrame({"level": [1.1000], "known_at": [T("2026-12-10 00:00")], "end": [T("2026-12-11 00:00")],
                           "first_close_above": [T(above) if above else pd.NaT],
                           "first_close_below": [T(below) if below else pd.NaT]})
    F.levels = pd.DataFrame({"kind": ["PDL", "PDH"], "price": [pdl, pdh], "known_at": [T("2026-12-10 00:00")] * 2})
    from tradeassist.strategy.signal import EngineSettings
    F.settings = EngineSettings()
    return F


def test_bias_line_blocks_longs_after_a_close_below():
    F = _line_ctx(below="2026-12-10 08:00")                   # known at 09:00
    assert fl.bias_line_lost(sig("2026-12-10 08:30"), F) == ""            # not known yet
    assert "bias line lost" in fl.bias_line_lost(sig("2026-12-10 09:30"), F)
    assert fl.bias_line_lost(sig("2026-12-10 09:30", side=-1, entry=1.10, stop=1.11, tp1=1.07), F) == ""
    F2 = _line_ctx(below="2026-12-10 08:00", above="2026-12-10 11:00")     # closed back above later
    assert fl.bias_line_lost(sig("2026-12-10 12:30"), F2) == ""


def test_bias_line_promotes_counter_trend_short_to_pdl():
    F = _line_ctx(below="2026-12-10 08:00", pdl=1.0950)
    s = sig("2026-12-10 10:00", side=-1, entry=1.1000, stop=1.1010, tp1=1.0970, tp2=1.0940,
            alert_only=True, alert_reason="counter-trend: against D1")
    assert fl.bias_line_promote(s, F) and not s.alert_only and "promoted" in s.warnings[-1]
    far = sig("2026-12-10 10:00", side=-1, entry=1.1000, stop=1.1010, tp1=1.0975, tp2=1.0960,
              alert_only=True, alert_reason="counter-trend: against D1")           # stops short of PDL
    assert not fl.bias_line_promote(far, F) and far.alert_only
    other = sig("2026-12-10 10:00", side=-1, entry=1.1000, stop=1.1010, tp1=1.0970, tp2=1.0940,
                alert_only=True, alert_reason="TP1 is 1.20R, below 2R")
    assert not fl.bias_line_promote(other, F)
    under = sig("2026-12-10 10:00", side=-1, entry=1.1000, stop=1.1030, tp1=1.0970, tp2=1.0940,
                alert_only=True, alert_reason="counter-trend: against D1")         # 1R to TP1
    assert fl.bias_line_promote(under, F) and under.alert_only and "below 2R" in under.alert_reason
