"""M5 / M15 built from M1."""
import os
import time

import numpy as np
import pandas as pd

from tradeassist.data.history import HistoryStore
from tradeassist.data.resample import aggregate, build_derived
from tradeassist.data.timeframes import Timeframe as T


def m1(start, minutes, seed=0):
    idx = pd.date_range(start, periods=minutes, freq="1min", tz="UTC", name="time")
    r = np.random.default_rng(seed)
    c = 1.1 + np.cumsum(r.normal(0, 1e-4, minutes))
    o = np.r_[c[0], c[:-1]]
    return pd.DataFrame({"open": o, "high": np.maximum(o, c) + 1e-5, "low": np.minimum(o, c) - 1e-5,
                         "close": c, "tick_volume": r.integers(1, 50, minutes),
                         "spread": r.integers(1, 9, minutes).astype("int32")}, index=idx)


def test_aggregate_follows_mt5_rules():
    df = m1("2026-11-04 10:00", 30)
    df = df.drop(df.index[[6, 7]])                       # a missing minute inside a bar
    m5 = aggregate(df, T.M5)
    assert len(m5) == 6 and m5.index[1] == pd.Timestamp("2026-11-04 10:05", tz="UTC")
    part = df.loc["2026-11-04 10:05":"2026-11-04 10:09"]
    row = m5.loc["2026-11-04 10:05"]
    assert row.open == part.open.iloc[0] and row.close == part.close.iloc[-1]
    assert row.high == part.high.max() and row.low == part.low.min()
    assert row.tick_volume == part.tick_volume.sum() and row.spread == part.spread.min()
    assert list(m5.dtypes) == list(df.dtypes)
    assert len(aggregate(df, T.M15)) == 2


def test_m15_starts_on_quarter_hours_even_with_a_late_first_minute():
    m15 = aggregate(m1("2026-11-04 10:07", 30), T.M15)
    assert [t.minute for t in m15.index] == [0, 15, 30]


def test_build_mirrors_m1_months_and_skips_up_to_date(tmp_path):
    st = HistoryStore(tmp_path)
    st.save("EURUSD", "M1", "2026-10", m1("2026-10-30", 600))
    st.save("EURUSD", "M1", "2026-11", m1("2026-11-02", 600), complete=False)
    r = build_derived(st, "EURUSD", T.M5)
    assert (r.built, r.skipped, r.candles) == (2, 0, 240)
    assert st.has("EURUSD", "M5", "2026-10")
    assert st.path("EURUSD", "M5", "2026-11", complete=False).exists()

    r = build_derived(st, "EURUSD", T.M5)
    assert (r.built, r.skipped) == (1, 1)               # finished month skipped, current month rebuilt


def test_finished_month_replaces_partial_and_newer_m1_is_rebuilt(tmp_path):
    st = HistoryStore(tmp_path)
    st.save("EURUSD", "M1", "2026-11", m1("2026-11-02", 300), complete=False)
    build_derived(st, "EURUSD", T.M15)
    st.save("EURUSD", "M1", "2026-11", m1("2026-11-02", 900))   # month completed by the downloader
    build_derived(st, "EURUSD", T.M15)
    assert st.has("EURUSD", "M15", "2026-11")
    assert not st.path("EURUSD", "M15", "2026-11", complete=False).exists()
    assert len(st.load("EURUSD", "M15")) == 60

    # M1 re-downloaded later (newer file): M15 is rebuilt
    p = st.path("EURUSD", "M1", "2026-11")
    later = time.time() + 10
    os.utime(p, (later, later))
    assert build_derived(st, "EURUSD", T.M15).built == 1
