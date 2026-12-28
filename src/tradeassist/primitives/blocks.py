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
* Breaker (2.5, his breaker pictures): built on the same small swings (2-candle fractals, no size
  rule). Low -> High -> a lower low that sweeps the Low -> the first candle that CLOSES above the
  High. Zone = the last up candle at or before the High candle, wick to wick (his grey box, drawn
  from that candle to the right). `mid` = 50% of the zone (engine only); entry = its top.
* Mitigation block (8.2, PDF 34): the same, but the low after the High is HIGHER than the Low (no
  sweep, a failure swing). Zone = the run of up candles that made the High (up to `zone_run_max`).
* Unicorn: a breaker overlapping a bullish FVG made between the lower low and the break -> star.

No ATR in this module (2026-12-28): ATR is for risk only. Swings, structure and FVGs (steps 1-4)
are used as approved.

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
    zone_run_max: int = 4          # most candles in a mitigation zone (a breaker is one candle)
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


def order_blocks(df: pd.DataFrame, st: Structure, s: BlockSettings) -> list[list]:
    idx = df.index
    o, h, l, c = (df[k].to_numpy(float) for k in ("open", "high", "low", "close"))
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
            parent = None
            for pk, pe, pf, pkn, ptouch in reversed(active[d]):
                if pkn >= k or (0 <= ptouch < k):     # not yet known, or already touched before
                    continue
                if (pf <= l[k] <= pe) if d > 0 else (pe <= h[k] <= pf):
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


def flip_blocks(df: pd.DataFrame, fv: pd.DataFrame, s: BlockSettings) -> list[list]:
    """Breakers and mitigation blocks from the small swings (bullish shown; bearish mirrors)."""
    idx = df.index
    o, h, l, c = (df[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    n = len(df)
    fr = fractals(df, s.fractal_left, s.fractal_right)
    fpos = idx.get_indexer(fr.index)
    rows = []
    for d in (1, -1):
        side, opp = ("high", "low") if d > 0 else ("low", "high")
        same = (c > o) if d > 0 else (c < o)                        # up candles in the bull case
        tgt = fr.kind.to_numpy() == side                            # the High
        ops = np.flatnonzero(fr.kind.to_numpy() == opp)             # the Lows
        ext_far = l if d > 0 else h
        broken_by = {}                                              # break candle -> the furthest High
        for r in np.flatnonzero(tgt):
            q, kq, price = int(fpos[r]), int(fr.known_pos.iat[r]), float(fr.price.iat[r])
            after = c[kq + 1:]
            hit = np.flatnonzero(after > price if d > 0 else after < price)
            if not len(hit):
                continue
            i = kq + 1 + int(hit[0])                                # first close beyond the High
            prev = broken_by.get(i)
            if prev is None or price * d > prev[2] * d:
                broken_by[i] = (q, kq, price)
        for i, (q, kq, price) in broken_by.items():
            lows = ops[(fpos[ops] < q)]
            if not len(lows):
                continue
            first = float(fr.price.iat[lows[-1]])                   # the Low before the High
            seg = ext_far[q + 1:i]
            if not len(seg):
                continue
            rp = q + 1 + (int(np.argmin(seg)) if d > 0 else int(np.argmax(seg)))
            second = ext_far[rp]                                    # the low between the High and the break
            if second == first:
                continue
            is_breaker = second < first if d > 0 else second > first
            k2 = next((m for m in range(q, max(-1, q - 6), -1) if same[m]), -1)
            if k2 < 0:
                continue
            k1 = k2
            while not is_breaker and k1 - 1 >= 0 and k2 - k1 + 1 < s.zone_run_max and same[k1 - 1]:
                k1 -= 1
            top, bottom = h[k1:k2 + 1].max(), l[k1:k2 + 1].min()
            mid = (top + bottom) / 2
            entry, far = (top, bottom) if d > 0 else (bottom, top)
            unicorn = False
            if is_breaker:
                ov = fv[(fv.kind == ("bull" if d > 0 else "bear")) & (fv.known_pos >= rp) & (fv.known_pos <= i)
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
    st = structure or market_structure(df, s.structure, atr=atr)
    fv = zones(df, FVGSettings(include_vi=False, include_gaps=False), atr=atr) if fvgs is None else fvgs
    fv = fv[fv.type == "fvg"]
    out = pd.DataFrame(order_blocks(df, st, s) + flip_blocks(df, fv, s), columns=BLOCK_COLUMNS)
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
