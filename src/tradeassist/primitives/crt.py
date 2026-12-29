"""Phase 2 step 9: Candle Range Theory and its confluences
(spec 1.5, 1.7 A/B, 7.2, 7.3, 7.6, 7.7, 7.12, 8.4, 8.5, 8.6).

Candles are Deriv's (8.1). Grading (1.7 C), stars and signals are combined in Phase 3; this module
finds the pieces.

* C2 closure (1.5): bullish = C2's wick trades below C1's low and its close is back inside C1's range;
  C2 must not also trade above C1's high (outside bar = no CRT). Protected swing = C2's low.
  TP1 = C1's 50%, TP2 = C1's high (8.6: for the fractal model C1's high is TP1). Bearish mirrors.
* C3 closure (7.2): bullish = C2's body closes below C1's low (a continuation closure), C3 holds
  C2's low and closes above the top of C2's body. Protected = C2's low, TP1 = C3's high,
  TP2 = C1's high. Entry zone for C4 = C3's high down to C3's 50% (C2+C3's 50% when C3 is smaller
  than C2). If C3 takes C2's low the sequence restarts with C3 as C2 (every pair is checked anyway).
* Outcomes (after the formation is known, over the next 60 candles): when TP1 / TP2 were reached, and
  `failed_at` = a body close beyond the protected swing before TP2 was reached, whether the expansion candle closed past the last formation candle's 50%
  (1.7 E), and the candle-4 check (1.7 D).
* SMT (1.7 B) and PSP (7.7) against each partner over the same C1 / C2 candles; stronger asset (7.12).
* Lower-timeframe confirmation (1.7 A, 8.4): a CISD in the CRT's direction that prints before C2
  closes (C2 closure) or before C3 closes with C3 closing beyond its line (C3 closure). The C2 entry
  check (sweep wick under 25% of C2's range so far, est.) and the projection anchors (7.6) come
  with it.
* AMD range CRT (7.3): a detected consolidation (accumulation), a false break out of it
  (manipulation), then a displacement move back inside and the move the other way (distribution).
  A manipulation that also went beyond the day's open is flagged `beyond_open` (a ★, not required).
* Helpers: projections (7.6), early / late entry (8.6), the C1-C3 dealing range (8.5), continuation
  blockers (8.5), the Asia rule and London-reversal label (8.5), the next HTF swing (8.6 TP2).

ATR is used only where the spec measures a size: the AMD consolidation (1.5 x the 1.10 size unit),
the consolidation blocker (1.5 x ATR, est.) and the large projection leg (D1 ATR).

No lookahead: `known_at` / `known_pos` = the candle on whose close a formation is known (C2, or C3
for a C3 closure). Outcome columns have their own times; `crt_state(z, at)` hides what isn't known.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .displacement import displacement
from .indicators import atr as _atr
from .liquidity import trading_days
from .sessions import NY
from .swings import size_unit

PARTNERS = {
    "EURUSD": [("GBPUSD", False), ("DXY", True)],
    "GBPUSD": [("EURUSD", False), ("DXY", True)],
    "USDJPY": [("DXY", False)],
    "XAUUSD": [("XAGUSD", False), ("DXY", True)],
    "NAS100": [("US30", False), ("US500", False)],
    "US30": [("NAS100", False), ("US500", False)],
}
STRONGER_PAIRS = {"NAS100": "US30", "US30": "NAS100", "EURUSD": "GBPUSD", "GBPUSD": "EURUSD"}
PROJECTION_LEGS = (1, 2, 2.5, 4, 4.5)

CRT_COLUMNS = ["formation", "direction", "c1_time", "c2_time", "c3_time", "known_at", "known_pos",
               "c1_high", "c1_low", "c1_mid", "protected", "tp1", "tp2", "c2_mid", "c2_beyond_mid",
               "entry_top", "entry_bottom", "tp1_at", "tp2_at", "failed_at", "expanded", "hold_50",
               "candle4"]


@dataclass(frozen=True)
class CRTSettings:
    follow: int = 60                  # candles watched after the formation for targets / failure
    c2_entry_wick: float = 0.25       # 8.4: C2 entry only if the sweep wick < 25% of C2 so far (est.)
    consol_len: int = 8               # 7.3 consolidation: at least 8 candles ...
    consol_unit: float = 1.5          # ... no wider than 1.5 x the size unit (1.10)
    amd_follow: int = 24              # candles allowed between the sweep and the move back in
    dist_max: int = 48                # candles watched for the distribution leg
    blocker_len: int = 8              # 8.5 blocker (a): last 8 LTF candles ...
    blocker_atr: float = 1.5          # ... inside a range under 1.5 x ATR (est.)


# ---- C2 / C3 closures --------------------------------------------------------------------------

def _first(mask: np.ndarray, start: int) -> int:
    hit = np.flatnonzero(mask[start:])
    return start + int(hit[0]) if len(hit) else -1


def crt(df: pd.DataFrame, settings: CRTSettings = CRTSettings()) -> pd.DataFrame:
    s = settings
    o, h, l, c = (df[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    idx, n = df.index, len(df)
    rows = []

    def outcome(d, last, prot, tp1, tp2):
        e = last + 1
        end = min(n, e + s.follow)
        if e >= n:
            return pd.NaT, pd.NaT, pd.NaT, None, None, ""
        up = d == 1
        hit1 = _first((h[e:end] >= tp1) if up else (l[e:end] <= tp1), 0)
        hit2 = _first((h[e:end] >= tp2) if up else (l[e:end] <= tp2), 0)
        bad = _first((c[e:end] < prot) if up else (c[e:end] > prot), 0)
        if bad >= 0:                       # targets count only up to the failure candle, failure only before TP2
            hit1 = hit1 if 0 <= hit1 <= bad else -1
            hit2 = hit2 if 0 <= hit2 <= bad else -1
            if hit2 >= 0:
                bad = -1
        t = lambda k: idx[e + k] if k >= 0 else pd.NaT
        expanded = bool(h[e] >= tp2) if up else bool(l[e] <= tp2)
        mid_last = (h[last] + l[last]) / 2
        hold = bool(c[e] > mid_last) if up else bool(c[e] < mid_last)
        c4 = ""
        if e + 1 < n:
            mid_e = (h[e] + l[e]) / 2
            if (c[e + 1] > c[e]) if up else (c[e + 1] < c[e]):
                c4 = "continuation"
            elif (c[e + 1] < mid_e) if up else (c[e + 1] > mid_e):
                c4 = "move done"
            else:
                c4 = "neutral"
        return t(hit1), t(hit2), t(bad), expanded, hold, c4

    for i in range(1, n):
        p = i - 1
        mid1 = (h[p] + l[p]) / 2
        mid2 = (h[i] + l[i]) / 2
        outside = h[i] > h[p] and l[i] < l[p]
        # C2 closures (reversal)
        for d in (1, -1):
            if outside:
                break
            if d == 1 and not (l[i] < l[p] and l[p] < c[i] <= h[p]):
                continue
            if d == -1 and not (h[i] > h[p] and l[p] <= c[i] < h[p]):
                continue
            prot = l[i] if d == 1 else h[i]
            tp1, tp2 = mid1, (h[p] if d == 1 else l[p])
            beyond = c[i] > mid1 if d == 1 else c[i] < mid1
            res = outcome(d, i, prot, tp1, tp2)
            rows.append(["C2 closure", d, idx[p], idx[i], idx[i + 1] if i + 1 < n else pd.NaT, idx[i], i,
                         h[p], l[p], mid1, prot, tp1, tp2, mid2, beyond, np.nan, np.nan, *res])
        # C3 closures: C2 = i closed beyond C1 = p, C3 = i + 1
        q = i + 1
        if q >= n:
            continue
        for d in (1, -1):
            if d == 1 and not (c[i] < l[p] and l[q] >= l[i] and c[q] > max(o[i], c[i])):
                continue
            if d == -1 and not (c[i] > h[p] and h[q] <= h[i] and c[q] < min(o[i], c[i])):
                continue
            prot = l[i] if d == 1 else h[i]
            tp1, tp2 = (h[q], h[p]) if d == 1 else (l[q], l[p])
            if (h[q] - l[q]) < (h[i] - l[i]):
                half = (max(h[i], h[q]) + min(l[i], l[q])) / 2
            else:
                half = (h[q] + l[q]) / 2
            top, bot = (h[q], half) if d == 1 else (half, l[q])
            res = outcome(d, q, prot, tp1, tp2)
            rows.append(["C3 closure", d, idx[p], idx[i], idx[q], idx[q], q,
                         h[p], l[p], mid1, prot, tp1, tp2, mid2, False, top, bot, *res])
    out = pd.DataFrame(rows, columns=CRT_COLUMNS)
    for col in ("c1_time", "c2_time", "c3_time", "known_at", "tp1_at", "tp2_at", "failed_at"):
        out[col] = pd.to_datetime(out[col], utc=True)
    out.index = pd.DatetimeIndex(out.known_at, name="time")
    return out


def crt_state(z: pd.DataFrame, at: pd.Timestamp) -> pd.DataFrame:
    """Formations known once the candle at `at` has closed, with outcomes as known then."""
    k = z[z.known_at <= at].copy()
    for col in ("tp1_at", "tp2_at", "failed_at"):
        k[col] = k[col].where(k[col] <= at)
    k["active"] = k.failed_at.isna() & k.tp2_at.isna()
    return k


# ---- SMT, PSP, stronger asset ------------------------------------------------------------------

def _colour(o, c):
    return np.sign(c - o)


def smt(z: pd.DataFrame, df: pd.DataFrame, partners: dict[str, pd.DataFrame], symbol: str) -> pd.DataFrame:
    """Per formation: smt_<P> / psp_<P> for each partner, `smt` / `psp` (any partner) and `stronger`
    (the pair partner that held its C1 extreme, 7.12)."""
    out = pd.DataFrame(index=z.index)
    out["smt"], out["psp"], out["stronger"] = False, False, ""
    ours = df[["open", "close"]]
    for name, inverse in PARTNERS.get(symbol.upper(), []):
        pdf = partners.get(name)
        if pdf is None or pdf.empty:
            continue
        p1 = pdf.reindex(z.c1_time)
        p2 = pdf.reindex(z.c2_time)
        bull = z.direction.to_numpy() == 1
        ok = p1.high.notna().to_numpy() & p2.high.notna().to_numpy()
        if inverse:      # bull for us = the inverse partner should make a higher high
            held = np.where(bull, p2.high.to_numpy() <= p1.high.to_numpy(), p2.low.to_numpy() >= p1.low.to_numpy())
        else:
            held = np.where(bull, p2.low.to_numpy() >= p1.low.to_numpy(), p2.high.to_numpy() <= p1.high.to_numpy())
        s_ = ok & held
        o1, o2 = ours.reindex(z.c1_time), ours.reindex(z.c2_time)
        psp = np.zeros(len(z), bool)
        for oc, pc in ((o1, p1), (o2, p2)):
            a = _colour(oc.open.to_numpy(), oc.close.to_numpy())
            b = _colour(pc.open.to_numpy(), pc.close.to_numpy())
            valid = (a != 0) & (b != 0) & ok
            psp |= valid & ((a == b) if inverse else (a != b))
        out[f"smt_{name}"], out[f"psp_{name}"] = s_, psp
        out["smt"] |= s_
        out["psp"] |= psp
        if STRONGER_PAIRS.get(symbol.upper()) == name:
            out.loc[s_, "stronger"] = name
    return out


# ---- lower-timeframe confirmation, C2 entry, projections ---------------------------------------

def projection_levels(one: float, zero: float, legs=PROJECTION_LEGS) -> dict[float, float]:
    """7.6: 1 = the manipulation's wick extreme, 0 = the opposing run's first-candle wick. Returns
    {-k: price} for k legs beyond 0."""
    return {-k: zero + k * (zero - one) for k in legs}


def large_leg(levels: dict[float, float], day_open: float, d1_atr: float) -> bool:
    """7.6: the -2 level lies further than the D1 ATR(14) from the day's open."""
    return abs(levels[-2] - day_open) > d1_atr


