"""Order-block family, as TTrades draws them (PDFs 32-35; spec 2.3, 2.5, 8.2 as changed 2026-12-28).

Bullish shown; bearish is the mirror image.

* Order block (OB): a down candle that a later candle (within `confirm_within` candles) CLOSES ABOVE
  THE OPEN of. It must be the last down candle before that close, and the candles in between must
  not close below its low. `why`:
    - 'sweep': the OB candle (or its run of down candles, or the candles up to the confirming
      close) traded below a recent, not yet taken SMALL swing low: a plain 2-candle fractal, no
      size rule (his dotted line, PDF 32). Sweeps of the 2 x ATR swings count too.
    - 'continuation': no sweep, but in the direction of the current structure (last BOS/CHoCH).
  Type 'propulsion': the OB candle traded into an earlier, still untouched OB of the same
  direction (an OB forming off an OB); `parent_time` = that OB's candle.
  Anything else is ignored.
  Lines: entry = the candle's OPEN; mean threshold (`mid`) = 50% of its BODY; far end = its LOW.
* Breaker (2.5): low -> high -> lower low that sweeps the low -> displacement close above the high
  (a BOS / CHoCH from step 4). Zone = the run of up candles that made the high, wick to wick;
  `mid` = 50% of the zone; entry = its top.
* Mitigation block (8.2): the same, but the second low is HIGHER (no sweep, a failure swing).
* Unicorn: a breaker overlapping an FVG made by the same break move -> star.

Lifecycle (events = open time of the candle, or NaT), counted from the candle after `known_at`:
* touched_at: first low at or below the entry line. Only this first touch is tradable.
* failed_at:  first body close below `mid`, from the first touch on.
* broken_at:  first body close below the far end (OB low / zone bottom).

No lookahead: `block_state(blocks, at)` shows only what was known at `at`.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .fvg import FVGSettings, zones
from .indicators import atr as _atr
from .structure import Structure, StructureSettings, market_structure
from .swings import fractals

BLOCK_COLUMNS = ["type", "kind", "why", "top", "bottom", "mid", "entry", "candle_time", "candles",
                 "parent_time", "unicorn", "known_at", "known_pos", "touched_at", "failed_at", "broken_at"]


@dataclass(frozen=True)
class BlockSettings:
    structure: StructureSettings = StructureSettings()
    confirm_within: int = 3        # candles after the OB candle in which a close beyond its open must come (est.)
    fractal_left: int = 2          # the small swings an OB sweeps (his dotted line)
    fractal_right: int = 2
    into_tol_atr: float = 0.1      # propulsion: how close to the parent OB's line counts as "into" it (est.)
    zone_run_max: int = 4          # most candles in a breaker / mitigation zone
    max_age: int = 2000            # candles a block is followed for


def _first(mask: np.ndarray, offset: int) -> int:
    if not mask.size:
        return -1
    k = int(np.argmax(mask))
    return offset + k if mask[k] else -1


def _life(l, h, c, k0, entry, mid, far, bull, max_age):
    j1 = min(len(c), k0 + 1 + max_age)
    s = slice(k0 + 1, j1)
    if bull:
        t = _first(l[s] <= entry, k0 + 1)
        f = _first(c[t:j1] < mid, t) if t >= 0 else -1
        b = _first(c[s] < far, k0 + 1)
    else:
        t = _first(h[s] >= entry, k0 + 1)
        f = _first(c[t:j1] > mid, t) if t >= 0 else -1
        b = _first(c[s] > far, k0 + 1)
    return t, f, b


def _events(idx, t, f, b):
    return [idx[e] if e >= 0 else pd.NaT for e in (t, f, b)]


def _swept_small_swings(df: pd.DataFrame, s: BlockSettings) -> dict[int, np.ndarray]:
    """Per candle: did it trade beyond a known, not yet taken 2-candle fractal? (1 = lows, -1 = highs)."""
    h, l = df.high.to_numpy(float), df.low.to_numpy(float)
    n = len(df)
    fr = fractals(df, s.fractal_left, s.fractal_right)
    out = {1: np.zeros(n, bool), -1: np.zeros(n, bool)}
    for d, kind, ext in ((1, "low", l), (-1, "high", h)):
        f = fr[fr.kind == kind]
        for price, kp in zip(f.price.to_numpy(float), f.known_pos.to_numpy(int)):
            seg = ext[kp + 1:]
            hit = np.flatnonzero(seg < price if d > 0 else seg > price)
            if len(hit):
                out[d][kp + 1 + hit[0]] = True          # only the first candle to take it
    return out


def _run_start(o, c, k, d):
    """Start of the run of opposite candles ending at k (down candles for a bullish OB)."""
    m = k
    while m - 1 >= 0 and ((c[m - 1] < o[m - 1]) if d > 0 else (c[m - 1] > o[m - 1])):
        m -= 1
    return m


def _trend(n: int, breaks: pd.DataFrame) -> np.ndarray:
    """Direction of the last break known before each candle (0 = none yet)."""
    tr = np.zeros(n, int)
    for b in breaks.itertuples(index=False):
        if b.known_pos + 1 < n:
            tr[b.known_pos + 1:] = b.direction
    return tr


def order_blocks(df: pd.DataFrame, st: Structure, s: BlockSettings, a: pd.Series) -> list[list]:
    idx = df.index
    o, h, l, c = (df[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    av = a.reindex(idx).to_numpy(float)
    n = len(df)
    trend = _trend(n, st.breaks)
    swept = _swept_small_swings(df, s)
    for r in st.sweeps.itertuples(index=False):
        swept[1 if r.side == "low" else -1][r.known_pos] = True
    rows, active = [], {1: [], -1: []}       # per OB: [candle, entry, far, known_pos, first_touch]

    for k in range(n - 1):
        for d in (1, -1):
            if not ((c[k] < o[k]) if d > 0 else (c[k] > o[k])):
                continue
            j = -1
            for m in range(k + 1, min(n, k + 1 + s.confirm_within)):
                if (c[m] > o[k]) if d > 0 else (c[m] < o[k]):
                    j = m
                    break
                opposite = (c[m] < o[m]) if d > 0 else (c[m] > o[m])
                broke = (c[m] < l[k]) if d > 0 else (c[m] > h[k])
                if opposite or broke:
                    break
            if j < 0:
                continue
            entry, far, mid = o[k], (l[k] if d > 0 else h[k]), (o[k] + c[k]) / 2
            tol = s.into_tol_atr * (av[k] if np.isfinite(av[k]) else 0.0)
            parent = None
            for pk, pe, pf, pkn, ptouch in reversed(active[d]):
                if pkn >= k or (0 <= ptouch < k):     # not yet known, or already touched before
                    continue
                if (pf <= l[k] <= pe + tol) if d > 0 else (pe - tol <= h[k] <= pf):
                    parent = pk
                    break
            if parent is not None:
                typ, why = "propulsion", "off an OB"
            elif swept[d][_run_start(o, c, k, d):j + 1].any():
                typ, why = "ob", "sweep"
            elif trend[k] == d:
                typ, why = "ob", "continuation"
            else:
                continue
            t, f, b = _life(l, h, c, j, entry, mid, far, d > 0, s.max_age)
            top, bottom = (entry, far) if d > 0 else (far, entry)
            rows.append([typ, "bull" if d > 0 else "bear", why, top, bottom, mid, entry, idx[k], 1,
                         idx[parent] if parent is not None else pd.NaT, False, idx[j], j] + _events(idx, t, f, b))
            active[d].append([k, entry, far, j, t])
            if len(active[d]) > 50:
                active[d].pop(0)
    return rows


def flip_blocks(df: pd.DataFrame, st: Structure, fv: pd.DataFrame, s: BlockSettings) -> list[list]:
    idx = df.index
    o, h, l, c = (df[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    sw = st.swings
    sw_pos = idx.get_indexer(sw.index)
    kinds, prices, kpos = sw.kind.to_numpy(), sw.price.to_numpy(float), sw.known_pos.to_numpy(int)
    rows = []
    for brk in st.breaks.itertuples(index=False):
        d, i = int(brk.direction), int(brk.known_pos)
        if pd.isna(brk.origin_time):
            continue
        same = lambda m: (c[m] > o[m]) if d > 0 else (c[m] < o[m])   # up candles in the bull case
        q = int(idx.get_loc(brk.swing_time))                            # the broken swing (the High)
        k2 = next((m for m in range(q, max(-1, q - 6), -1) if same(m)), -1)
        if k2 < 0:
            continue
        k1 = k2
        while k1 - 1 >= 0 and k2 - k1 + 1 < s.zone_run_max and same(k1 - 1):
            k1 -= 1
        top, bottom = h[k1:k2 + 1].max(), l[k1:k2 + 1].min()
        opp = "low" if d > 0 else "high"
        before = np.flatnonzero((kinds == opp) & (sw_pos < q) & (kpos <= i))
        if not len(before):
            continue
        first = prices[before[-1]]                                      # the Low before the High
        origin = int(idx.get_loc(brk.origin_time))
        second = l[origin] if d > 0 else h[origin]                      # the low the break came from
        is_breaker = second < first if d > 0 else second > first
        mid = (top + bottom) / 2
        entry, far = (top, bottom) if d > 0 else (bottom, top)
        unicorn = False
        if is_breaker:
            j = int(idx.get_loc(brk.move_start))
            ov = fv[(fv.kind == ("bull" if d > 0 else "bear")) & (fv.known_pos >= j) & (fv.known_pos <= i)
                    & (fv.bottom <= top) & (fv.top >= bottom)]
            unicorn = not ov.empty
        t, f, b = _life(l, h, c, i, entry, mid, far, d > 0, s.max_age)
        why = ("swept the low" if d > 0 else "swept the high") if is_breaker else "failure swing"
        rows.append(["breaker" if is_breaker else "mitigation", "bull" if d > 0 else "bear", why,
                     top, bottom, mid, entry, idx[k1], k2 - k1 + 1, pd.NaT, unicorn, idx[i], i]
                    + _events(idx, t, f, b))
    return rows


def blocks(df: pd.DataFrame, settings: BlockSettings = BlockSettings(), structure: Structure | None = None,
           fvgs: pd.DataFrame | None = None, atr: pd.Series | None = None) -> pd.DataFrame:
    s = settings
    a = _atr(df, s.structure.swings.atr_period) if atr is None else atr
    st = structure or market_structure(df, s.structure, atr=atr)
    fv = zones(df, FVGSettings(include_vi=False, include_gaps=False), atr=atr) if fvgs is None else fvgs
    fv = fv[fv.type == "fvg"]
    out = pd.DataFrame(order_blocks(df, st, s, a) + flip_blocks(df, st, fv, s), columns=BLOCK_COLUMNS)
    for col in ("candle_time", "parent_time", "known_at", "touched_at", "failed_at", "broken_at"):
        out[col] = pd.to_datetime(out[col], utc=True)
    out.index = pd.DatetimeIndex(out.known_at, name="time")
    return out.sort_index(kind="stable")


def block_state(b: pd.DataFrame, at: pd.Timestamp) -> pd.DataFrame:
    """Blocks known at `at`, with: tradable (not yet touched, failed or broken), touched, failed, broken."""
    k = b[b.known_at <= at].copy()
    seen = lambda col: (k[col].notna() & (k[col] <= at)).to_numpy()
    k["touched"], k["failed"], k["broken"] = seen("touched_at"), seen("failed_at"), seen("broken_at")
    k["tradable"] = ~(k.touched | k.failed | k.broken)
    return k
