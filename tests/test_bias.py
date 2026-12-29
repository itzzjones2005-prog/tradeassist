import numpy as np
import pandas as pd
import pytest

from tradeassist.strategy import bias as B

from test_structure import walk


@pytest.mark.parametrize("w,d,h,state,direction", [
    (1, 1, 1, "full alignment", 1),
    (0, -1, -1, "weekly neutral", -1),
    (-1, 1, 1, "weekly against", 1),
    (1, 1, 0, "waiting for H4", 0),
    (1, 1, -1, "counter-trend", -1),
    (1, 0, 1, "no context", 0),
])
def test_combine_table(w, d, h, state, direction):
    assert B.combine(w, d, h) == (state, direction)


def test_direction_follows_an_active_crt():
    df = walk(800)
    t = B.tf_direction(df, "H1")
    crt_rows = t[t.source.str.startswith("CRT")]
    assert len(crt_rows) > 50
    # wherever a CRT sets the direction, it is the most recent active one and known by then
    assert (crt_rows.since <= crt_rows.index).all()
    assert set(t.direction.unique()) <= {-1, 0, 1}


def test_no_lookahead():
    df = walk(700)
    full = B.tf_direction(df, "H1")
    for cut in (250, 420, 650):
        part = B.tf_direction(df.iloc[:cut], "H1")
        # a CRT's or break's end can only be seen later, so compare what was known at each candle
        pd.testing.assert_series_equal(part.direction, full.direction.iloc[:cut], check_names=False)


def test_bias_at_uses_only_closed_candles():
    df = walk(300)
    t = B.tf_direction(df, "H1")
    at = pd.DatetimeIndex([df.index[100], df.index[100] + pd.Timedelta(minutes=59), df.index[101]])
    b = B.bias_at(t, at)
    # at 100:00 and 100:59 the candle opening at 100 hasn't closed: we see candle 99
    assert b.direction.iloc[0] == t.direction.iloc[99] == b.direction.iloc[1]
    assert b.direction.iloc[2] == t.direction.iloc[100]


def test_htf_bias_columns():
    h4 = walk(600)
    d1 = h4.resample("1D").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    w1 = h4.resample("7D").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    b = B.htf_bias(h4.index[300:], w1, d1, h4)
    assert set(b.state) <= set(B.STATES)
    assert (b.alert_only == b.state.isin(B.ALERT_STATES)).all()
    assert (b.direction[b.state == "no context"] == 0).all()