def ltf_confirmation(row: pd.Series, ltf: pd.DataFrame, ltf_cisd: pd.DataFrame, htf_minutes: int,
                     settings: CRTSettings = CRTSettings()) -> dict:
    """The first lower-timeframe CISD that confirms a formation in time (8.4). Keys: cisd_at (LTF
    candle), level, extreme, c2_entry (bool, C2 closures), proj (projection levels), zero_anchor."""
    d = int(row.direction)
    span = pd.Timedelta(minutes=htf_minutes)
    start = row.c2_time
    end = row.c2_time + span if row.formation == "C2 closure" else row.c3_time + span
    k = ltf_cisd[(ltf_cisd.direction == d) & (ltf_cisd.known_at >= start) & (ltf_cisd.known_at < end)]
    # after the sweep: the run's extreme is the C2 extreme (it went beyond C1)
    k = k[(k.extreme <= row.c1_low) if d == 1 else (k.extreme >= row.c1_high)] if row.formation == "C2 closure" else k
    out = {"cisd_at": pd.NaT, "level": np.nan, "extreme": np.nan, "c2_entry": False, "proj": None,
           "zero_anchor": np.nan}
    for r in k.itertuples():
        if row.formation == "C3 closure":
            c3_close = ltf.close[(ltf.index >= row.c3_time) & (ltf.index < row.c3_time + span)]
            if c3_close.empty or not ((c3_close.iloc[-1] > r.level) if d == 1 else (c3_close.iloc[-1] < r.level)):
                continue
        so_far = ltf[(ltf.index >= start) & (ltf.index <= r.known_at)]
        hi, lo = so_far.high.max(), so_far.low.min()
        wick = (row.c1_low - lo) if d == 1 else (hi - row.c1_high)
        zero = ltf.high.at[r.run_start] if d == 1 else ltf.low.at[r.run_start]
        out.update(cisd_at=r.known_at, level=r.level, extreme=r.extreme, zero_anchor=zero,
                   proj=projection_levels(r.extreme, zero))
        if row.formation == "C2 closure" and hi > lo:
            out["c2_entry"] = bool(wick / (hi - lo) < settings.c2_entry_wick)
        break
    return out


