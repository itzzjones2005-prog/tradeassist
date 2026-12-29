"""Filters and limits (Phase 3 step 6; spec 5.1-5.4, 8.5).

Each filter looks at a signal with its plan (step 5) and, when it applies, turns the signal into an alert
with the reason (the signal is still listed so you can see what was filtered and why). A filter that
applies to a signal that is already an alert only adds a warning.

Filters, in order:
1. **Friday afternoon** (5.3): signal after 12:00 New York time on a Friday.
2. **Bank holiday** (5.3): the signal's day is a bank holiday for either currency of the pair (US for
   gold and US indices), counted in that currency's own time zone.
3. **News blackout** (5.2): 30 minutes either side of a high-impact event for either currency. Needs the
   calendar from Phase 5: with no events given, it is skipped.
4. **Asia rule** (8.5 Y29): a signal in the Asia session (20:00-24:00 NY) only when the day is D1's C3
   after a D1 C2 closure in the same direction.
5. **Dealing-range half** (8.5 Y26): a long above the dealing range's 50%, or a short below it. CRT and
   C3 closure use the C1-C3 leg; S/R, S&D and AMD use the latest known structure-TF swing high and low
   (H4 for AMD).
6. **Continuation blockers** (8.5 Y38), for continuation signals only (est.: the signal goes the same
   way as the structure TF's last BOS / CHoCH): (a) the CISD formed inside a consolidation, (b) the
   nearest draw beyond the entry was taken before the signal, (c) the target was already reached today
   since the sweep.
7. **Intraday bias line** (8.5 Y34): the line = yesterday's 50%. Once an H1 candle closes below it
   today (known at that candle's close), longs for the rest of the day become alerts; mirror for shorts.
   The other side of the rule: a short that was an alert only because it went against the bias
   (counter-trend / weekly against) is promoted back to a normal signal when the line was lost today
   and the short draws to PDL (PDL below the entry, TP2 at or past it, est.). A promoted signal still
   goes through the grade and 2R checks and every filter above. Mirror for longs and PDH.
8. **One signal per setup**: signals on the same side with the same protected swing are one setup; the
   best (grade, then stars, then the earliest) is kept and the others are marked duplicates.

**Limits** (5.4) are counters for the Phase 4 backtest (they need trade results): max 3 new trades a
day, stop for the day after 2 losses in a row, -2% daily and -5% weekly loss caps.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from datetime import date, timedelta

import numpy as np
import pandas as pd
from pandas.tseries.holiday import EasterMonday, GoodFriday, USFederalHolidayCalendar

from ..primitives import crt as crtm
from ..primitives import sessions as ses
from ..primitives.swings import fractals
from . import bias as biasm
from .signal import EngineSettings, Signal

NY = "America/New_York"
ZONES = {"USD": NY, "EUR": "Europe/Berlin", "GBP": "Europe/London", "JPY": "Asia/Tokyo"}
ASIA = (20 * 60, 24 * 60)


# ---- bank holidays ----------------------------------------------------------------------------

def currencies(symbol: str) -> tuple[str, ...]:
    """The currencies whose holidays and news count for a symbol (USD for gold and US indices)."""
    s = symbol.upper()
    if len(s) == 6 and s[:3] in ZONES and s[3:] in ZONES:
        return (s[:3], s[3:])
    return ("USD",)


def _nth_weekday(y, m, wd, n):
    d = date(y, m, 1)
    d += timedelta(days=(wd - d.weekday()) % 7)
    return d + timedelta(weeks=n - 1)


def _last_weekday(y, m, wd):
    d = date(y, m + 1, 1) - timedelta(days=1) if m < 12 else date(y, 12, 31)
    return d - timedelta(days=(d.weekday() - wd) % 7)


def _observed(d: date) -> date:
    """UK rule: a holiday on a weekend moves to the next weekday."""
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


@lru_cache(maxsize=None)
def bank_holidays(currency: str, year: int) -> frozenset[date]:
    """Bank holidays for one currency in one year (est.: the main fixed and moving days; JPY without
    substitute days)."""
    s, e = pd.Timestamp(year, 1, 1), pd.Timestamp(year, 12, 31)
    easter = {"gf": GoodFriday.dates(s, e).date, "em": EasterMonday.dates(s, e).date}
    if currency == "USD":
        return frozenset(set(USFederalHolidayCalendar().holidays(s, e).date) | set(easter["gf"]))
    if currency == "EUR":                                   # TARGET2 closing days
        return frozenset({date(year, 1, 1), date(year, 5, 1), date(year, 12, 25), date(year, 12, 26),
                          *easter["gf"], *easter["em"]})
    if currency == "GBP":
        days = {_observed(date(year, 1, 1)), _nth_weekday(year, 5, 0, 1), _last_weekday(year, 5, 0),
                _last_weekday(year, 8, 0), *easter["gf"], *easter["em"]}
        xmas = _observed(date(year, 12, 25))
        box = _observed(xmas + timedelta(days=1))
        return frozenset(days | {xmas, box})
    if currency == "JPY":
        fixed = [(1, 1), (1, 2), (1, 3), (2, 11), (2, 23), (3, 20), (4, 29), (5, 3), (5, 4), (5, 5),
                 (8, 11), (9, 23), (11, 3), (11, 23), (12, 31)]
        return frozenset({date(year, m, d) for m, d in fixed}) | {
            _nth_weekday(year, 1, 0, 2), _nth_weekday(year, 7, 0, 3), _nth_weekday(year, 9, 0, 3),
            _nth_weekday(year, 10, 0, 2)}
    return frozenset()


def holiday_for(symbol: str, t: pd.Timestamp) -> str:
    """'' or e.g. 'GBP bank holiday' when t falls on a bank holiday of the pair."""
    for cur in currencies(symbol):
        local = t.tz_convert(ZONES[cur]).date()
        if local in bank_holidays(cur, local.year):
            return f"{cur} bank holiday"
    return ""


# ---- context ----------------------------------------------------------------------------------

@dataclass
class FilterContext:
    symbol: str
    stf: pd.DataFrame
    ltf: pd.DataFrame
    c3_days: pd.Series
    structure: pd.DataFrame          # tf_direction of the structure TF (structure_dir, known_at)
    dr: pd.DataFrame                 # per structure-TF candle: swing high / low and 50% (dealing range)
    dr_index: pd.DatetimeIndex
    levels: pd.DataFrame
    ltf_atr: pd.Series
    line: pd.DataFrame | None = None     # bias_line per trading day
    events: pd.DataFrame | None = None   # Phase 5: columns time (UTC), currency, impact
    settings: EngineSettings = field(default_factory=EngineSettings)

    @classmethod
    def build(cls, inp, plan_ctx, events: pd.DataFrame | None = None,
              settings: EngineSettings = EngineSettings()) -> "FilterContext":
        stf = inp.df
        step = stf.index[1] - stf.index[0]
        src = inp.h4 if step < pd.Timedelta(hours=1) and len(inp.h4) else stf    # AMD: H4 swings
        fr = fractals(src)
        dr = ses.dealing_range(src.index, fr)
        sdir = biasm.tf_direction(stf, inp.stf)
        return cls(inp.symbol, stf, inp.ltf, crtm.d1_c3_days(inp.d1) if len(inp.d1) else pd.Series(dtype=int),
                   sdir, dr, src.index, plan_ctx.levels, plan_ctx.ltf_atr,
                   ses.bias_line(inp.h1, inp.d1) if len(inp.h1) and len(inp.d1) else None, events, settings)


def _asof(df: pd.DataFrame, at: pd.Timestamp, col: str = "known_at"):
    k = df[df[col] <= at]
    return None if k.empty else k.iloc[-1]


# ---- the filters ------------------------------------------------------------------------------

def friday_afternoon(sig: Signal, F: FilterContext) -> str:
    ny = sig.known_at.tz_convert(NY)
    return "Friday after 12:00 NY: no new entries" if ny.weekday() == 4 and ny.hour >= 12 else ""


def bank_holiday(sig: Signal, F: FilterContext) -> str:
    h = holiday_for(F.symbol, sig.known_at)
    return f"{h}: no new entries" if h else ""


def news_blackout(sig: Signal, F: FilterContext, window: pd.Timedelta = pd.Timedelta(minutes=30)) -> str:
    ev = F.events
    if ev is None or ev.empty:
        return ""
    k = ev[(ev.impact == "high") & ev.currency.isin(currencies(F.symbol))
           & ((ev.time - sig.known_at).abs() <= window)]
    return f"news blackout: {k.currency.iloc[0]} event at {k.time.iloc[0]:%H:%M} UTC" if len(k) else ""


def asia_rule(sig: Signal, F: FilterContext) -> str:
    ny = sig.known_at.tz_convert(NY)
    m = ny.hour * 60 + ny.minute
    if not (ASIA[0] <= m < ASIA[1]):
        return ""
    # the Asia session belongs to the next trading day (it starts at 20:00 NY)
    day = (sig.known_at + pd.Timedelta(hours=6)).normalize()
    if crtm.asia_allowed(day, sig.side, F.c3_days):
        return ""
    return "Asia session: D1 is not in C3 after a C2 closure this way"


def dealing_half(sig: Signal, F: FilterContext) -> str:
    p = sig.plan or {}
    if p.get("dealing_range") is not None:
        hi, lo, eq = p["dealing_range"]
    else:
        pos = int(F.dr_index.searchsorted(sig.known_at, side="right")) - 1
        if pos < 0:
            return ""
        r = F.dr.iloc[pos]
        hi, lo, eq = r.high, r.low, r.equilibrium
        if not np.isfinite(eq) or hi <= lo:
            return ""
    wrong = sig.entry > eq if sig.side == 1 else sig.entry < eq
    if not wrong:
        return ""
    return f"{'long in premium' if sig.side == 1 else 'short in discount'}: entry beyond the dealing range's 50% ({eq:g})"


def is_continuation(sig: Signal, F: FilterContext) -> bool:
    r = _asof(F.structure, sig.plan.get("setup_at", sig.known_at))
    return r is not None and int(r.structure_dir) == sig.side


def continuation_blockers(sig: Signal, F: FilterContext) -> str:
    p = sig.plan or {}
    if not p or not is_continuation(sig, F):
        return ""
    cisd = p.get("cisd_at")
    if cisd is not None and pd.notna(cisd):
        pos = int(F.ltf.index.searchsorted(cisd, side="right")) - 1
        if pos >= 0 and crtm.in_consolidation(F.ltf, pos, atr=F.ltf_atr):
            return "continuation blocked: the CISD formed inside a consolidation"
    if len(F.levels) and crtm.draw_already_taken(F.levels, sig.side, sig.entry, p.get("sweep_from", sig.known_at),
                                                 sig.known_at):
        return "continuation blocked: the nearest draw was already taken"
    target = sig.tp2 if sig.tp2 is not None else sig.tp1
    if target is not None:
        # (c) counted from the sweep (or today's start, if later): a level traded before the setup
        # existed is not a target already reached (est.)
        since = max(sig.known_at.normalize(), p.get("sweep_from", sig.known_at))
        seg = F.ltf[(F.ltf.index >= since) & (F.ltf.index < sig.known_at)]
        if len(seg) and ((seg.high.max() >= target) if sig.side == 1 else (seg.low.min() <= target)):
            return "continuation blocked: the target was already reached today"
    return ""


def _line_lost(F: FilterContext, t: pd.Timestamp) -> tuple[int, float] | None:
    """Which way the bias line was closed through today by t: (+1 = an H1 close above it, -1 = below,
    0 = neither; the later of the two if both), with the line. None when there is no line."""
    L = F.line
    if L is None or L.empty:
        return None
    k = L[(L.known_at <= t) & (L.end.isna() | (L.end > t))]
    if k.empty:
        return None
    r = k.iloc[-1]
    hour = pd.Timedelta(hours=1)
    up = r.first_close_above if pd.notna(r.first_close_above) and r.first_close_above + hour <= t else pd.NaT
    dn = r.first_close_below if pd.notna(r.first_close_below) and r.first_close_below + hour <= t else pd.NaT
    if pd.isna(up) and pd.isna(dn):
        return 0, float(r.level)
    if pd.isna(dn) or (pd.notna(up) and up > dn):
        return 1, float(r.level)
    return -1, float(r.level)


def bias_line_lost(sig: Signal, F: FilterContext) -> str:
    """Longs become alerts once today's H1 closed below yesterday's 50% (shorts: above), unless it
    closed back on the trade's side later (est.: the latest close through counts)."""
    w = _line_lost(F, sig.known_at)
    if w is None or w[0] != -sig.side:
        return ""
    return f"bias line lost: H1 closed {'below' if sig.side == 1 else 'above'} yesterday's 50% ({w[1]:g})"


