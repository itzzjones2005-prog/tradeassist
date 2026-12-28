"""Phase 2 step 6: support & resistance (2.1) and supply & demand (2.2), no ATR."""
import pandas as pd

from tradeassist.primitives.sd import sd_state, sd_zones
from tradeassist.primitives.sr import sr_state, sr_zones
from tradeassist.primitives.structure import market_structure

from test_structure import SET, frame, walk

# ---- support & resistance -------------------------------------------------------------------

SR = [
    (100, 100.5, 99.5, 100.2), (100.2, 101, 100, 100.8), (100.8, 102, 100.6, 101.0),
    (101.0, 103, 100.9, 101.5),          # 3: first touch, high 103, body top 101.5
    (101.5, 102.5, 100.5, 100.8), (100.8, 101.5, 99.5, 99.8), (99.8, 100.5, 99, 100.2),
    (100.2, 101, 99.8, 100.9), (100.9, 102, 100.7, 101.2),
    (101.2, 103.2, 101.1, 101.4),        # 9: second touch, wick into the zone, closes below it
    (101.4, 102, 100.5, 100.7), (100.7, 101, 99.8, 100),
    (100, 104, 99.9, 103.8),             # 12: body closes above 103.2 -> flips to support
    (103.8, 105, 103.5, 104.8), (104.8, 105.2, 104, 104.2),
    (104.2, 104.5, 103.0, 104.0),        # 15: touch as support
    (104, 105, 103.6, 104.9), (104.9, 106, 104.5, 105.8),
    (105.8, 106, 101, 101.2),            # 18: closes back below the zone -> removed
]


def sr_run(rows=SR):
    df = frame(rows)
    st = market_structure(df, SET, atr=pd.Series(1.0, index=df.index))
    return df, sr_zones(df, structure=st)


def test_resistance_from_two_touches_then_flip_and_removal():
    df, z = sr_run()
    r = z[z.first_time == df.index[3]].iloc[0]
    assert r.role == "resistance" and r.valid_at == df.index[11]          # 2nd touch known 2 candles later
    assert r.touches == [df.index[3], df.index[9], df.index[15]]
    assert r.flipped_at == df.index[12] and r.removed_at == df.index[18]
    assert r.why == "touches + flip"
    st = sr_state(z, df.index[11])
    first = st[st.first_time == df.index[3]].iloc[0]
    assert (first.top, first.bottom, first.level) == (103.2, 101.5, 103.2) and first.role_now == "resistance"
    assert first.touches_so_far == 2


def test_state_never_looks_ahead():
    df, z = sr_run()
    assert sr_state(z, df.index[10])[lambda k: k.first_time == df.index[3]].empty    # not valid yet
    assert sr_state(z, df.index[13])[lambda k: k.first_time == df.index[3]].iloc[0].role_now == "support"
    assert sr_state(z, df.index[18])[lambda k: k.first_time == df.index[3]].empty    # removed


def test_touches_must_be_apart():
    rows = list(SR[:5]) + [(100.8, 103.1, 100.6, 101.2)] + [(101.2, 101.5, 100, 100.2), (100.2, 100.8, 99.5, 99.8)]
    df, z = sr_run(rows)
    assert z[(z.first_time == df.index[3]) & (z.why == "touches")].empty     # 2 candles apart: one touch


def test_sr_properties_and_no_lookahead():
    df = walk()
    z = sr_zones(df)
    assert len(z) > 10 and (z.top >= z.bottom).all()
    full = sr_zones(df)
    cols = ["role", "role_now", "top", "bottom", "touches_so_far"]
    for cut in (900, 1800):
        at = df.index[cut - 1]
        a = sr_state(sr_zones(df.iloc[:cut]), at)[cols].sort_values(["top", "bottom"]).reset_index(drop=True)
        b = sr_state(full, at)[cols].sort_values(["top", "bottom"]).reset_index(drop=True)
        pd.testing.assert_frame_equal(a, b)


# ---- supply & demand ------------------------------------------------------------------------

SD = [
    (105, 105.2, 103.8, 104), (104, 104.2, 102.8, 103), (103, 103.1, 101.8, 102),   # drop
    (102, 102.6, 101.5, 102.2), (102.2, 102.7, 101.6, 102.0),                       # 3-4: base
    (102, 104, 101.9, 103.9), (103.9, 105, 103.8, 104.8),                           # 5-6: rally, FVG
    (104.8, 105, 104.0, 104.5),
    (104.5, 104.6, 102.1, 103),          # 8: first test (low reaches 102.2)
    (103, 104, 102.8, 103.8),            # 9: away
    (103.8, 103.9, 102.0, 102.4),        # 10: second test
    (102.4, 102.5, 101, 101.2),          # 11: closes below 101.5 -> broken
]


def test_demand_base_and_departure_with_fvg():
    df = frame(SD)
    z = sd_zones(df)
    r = z[(z.kind == "demand") & (z.first_time == df.index[3])].iloc[0]
    assert r.why == "base" and r.pattern == "DBR" and r.candles == 2
    assert (r.proximal, r.distal) == (102.2, 101.5) and r.known_at == df.index[6]
    assert (r.test1_at, r.test2_at, r.broken_at) == (df.index[8], df.index[10], df.index[11])
    st = sd_state(z, df.index[9])
    s9 = st[st.first_time == df.index[3]].iloc[0]
    assert s9.tests_so_far == 1 and s9.tradable


def test_no_fvg_no_zone():
    rows = list(SD[:5]) + [(102, 104, 101.9, 103.9), (103.9, 105, 102.6, 104.8)]   # candle 6 dips into 4's high
    df = frame(rows)
    z = sd_zones(df)
    assert z[(z.kind == "demand") & (z.first_time == df.index[3])].empty


def test_sd_properties_and_no_lookahead():
    df = walk()
    z = sd_zones(df)
    assert set(z.why) == {"base"} and (z.candles >= 2).all() and set(z.pattern) <= {"RBR", "DBR", "DBD", "RBD"}
    assert ((z.kind == "demand") == (z.proximal >= z.distal)).all()
    for _, r in z.iterrows():
        for e in ("test1_at", "test2_at", "broken_at"):
            assert pd.isna(r[e]) or r[e] > r.known_at
    full = z
    cols = ["kind", "proximal", "distal", "tests_so_far", "broken", "tradable"]
    for cut in (900, 1800):
        at = df.index[cut - 1]
        a = sd_state(sd_zones(df.iloc[:cut]), at)[cols].reset_index(drop=True)
        b = sd_state(full, at)[cols].reset_index(drop=True)
        pd.testing.assert_frame_equal(a, b)


def test_wick_far_past_the_zone_is_a_sweep_not_a_new_edge():
    rows = list(SR)
    rows[9] = (101.2, 106, 101.1, 101.4)          # 3 past the top of a 1.5-tall zone
    df, z = sr_run(rows)
    r = sr_state(z, df.index[11])[lambda k: k.first_time == df.index[3]].iloc[0]
    assert r.touches_so_far == 2 and r.top == 103


def test_one_candle_is_not_a_consolidation():
    rows = [SD[0], SD[1], SD[2], (102, 102.6, 101.5, 102.2), (102.2, 104, 102.1, 103.9), (103.9, 105, 103.8, 104.8)]
    df = frame(rows)
    assert sd_zones(df)[lambda z: z.kind == "demand"].empty