# ---- entry timing, dealing range, targets ------------------------------------------------------

def entry_timing(t: pd.Timestamp, c3_start: pd.Timestamp, htf_minutes: int) -> str:
    """8.6: 'early' in the first half of C3's time, 'late' in the second half."""
    half = c3_start + pd.Timedelta(minutes=htf_minutes / 2)
    return "early" if t < half else "late"


def crt_dealing_range(row: pd.Series, df: pd.DataFrame) -> tuple[float, float, float]:
    """8.5: the C1-C3 leg's high, low and 50% (C1 to the last formation candle)."""
    seg = df.loc[row.c1_time:row.known_at]
    hi, lo = float(seg.high.max()), float(seg.low.min())
    return hi, lo, (hi + lo) / 2


def wrong_half(row: pd.Series, price: float, df: pd.DataFrame) -> bool:
    """8.5: a long above the C1-C3 50% (short below) = warning, alert only."""
    _, _, eq = crt_dealing_range(row, df)
    return price > eq if row.direction == 1 else price < eq


def next_swing_beyond(sw: pd.DataFrame, price: float, direction: int, at: pd.Timestamp) -> float | None:
    """8.6 TP2: the nearest higher-timeframe swing beyond `price` (above for longs), known by `at` and
    not yet broken. `sw` = market_structure(...).swings."""
    side = "high" if direction == 1 else "low"
    k = sw[(sw.kind == side) & (sw.known_at <= at)]
    k = k[k.broken_at.isna() | (k.broken_at > at)]
    k = k[(k.price > price) if direction == 1 else (k.price < price)]
    if k.empty:
        return None
    return float(k.price.min() if direction == 1 else k.price.max())