def _prev_day_level(F: FilterContext, side: int, t: pd.Timestamp) -> float | None:
    if not len(F.levels):
        return None
    k = F.levels[(F.levels.kind == ("PDH" if side == 1 else "PDL")) & (F.levels.known_at <= t)]
    return None if k.empty else float(k.price.iloc[-1])


def bias_line_promote(sig: Signal, F: FilterContext) -> bool:
    """Promote a counter-bias alert that draws to PDL (shorts) / PDH (longs) after the line was lost
    its way today. Returns True when promoted."""
    r = sig.alert_reason
    if not sig.alert_only or not (r.startswith("counter-trend") or r.startswith("weekly against")):
        return False
    w = _line_lost(F, sig.known_at)
    if w is None or w[0] != sig.side or sig.tp2 is None and sig.tp1 is None:
        return False
    lvl = _prev_day_level(F, sig.side, sig.known_at)
    tgt = sig.tp2 if sig.tp2 is not None else sig.tp1
    if lvl is None or (lvl - sig.entry) * sig.side <= 0 or (tgt - lvl) * sig.side < 0:
        return False
    name = "PDH" if sig.side == 1 else "PDL"
    sig.warnings.append(f"was an alert ({r}); promoted: bias line lost {'up' if sig.side == 1 else 'down'} "
                        f"today and the trade draws to {name} {lvl:g}")
    sig.alert_only, sig.alert_reason = False, ""
    sig.check(F.settings)
    return True


