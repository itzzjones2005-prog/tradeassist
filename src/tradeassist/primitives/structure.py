"""Market structure (spec 1.3, 1.7 A, 1.10, 7.1): sweeps, BOS / CHoCH, major swings, CISD,
protected highs / lows.

* Liquidity sweep: a wick beyond a known swing whose candle closes back inside. Also recorded
  (as kind 'close') when a body closes beyond without displacement: the liquidity is taken, but it
  is not a break.
* Break (BOS / CHoCH): a candle BODY closes beyond a known swing as part of a displacement move
  (1.11). The event is known when that displacement move is complete (its last candle). When one
  move closes beyond several swings, one event is recorded with the furthest level; the others are
  listed. BOS = in the direction of the last break; CHoCH = against it (the first break of a trend
  change). The very first break in a series is labelled BOS.
* Major swing (1.10): a sized swing that also took liquidity (its own candle traded beyond an earlier
  known swing on the same side) or that the move came from when structure broke (the most extreme
  opposite swing between the broken swing and the break). `major_at` = when that became known.
* CISD (1.7 A): bullish = after a run of consecutive down candles, a candle closes above the open of
  the run's first candle. Its extreme = the lowest low from the run's start to the CISD candle. The reference run is the one that made the lowest low since the last
  bullish CISD (a later run that doesn't go lower doesn't replace it). Bearish is the mirror image.
* Protected low / high (7.1): the extreme of the run a CISD closed through. Confirmed by that CISD
  close; invalidated by a later body close beyond it.

The CISD-before-the-HTF-candle-closes rule (8.4) needs the higher timeframe and is applied in step 9.

No lookahead: every event has `known_at` / `known_pos` = the candle on whose close it is known.
Use `known(frame, at)` to see only what was known once the candle opening at `at` had closed.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .displacement import DisplacementSettings, displacement
from .indicators import atr as _atr
from .swings import SwingSettings, swings


@dataclass(frozen=True)
class StructureSettings:
    swings: SwingSettings = SwingSettings()
    displacement: DisplacementSettings = DisplacementSettings()
    max_active: int = 60          # known, unbroken swings tracked per side


@dataclass
class Structure:
    swings: pd.DataFrame          # sized swings + major, major_reason, major_at, swept_at, broken_at
    sweeps: pd.DataFrame
    breaks: pd.DataFrame
    cisd: pd.DataFrame
    protected: pd.DataFrame


def _frame(rows, cols, index_col):
    df = pd.DataFrame(rows, columns=cols)
    for c in cols:
        if c.endswith(("_at", "_time")) or c in ("time", "run_start", "move_start"):
            df[c] = pd.to_datetime(df[c], utc=True)
    return df.set_index(index_col, drop=False).rename_axis("time")


def market_structure(df: pd.DataFrame, settings: StructureSettings = StructureSettings(),
                     atr: pd.Series | None = None) -> Structure:
    s = settings
    a = _atr(df, s.swings.atr_period) if atr is None else atr
    sw = swings(df, s.swings, atr=a).copy()
    dmoves = displacement(df, s.displacement, atr=a)
    idx = df.index
    o, h, l, c = (df[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    n = len(df)

    pos = idx.get_indexer(sw.index)
    sw["pos"] = pos
    sw = sw.reset_index()
    m = len(sw)
    major, reason = np.zeros(m, bool), [""] * m
    major_at, swept_at, broken_at = [pd.NaT] * m, [pd.NaT] * m, [pd.NaT] * m
    order = np.argsort(sw.known_pos.to_numpy(), kind="stable")
    price, kpos, spos = sw.price.to_numpy(float), sw.known_pos.to_numpy(int), sw.pos.to_numpy(int)
    kinds, times = sw.kind.to_numpy(), sw.time.to_numpy()
    disp_end = {int(r.known_pos): (int(r.direction), int(r.start_pos)) for r in dmoves.itertuples()}

    took_liq = {"high": np.zeros(n, bool), "low": np.zeros(n, bool)}
    active = {"high": [], "low": []}        # row numbers into sw
    sweeps, breaks = [], []
    trend = 0
    ptr = 0

    reasons = reason

    def mark_major(row, why, at_pos):
        if not major[row]:
            major[row], reasons[row], major_at[row] = True, why, idx[at_pos]

    for i in range(n):
        while ptr < len(order) and kpos[order[ptr]] < i:       # known before candle i
            r = order[ptr]
            kind = kinds[r]
            if took_liq[kind][spos[r]]:
                mark_major(r, "took liquidity", kpos[r])
            active[kind].append(r)
            if len(active[kind]) > s.max_active:
                active[kind].pop(0)
            ptr += 1
        # breaks: a displacement move ending on this candle
        if i in disp_end:
            d, j = disp_end[i]
            side = "high" if d > 0 else "low"
            best_close = c[j:i + 1].max() if d > 0 else c[j:i + 1].min()
            hit = [r for r in active[side]
                   if kpos[r] < i and
                   (best_close > price[r] if d > 0 else best_close < price[r])]
            # the closing candle must come after the swing was known
            hit = [r for r in hit if any(
                (c[k] > price[r] if d > 0 else c[k] < price[r]) and kpos[r] < k
                for k in range(j, i + 1))]
            if hit:
                lead = max(hit, key=lambda r: price[r] * d)
                kind = "CHoCH" if trend == -d else "BOS"
                trend = d
                for r in hit:
                    broken_at[r] = idx[i]
                    active[side].remove(r)
                # the swing the move came from: most extreme opposite swing since the broken one
                opp = "low" if d > 0 else "high"
                ok = (kinds == opp) & (kpos <= i)
                cands = np.flatnonzero(ok & (spos > spos[lead]) & (spos <= i))
                if not len(cands):
                    cands = np.flatnonzero(ok & (spos < i))[-1:]
                origin = None
                if len(cands):
                    origin = int(cands[np.argmin(price[cands] * d)])
                    mark_major(origin, "led to " + kind, i)
                breaks.append((idx[i], d, kind, price[lead], sw.time.iat[lead], len(hit),
                               idx[j], None if origin is None else sw.time.iat[origin], idx[i], i))
        # sweeps / liquidity taken on this candle
        for side, beyond, back in (("high", h[i], c[i]), ("low", l[i], c[i])):
            for r in list(active[side]):
                p = price[r]
                if (beyond > p) if side == "high" else (beyond < p):
                    took_liq[side][i] = True
                    if pd.isna(swept_at[r]):
                        swept_at[r] = idx[i]
                        closed_back = (back <= p) if side == "high" else (back >= p)
                        sweeps.append((idx[i], side, p, sw.time.iat[r], "wick" if closed_back else "close",
                                       idx[i], i))

    sw["major"], sw["major_reason"] = major, reasons
    for col, vals in (("major_at", major_at), ("swept_at", swept_at), ("broken_at", broken_at)):
        sw[col] = pd.to_datetime(pd.Series(vals, dtype="object"), utc=True)
    sw_out = sw.set_index("time")
    sweeps_df = _frame(sweeps, ["time", "side", "level", "swing_time", "kind", "known_at", "known_pos"], "time")
    breaks_df = _frame(breaks, ["time", "direction", "kind", "level", "swing_time", "levels_broken",
                                "move_start", "origin_time", "known_at", "known_pos"], "time")
    cisd_df = cisd(df)
    return Structure(sw_out, sweeps_df, breaks_df, cisd_df, protected_swings(df, cisd_df))


def cisd(df: pd.DataFrame) -> pd.DataFrame:
    """All CISDs. Columns: direction, level (the run's first open), run_start, extreme (the run's
    low for a bullish CISD / high for bearish), extreme_time, known_at, known_pos."""
    idx = df.index
    o, h, l, c = (df[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    n = len(df)
    rows = []
    ref = {1: None, -1: None}   # reference run per CISD direction: (start, end, open, extreme, extreme_pos)
    run_dir, run_start = 0, 0
    for i in range(n):
        d = 1 if c[i] > o[i] else (-1 if c[i] < o[i] else 0)
        # CISD checks first (against reference runs that ended before i)
        for cd in (1, -1):
            r = ref[cd]
            if r is not None and r[1] < i and ((c[i] > r[2]) if cd == 1 else (c[i] < r[2])):
                seg = slice(r[0], i + 1)           # extreme: from the run's start to the CISD candle
                ep = r[0] + (int(np.argmin(l[seg])) if cd == 1 else int(np.argmax(h[seg])))
                rows.append((idx[i], cd, r[2], idx[r[0]], l[ep] if cd == 1 else h[ep], idx[ep], idx[i], i))
                ref[cd] = None
        # run tracking
        if d != 0 and d == run_dir:
            pass
        else:
            run_dir, run_start = d, i
        if d != 0:
            cd = -d                                 # a down run is the reference for a bullish CISD
            seg = slice(run_start, i + 1)
            ext_pos = run_start + (int(np.argmin(l[seg])) if cd == 1 else int(np.argmax(h[seg])))
            ext = l[ext_pos] if cd == 1 else h[ext_pos]
            r = ref[cd]
            same_run = r is not None and r[0] == run_start
            further = r is None or (ext < r[3] if cd == 1 else ext > r[3])
            if same_run or further:
                ref[cd] = (run_start, i, o[run_start], ext, ext_pos)
    return _frame(rows, ["time", "direction", "level", "run_start", "extreme", "extreme_time",
                         "known_at", "known_pos"], "time")


def protected_swings(df: pd.DataFrame, cisd_df: pd.DataFrame) -> pd.DataFrame:
    """Protected lows (after bullish CISDs) and highs (after bearish), with invalidation."""
    c = df.close.to_numpy(float)
    rows = []
    for r in cisd_df.itertuples(index=False):
        k = r.known_pos
        after = c[k + 1:]
        bad = np.flatnonzero(after < r.extreme) if r.direction == 1 else np.flatnonzero(after > r.extreme)
        inv = df.index[k + 1 + bad[0]] if len(bad) else pd.NaT
        rows.append((r.extreme_time, "low" if r.direction == 1 else "high", r.extreme, r.time, inv,
                     r.known_at, k))
    return _frame(rows, ["time", "kind", "price", "confirmed_at", "invalidated_at", "known_at", "known_pos"],
                  "time").sort_index(kind="stable")


def known(frame: pd.DataFrame, at: pd.Timestamp) -> pd.DataFrame:
    """Rows known once the candle opening at `at` has closed."""
    return frame[frame.known_at <= at]


def protected_at(prot: pd.DataFrame, at: pd.Timestamp, kind: str) -> pd.Series | None:
    """The most recent confirmed, not yet invalidated protected low/high at `at`."""
    p = prot[(prot.kind == kind) & (prot.known_at <= at)]
    p = p[p.invalidated_at.isna() | (p.invalidated_at > at)]
    return None if p.empty else p.sort_values("known_at").iloc[-1]
