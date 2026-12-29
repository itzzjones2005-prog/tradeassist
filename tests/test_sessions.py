"""Phase 2 step 8: killzones, time-level opens, time candles, daily profile, OTE, dealing range, bias line."""
import numpy as np
import pandas as pd

from tradeassist.primitives import sessions as S

from test_structure import frame, walk

T = lambda s: pd.Timestamp(s, tz="UTC")


# ---- killzones -----------------------------------------------------------------------------------

def test_killzones_per_market_in_new_york_time():
    idx = pd.DatetimeIndex([T("2026-11-04 13:00"), T("2026-11-04 15:00"), T("2026-11-04 18:30"),
                            T("2026-11-04 19:00"), T("2026-07-01 14:00")])          # winter UTC-5, summer UTC-4
    fx, ix = S.killzones(idx, "EURUSD"), S.killzones(idx, "NAS100")
    assert list(fx.killzone) == ["ny am", "silver bullet", "", "", "silver bullet"]
    assert "london close" in fx.windows.iloc[1]                                    # windows don't stack: one ★
    assert list(ix.killzone) == ["", "silver bullet", "ny pm", "ny pm", "silver bullet"]
    assert "pm silver bullet" in ix.windows.iloc[3] and "ny am" in ix.windows.iloc[1]


def test_killzone_levels_include_london_close():
    m15 = frame([(100, 100 + (i % 7) * 0.1, 99.9, 100) for i in range(96)], start="2026-11-04 00:00")
    m15.index = pd.date_range("2026-11-04 00:00", periods=96, freq="15min", tz="UTC", name="time")
    kl = S.killzone_levels(m15, "EURUSD")
    lc = kl[kl.kind == "london close high"].iloc[0]
    assert lc.start == T("2026-11-04 15:00") and lc.known_at == T("2026-11-04 17:00")   # 10:00-12:00 NY


# ---- time-level opens ----------------------------------------------------------------------------

def test_midnight_and_0830_opens():
    h1 = frame([(100 + i, 100 + i + 0.5, 100 + i - 0.5, 100 + i) for i in range(24)], start="2026-11-04 00:00")
    m1 = frame([(1.0, 1.0, 1.0, 1.0)] * 3, start="2026-11-04 13:29")
    m1.index = pd.date_range("2026-11-04 13:29", periods=3, freq="1min", tz="UTC", name="time")
    m1.loc[T("2026-11-04 13:30"), "open"] = 555.0
    op = S.time_opens(h1, "EURUSD", m1)
    mid = op[op.kind == "midnight open"].iloc[0]
    assert mid.price == 105 and mid.known_at == T("2026-11-04 05:00")               # 00:00 NY = 05:00 UTC
    o830 = op[op.kind == "08:30 open"].iloc[0]
    assert o830.price == 555.0 and o830.known_at == T("2026-11-04 14:00")           # next H1 after 08:30
    assert mid.end == T("2026-11-04 22:00")                                          # 17:00 NY
    st = S.opens_state(op, T("2026-11-04 12:00"))
    assert set(st.kind) == {"midnight open", "02:00 open"}


# ---- time candles and the daily profile ----------------------------------------------------------

def test_m3_from_m1():
    m1 = frame([(1, 2, 0.5, 1.5), (1.5, 3, 1, 2), (2, 2.5, 0.2, 2.2), (2.2, 2.4, 2, 2.1)], start="2026-11-04 10:00")
    m1.index = pd.date_range("2026-11-04 10:00", periods=4, freq="1min", tz="UTC", name="time")
    m3 = S.resample_minutes(m1, 3)
    assert tuple(m3.iloc[0][["open", "high", "low", "close"]]) == (1, 3, 0.2, 2.2) and len(m3) == 2


A18 = [(100, 100.5, 99, 100.2)] * 7          # 18:00-01:00 NY: holds the low (99)
L01 = [(100.2, 101.2, 99.8, 101)] * 7        # 01:00-08:00 NY: expands, closes above the 18:00 body
N08 = [(101, 101.5, 100.6, 101.2)] * 3 + [(101.2, 101.3, 100.3, 100.9)] + [(100.9, 101, 100.5, 100.8)] * 3


def _day(a18, l01, n08):
    return frame(a18 + l01 + n08, start="2026-11-03 23:00")                       # 18:00 NY Tue → Wed's day