# ---- continuation blockers (8.5) ---------------------------------------------------------------

def in_consolidation(ltf: pd.DataFrame, pos: int, settings: CRTSettings = CRTSettings(),
                     atr: pd.Series | None = None) -> bool:
    """(a) the last 8 LTF candles up to `pos` sit inside a range under 1.5 x ATR(14)."""
    s = settings
    if pos + 1 < s.blocker_len:
        return False
    a = (_atr(ltf) if atr is None else atr).iat[pos]
    seg = ltf.iloc[pos + 1 - s.blocker_len:pos + 1]
    return bool(seg.high.max() - seg.low.min() < s.blocker_atr * a)


def draw_already_taken(levels: pd.DataFrame, direction: int, price: float, since: pd.Timestamp,
                       at: pd.Timestamp) -> bool:
    """(b) the nearest liquidity level beyond `price` in the trade's direction, known by `since`, was
    taken before `at`."""
    side = "high" if direction == 1 else "low"
    k = levels[(levels.side == side) & (levels.known_at <= since)]
    k = k[k.taken_at.isna() | (k.taken_at > since)]
    k = k[(k.price > price) if direction == 1 else (k.price < price)]
    if k.empty:
        return False
    near = k.iloc[int(np.argmin((k.price - price).abs().to_numpy()))]
    return bool(pd.notna(near.taken_at) and near.taken_at <= at)


def target_reached_today(df: pd.DataFrame, target: float, direction: int, at: pd.Timestamp) -> bool:
    """(c) the HTF target was already reached earlier in the same (UTC) day."""
    day = df[(df.index >= at.normalize()) & (df.index < at)]
    if day.empty:
        return False
    return bool(day.high.max() >= target) if direction == 1 else bool(day.low.min() <= target)


