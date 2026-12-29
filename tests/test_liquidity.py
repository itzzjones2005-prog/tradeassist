"""Phase 2 step 7: liquidity levels and daily context (1.9, 1.7 F, 7.8, 7.9, 8.6, 8.7)."""
import numpy as np
import pandas as pd

from tradeassist.primitives import liquidity as L

from test_structure import frame, walk


def daily(rows, start="2026-01-05"):            # trading days, Monday first, weekends skipped
    idx = pd.bdate_range(start, periods=len(rows), tz="UTC", name="time")
    o, h, l, c = zip(*rows)
    return pd.DataFrame({"open": o, "high": h, "low": l, "close": c, "tick_volume": 100,
                         "spread": np.int32(1)}, index=idx)


# ---- periods and sessions ----------------------------------------------------------------------

def test_sunday_candle_is_merged_into_monday():
    idx = pd.DatetimeIndex(["2026-11-06", "2026-11-08", "2026-11-09"], tz="UTC")       # Fri, Sun, Mon
    d1 = pd.DataFrame({"open": [1.0, 1.1, 1.12], "high": [1.2, 1.25, 1.15], "low": [0.9, 1.05, 1.0],
                       "close": [1.1, 1.12, 1.14]}, index=idx)
    days = L.trading_days(d1)
    assert list(days.index.day_of_week) == [4, 0]
    mon = days.iloc[1]
    assert (mon.open, mon.high, mon.low, mon.close) == (1.1, 1.25, 1.0, 1.14) and mon.start == idx[1]


def test_previous_day_high_known_at_next_day_and_taken_when_exceeded():
    h1 = frame([(100, 101, 99, 100)] * 24 + [(100, 100.5, 99.5, 100)] * 10 + [(100, 101.5, 99.8, 101)],
               start="2026-11-02 00:00")
    d1 = h1.resample("1D").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    w1 = d1.iloc[:0]
    pl = L.period_levels(h1, d1, w1)
    pdh = pl[pl.kind == "PDH"].iloc[0]
    assert pdh.price == 101 and pdh.known_at == h1.index[24] and pdh.taken_at == h1.index[34]
    st = L.liquidity_state(pl, h1.index[30])
    assert st[st.kind == "PDH"].iloc[0].untaken


def test_london_session_in_new_york_time():
    h1 = frame([(100, 100 + (i % 5) * 0.1, 99.9, 100) for i in range(30)], start="2026-11-04 00:00")   # winter: NY = UTC-5
    sl = L.session_levels(h1)
    lon = sl[sl.kind == "london high"].iloc[0]
    assert lon.start == pd.Timestamp("2026-11-04 07:00", tz="UTC")                   # 02:00 New York
    assert lon.known_at == pd.Timestamp("2026-11-04 10:00", tz="UTC")                # after the 04:00 NY candle
    assert lon.price == h1.high.iloc[7:10].max()


# ---- equal highs / lows ------------------------------------------------------------------------

EQ = [(100, 100.5, 99.5, 100), (100, 101, 99.8, 100.8), (100.8, 103, 100.6, 101),          # 2: high 103
      (101, 101.5, 100, 100.2), (100.2, 100.8, 99.6, 100), (100, 101.2, 99.9, 101),
      (101, 103.05, 100.9, 102), (102, 102.2, 100.5, 100.7), (100.7, 101, 99.5, 99.8),     # 6: 103.05
      (99.8, 100.4, 99.2, 100), (100, 103.4, 99.9, 103.2)]                                  # 10: takes it


def test_equal_highs_within_a_tenth_of_atr():
    df = frame(EQ)
    eq = L.equal_levels(df, atr=pd.Series(1.0, index=df.index))
    r = eq[eq.kind == "EQH"].iloc[0]
    assert r.price == 103.05 and r.start == df.index[2] and r.known_at == df.index[8]
    assert r.taken_at == df.index[10] and len(r["count"]) == 2
    assert L.equal_levels(df, atr=pd.Series(0.4, index=df.index)).query("kind == 'EQH'").empty   # 0.05 > 0.04


def test_equal_levels_no_lookahead():
    df = walk()
    full = L.equal_levels(df)
    assert len(full) > 5
    for cut in (900, 1800):
        at = df.index[cut - 1]
        cols = ["kind", "price", "untaken", "count_so_far"]
        a = L.liquidity_state(L.equal_levels(df.iloc[:cut]), at)[cols].reset_index(drop=True)
        b = L.liquidity_state(full, at)[cols].reset_index(drop=True)
        pd.testing.assert_frame_equal(a, b)


# ---- round numbers -------------------------------------------------------------------------------

def test_round_levels_by_market():
    fx = L.round_levels("EURUSD", 1.0790, 1.0860)
    assert list(fx.price) == [1.075, 1.08, 1.085, 1.09] and list(fx.major) == [False, True, False, True]
    assert L.near_round(1.08004, "EURUSD", 0.0001) == (1.08, True)
    assert L.near_round(2655.0, "XAUUSD", 1.0) is None
    assert L.near_round(2650.4, "XAUUSD", 1.0) == (2650.0, True)
    assert L.near_round(2660.2, "XAUUSD", 1.0) == (2660.0, False)


# ---- daily context -------------------------------------------------------------------------------

FLAT = [(100, 100.5, 99.5, 100)] * 16
DAYS = FLAT + [
    (100, 100.5, 98, 98.5),        # 16: L1 = 98
    (98.5, 99.8, 98.3, 99.6), (99.6, 100.8, 99.4, 100.6), (100.6, 100.7, 99.5, 99.7),
    (99.7, 99.8, 98.1, 98.4),      # 20: L2 = 98.1, just above L1 after moving away: failure swing
    (98.4, 99.5, 98.3, 99.3),
    (99.3, 99.5, 97.6, 99.2),      # 22: sweeps the relevant low 98, closes back above: manipulation
    (99.2, 100.5, 98.9, 100.3),    # 23: stays above 50% of day 22 (98.4): continuation
    (100.3, 100.6, 100, 100.4),
]


def test_failure_swing_manipulation_and_continuation():
    d1 = daily(DAYS)
    days, sw = L.daily_context(d1)
    l2 = sw.loc[days.index[20]]
    assert l2.kind == "low" and l2.failure and l2.failure_of == days.index[16]
    assert not sw.loc[days.index[16]].failure
    assert days.manipulation.iloc[22] == 1
    assert days.day_type.iloc[23] == "continuation" and days.day_dir.iloc[23] == 1
    assert np.isclose(days.adr.iloc[23], np.mean([h - l for _, h, l, _ in DAYS[18:23]]))


def test_weekly_profiles():
    classic = daily([(100, 100.5, 99, 100.3), (100.3, 101.5, 100.1, 101.4), (101.4, 102.5, 101.2, 102.3),
                     (102.3, 103.5, 102.1, 103.2), (103.2, 103.6, 102.8, 103.3)])
    assert L.weekly_profile(classic) == "classic expansion (bull)"
    midweek = daily([(100, 100.2, 99, 99.2), (99.2, 99.4, 98, 98.2), (98.2, 98.4, 96.5, 98.3),
                     (98.3, 100.5, 98.1, 100.3), (100.3, 101, 100, 100.8)])
    assert L.weekly_profile(midweek) == "midweek reversal (bull)"
    bear = classic.copy()
    bear[["open", "close"]] = -bear[["open", "close"]] + 200
    bear["high"], bear["low"] = 200 - classic.low, 200 - classic.high
    assert L.weekly_profile(bear) == "classic expansion (bear)"
    assert L.weekly_profile(classic.iloc[:2]) == "forming"