FILTERS = (friday_afternoon, bank_holiday, news_blackout, asia_rule, dealing_half, continuation_blockers,
           bias_line_lost)


def apply(signals: list[Signal], F: FilterContext) -> list[Signal]:
    """Run every filter on every planned signal, then keep one signal per setup. Changes signals in place."""
    for s in signals:
        if s.entry is None:
            continue
        s.plan["promoted"] = bias_line_promote(s, F)
        hits = [why for why in (f(s, F) for f in FILTERS) if why]
        s.plan["filters"] = hits
        if not hits:
            continue
        if s.alert_only:
            s.warnings += [f"filter: {h}" for h in hits]
        else:
            s.alert_only, s.alert_reason = True, hits[0]
            s.warnings += [f"filter: {h}" for h in hits[1:]]
    one_per_setup(signals)
    return signals


def one_per_setup(signals: list[Signal]) -> None:
    """Same side + same protected swing (leg anchor) = one setup: the best signal stays a signal, the
    others become alerts 'duplicate of ...'."""
    groups: dict = {}
    for s in signals:
        if s.entry is None or s.alert_only or not s.plan:
            continue
        groups.setdefault((s.side, s.plan.get("leg_from"), round(s.plan.get("leg_anchor", 0.0), 8)), []).append(s)
    for g in groups.values():
        if len(g) < 2:
            continue
        g.sort(key=lambda s: (-s.score, s.known_at))
        best = g[0]
        for s in g[1:]:
            s.alert_only = True
            s.alert_reason = f"duplicate of the {best.model} {best.label.strip()} signal at {best.known_at:%d %b %H:%M}"


