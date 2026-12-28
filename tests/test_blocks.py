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


def test_bearish_breaker_is_the_run_of_down_candles_before_the_rally():
    df, b = run()
    br = b[b.type == "breaker"]
    assert len(br) == 1
    r = br.iloc[0]
    assert r.kind == "bear" and r.why == "swept the high" and r.known_at == df.index[18]
    assert r.candle_time == df.index[5] and r.candles == 3 and (r.top, r.bottom) == (108.5, 101)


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
