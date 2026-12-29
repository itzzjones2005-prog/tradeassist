"""Phase 2 step 1: indicators and swing points."""
import numpy as np
import pandas as pd
import pytest

from tradeassist.primitives.indicators import atr, mfi, rsi, true_range
from tradeassist.primitives.swings import SwingSettings, fractals, known_swings, size_unit, swings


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


# ---------------------------------------------------------------- swings

S = SwingSettings(min_size_atr=0.5, atr_period=3, atr_smooth=1, skip_rollover=False)


def test_simple_swing_high_and_low():
    #        0   1   2   3   4   5   6   7   8   9  10
    h = [10, 11, 12, 13, 16, 13, 12, 11, 12, 13, 14]
    df = bars(h)
    sw = swings(df, S)
    hs = sw[sw.kind == "high"]
    assert list(hs.price) == [16.0]
    assert hs.index[0] == df.index[4]
    lows = sw[sw.kind == "low"]
    assert list(lows.price) == [10.0]                    # low of candle 7 (11 - 1)


def test_known_at_waits_for_right_candles_and_minimum_move():
    h = [10, 11, 12, 13, 16, 15.8, 15.7, 15.9, 12, 11, 10]
    lo = [9, 10, 11, 12, 15, 15.6, 15.5, 15.6, 11, 10, 9]
    df = bars(h, lows=lo)
    sw = swings(df, S)
    top = sw[sw.kind == "high"].iloc[0]
    assert top.price == 16
    # right candles close at 6, but the 0.5 ATR move only happens at candle 8
    assert top.known_pos == 8 and top.known_at == df.index[8]
    assert known_swings(sw, df.index[7]).query("kind == 'high'").empty
    assert len(known_swings(sw, df.index[8]).query("kind == 'high'")) == 1


def test_swing_broken_before_minimum_move_does_not_count():
    h = [10, 11, 12, 13, 16, 15.9, 15.8, 16.5, 17, 12, 11]
    lo = [9, 10, 11, 12, 15.5, 15.6, 15.5, 15.9, 16, 11, 10]
    sw = swings(bars(h, lows=lo), S)
    assert 16.0 not in sw[sw.kind == "high"].price.tolist()


def test_equal_highs_only_the_first_counts():
    h = [10, 11, 12, 15, 15, 12, 11, 10, 9]
    df = bars(h)
    hs = swings(df, S).query("kind == 'high'")
    assert list(hs.index) == [df.index[3]]


def test_one_vs_three_candle_fractals():
    df = walk(2000)
    n1, n2, n3 = (len(swings(df, SwingSettings(k, k, 0.5))) for k in (1, 2, 3))
    assert n1 > n2 > n3 > 0                               # 1 = noisier, 3 = fewer and later
    lag = {k: (swings(df, SwingSettings(k, k, 0.0)).known_pos
               - df.index.get_indexer(swings(df, SwingSettings(k, k, 0.0)).index)).min() for k in (1, 3)}
    assert lag == {1: 1, 3: 3}                            # never known before its right-hand candles


def test_rollover_candles_can_be_skipped():
    h = [10, 11, 12, 13, 16, 13, 12, 11, 10]
    df = bars(h, start="2026-11-04 18:00")              # candle 4 opens 22:00 UTC = 17:00 New York (winter)
    assert swings(df, S).query("kind == 'high'").empty is False
    on = SwingSettings(min_size_atr=0.5, atr_period=3, atr_smooth=1, skip_rollover=True)
    assert swings(df, on).query("kind == 'high'").empty
    summer = bars(h, start="2026-07-01 17:00")          # candle 4 opens 21:00 UTC = 17:00 New York (summer)
    assert swings(summer, on).query("kind == 'high'").empty
    late_ny = bars(h, start="2026-11-04 16:00")         # candle 4 opens 20:00 UTC = 15:00 New York: kept
    assert not swings(late_ny, on).query("kind == 'high'").empty
    daily = bars(h, start="2026-11-02", freq="1D")      # daily candles are never skipped
    assert not swings(daily, on).query("kind == 'high'").empty


def test_swings_have_no_lookahead():
    df = walk(1500)
    full = swings(df)
    assert len(full) > 50
    for cut in (300, 777, 1499):
        part = swings(df.iloc[:cut + 1])
        expect = full[full.known_pos <= cut]
        pd.testing.assert_frame_equal(part, expect)


