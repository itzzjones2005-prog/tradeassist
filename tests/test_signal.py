import pandas as pd
import pytest

from tradeassist.strategy.signal import EngineSettings, Grade, Signal, to_frame

T = pd.Timestamp("2026-12-01 10:00", tz="UTC")


def sig(**kw):
    base = dict(symbol="EURUSD", side=1, model="CRT", structure_tf="H4", confirm_tf="M15", known_at=T,
                grade=Grade.A, entry=1.1000, stop=1.0990, tp1=1.1030, tp2=1.1050)
    base.update(kw)
    return Signal(**base)


def test_grades_order_and_downgrade():
    assert Grade.B < Grade.A < Grade.A_PLUS
    assert Grade.A_PLUS.down() is Grade.A and Grade.A.down() is Grade.B and Grade.B.down() is Grade.B
    assert Grade.parse("a+") is Grade.A_PLUS and str(Grade.A_PLUS) == "A+"


def test_rr_both_sides():
    assert sig().rr_tp1 == pytest.approx(3.0)
    s = sig(side=-1, entry=1.1000, stop=1.1010, tp1=1.0980)
    assert s.rr_tp1 == pytest.approx(2.0)


def test_stop_must_be_on_the_losing_side():
    with pytest.raises(ValueError):
        sig(stop=1.1010)


def test_gate_grade_and_rr():
    assert not sig().check().alert_only
    b = sig(grade=Grade.B).check()
    assert b.alert_only and "below the minimum" in b.alert_reason
    low = sig(tp1=1.1015).check()
    assert low.alert_only and "1.50R" in low.alert_reason
    assert not sig(tp1=1.1015).check(EngineSettings(min_rr_tp1=1.5)).alert_only


def test_score_label_and_table():
    a3 = sig(stars=["SMT", "OTE", "killzone"])
    ap = sig(grade=Grade.A_PLUS)
    assert ap.score > a3.score and a3.label == "A ★★★"
    df = to_frame([a3, ap])
    assert list(df.label) == ["A+", "A ★★★"] and df.side.iloc[0] == "buy"


def test_settings_from_config():
    st = EngineSettings.from_config({"strategy": {"min_grade": "A+", "min_rr_tp1": 2.5}})
    assert st.min_grade is Grade.A_PLUS and st.min_rr_tp1 == 2.5
    assert EngineSettings.from_config().min_grade is Grade.A