# ---- Asia rule and London-reversal label (8.5) -------------------------------------------------

def d1_c3_days(d1: pd.DataFrame) -> pd.Series:
    """Trading days (Sunday merged into Monday) that are C3 after a D1 C2 closure: index = day,
    value = the CRT's direction. Asia signals are allowed only on these days, in that direction."""
    days = trading_days(d1)[["open", "high", "low", "close"]]
    z = crt(days)
    z = z[z.formation == "C2 closure"]
    out = pd.Series(z.direction.to_numpy(), index=pd.DatetimeIndex(z.c3_time), dtype=int)
    return out[~out.index.isna()]


def asia_allowed(t: pd.Timestamp, direction: int, c3_days: pd.Series) -> bool:
    day = t.normalize()
    return bool(day in c3_days.index and (c3_days.loc[[day]] == direction).any())


def london_reversals(df: pd.DataFrame, d1: pd.DataFrame, ltf_cisd: pd.DataFrame) -> pd.DataFrame:
    """Label days where London (02:00-05:00 NY) traded through the previous day's high or low, a CISD
    the other way printed inside London after it, and New York (to 16:00) closed beyond London's close
    in that direction (est.). Labelled after the fact (known at 16:00 NY)."""
    days = trading_days(d1)
    ny = df.index.tz_convert(NY)
    mins = np.asarray(ny.hour * 60 + ny.minute)
    date = np.asarray(ny.normalize().tz_localize(None))
    rows = []
    for dte in np.unique(date):
        lon = np.flatnonzero((date == dte) & (mins >= 120) & (mins < 300))
        nyw = np.flatnonzero((date == dte) & (mins >= 420) & (mins < 960))
        if not len(lon) or not len(nyw):
            continue
        t0 = df.index[lon[0]]
        prev = days[days.end <= t0]
        if prev.empty:
            continue
        pdh, pdl = prev.high.iloc[-1], prev.low.iloc[-1]
        seg = df.iloc[lon]
        lon_close, ny_close = df.close.iat[lon[-1]], df.close.iat[nyw[-1]]
        for d, swept in ((1, seg.low.min() < pdl), (-1, seg.high.max() > pdh)):
            if not swept:
                continue
            sweep_t = seg.index[int(np.argmin(seg.low.to_numpy()))] if d == 1 else seg.index[int(np.argmax(seg.high.to_numpy()))]
            k = ltf_cisd[(ltf_cisd.direction == d) & (ltf_cisd.known_at >= sweep_t) & (ltf_cisd.known_at <= seg.index[-1])]
            if k.empty or not ((ny_close > lon_close) if d == 1 else (ny_close < lon_close)):
                continue
            rows.append([pd.Timestamp(dte), d, "PDL" if d == 1 else "PDH", sweep_t, k.known_at.iloc[0], df.index[nyw[-1]]])
    out = pd.DataFrame(rows, columns=["day", "direction", "level", "sweep_at", "cisd_at", "known_at"])
    for col in ("sweep_at", "cisd_at", "known_at"):
        out[col] = pd.to_datetime(out[col], utc=True)
    return out.set_index("day")


# ---- AMD range CRT (7.3) -----------------------------------------------------------------------

def consolidations(df: pd.DataFrame, settings: CRTSettings = CRTSettings(), atr: pd.Series | None = None) -> list[tuple[int, int]]:
    """Spans (first, last position) of at least 8 candles no wider than 1.5 x the size unit, whose high
    and low are not on the span's first / last two candles (so both are raw swing points, est.)."""
    s = settings
    unit = size_unit(_atr(df) if atr is None else atr, 100).to_numpy(float)
    h, l = df.high.to_numpy(float), df.low.to_numpy(float)
    n, spans, i = len(df), [], 0
    while i + s.consol_len <= n:
        j = i + s.consol_len - 1
        if np.isnan(unit[j]) or h[i:j + 1].max() - l[i:j + 1].min() > s.consol_unit * unit[j]:
            i += 1
            continue
        while j + 1 < n and h[i:j + 2].max() - l[i:j + 2].min() <= s.consol_unit * unit[j + 1]:
            j += 1
        hp, lp = i + int(np.argmax(h[i:j + 1])), i + int(np.argmin(l[i:j + 1]))
        if i + 2 <= hp <= j - 2 and i + 2 <= lp <= j - 2:
            spans.append((i, j))
            i = j + 1
        else:
            i += 1                         # try again from the next candle
    return spans


