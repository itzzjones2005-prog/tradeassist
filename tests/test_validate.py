"""Phase 1 step 3: data validation checks, on small synthetic series."""
from datetime import date

import numpy as np
import pandas as pd
import pytest
import yaml

from tradeassist.config import ROOT, load_settings
from tradeassist.data.symbols import SymbolMap
from tradeassist.data.timeframes import Timeframe as T
from tradeassist.data.validate import (
    classify_gaps, holiday_dates, load_known_holes, load_reviewed_spikes, rebuild, validate,
)


def candles(start, end, freq="1min", drop=None, seed=1):
    """Random-walk candles on a UTC grid, Mon 00:00 - Fri 21:00, optional extra holes."""
    idx = pd.date_range(start, end, freq=freq, tz="UTC", inclusive="left")
    keep = ~((idx.dayofweek == 5) | ((idx.dayofweek == 4) & (idx.hour >= 21)) |
             ((idx.dayofweek == 6) & (idx.hour < 21)))
    idx = idx[keep]
    if drop is not None:
        idx = idx[~drop(idx)]
    rng = np.random.default_rng(seed)
    close = 1.1 + np.cumsum(rng.normal(0, 1e-4, len(idx)))
    open_ = np.r_[close[0], close[:-1]]
    wig = np.abs(rng.normal(0, 1e-4, len(idx)))
    df = pd.DataFrame({"open": open_, "high": np.maximum(open_, close) + wig,
                       "low": np.minimum(open_, close) - wig, "close": close,
                       "tick_volume": 10, "spread": 2}, index=idx)
    df.index.name = "time"
    return df


WEEKS = ("2026-11-02", "2026-11-17")        # Mon 2 Nov -> Tue 17 Nov, two weekends, no holidays


def reasons(df, tf=T.M1, holidays=frozenset(), holes=()):
    return classify_gaps(df.index, tf, set(holidays), holes).reason.value_counts().to_dict()


# ---------------------------------------------------------------- structure

def test_clean_series_passes():
    rep = validate("EURUSD", T.M1, candles(*WEEKS), holidays=set())
    assert rep.status == "PASS", rep.findings
    assert any("weekend" in f.message for f in rep.findings)


@pytest.mark.parametrize("break_it, text", [
    (lambda d: pd.concat([d, d.iloc[[100]]]).sort_index(), "duplicate"),
    (lambda d: d.iloc[np.r_[0:50, 51, 50, 52:len(d)]], "out of order"),
    (lambda d: d.set_axis(d.index.where(d.index != d.index[10], d.index[10] + pd.Timedelta(seconds=30))),
     "not on the M1 grid"),
    (lambda d: d.assign(high=d.high.where(d.index != d.index[5], d.low.iloc[5] - 1e-4)), "impossible"),
    (lambda d: d.assign(low=d.low.where(d.index != d.index[7], 0.0)), "non-positive"),
    (lambda d: d.assign(spread=d.spread.where(d.index != d.index[9], -1)), "negative"),
])
def test_structure_problems_fail(break_it, text):
    rep = validate("EURUSD", T.M1, break_it(candles(*WEEKS)), holidays=set())
    assert rep.status == "FAIL"
    assert any(text in f.message for f in rep.findings if f.severity == "FAIL"), rep.findings


def test_empty_series_fails():
    assert validate("EURUSD", T.M1, candles(*WEEKS).iloc[:0], holidays=set()).status == "FAIL"


# ---------------------------------------------------------------- gaps

def test_weekend_and_quiet_minutes_are_expected():
    df = candles(*WEEKS, drop=lambda i: (i.day == 4) & (i.hour == 10) & (i.minute.isin([1, 2, 3])))
    r = reasons(df)
    assert r == {"weekend": 2, "quiet": 1}


def test_unexplained_hours_warn_and_missing_days_fail():
    hours = candles(*WEEKS, drop=lambda i: (i.day == 4) & (i.hour >= 9) & (i.hour < 12))
    rep = validate("EURUSD", T.M1, hours, holidays=set())
    assert rep.status == "WARN"
    assert any("3h00m" in e for f in rep.findings for e in f.examples)

    days = candles(*WEEKS, drop=lambda i: i.day.isin([10, 11]))           # Tue-Wed gone
    assert validate("EURUSD", T.M1, days, holidays=set()).status == "FAIL"


def test_weekend_that_is_too_long_is_not_excused():
    df = candles(*WEEKS, drop=lambda i: i.day == 9)                       # Monday missing too
    assert reasons(df).get("unexplained") == 1


