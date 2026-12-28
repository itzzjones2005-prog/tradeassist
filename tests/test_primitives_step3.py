"""Phase 2 step 3: displacement (1.11) and FVG / VI / gap zones with their lifecycle (2.4)."""
import numpy as np
import pandas as pd
import pytest

from tradeassist.primitives.displacement import displacement, displacement_candles
from tradeassist.primitives.fvg import FVGSettings, zone_state, zones


def candles(rows, start="2026-11-02 08:00"):
    """rows: (open, high, low, close)."""
    idx = pd.date_range(start, periods=len(rows), freq="1h", tz="UTC", name="time")
    o, h, l, c = zip(*rows)
    return pd.DataFrame({"open": o, "high": h, "low": l, "close": c,
                         "tick_volume": 100, "spread": np.int32(1)}, index=idx)


FVG_ONLY = FVGSettings(include_vi=False, include_gaps=False)


# ---- displacement (no ATR: a candle that leaves an FVG in its own direction) -------------------

def test_displacement_candle_leaves_an_fvg():
    df = candles([(10.0, 10.2, 9.9, 10.1), (10.1, 11.0, 10.05, 10.9), (10.9, 11.2, 10.6, 11.1)])
    m = displacement(df)
    assert len(m) == 1 and m.iloc[0].direction == 1 and m.iloc[0].start == df.index[1]
    assert m.iloc[0].known_at == df.index[2]                     # known when candle 3 closes
    assert list(displacement_candles(df, m)) == [0, 1, 0]


def test_no_gap_no_displacement_even_for_a_big_candle():
    df = candles([(10.0, 10.5, 9.9, 10.4), (10.4, 13.0, 10.3, 12.9), (12.9, 13.1, 10.4, 12.0)])
    assert displacement(df).empty                                 # candle 3 trades back into candle 1


def test_middle_candle_must_close_the_way_of_the_gap():
    df = candles([(10.0, 10.2, 9.9, 10.1), (10.9, 11.0, 10.05, 10.2), (10.9, 11.2, 10.6, 11.1)])
    assert displacement(df).empty                                 # gap up, but candle 2 closed down


# ---- FVG detection ----------------------------------------------------------------------------

def bull_fvg_rows():
    # c1 high 10.2, c3 low 10.6 -> bullish FVG 10.2 .. 10.6, CE 10.4
    return [(10.0, 10.2, 9.9, 10.1), (10.1, 11.0, 10.05, 10.9), (10.9, 11.2, 10.6, 11.1)]


def test_bull_and_bear_fvg_edges():
    df = candles(bull_fvg_rows())
    z = zones(df, FVG_ONLY)
    assert len(z) == 1
    r = z.iloc[0]
    assert (r.type, r.kind, r.top, r.bottom, r.ce) == ("fvg", "bull", 10.6, 10.2, pytest.approx(10.4))
    assert r.start_price == 10.6 and r.fill_price == 10.2 and r.known_at == df.index[2]
    bear = candles([(11.0, 11.1, 10.8, 10.9), (10.9, 10.95, 10.0, 10.1), (10.1, 10.4, 9.8, 9.9)])
    zb = zones(bear, FVG_ONLY)
    assert (zb.iloc[0].kind, zb.iloc[0].top, zb.iloc[0].bottom) == ("bear", 10.8, 10.4)


def test_no_minimum_size_every_gap_counts():
    df = candles([(10.0, 10.2, 9.9, 10.1), (10.1, 11.0, 10.05, 10.9), (10.9, 11.2, 10.2001, 11.1)])
    z = zones(df, FVG_ONLY)
    assert len(z) == 1 and z.iloc[0].height == pytest.approx(0.0001)


def test_respected_return_wick_past_ce_but_close_above():
    rows = bull_fvg_rows() + [(11.1, 11.15, 10.5, 10.9),    # tapped (low 10.5 <= 10.6)
                              (10.9, 11.0, 10.3, 10.7),     # wick past CE, close above CE: respected
                              (10.7, 11.5, 10.6, 11.4)]
    df = candles(rows)
    z = zones(df, FVG_ONLY).iloc[0]
    assert z.tapped_at == df.index[3] and z.ce_at == df.index[4]
    assert pd.isna(z.not_respected_at) and pd.isna(z.filled_at) and pd.isna(z.inverted_at)
    st = zone_state(zones(df, FVG_ONLY), df.index[-1]).iloc[0]
    assert st.state == "ce" and st.key_level and st.target


