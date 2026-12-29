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


def test_h4_crt_against_d1_needs_a_break():
    h4 = walk(900, seed=5)
    d1 = h4.resample("1D").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    w1 = h4.resample("7D").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    at = h4.index[400:]
    b = B.htf_bias(at, w1, d1, h4)
    raw = B.bias_at(B.tf_direction(h4, "H4"), at)
    pull = b.h4_pullback_crt
    assert pull.any()
    assert (b.h4[pull] == b.d1[pull]).all()                       # H4 keeps D1's direction
    assert (raw.structure_dir[pull] != raw.crt_dir[pull]).all()   # no break confirmed the CRT
    flip = (raw.crt_dir == -b.d1) & (b.d1 != 0) & ~pull
    assert (b.h4[flip] == raw.crt_dir[flip]).all()               # confirmed: H4 flips
