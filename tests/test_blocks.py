"""Phase 2 step 5: order blocks, breakers, mitigation and propulsion blocks (2.3, 2.5, 8.2)."""
import pandas as pd

from tradeassist.primitives.blocks import BlockSettings, block_state, blocks
from tradeassist.primitives.structure import market_structure

from test_structure import ROWS, SET, frame, walk


def run():
    df = frame(ROWS)
    atr = pd.Series(1.0, index=df.index)
    return df, blocks(df, BlockSettings(structure=SET), atr=atr)


def test_bullish_order_block_is_last_down_candle_before_the_break():
    df, b = run()
    ob = b[(b.type == "ob") & (b.kind == "bull")].iloc[0]
    assert ob.candle_time == df.index[12] and ob.known_at == df.index[13]
    assert (ob.top, ob.bottom, ob.mid, ob.entry) == (109.8, 107, 108.4, 109.5)
    assert ob.touched_at == df.index[16] and ob.failed_at == df.index[16] and ob.broken_at == df.index[16]


def test_bearish_breaker_after_a_sweep():
    df, b = run()
    br = b[b.type == "breaker"]
    assert len(br) == 1
    r = br.iloc[0]
    assert r.kind == "bear" and r.candle_time == df.index[7] and r.known_at == df.index[18]
    assert (r.top, r.bottom) == (103.5, 101)


def test_bearish_order_block_uses_the_start_of_the_multi_candle_move():
    df, b = run()
    ob = b[(b.type == "ob") & (b.kind == "bear")].iloc[0]
    assert ob.candle_time == df.index[14]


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