def test_holiday_gap():
    df = candles("2026-12-21", "2026-12-31", drop=lambda i: i.day == 25)  # Christmas Friday
    hol = holiday_dates(date(2026, 12, 1), date(2027, 1, 31))
    assert date(2026, 12, 25) in hol and date(2026, 11, 27) in hol        # day after Thanksgiving too
    assert "unexplained" not in reasons(df, holidays=hol)


def test_recurring_daily_break_is_recognised():
    df = candles("2026-10-05", "2026-11-03", drop=lambda i: (i.hour == 18) & (i.minute < 30))
    assert "session break" in reasons(df) and "unexplained" not in reasons(df)


def test_rollover_hour_gap_is_expected():
    df = candles(*WEEKS, drop=lambda i: (i.day == 4) & (i.hour == 21) & (i.minute < 40))
    assert reasons(df).get("rollover hour") == 1


def test_known_hole_is_excused():
    df = candles(*WEEKS, drop=lambda i: (i.day == 4) & (i.hour >= 9) & (i.hour < 12))
    hole = [(pd.Timestamp("2026-11-04 09:00", tz="UTC"), pd.Timestamp("2026-11-04 12:00", tz="UTC"))]
    assert reasons(df, holes=hole).get("known hole") == 1
    assert validate("EURUSD", T.M1, df, holidays=set(), known_holes=hole).status == "PASS"


# ---------------------------------------------------------------- consistency

def test_rebuilt_timeframes_match_and_mismatches_are_caught():
    m1 = candles(*WEEKS)
    h1 = rebuild(m1, T.H1)
    assert h1.loc["2026-11-04 10:00", "high"] == m1.loc["2026-11-04 10:00":"2026-11-04 10:59", "high"].max()
    stored = h1.assign(tick_volume=1, spread=1)
    rep = validate("EURUSD", T.H1, stored, lower=(T.M1, m1), holidays=set())
    assert rep.status == "PASS"
    assert any("all" in f.message and "match" in f.message for f in rep.findings)

    bad = stored.copy()
    bad.loc[bad.index[20:30], "high"] += 0.01                              # 10 of ~230 hours wrong
    rep = validate("EURUSD", T.H1, bad, lower=(T.M1, m1), holidays=set())
    assert rep.status == "FAIL"
    assert any("10 differ in price" in f.message for f in rep.findings)


def test_weeks_start_on_sunday():
    d1 = rebuild(candles(*WEEKS), T.D1)
    w1 = rebuild(d1, T.W1)
    assert all(w1.index.dayofweek == 6)
    assert w1.index[0] == pd.Timestamp("2026-11-01", tz="UTC")


# ---------------------------------------------------------------- spikes

def _with_spike(at, body=False):
    df = candles(*WEEKS)
    t = pd.Timestamp(at, tz="UTC")
    o = df.loc[t, "open"]
    df.loc[t, ["open", "close", "high", "low"]] = [o, o + (0.01 if body else 0), o + 0.01, o - 0.0002]
    return df


def test_lone_wick_warns_news_candle_does_not():
    assert validate("EURUSD", T.M1, _with_spike("2026-11-04 10:30"), holidays=set()).status == "WARN"
    rep = validate("EURUSD", T.M1, _with_spike("2026-11-04 13:30", body=True), holidays=set())
    assert rep.status == "PASS" and any("news-size" in f.message for f in rep.findings)


def test_rollover_and_reviewed_wicks_are_expected():
    assert validate("EURUSD", T.M1, _with_spike("2026-11-04 21:30"), holidays=set()).status == "PASS"
    t = pd.Timestamp("2026-11-04 10:30", tz="UTC")
    assert validate("EURUSD", T.M1, _with_spike("2026-11-04 10:30"), holidays=set(), reviewed_spikes={t}).status == "PASS"


# ---------------------------------------------------------------- the real exceptions file

def test_exceptions_file_is_well_formed():
    path = ROOT / "config" / "data_exceptions.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    known = set(SymbolMap.from_settings(load_settings()).all)
    for group, entries in data.items():
        for e in entries:
            syms = [e["symbol"]] if "symbol" in e else e["symbols"]
            assert syms == "all" or set(syms) <= known, (group, e)
            if "start" in e:
                assert pd.Timestamp(e["start"]) < pd.Timestamp(e["end"]), e
            else:
                assert e["tf"] in {t.value for t in T} and e["note"], e
    assert load_known_holes(path, "EURUSD") and load_reviewed_spikes(path, "GBPUSD", T.H4)