def test_seven_hour_candles():
    c7 = S.seven_hour(_day(A18, L01, N08))
    assert list(c7.block) == ["18", "01", "08"] and list(c7.index) == [T("2026-11-03 23:00"), T("2026-11-04 06:00"),
                                                                       T("2026-11-04 13:00")]
    assert c7.iloc[1].close == 101 and c7.iloc[0].low == 99


def test_18_reversal_and_invalidation_line():
    h1 = _day(A18, L01, N08)
    dp = S.daily_profile(S.seven_hour(h1), h1).iloc[0]
    assert (dp.profile, dp.direction) == ("18 reversal", 1)
    assert dp.known_at == T("2026-11-04 13:00") and dp.line == (101 + 99.8) / 2
    assert dp.invalidated_at == T("2026-11-04 16:00")                               # low 100.3 < 100.4


def test_01_reversal():
    l01 = [(100.2, 100.4, 98.5, 99.5)] + [(99.5, 100.8, 99.4, 100.6)] * 6           # runs Asia's low, closes up
    h1 = _day(A18, l01, N08)
    dp = S.daily_profile(S.seven_hour(h1), h1).iloc[0]
    assert (dp.profile, dp.direction) == ("01 reversal", 1) and pd.isna(dp.invalidated_at)


def test_profile_no_lookahead():
    df = walk(n=1200)
    full = S.daily_profile(S.seven_hour(df), df)
    for cut in (400, 900):
        at = df.index[cut - 1]
        part = S.daily_profile(S.seven_hour(df.iloc[:cut]), df.iloc[:cut])
        a, b = part[part.known_at <= at], full[full.known_at <= at]
        pd.testing.assert_frame_equal(a[["profile", "direction", "line"]], b[["profile", "direction", "line"]])
        inv = lambda x: x.invalidated_at.where(x.invalidated_at <= at)
        pd.testing.assert_series_equal(inv(a), inv(b))


# ---- OTE, premium / discount, dealing range, bias line -------------------------------------------

LEG = [(101, 101.5, 100, 101.2), (101.2, 104, 101, 103.8), (103.8, 107, 103.5, 106.8),
       (106.8, 110, 106, 109),                                   # 3: extreme 110 (its low 106)
       (109, 109.5, 105.5, 105.8),                               # 4: closes below 106 → leg fixed
       (105.8, 106, 103.5, 104),                                 # 5: reaches 0.62 (103.8)
       (104, 104.5, 102.8, 103.5),                               # 6: reaches 0.705 (102.95)
       (103.5, 106, 103.2, 105.5)]


def test_ote_leg_follows_the_extreme_then_fixes():
    leg = S.ote_leg(frame(LEG), 0, 1)
    df = frame(LEG)
    assert (leg["anchor"], leg["extreme"], leg["fixed_pos"]) == (100, 110, 4)
    assert np.isclose(leg["levels"][0.705], 102.95) and np.isclose(leg["levels"][0.5], 105)
    assert leg["zone_at"] == df.index[5] and leg["ote_705_at"] == df.index[6] and pd.isna(leg["ote_79_at"])


def test_ote_leg_ends_on_new_extreme_first():
    rows = LEG[:5] + [(105.8, 111, 105.6, 110.5)]
    leg = S.ote_leg(frame(rows), 0, 1)
    assert leg["end_reason"] == "new extreme first" and pd.isna(leg["zone_at"])


def test_premium_discount_and_dealing_range():
    assert S.premium_discount(105, 110, 100) == 0.5 and S.premium_discount(108, 110, 100) > 0.5
    idx = pd.date_range("2026-11-02", periods=6, freq="1h", tz="UTC")
    sw = pd.DataFrame({"kind": ["high", "low", "high"], "price": [110.0, 100.0, 112.0],
                       "known_at": [idx[1], idx[2], idx[4]]})
    dr = S.dealing_range(idx, sw)
    assert np.isnan(dr.equilibrium.iloc[1]) and dr.equilibrium.iloc[2] == 105 and dr.equilibrium.iloc[4] == 106


def test_bias_line_yesterdays_half():
    h1 = frame([(100, 101, 99, 100)] * 24 + [(100.4, 100.6, 100.3, 100.5)] * 5 + [(100.5, 100.5, 99.4, 99.5)] * 3,
               start="2026-11-04 00:00")
    d1 = h1.resample("1D").agg({"open": "first", "high": "max", "low": "min", "close": "last"})
    bl = S.bias_line(h1, d1).iloc[0]
    assert bl.level == 100 and bl.known_at == h1.index[24]
    assert bl.first_close_above == h1.index[24] and bl.first_close_below == h1.index[29]
