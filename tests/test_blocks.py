"""Phase 2 step 5: order blocks, breakers, mitigation and propulsion blocks (2.3, 2.5, 8.2)."""
import pandas as pd

from tradeassist.primitives.blocks import BlockSettings, block_state, blocks
from tradeassist.primitives.structure import market_structure

from test_structure import ROWS, SET, frame, walk


def run(rows=ROWS):
    df = frame(rows)
    atr = pd.Series(1.0, index=df.index)
    return df, blocks(df, BlockSettings(structure=SET), atr=atr)


# swing high 110 (candle 4) and low 100.5 (candle 8) from ROWS; then:
SWEEP = list(ROWS[:11]) + [
    (108, 110.6, 107.8, 109.6),     # 11: up candle wicks above 110 and closes back below: sweep
    (109.6, 109.7, 106.5, 106.8),   # 12: closes below the open of 11 -> bearish OB at 11
    (106.8, 107.5, 105, 105.3),     # 13
    (105.3, 108.3, 105.1, 108.1),   # 14: retrace up into the OB's open line (108) -> first touch
    (108.1, 108.2, 104, 104.2),     # 15: closes below 14's open -> propulsion block at 14
]


def test_order_block_at_a_sweep_is_a_line_at_its_open():
    df, b = run(SWEEP)
    ob = b[(b.type == "ob") & (b.kind == "bear")]
    assert len(ob) == 1
    r = ob.iloc[0]
    assert r.why == "sweep" and r.candle_time == df.index[11] and r.known_at == df.index[12]
    assert r.entry == 108 and r["mid"] == 108.8 and r.top == 110.6      # open, 50% of body, far end = high
    assert r.touched_at == df.index[14] and pd.isna(r.failed_at)


def test_propulsion_block_forms_off_the_order_block():
    df, b = run(SWEEP)
    pb = b[b.type == "propulsion"]
    assert len(pb) == 1
    r = pb.iloc[0]
    assert r.kind == "bear" and r.candle_time == df.index[14] and r.parent_time == df.index[11]
    assert r.entry == 105.3 and abs(r["mid"] - 106.7) < 1e-9


def test_no_order_block_without_sweep_or_trend():
    df, b = run(SWEEP)
    assert not ((b.type == "ob") & (b.kind == "bull")).any()      # candle 13 -> 14: no sweep, no trend yet


def test_bearish_breaker_is_the_last_down_candle_before_the_low():
    df, b = run()
    br = b[b.type == "breaker"]
    assert len(br) == 1
    r = br.iloc[0]
    assert r.kind == "bear" and r.why == "swept the high" and r.known_at == df.index[18]
    assert r.candle_time == df.index[7] and r.candles == 1 and (r.top, r.bottom) == (103.5, 101)   # the breaker box


def test_properties_and_state_on_random_walk():
    df = walk()
    b = blocks(df)
    assert set(b.type) >= {"ob", "breaker", "mitigation"}
    assert not b[b.type != "breaker"].unicorn.any()
    for _, r in b.iterrows():
        assert r.top >= r.bottom and r.bottom <= r.mid <= r.top
        for e in ("touched_at", "failed_at", "broken_at"):
            assert pd.isna(r[e]) or r[e] > r.known_at
    st = block_state(b, df.index[-1])
    assert (st.tradable == ~(st.touched | st.failed | st.broken)).all()


def test_no_lookahead_cut_series():
    df = walk()
    full = blocks(df)
    cols = ["type", "kind", "top", "bottom", "mid", "tradable", "touched", "failed", "broken"]
    for cut in (800, 1700):
        at = df.index[cut - 1]
        a = block_state(blocks(df.iloc[:cut]), at)[cols].reset_index(drop=True)
        f = block_state(full, at)[cols].reset_index(drop=True)
        pd.testing.assert_frame_equal(a, f)


# The bullish OB reference picture: a drop, a small swing low (2-candle fractal, far under
# 2 x ATR), a down candle that sweeps it, a candle that goes lower still, then a close above the
# down candle's open.
PICTURE = [
    (110, 111, 109.5, 110.8), (110.8, 111, 109, 109.2), (109.2, 109.4, 104, 104.3),
    (104.3, 105.2, 103.6, 105),      # 3: the small swing low 103.6 (the swept level)
    (105, 106, 104.6, 105.8), (105.8, 106.8, 105.5, 106.4),
    (106.4, 106.6, 102.9, 103.3),    # 6: down candle sweeps 103.6 -> the OB
    (103.3, 105.6, 102.6, 105.4),    # 7: lower low, closes below the OB's open
    (105.4, 107.8, 105, 107.5),      # 8: closes above 106.4 -> confirmed
    (107.5, 108, 106.6, 107),
    (107, 107.4, 106.2, 107.2),      # 10: back to the OB line -> first touch
]


def test_order_block_like_his_picture_sweeps_a_small_swing():
    df, b = run(PICTURE)
    ob = b[b.type == "ob"]
    assert len(ob) == 1
    r = ob.iloc[0]
    assert r.kind == "bull" and r.why == "sweep" and r.candle_time == df.index[6] and r.known_at == df.index[8]
    assert r.entry == 106.4 and abs(r["mid"] - 104.85) < 1e-9 and r.bottom == 102.9
    assert r.touched_at == df.index[10] and pd.isna(r.failed_at)


# The bullish breaker reference picture: Low, High (a down candle), lower low that sweeps the Low, then a big
# candle closing above the High. The box is the up candle just before the High candle.
BREAKER = [
    (100, 101, 99.5, 100.8), (100.8, 101.2, 100, 100.2),
    (100.2, 100.5, 98, 98.4),        # 2: the Low 98
    (98.4, 100, 98.3, 99.8),
    (99.8, 102, 99.6, 101.8),        # 4: last up candle before the High -> the breaker box
    (101.8, 103, 101.2, 101.5),      # 5: the High 103 (a down candle)
    (101.5, 101.8, 99, 99.2),
    (99.2, 99.5, 97, 97.3),          # 7: lower low 97, sweeps 98
    (97.3, 99, 97.1, 98.8),
    (98.8, 103.8, 98.6, 103.5),      # 9: closes above 103 -> breaker
    (103.5, 104, 101.9, 103.8),      # 10: back into the box -> first touch
]


def test_bullish_breaker_like_his_picture():
    df, b = run(BREAKER)
    br = b[(b.type == "breaker") & (b.kind == "bull")]
    assert len(br) == 1
    r = br.iloc[0]
    assert r.why == "swept the low" and r.known_at == df.index[9]
    assert r.candle_time == df.index[4] and r.candles == 1 and (r.top, r.bottom) == (102, 99.6)
    assert r.touched_at == df.index[10]