def amd(df: pd.DataFrame, settings: CRTSettings = CRTSettings(), atr: pd.Series | None = None) -> pd.DataFrame:
    """AMD setups: accumulation = a detected consolidation, manipulation = the false break out of it,
    distribution = the move the other way. Columns: source, direction, range_high, range_low, range_mid,
    range_start, range_end, day_open, beyond_open (★), sweep_at, extreme (protected swing), known_at / known_pos (the
    displacement candle closing back inside), tp1 (mid), tp2 (opposite side), and the distribution
    outcome: dist_extreme / dist_end (furthest price reached before a close back beyond the
    manipulation extreme, within `dist_max` candles), tp1_at, tp2_at, failed_at."""
    s = settings
    a = _atr(df) if atr is None else atr
    o, h, l, c = (df[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    idx, n = df.index, len(df)
    disp = displacement(df, atr=a)
    dpos, ddir = disp.known_pos.to_numpy(int), disp.direction.to_numpy(int)
    day_key = idx.normalize()
    first_of_day = pd.Series(np.arange(n), index=idx).groupby(day_key).transform("min").to_numpy()
    ranges = []                    # the Asia range was dropped as a source on 2026-12-29 (your call)
    for i, j in consolidations(df, s, a):
        ranges.append(("consolidation", h[i:j + 1].max(), l[i:j + 1].min(), idx[i], j))
    rows = []
    for src, rh, rl, start, last in ranges:
        e = last + 1
        end = min(n, e + s.amd_follow)
        if e >= n:
            continue
        for d in (1, -1):
            out_side = (l[e:end] < rl) if d == 1 else (h[e:end] > rh)
            k = _first(out_side, 0)
            if k < 0:
                continue
            sp = e + k
            day_open = o[first_of_day[sp]]
            beyond_open = bool(l[sp] < day_open if d == 1 else h[sp] > day_open)   # ★ only (2026-12-29)
            if _first((c[e:sp] > rh) if d == 1 else (c[e:sp] < rl), 0) >= 0:   # left the other way first
                continue
            back = np.flatnonzero((ddir == d) & (dpos >= sp) & (dpos < end))
            back = [b for b in back if ((c[dpos[b]] > rl) if d == 1 else (c[dpos[b]] < rh))]
            if not back:
                continue
            kp = int(dpos[back[0]])
            ext = l[sp:kp + 1].min() if d == 1 else h[sp:kp + 1].max()
            mid, tp2 = (rh + rl) / 2, (rh if d == 1 else rl)
            stop = min(n, kp + 1 + s.dist_max)
            bad = _first((c[kp + 1:stop] < ext) if d == 1 else (c[kp + 1:stop] > ext), 0)
            seg_end = kp + 1 + bad if bad >= 0 else stop
            seg = slice(kp, max(seg_end, kp + 1))
            dp = kp + (int(np.argmax(h[seg])) if d == 1 else int(np.argmin(l[seg])))
            dext = h[dp] if d == 1 else l[dp]
            t = lambda k0: idx[kp + k0] if k0 >= 0 else pd.NaT
            hit1 = _first((h[kp:seg.stop] >= mid) if d == 1 else (l[kp:seg.stop] <= mid), 0)
            hit2 = _first((h[kp:seg.stop] >= tp2) if d == 1 else (l[kp:seg.stop] <= tp2), 0)
            rows.append([src, d, rh, rl, mid, start, idx[last], day_open, beyond_open, idx[sp], ext, idx[kp], kp, mid, tp2,
                         dext, idx[dp], t(hit1), t(hit2), idx[kp + 1 + bad] if bad >= 0 else pd.NaT])
            break
    out = pd.DataFrame(rows, columns=["source", "direction", "range_high", "range_low", "range_mid", "range_start",
                                      "range_end", "day_open", "beyond_open", "sweep_at", "extreme", "known_at", "known_pos",
                                      "tp1", "tp2", "dist_extreme", "dist_end", "tp1_at", "tp2_at", "failed_at"])
    for col in ("range_start", "range_end", "sweep_at", "known_at", "dist_end", "tp1_at", "tp2_at", "failed_at"):
        out[col] = pd.to_datetime(out[col], utc=True)
    out.index = pd.DatetimeIndex(out.known_at, name="time")
    return out.sort_index(kind="stable")
