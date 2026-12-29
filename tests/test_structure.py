"""Phase 2 step 4: market structure (1.3, 1.7 A, 1.10, 7.1)."""
import numpy as np
import pandas as pd

from tradeassist.primitives.structure import StructureSettings, known, market_structure, protected_at
from tradeassist.primitives.swings import SwingSettings

SET = StructureSettings(swings=SwingSettings(atr_smooth=1, skip_rollover=False))

ROWS = [  # ATR = 1 throughout
    (100, 101.5, 99.8, 101.4), (101.4, 103, 101.3, 102.9), (102.9, 105, 102.8, 104.9),
    (104.9, 107, 104.8, 106.9), (106.9, 110, 106.8, 108),            # 4: swing high 110
    (108, 108.5, 105, 105.2), (105.2, 105.5, 103, 103.2), (103.2, 103.5, 101, 101.2),   # 5-7 down run
    (101.2, 102, 100.5, 101.8),                                        # 8: swing low 100.5
    (101.8, 103, 101.5, 102.9), (102.9, 104, 102.7, 103.9),
    (103.9, 110.5, 103.8, 109.5),                                      # 11: wick above 110, closes below: sweep
    (109.5, 109.8, 107, 107.2),
    (107.2, 113, 107, 112.8),                                          # 13: displacement close above 110: BOS
    (112.8, 114, 112.5, 113.5),                                        # 14: swing high 114
    (113.5, 113.8, 110, 110.2), (110.2, 110.5, 106, 106.2), (106.2, 106.5, 102, 102.2),
    (102.2, 102.4, 96, 96.5),                                          # 18: displacement close below 100.5: CHoCH
]


def frame(rows, start="2026-11-02 08:00"):
    idx = pd.date_range(start, periods=len(rows), freq="1h", tz="UTC", name="time")
    o, h, l, c = zip(*rows)
    return pd.DataFrame({"open": o, "high": h, "low": l, "close": c, "tick_volume": 100,
                         "spread": np.int32(1)}, index=idx)


def run(rows=ROWS):
    df = frame(rows)
    return df, market_structure(df, SET, atr=pd.Series(1.0, index=df.index))


def test_wick_beyond_is_a_sweep_not_a_break():
    df, st = run()
    sw = st.sweeps[st.sweeps.side == "high"].iloc[0]
    assert sw.time == df.index[11] and sw.level == 110 and sw.kind == "wick"
    assert df.index[11] not in st.breaks.index


def test_displacement_close_beyond_is_a_break_then_choch():
    df, st = run()
    b = st.breaks
    assert list(b.index) == [df.index[13], df.index[18]]
    assert list(b.kind) == ["BOS", "CHoCH"] and list(b.direction) == [1, -1]
    assert list(b.level) == [110, 100.5]


def test_major_swings_led_to_the_break():
    df, st = run()
    s = st.swings
    low = s.loc[df.index[8]]
    assert low.kind == "low" and low.major and low.major_reason == "led to BOS" and low.major_at == df.index[13]
    high = s.loc[df.index[14]]
    assert high.major and high.major_reason == "led to CHoCH"


def test_cisd_and_protected_low():
    df, st = run()
    first = st.cisd.iloc[0]
    assert first.time == df.index[11] and first.direction == 1 and first.level == 108
    assert first.extreme == 100.5 and first.extreme_time == df.index[8]
    p = protected_at(st.protected, df.index[12], "low")
    assert p is not None and p.price == 100.5
    assert protected_at(st.protected, df.index[18], "low") is None or protected_at(st.protected, df.index[18], "low").price != 100.5


def test_close_beyond_without_displacement_takes_liquidity_but_does_not_break():
    rows = list(ROWS[:13]) + [(109.8, 110.4, 109.5, 110.2)]        # small body closing just above 110
    df, st = run(rows)
    assert st.breaks.empty
    assert (st.sweeps.kind == "wick").any()


# ---- generic properties + no lookahead on a random walk ------------------------------------------

def walk(n=2500, seed=11):
    r = np.random.default_rng(seed)
    c = 100 + np.cumsum(r.normal(0, 0.35, n))
    o = np.r_[c[0], c[:-1]]
    h = np.maximum(o, c) + r.exponential(0.12, n)
    l = np.minimum(o, c) - r.exponential(0.12, n)
    return frame(list(zip(o, h, l, c)), start="2026-01-05 00:00")


def test_properties_on_random_walk():
    df = walk()
    st = market_structure(df)
    assert len(st.breaks) > 10 and len(st.cisd) > 50
    prev = 0
    for t, b in st.breaks.iterrows():
        assert b.kind == ("CHoCH" if prev == -b.direction else "BOS")
        prev = b.direction
        closes = df.close.loc[b.move_start:t]
        assert (closes.max() > b.level) if b.direction > 0 else (closes.min() < b.level)
    for t, s in st.sweeps[st.sweeps.kind == "wick"].iterrows():
        row = df.loc[t]
        assert (row.high > s.level and row.close <= s.level) if s.side == "high" else (row.low < s.level and row.close >= s.level)
    for t, c in st.cisd.iterrows():
        assert (df.close.loc[t] > c.level) if c.direction > 0 else (df.close.loc[t] < c.level)


def test_no_lookahead_cut_series():
    df = walk()
    full = market_structure(df)
    for cut in (700, 1600):
        part = market_structure(df.iloc[:cut])
        for name in ("sweeps", "breaks", "cisd"):
            a, b = getattr(part, name), getattr(full, name)
            pd.testing.assert_frame_equal(a[a.known_pos < cut], b[b.known_pos < cut], check_dtype=False)
        at = df.index[cut - 1]
        cols = ["kind", "price", "major"]
        ma = part.swings[part.swings.major & (part.swings.major_at <= at)][cols]
        mb = full.swings[full.swings.major & (full.swings.major_at <= at)][cols]
        pd.testing.assert_frame_equal(ma, mb)
        pa = known(part.protected, at)[["kind", "price"]]
        pb = known(full.protected, at)[["kind", "price"]]
        pd.testing.assert_frame_equal(pa, pb)
