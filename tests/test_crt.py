"""Phase 2 step 9: CRT formations, SMT / PSP, LTF confirmation, projections, AMD, helpers."""
import numpy as np
import pandas as pd

from tradeassist.primitives import crt as C
from tradeassist.primitives.structure import cisd

from test_structure import frame, walk

BULL = [(100, 102, 99, 101), (101, 101.5, 98.5, 100.8), (100.8, 102.3, 100.6, 102.1), (102.1, 102.8, 101.9, 102.6)]


def test_bullish_c2_closure_and_outcomes():
    df = frame(BULL)
    z = C.crt(df)
    r = z[(z.formation == "C2 closure") & (z.direction == 1)].iloc[0]
    assert (r.protected, r.tp1, r.tp2, r.c1_mid) == (98.5, 100.5, 102, 100.5)
    assert r.known_at == df.index[1] and r.c3_time == df.index[2] and r.c2_beyond_mid
    assert r.tp1_at == df.index[2] and r.tp2_at == df.index[2] and pd.isna(r.failed_at)
    assert r.expanded and r.hold_50 and r.candle4 == "continuation"


def test_outside_bar_is_not_a_crt():
    df = frame([(100, 102, 99, 101), (101, 102.5, 98.5, 100)])
    assert C.crt(df).query("formation == 'C2 closure'").empty


def test_failed_when_body_closes_beyond_protected_swing():
    df = frame(BULL[:2] + [(100.8, 101, 98, 98.2), (98.2, 102.5, 98, 102.4)])
    r = C.crt(df).query("formation == 'C2 closure' and direction == 1").iloc[0]
    assert r.failed_at == df.index[2] and pd.isna(r.tp2_at)            # TP2 reached only after the failure


def test_bullish_c3_closure():
    df = frame([(100, 101, 99, 99.5), (99.5, 99.6, 98, 98.2), (98.2, 99.9, 98.1, 99.8), (99.8, 101.2, 99.5, 101)])
    z = C.crt(df)
    r = z[(z.formation == "C3 closure") & (z.direction == 1)].iloc[0]
    assert (r.protected, r.tp1, r.tp2) == (98, 99.9, 101)
    assert r.known_at == df.index[2] and (r.entry_top, r.entry_bottom) == (99.9, 99.0)
    assert r.tp2_at == df.index[3]
    assert z[z.formation == "C2 closure"].empty                       # C2 closed outside: no C2 closure


def test_crt_no_lookahead():
    df = walk(n=1500)
    full = C.crt(df)
    cols = ["formation", "direction", "c1_time", "protected", "tp1", "tp2", "tp1_at", "tp2_at", "failed_at"]
    for cut in (500, 1100):
        at = df.index[cut - 1]
        a = C.crt_state(C.crt(df.iloc[:cut]), at)[cols].reset_index(drop=True)
        b = C.crt_state(full, at)[cols].reset_index(drop=True)
        pd.testing.assert_frame_equal(a, b)


def test_smt_and_psp():
    df = frame(BULL)
    z = C.crt(df).query("formation == 'C2 closure'")
    gbp = frame([(100, 102, 99, 99.5), (99.5, 101, 99.2, 100.5), (100.5, 102, 100, 101.8), (101.8, 102, 101, 101.5)])
    dxy = frame([(100, 101, 99, 100.5), (100.5, 101.5, 100, 101), (101, 101.2, 99, 99.2), (99.2, 99.5, 98, 98.5)])
    sm = C.smt(z, df, {"GBPUSD": gbp, "DXY": dxy}, "EURUSD").iloc[0]
    assert sm.smt_GBPUSD and sm.stronger == "GBPUSD"                   # GBPUSD held its low (99.2 >= 99)
    assert sm.psp_GBPUSD                                               # C1: ours up, GBPUSD down
    assert not sm.smt_DXY                                              # DXY made the higher high, no SMT
    assert sm.psp_DXY                                                  # inverse partner: same colour at C1


def test_ltf_cisd_confirms_inside_c2_with_projections():
    t0 = pd.Timestamp("2026-11-02 08:00", tz="UTC")
    row = pd.Series({"direction": 1, "formation": "C2 closure", "c2_time": t0, "c3_time": t0 + pd.Timedelta(hours=4),
                     "c1_low": 99.0, "c1_high": 102.0})
    ltf = frame([(100.4, 100.6, 100.3, 100.5), (100.5, 100.6, 99.5, 99.6), (99.6, 99.7, 98.6, 98.7),
                 (98.7, 100.8, 98.6, 100.7)], start="2026-11-02 08:00")
    out = C.ltf_confirmation(row, ltf, cisd(ltf), 240)
    assert out["cisd_at"] == ltf.index[3] and out["level"] == 100.5 and out["extreme"] == 98.6
    assert out["zero_anchor"] == 100.6 and np.isclose(out["proj"][-2], 104.6) and out["c2_entry"]
    late = C.ltf_confirmation(row.copy().set_axis(row.index), ltf, cisd(ltf).iloc[:0], 240)
    assert pd.isna(late["cisd_at"])