# ---- limits (5.4): counters for the backtest ---------------------------------------------------

@dataclass
class Limits:
    max_trades_day: int = 3
    max_losses_row: int = 2
    daily_cap_pct: float = -2.0
    weekly_cap_pct: float = -5.0
    _day: date | None = None
    _week: tuple | None = None
    trades_today: int = 0
    losses_row: int = 0
    pnl_day: float = 0.0
    pnl_week: float = 0.0
    log: list = field(default_factory=list)

    def _roll(self, t: pd.Timestamp) -> None:
        ny = t.tz_convert(NY)
        d, w = ny.date(), tuple(ny.isocalendar()[:2])
        if d != self._day:
            self._day, self.trades_today, self.losses_row, self.pnl_day = d, 0, 0, 0.0
        if w != self._week:
            self._week, self.pnl_week = w, 0.0

    def blocked(self, t: pd.Timestamp) -> str:
        """'' when a new trade may open at t, else the reason."""
        self._roll(t)
        if self.trades_today >= self.max_trades_day:
            return f"{self.max_trades_day} trades today already"
        if self.losses_row >= self.max_losses_row:
            return f"{self.max_losses_row} losses in a row today"
        if self.pnl_day <= self.daily_cap_pct:
            return f"daily loss cap ({self.daily_cap_pct:g}%) reached"
        if self.pnl_week <= self.weekly_cap_pct:
            return f"weekly loss cap ({self.weekly_cap_pct:g}%) reached"
        return ""

    def opened(self, t: pd.Timestamp) -> None:
        self._roll(t)
        self.trades_today += 1

    def closed(self, t: pd.Timestamp, pnl_pct: float) -> None:
        """A trade closed at t with this result in % of the account (counted on the close's day)."""
        self._roll(t)
        self.pnl_day += pnl_pct
        self.pnl_week += pnl_pct
        self.losses_row = self.losses_row + 1 if pnl_pct < 0 else 0
        self.log.append((t, pnl_pct))