def test_every_swing_meets_its_rules():
    df = walk(1500)
    sw = swings(df)
    a = size_unit(atr(df), 100)
    for t, r in sw.iterrows():
        i = df.index.get_loc(t)
        k = int(r.known_pos)
        win = df.iloc[i + 1:k + 1]
        if r.kind == "high":
            assert df.high.iloc[i - 2:i].lt(r.price).all() and df.high.iloc[i + 1:i + 3].le(r.price).all()
            assert win.high.le(r.price).all() and win.low.min() <= r.price - SwingSettings().min_size_atr * a.iloc[i]
        else:
            assert df.low.iloc[i - 2:i].gt(r.price).all() and df.low.iloc[i + 1:i + 3].ge(r.price).all()
            assert win.low.ge(r.price).all() and win.high.max() >= r.price + SwingSettings().min_size_atr * a.iloc[i]


def test_review_chart_is_self_contained_and_library_unchanged():
    from tradeassist.viz import Layer, Marker, chart_html
    df = walk(100)
    page = chart_html(df, "t", [Layer("x", [Marker(df.index[5], "aboveBar", "#000", "arrowDown")])])
    assert "TradingView Lightweight Charts™ v4.2.3" in page       # embedded, checksum verified
    assert "<script src=" not in page                             # nothing loaded from the internet
    assert page.count("</script>") == 2


def _rally_range_drop():
    """Rally of big candles, a tight 12-candle range (zig-zag), then a big drop."""
    up = np.arange(100, 120, 1.0)                                    # 20 candles, range ~2 each
    rng = np.array([120.4, 120.0, 120.6, 120.1, 120.5, 119.9, 120.7, 120.2, 120.5, 120.0, 120.6, 120.1])
    down = np.arange(119, 99, -1.0)
    h = np.r_[up + 1, rng + 0.3, down + 1]
    lo = np.r_[up - 1, rng - 0.3, down - 1]
    return bars(h, lows=lo)


def test_no_swings_inside_a_tight_consolidation():
    df = _rally_range_drop()
    raw = fractals(df)
    assert len(raw[(raw.index >= df.index[20]) & (raw.index < df.index[32])]) >= 4   # lots of wiggles
    sw = swings(df, SwingSettings(min_size_atr=1.0, min_leg_atr=1.0, atr_smooth=20, skip_rollover=False))  # tiny synthetic range
    in_range = sw[(sw.index >= df.index[20]) & (sw.index < df.index[32])]
    assert list(in_range.kind) == ["high"]                         # only the range top
    top = in_range.iloc[0]
    assert top.price == df.high.iloc[20:32].max()
    assert top.known_pos >= 32                                     # candle 32 is the first one outside the range


def test_old_rule_marked_the_wiggles():
    df = _rally_range_drop()
    old = swings(df, SwingSettings(min_size_atr=0.5, min_leg_atr=0, atr_smooth=20, skip_rollover=False))
    new = swings(df, SwingSettings(min_size_atr=1.0, min_leg_atr=1.0, atr_smooth=20, skip_rollover=False))
    assert len(old) > len(new)
    plain = swings(df, SwingSettings(min_size_atr=1.0, min_leg_atr=1.0, atr_smooth=1, skip_rollover=False))
    assert len(plain) > len(new)            # plain ATR(14) shrinks in the range and lets a wiggle back in


def test_every_swing_stands_out_on_both_sides():
    df = walk(1500)
    sw = swings(df)
    a = size_unit(atr(df), 100)
    for t, r in sw.iterrows():
        i = df.index.get_loc(t)
        back = df.iloc[max(0, i - 500):i]
        if r.kind == "high":
            higher = np.flatnonzero(back.high.to_numpy() > r.price)
            start = max(0, i - 500) + (higher[-1] + 1 if len(higher) else 0)
            assert r.price - df.low.iloc[start:i + 1].min() >= SwingSettings().min_leg_atr * a.iloc[i] - 1e-12
        else:
            lower = np.flatnonzero(back.low.to_numpy() < r.price)
            start = max(0, i - 500) + (lower[-1] + 1 if len(lower) else 0)
            assert df.high.iloc[start:i + 1].max() - r.price >= SwingSettings().min_leg_atr * a.iloc[i] - 1e-12


def test_raw_fractals_are_known_two_candles_later():
    df = walk(300)
    f = fractals(df)
    assert (f.known_pos - df.index.get_indexer(f.index) == 2).all()
    assert len(f) > len(swings(df))
