"""Phase 2 step 1: indicators and swing points."""
import numpy as np
import pandas as pd
import pytest

from tradeassist.primitives.indicators import atr, mfi, rsi, true_range
from tradeassist.primitives.swings import SwingSettings, fractals, known_swings, swings


def bars(highs, lows=None, opens=None, closes=None, start="2026-11-04 08:00", freq="1h", vol=None):
    highs = np.asarray(highs, float)
    lows = np.asarray(lows, float) if lows is not None else highs - 1
    mid = (highs + lows) / 2
    df = pd.DataFrame({"open": opens if opens is not None else mid, "high": highs, "low": lows,
                       "close": closes if closes is not None else mid,
                       "tick_volume": vol if vol is not None else 100, "spread": 2},
                      index=pd.date_range(start, periods=len(highs), freq=freq, tz="UTC", name="time"))
    return df


def walk(n=3000, seed=3, freq="15min"):
    r = np.random.default_rng(seed)
    c = 100 + np.cumsum(r.normal(0, 0.2, n))
    o = np.r_[c[0], c[:-1]]
    w = np.abs(r.normal(0, 0.1, (2, n)))
    return pd.DataFrame({"open": o, "high": np.maximum(o, c) + w[0], "low": np.minimum(o, c) - w[1],
                         "close": c, "tick_volume": r.integers(1, 200, n), "spread": 2},
                        index=pd.date_range("2026-01-05", periods=n, freq=freq, tz="UTC", name="time"))


# ---------------------------------------------------------------- indicators

def test_atr_is_simple_average_of_true_range_like_mt5():
    df = bars([10, 11, 12, 11, 15], lows=[9, 10, 10, 9, 13], closes=[9.5, 10.5, 11.5, 9.5, 14])
    tr = true_range(df)
    assert np.isnan(tr.iloc[0])
    assert tr.tolist()[1:] == [1.5, 2.0, 2.5, 5.5]        # gap up on the last candle uses prev close 9.5
    a = atr(df, 2)
    assert np.isnan(a.iloc[1]) and a.iloc[2] == 1.75 and a.iloc[4] == 4.0


def test_rsi_known_values():
    up = pd.Series(np.arange(30, dtype=float))
    assert rsi(up).iloc[14:].eq(100).all() and rsi(up).iloc[:14].isna().all()
    flat = pd.Series(np.full(30, 5.0))
    assert rsi(flat).iloc[14:].eq(50).all()
    # textbook example (Wilder): 14 changes of +1 and -1 alternating -> 50, then a +2 change
    c = pd.Series(np.r_[10.0, np.tile([11.0, 10.0], 7), 12.0])
    r = rsi(c)
    avg_g = ((7 / 14) * 13 + 2) / 14
    avg_l = (7 / 14) * 13 / 14
    assert r.iloc[14] == pytest.approx(50.0)
    assert r.iloc[15] == pytest.approx(100 - 100 / (1 + avg_g / avg_l))


def test_mfi_known_values_and_warm_up():
    df = walk(200)
    m = mfi(df)
    assert m.iloc[:14].isna().all() and m.iloc[14:].between(0, 100).all()
    tp = (df.high + df.low + df.close) / 3
    flow = tp * df.tick_volume
    i = 50
    w = range(i - 13, i + 1)
    pos = sum(flow.iloc[j] for j in w if tp.iloc[j] > tp.iloc[j - 1])
    neg = sum(flow.iloc[j] for j in w if tp.iloc[j] < tp.iloc[j - 1])
    assert m.iloc[i] == pytest.approx(100 - 100 / (1 + pos / neg))
    rising = bars(np.arange(1, 40, dtype=float) + 1)
    assert mfi(rising).iloc[14:].eq(100).all()


@pytest.mark.parametrize("fn", [lambda d: atr(d), lambda d: rsi(d.close), lambda d: mfi(d)])
def test_indicators_have_no_lookahead(fn):
    df = walk(600)
    full = fn(df)
    for cut in (20, 137, 599):
        part = fn(df.iloc[:cut + 1])
        pd.testing.assert_series_equal(part, full.iloc[:cut + 1])


# ---------------------------------------------------------------- swings (his 3-candle swing point)

S = SwingSettings(skip_rollover=False)


def test_three_candle_swing_high_and_low():
    #        0   1   2   3   4   5   6   7   8
    h = [10, 11, 12, 16, 13, 12, 11, 12, 13]
    df = bars(h)
    sw = swings(df, S)
    assert list(sw[sw.kind == "high"].price) == [16.0] and sw[sw.kind == "high"].index[0] == df.index[3]
    lows = sw[sw.kind == "low"]
    assert list(lows.price) == [10.0] and lows.index[0] == df.index[6]


def test_known_once_the_third_candle_closes():
    df = bars([10, 11, 12, 16, 13, 12, 11, 12, 13])
    sw = swings(df, S)
    assert (sw.known_pos - df.index.get_indexer(sw.index) == 1).all()
    assert sw.loc[df.index[3], "known_at"] == df.index[4]


def test_no_size_rule_tiny_swings_count():
    h = [10, 10.01, 10.02, 10.01, 10.0]                 # a 0.01 wiggle is still a swing
    sw = swings(bars(h), S)
    assert list(sw[sw.kind == "high"].price) == [10.02]


def test_equal_highs_only_the_first_counts():
    df = bars([10, 12, 12, 11, 10])
    sw = swings(df, S)
    hs = sw[sw.kind == "high"]
    assert list(hs.index) == [df.index[1]]


def test_rollover_candles_can_be_skipped():
    df = bars([10, 11, 10, 9, 10, 11, 13, 11], start="2026-11-04 20:15", freq="15min")   # candle 6 = 16:45 NY
    on = swings(df, SwingSettings(skip_rollover=True))
    off = swings(df, S)
    assert df.index[6] in off.index and df.index[6] not in on.index

def test_swings_have_no_lookahead():
    df = walk(1200)
    full = swings(df, S)
    for cut in (100, 555, 1000):
        part = swings(df.iloc[:cut], S)
        at = df.index[cut - 1]
        pd.testing.assert_frame_equal(known_swings(part, at), known_swings(full, at))


def test_every_swing_is_beyond_its_neighbours():
    df = walk(1500)
    for t, r in swings(df, S).iterrows():
        i = df.index.get_loc(t)
        if r.kind == "high":
            assert df.high.iloc[i - 1] < r.price and df.high.iloc[i + 1] <= r.price
        else:
            assert df.low.iloc[i - 1] > r.price and df.low.iloc[i + 1] >= r.price


def test_review_chart_is_self_contained_and_library_unchanged():
    from tradeassist.viz import Layer, Marker, chart_html
    df = walk(100)
    page = chart_html(df, "t", [Layer("x", [Marker(df.index[5], "aboveBar", "#000", "arrowDown")])])
    assert "TradingView Lightweight Charts™ v4.2.3" in page       # embedded, checksum verified
    assert "<script src=" not in page                             # nothing loaded from the internet
    assert page.count("</script>") == 2


