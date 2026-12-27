"""Phase 1 step 3: data validation.

Every stored candle series is checked before anything is built on it:

* structure   - duplicates, order, timestamps on the timeframe grid,
                impossible candles (high below open/close, low above them),
                non-positive prices, negative volume or spread
* gaps        - every hole is explained as a weekend, a holiday, a recurring
                session break, or a few quiet minutes; anything else is listed
* consistency - H1 rebuilt from M1, H4 and D1 rebuilt from H1, W1 from D1,
                must match the broker's own candles
* spikes      - candles far larger than their neighbours, listed for review

Severity: FAIL blocks building on the data, WARN needs a written explanation,
INFO is expected behaviour that is only counted.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

import numpy as np
import pandas as pd
from pandas.tseries.holiday import EasterMonday, GoodFriday, USFederalHolidayCalendar

from .timeframes import Timeframe

PRICE = ["open", "high", "low", "close"]

QUIET_GAP_MINUTES = 15        # M1-M15: up to 15 minutes without a tick is normal
RECURRING_MIN_DAYS = 10       # a break seen on 10+ days is part of the schedule
RECURRING_SAME_WEEKDAY = 4    # ...or on the same weekday 4+ times
ROLLOVER = (pd.Timedelta(hours=20), pd.Timedelta(hours=23, minutes=15))


def KNOWN_SLACK(tf):          # a known hole cuts the candle it falls in, so allow one candle each side
    return pd.Timedelta(minutes=tf.minutes)
SPIKE_RANGE_X = 15            # candle range vs the median of the last 500 candles
CONSISTENCY_MAX_BAD = 0.001   # up to 0.1% of rebuilt candles may differ (logged)


@dataclass
class Finding:
    severity: str             # FAIL / WARN / INFO
    check: str
    message: str
    examples: list[str] = field(default_factory=list)


@dataclass
class Report:
    symbol: str
    tf: str
    rows: int
    first: pd.Timestamp | None
    last: pd.Timestamp | None
    findings: list[Finding] = field(default_factory=list)

    @property
    def status(self) -> str:
        sev = {f.severity for f in self.findings}
        return "FAIL" if "FAIL" in sev else "WARN" if "WARN" in sev else "PASS"

    def add(self, severity, check, message, examples=()):
        self.findings.append(Finding(severity, check, message, [str(e) for e in list(examples)[:5]]))


# ---------------------------------------------------------------- holidays

SPECIAL_CLOSURES = {
    date(2012, 10, 29), date(2012, 10, 30),   # US markets shut: Hurricane Sandy
    date(2018, 12, 5),                         # US day of mourning, President G.H.W. Bush
    date(2025, 1, 9),                          # US day of mourning, President Carter
}

def holiday_dates(start: date, end: date) -> set[date]:
    """Days on which some of our markets close or trade a short session."""
    s, e = pd.Timestamp(start) - pd.Timedelta(days=7), pd.Timestamp(end) + pd.Timedelta(days=7)
    days = set(USFederalHolidayCalendar().holidays(s, e).date)
    for rule in (GoodFriday, EasterMonday):
        days |= set(rule.dates(s, e).date)
    days |= {d + timedelta(days=1) for d in days if d.month == 11 and d.weekday() == 3}  # day after Thanksgiving
    for y in range(s.year, e.year + 1):
        days |= {date(y, 12, 24), date(y, 12, 25), date(y, 12, 26), date(y, 12, 31), date(y, 1, 1)}
    return days | SPECIAL_CLOSURES


# ---------------------------------------------------------------- checks

def check_structure(df: pd.DataFrame, tf: Timeframe, rep: Report) -> None:
    idx = df.index
    if idx.tz is None or str(idx.tz) != "UTC":
        rep.add("FAIL", "structure", f"index is not UTC (tz={idx.tz})")
    dup = idx[idx.duplicated()]
    if len(dup):
        rep.add("FAIL", "structure", f"{len(dup)} duplicate timestamps", dup)
    if not idx.is_monotonic_increasing:
        back = idx[1:][np.diff(idx.asi8) < 0]
        rep.add("FAIL", "structure", f"{len(back)} candles out of order", back)
    off = _off_grid(idx, tf)
    if len(off):
        rep.add("FAIL", "structure", f"{len(off)} timestamps not on the {tf.value} grid", off)
    hi_bad = df.high < df[["open", "close", "low"]].max(axis=1)
    lo_bad = df.low > df[["open", "close", "high"]].min(axis=1)
    bad = idx[hi_bad | lo_bad]
    if len(bad):
        rep.add("FAIL", "structure", f"{len(bad)} impossible candles (high/low outside open/close)", bad)
    nonpos = idx[(df[PRICE] <= 0).any(axis=1) | df[PRICE].isna().any(axis=1)]
    if len(nonpos):
        rep.add("FAIL", "structure", f"{len(nonpos)} candles with missing or non-positive prices", nonpos)
    neg = idx[(df.tick_volume < 0) | (df.spread < 0)]
    if len(neg):
        rep.add("FAIL", "structure", f"{len(neg)} candles with negative volume or spread", neg)


def _off_grid(idx: pd.DatetimeIndex, tf: Timeframe) -> pd.DatetimeIndex:
    if tf is Timeframe.W1:                      # MT5 weeks start on Sunday 00:00
        return idx[(idx.dayofweek != 6) | (idx != idx.normalize())]
    step = pd.Timedelta(minutes=tf.minutes)
    return idx[idx != idx.floor(step)]


def classify_gaps(idx: pd.DatetimeIndex, tf: Timeframe, holidays: set[date],
                  known_holes: list[tuple[pd.Timestamp, pd.Timestamp]] = ()) -> pd.DataFrame:
    """One row per hole in the series, with a reason (or 'unexplained')."""
    step = pd.Timedelta(minutes=tf.minutes)
    if tf is Timeframe.W1 or len(idx) < 2:
        return pd.DataFrame(columns=["start", "end", "missing_min", "reason"])
    t = pd.Series(idx)
    nxt = t.shift(-1)
    gap = (nxt - t - step)
    m = gap > pd.Timedelta(0)
    g = pd.DataFrame({"start": t[m] + step, "end": nxt[m]})   # [start, end) has no candles
    g["missing_min"] = (g.end - g.start).dt.total_seconds() / 60
    g["reason"] = "unexplained"

    # weekend: the hole covers Saturday
    sat = g.start + pd.to_timedelta((5 - g.start.dt.dayofweek) % 7, unit="D")
    sat_noon = sat.dt.normalize() + pd.Timedelta(hours=12)
    weekend = (sat_noon >= g.start) & (sat_noon < g.end)

    # holiday: the hole starts, ends or lies on a holiday (with D1 the bar date itself)
    hol = pd.Series(False, index=g.index)
    if holidays:
        hs = pd.to_datetime(sorted(holidays)).tz_localize("UTC")
        for h in hs:
            hol |= (g.start < h + pd.Timedelta(days=1, hours=6)) & (g.end > h - pd.Timedelta(hours=6))
    normal_weekend_min = 2.6 * 24 * 60        # Fri ~21:00 -> Sun ~21:00 is ~48h; allow 62h
    g.loc[weekend, "reason"] = "weekend"
    g.loc[weekend & hol & (g.missing_min > normal_weekend_min), "reason"] = "weekend+holiday"
    g.loc[~weekend & hol, "reason"] = "holiday"
    g.loc[weekend & ~hol & (g.missing_min > normal_weekend_min), "reason"] = "unexplained"  # weekend too long

    # quiet minutes on the small timeframes
    if tf.minutes <= 15:
        g.loc[(g.reason == "unexplained") & (g.missing_min <= QUIET_GAP_MINUTES), "reason"] = "quiet"

    # recurring session break: same start time and similar length on many days,
    # or on the same weekday several weeks running (e.g. a new Monday schedule)
    u = g.reason == "unexplained"
    if u.any():
        key = (g.start.dt.hour * 60 + g.start.dt.minute) // 15 * 1000 + (g.missing_min // 15)
        days = g[u].groupby(key[u])["start"].transform(lambda s: s.dt.normalize().nunique())
        g.loc[days[days >= RECURRING_MIN_DAYS].index, "reason"] = "session break"
        u = g.reason == "unexplained"
        wkey = key * 10 + g.start.dt.dayofweek
        weeks = g[u].groupby(wkey[u])["start"].transform(lambda s: s.dt.normalize().nunique())
        g.loc[weeks[weeks >= RECURRING_SAME_WEEKDAY].index, "reason"] = "session break"

    # rollover hour: 20:00-23:15 UTC (17:00 New York) is thin and often paused
    u = g.reason == "unexplained"
    day = g.start.dt.normalize()
    in_rollover = (g.start >= day + ROLLOVER[0]) & (g.end <= day + ROLLOVER[1])
    g.loc[u & in_rollover, "reason"] = "rollover hour"

    # holes already checked by hand (config/data_exceptions.yaml)
    if known_holes:
        u = g.reason == "unexplained"
        for a, b in known_holes:
            g.loc[u & (g.start >= a - KNOWN_SLACK(tf)) & (g.end <= b + KNOWN_SLACK(tf)), "reason"] = "known hole"
    return g.reset_index(drop=True)


def check_gaps(df: pd.DataFrame, tf: Timeframe, rep: Report, holidays: set[date],
               known_holes=()) -> pd.DataFrame:
    g = classify_gaps(df.index, tf, holidays, known_holes)
    counts = g.reason.value_counts().to_dict()
    expected = {k: v for k, v in counts.items() if k != "unexplained"}
    if expected:
        rep.add("INFO", "gaps", "expected gaps: " + ", ".join(f"{v} {k}" for k, v in sorted(expected.items())))
    un = g[g.reason == "unexplained"].sort_values("missing_min", ascending=False)
    if len(un):
        long_ = un[un.missing_min >= 24 * 60]
        sev = "FAIL" if len(long_) else "WARN"
        ex = [f"{r.start:%Y-%m-%d %a %H:%M} -> {r.end:%a %H:%M} ({_dur(r.missing_min)})" for r in un.itertuples()]
        rep.add(sev, "gaps", f"{len(un)} unexplained gaps, largest {_dur(un.missing_min.iloc[0])}"
                + (f"; {len(long_)} longer than a day" if len(long_) else ""), ex)
    return g


def _dur(minutes: float) -> str:
    minutes = int(minutes)
    if minutes >= 24 * 60:
        return f"{minutes / 1440:.1f}d"
    return f"{minutes // 60}h{minutes % 60:02d}m" if minutes >= 60 else f"{minutes}m"


def rebuild(df: pd.DataFrame, tf: Timeframe) -> pd.DataFrame:
    """Build tf candles from a lower timeframe the way MT5 does (UTC grid, weeks from Sunday)."""
    if tf is Timeframe.W1:
        key = (df.index - pd.to_timedelta((df.index.dayofweek + 1) % 7, unit="D")).normalize()
    else:
        key = df.index.floor(pd.Timedelta(minutes=tf.minutes))
    g = df.groupby(key)
    out = pd.DataFrame({"open": g.open.first(), "high": g.high.max(), "low": g.low.min(), "close": g.close.last()})
    out.index.name = "time"
    return out


def check_consistency(lower: pd.DataFrame, lower_tf: Timeframe, higher: pd.DataFrame,
                      higher_tf: Timeframe, rep: Report) -> None:
    if lower.empty or higher.empty:
        return
    built = rebuild(lower, higher_tf)
    # compare only the span both cover, dropping the edge candles that may be cut off
    a, b = max(built.index[0], higher.index[0]), min(built.index[-1], higher.index[-1])
    built = built[(built.index > a) & (built.index < b)]
    stored = higher[(higher.index > a) & (higher.index < b)][PRICE]
    if built.empty:
        return
    both = stored.index.intersection(built.index)
    only_stored = stored.index.difference(built.index)
    only_built = built.index.difference(stored.index)
    s, r = stored.loc[both, PRICE].to_numpy(), built.loc[both, PRICE].to_numpy()
    diff_rows = ~np.isclose(s, r, rtol=1e-7, atol=0).all(axis=1)
    bad = both[diff_rows]
    total = len(both) + len(only_stored) + len(only_built)
    n_bad = len(bad) + len(only_stored) + len(only_built)
    label = f"{higher_tf.value} vs rebuilt from {lower_tf.value}"
    if n_bad == 0:
        rep.add("INFO", "consistency", f"{label}: all {len(both):,} candles match")
        return
    share = n_bad / total
    sev = "FAIL" if share > CONSISTENCY_MAX_BAD else "WARN"
    parts = []
    if len(bad):
        parts.append(f"{len(bad)} differ in price")
    if len(only_stored):
        parts.append(f"{len(only_stored)} only in {higher_tf.value}")
    if len(only_built):
        parts.append(f"{len(only_built)} only in {lower_tf.value}")
    ex = [f"{t:%Y-%m-%d %H:%M} differs" for t in bad[:3]] + \
         [f"{t:%Y-%m-%d %H:%M} only in {higher_tf.value}" for t in only_stored[:2]] + \
         [f"{t:%Y-%m-%d %H:%M} only in {lower_tf.value}" for t in only_built[:2]]
    rep.add(sev, "consistency", f"{label}: {', '.join(parts)} of {total:,} ({share:.3%})", ex)


def check_spikes(df: pd.DataFrame, rep: Report, reviewed: set[pd.Timestamp] = frozenset()) -> None:
    """Huge candles. Most are news (INFO). A lone wick with calm candles on both sides
    and almost no body looks like a bad tick (WARN)."""
    if len(df) < 600:
        return
    rng = df.high - df.low
    med = rng.rolling(500, min_periods=200).median().shift(1)
    x = rng / med
    big = (x > SPIKE_RANGE_X) & (med > 0)
    if not big.any():
        return
    calm_sides = (x.shift(1) < 3) & (x.shift(-1) < 3)
    small_body = (df.close - df.open).abs() < 0.3 * rng
    lone = big & calm_sides & small_body
    news = big & ~lone
    t = df.index
    day = t.normalize()
    rollover = pd.Series((t >= day + ROLLOVER[0]) & (t < day + ROLLOVER[1]), index=t)
    done = pd.Series(t.isin(list(reviewed)), index=t)
    roll_wick, ok_wick = lone & rollover, lone & ~rollover & done
    lone = lone & ~rollover & ~done
    if news.any():
        top = x[news].sort_values(ascending=False)
        rep.add("INFO", "spikes", f"{int(news.sum())} news-size candles (over {SPIKE_RANGE_X}x normal range)",
                [f"{t:%Y-%m-%d %H:%M} {v:.0f}x" for t, v in top.items()])
    if roll_wick.any():
        rep.add("INFO", "spikes", f"{int(roll_wick.sum())} rollover-hour wicks (thin market, expected)",
                [f"{t:%Y-%m-%d %H:%M} {v:.0f}x" for t, v in x[roll_wick].sort_values(ascending=False).items()])
    if ok_wick.any():
        rep.add("INFO", "spikes", f"{int(ok_wick.sum())} lone wicks already reviewed (config/data_exceptions.yaml)")
    if lone.any():
        top = x[lone].sort_values(ascending=False)
        rep.add("WARN", "spikes", f"{int(lone.sum())} lone wick spikes (possible bad ticks)",
                [f"{t:%Y-%m-%d %H:%M} {v:.0f}x" for t, v in top.items()])


# ---------------------------------------------------------------- runner

def validate(symbol: str, tf: Timeframe, df: pd.DataFrame, lower: tuple[Timeframe, pd.DataFrame] | None = None,
             holidays: set[date] | None = None, known_holes=(), reviewed_spikes=frozenset()) -> Report:
    rep = Report(symbol, tf.value, len(df), df.index[0] if len(df) else None, df.index[-1] if len(df) else None)
    if df.empty:
        rep.add("FAIL", "structure", "no candles stored")
        return rep
    if holidays is None:
        holidays = holiday_dates(df.index[0].date(), df.index[-1].date())
    check_structure(df, tf, rep)
    check_gaps(df, tf, rep, holidays, known_holes)
    if lower is not None:
        check_consistency(lower[1], lower[0], df, tf, rep)
    check_spikes(df, rep, reviewed_spikes)
    return rep


def load_known_holes(path, symbol: str) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """Known holes for one symbol from config/data_exceptions.yaml."""
    import yaml
    data = yaml.safe_load(open(path, encoding="utf-8")) or {}
    out = []
    for key, group in data.items():
        if key == "reviewed_spikes":
            continue
        for e in group or []:
            syms = e["symbols"]
            if syms == "all" or symbol in syms:
                out.append((pd.Timestamp(e["start"], tz="UTC"), pd.Timestamp(e["end"], tz="UTC")))
    return out


def load_reviewed_spikes(path, symbol: str, tf: Timeframe) -> set[pd.Timestamp]:
    import yaml
    data = yaml.safe_load(open(path, encoding="utf-8")) or {}
    return {pd.Timestamp(e["time"], tz="UTC") for e in data.get("reviewed_spikes") or []
            if e["symbol"] == symbol and e["tf"] == tf.value}


# which stored timeframe each one is rebuilt from
REBUILD_FROM = {Timeframe.M5: Timeframe.M1, Timeframe.M15: Timeframe.M1, Timeframe.H1: Timeframe.M1, Timeframe.H4: Timeframe.H1,
                Timeframe.D1: Timeframe.H1, Timeframe.W1: Timeframe.D1}