def test_projection_helpers_and_entry_timing():
    lv = C.projection_levels(98, 100)
    assert lv[-1] == 102 and lv[-2.5] == 105 and lv[-4.5] == 109
    assert C.large_leg(lv, day_open=100, d1_atr=3) and not C.large_leg(lv, day_open=100, d1_atr=5)
    c3 = pd.Timestamp("2026-11-02 08:00", tz="UTC")
    assert C.entry_timing(c3 + pd.Timedelta(hours=1), c3, 240) == "early"
    assert C.entry_timing(c3 + pd.Timedelta(hours=3), c3, 240) == "late"


def test_dealing_range_and_blockers():
    df = frame(BULL)
    r = C.crt(df).query("formation == 'C2 closure'").iloc[0]
    assert C.crt_dealing_range(r, df) == (102, 98.5, 100.25)
    assert C.wrong_half(r, 101, df) and not C.wrong_half(r, 99.5, df)
    flat = frame([(100, 100.2, 99.9, 100.1)] * 20)
    assert C.in_consolidation(flat, 19, atr=pd.Series(1.0, index=flat.index))
    assert C.target_reached_today(df, 102, 1, df.index[3]) and not C.target_reached_today(df, 103, 1, df.index[3])
    lv = pd.DataFrame({"side": ["high", "high"], "price": [101.5, 103.0], "known_at": [df.index[0]] * 2,
                       "taken_at": [df.index[2], pd.NaT]})
    assert C.draw_already_taken(lv, 1, 100.8, df.index[1], df.index[3])
    assert not C.draw_already_taken(lv, 1, 100.8, df.index[1], df.index[1])


def test_d1_c3_days_and_asia_rule():
    idx = pd.bdate_range("2026-11-02", periods=4, tz="UTC", name="time")
    o, h, l, c = zip(*BULL)
    d1 = pd.DataFrame({"open": o, "high": h, "low": l, "close": c}, index=idx)
    days = C.d1_c3_days(d1)
    assert list(days.index) == [idx[2]] and days.iloc[0] == 1
    assert C.asia_allowed(idx[2] + pd.Timedelta(hours=2), 1, days)
    assert not C.asia_allowed(idx[2] + pd.Timedelta(hours=2), -1, days)
    assert not C.asia_allowed(idx[3] + pd.Timedelta(hours=2), 1, days)


RANGE = [(100, 100.2, 99.8, 100.1), (100.1, 100.3, 99.8, 99.9), (99.9, 100.2, 99.7, 100.0), (100.0, 100.3, 99.8, 100.2),
         (100.2, 100.5, 100.0, 100.1),                                     # 4: range high 100.5
         (100.1, 100.2, 99.7, 99.8), (99.8, 100.0, 99.5, 99.9),            # 6: range low 99.5
         (99.9, 100.2, 99.7, 100.1), (100.1, 100.3, 99.8, 99.9), (99.9, 100.1, 99.7, 99.8)]
WARM = [(115 - 0.5 * k, 115 - 0.5 * k + 0.1, 114.4 - 0.5 * k, 114.5 - 0.5 * k) for k in range(30)]   # a clean fall:
# no consolidation, and the size unit (average ATR over up to 100 candles) needs 25 candles first
AMD_ROWS = WARM + RANGE + [(99.8, 99.9, 98.8, 99.0),                              # 10: manipulation below range and day open
                    (99.0, 100.3, 98.9, 100.2),                            # 11: displacement back inside
                    (100.2, 101.2, 100.1, 101.0), (101.0, 101.8, 100.9, 101.6), (101.6, 101.7, 101.0, 101.2)]


def test_amd_accumulation_manipulation_distribution():
    df = frame(AMD_ROWS, start="2026-11-02 00:00")
    am = C.amd(df, atr=pd.Series(1.0, index=df.index))
    r = am.iloc[0]
    x = lambda k: df.index[30 + k]
    assert (r.source, r.direction, r.range_high, r.range_low) == ("consolidation", 1, 100.5, 99.5)
    assert r.range_end == x(9) and r.sweep_at == x(10) and r.extreme == 98.8 and r.beyond_open
    assert r.known_at == x(11) and r.dist_extreme == 101.8 and r.dist_end == x(13)
    assert r.tp1_at == x(11) and r.tp2_at == x(12) and pd.isna(r.failed_at)


def test_amd_needs_the_move_back_inside():
    rows = AMD_ROWS[:41] + [(99.0, 99.2, 98.5, 98.6)] * 4                 # keeps going down: a breakout
    df = frame(rows, start="2026-11-02 00:00")
    assert C.amd(df, atr=pd.Series(1.0, index=df.index)).query("direction == 1").empty