def test_body_close_past_ce_ends_key_level_but_not_target():
    rows = bull_fvg_rows() + [(11.1, 11.1, 10.3, 10.35)]   # close 10.35 < CE 10.4
    df = candles(rows)
    st = zone_state(zones(df, FVG_ONLY), df.index[-1]).iloc[0]
    assert st.state == "not_respected" and not st.key_level and st.target


def test_fill_and_inversion_then_retest_and_invalidation():
    rows = bull_fvg_rows() + [
        (11.1, 11.1, 10.1, 10.15),   # 3: wick through 10.2 (filled), close 10.15 < 10.2: inverted
        (10.15, 10.18, 9.6, 9.7),    # 4: away below the zone
        (9.7, 10.25, 9.65, 10.0),    # 5: back into the zone (high 10.25 >= 10.2): retest 1
        (10.0, 10.05, 9.5, 9.6),     # 6: away
        (9.6, 10.3, 9.55, 10.1),     # 7: retest 2, close 10.1 < CE: still valid
        (10.1, 10.6, 10.05, 10.5)]   # 8: body close above CE 10.4: inversion invalidated
    df = candles(rows)
    z = zones(df, FVG_ONLY)
    r = z.iloc[0]
    assert r.filled_at == df.index[3] and r.inverted_at == df.index[3]
    assert r.ifvg_retests == [df.index[5], df.index[7]] and r.ifvg_invalid_at == df.index[8]
    s5 = zone_state(z, df.index[5]).iloc[0]
    assert s5.state == "inverted" and s5.ifvg_active and s5.ifvg_retests_so_far == 1 and not s5.target
    assert not zone_state(z, df.index[8]).iloc[0].ifvg_active


def test_one_candle_inverts_two_stacked_gaps():
    rows = [(10.0, 10.2, 9.9, 10.1), (10.1, 11.0, 10.05, 10.9), (10.9, 11.2, 10.6, 11.1),   # FVG 10.2-10.6
            (11.1, 12.0, 11.05, 11.9), (11.9, 12.3, 11.5, 12.2),                           # FVG 11.2-11.5
            (12.2, 12.25, 10.0, 10.05)]                                                    # closes below both
    df = candles(rows)
    z = zones(df, FVG_ONLY)
    assert len(z) >= 2 and (z.inverted_at == df.index[5]).sum() >= 2


# ---- VI and opening gaps --------------------------------------------------------------------------

def test_volume_imbalance_and_opening_gap():
    vi = candles([(10.0, 10.5, 9.9, 10.4), (10.6, 11.0, 10.3, 10.9)])    # bodies 10.0-10.4 / 10.6-10.9, wicks overlap
    z = zones(vi)
    assert list(z.type) == ["vi"] and (z.iloc[0].top, z.iloc[0].bottom) == (10.6, 10.4)
    gap = candles([(10.0, 10.5, 9.9, 10.4), (10.8, 11.0, 10.7, 10.9)])   # wicks don't overlap
    z = zones(gap)
    assert list(z.type) == ["gap"] and (z.iloc[0].top, z.iloc[0].bottom) == (10.7, 10.5)


# ---- no lookahead ---------------------------------------------------------------------------------

def random_walk(n=1500, seed=3):
    r = np.random.default_rng(seed)
    c = 100 + np.cumsum(r.normal(0, 0.3, n))
    o = np.r_[c[0], c[:-1]] + r.normal(0, 0.05, n)
    h = np.maximum(o, c) + r.exponential(0.15, n)
    l = np.minimum(o, c) - r.exponential(0.15, n)
    return candles(list(zip(o, h, l, c)), start="2026-01-05 00:00")


def test_no_lookahead_state_on_cut_series_equals_full_series():
    df = random_walk()
    full = zones(df)
    assert len(full) > 50
    cols = ["type", "kind", "top", "bottom", "state", "key_level", "target", "ifvg_active", "ifvg_retests_so_far"]
    for cut in (300, 777, 1200):
        at = df.index[cut - 1]
        a = zone_state(zones(df.iloc[:cut]), at)[cols].reset_index(drop=True)
        b = zone_state(full, at)[cols].reset_index(drop=True)
        pd.testing.assert_frame_equal(a, b)


def test_no_lookahead_displacement_on_cut_series():
    df = random_walk()
    full = displacement(df)
    cut = displacement(df.iloc[:900])
    pd.testing.assert_frame_equal(cut, full[full.known_pos < 900])
