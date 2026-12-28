"""Order-block family (spec 2.3, 2.5, 8.2): order blocks, breakers, mitigation and propulsion blocks.

All are built from the structure breaks of step 4 (a displacement body close beyond a swing):

* Order block (2.3): the last opposite candle before the displacement move that broke structure
  (bullish OB = last down candle before the rally). Zone = that candle wick to wick; mean threshold
  = its 50% (column `mid`); entry line = its open (8.2).
* Breaker (2.5) and mitigation block (8.2) are the two kinds of "flip" block. For a bullish break
  of swing high H, the block is the last up candle before the drop from H (the bearish OB of that
  drop). Then:
    - breaker: the drop swept liquidity (its low went below the swing low before H) and the break
      move closed above the block's top (it closed through the old OB with displacement + BOS);
    - mitigation block: the drop made a HIGHER low (no sweep, a failure swing) and the high broke.
  Bearish is the mirror image. Zone = that candle wick to wick, 50% as the key level.
* Propulsion block (8.2): the candle that trades into an order block on its first touch and pushes
  away (bullish: an up candle whose low is inside a bullish OB). Line at its open; mean threshold
  = 50% of its BODY; a body close back past that = failed.
* Unicorn (8.2): a breaker that overlaps an FVG made by the same break move -> star.

Lifecycle (bullish block; bearish is the mirror image), events = open time of the candle, or NaT:
* touched_at: first candle after the block is known whose low reaches the top. Only this first
  touch is tradable; afterwards the block is mitigated (2.3).
* failed_at:  first body close below the mean threshold, from the first touch on.
* broken_at:  first body close below the bottom.

No lookahead: a block is known when its break is known (`known_at`); a propulsion block when its
candle closes. Use `block_state(blocks, at)` to see only what was known at `at`.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .fvg import FVGSettings, zones
from .structure import Structure, StructureSettings, market_structure

BLOCK_COLUMNS = ["type", "kind", "top", "bottom", "mid", "entry", "candle_time", "break_time",
                 "unicorn", "known_at", "known_pos", "touched_at", "failed_at", "broken_at"]


@dataclass(frozen=True)
class BlockSettings:
    structure: StructureSettings = StructureSettings()
    search_back: int = 6           # candles searched back for the opposite candle
    max_age: int = 2000            # candles a block is followed for
    propulsion_window: int = 3     # candles after the first touch that may form the propulsion block


def _first(mask: np.ndarray, offset: int) -> int:
    if not mask.size:
        return -1
    k = int(np.argmax(mask))
    return offset + k if mask[k] else -1


def _last_opposite(o, c, start, d, back):
    """Last candle of the opposite colour at or before `start` (within `back` candles)."""
    for k in range(start, max(-1, start - back), -1):
        if (c[k] < o[k]) if d > 0 else (c[k] > o[k]):
            return k
    return -1


def _life(h, l, c, k0, top, bottom, mean, bull, max_age):
    n = len(c)
    j1 = min(n, k0 + 1 + max_age)
    hh, ll, cc = h[k0 + 1:j1], l[k0 + 1:j1], c[k0 + 1:j1]
    if bull:
        t = _first(ll <= top, k0 + 1)
        f = _first(cc[t - k0 - 1:] < mean, t) if t >= 0 else -1
        b = _first(cc < bottom, k0 + 1)
    else:
        t = _first(hh >= bottom, k0 + 1)
        f = _first(cc[t - k0 - 1:] > mean, t) if t >= 0 else -1
        b = _first(cc > top, k0 + 1)
    return t, f, b


def blocks(df: pd.DataFrame, settings: BlockSettings = BlockSettings(), structure: Structure | None = None,
           fvgs: pd.DataFrame | None = None, atr: pd.Series | None = None) -> pd.DataFrame:
    s = settings
    st = structure or market_structure(df, s.structure, atr=atr)
    fv = zones(df, FVGSettings(include_vi=False, include_gaps=False), atr=atr) if fvgs is None else fvgs
    fv = fv[fv.type == "fvg"]
    idx = df.index
    o, h, l, c = (df[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    sw = st.swings
    sw_pos = idx.get_indexer(sw.index)
    rows = []

    def add(typ, kind, k, known_pos, brk_time, unicorn=False, top=None, bottom=None, mean=None):
        top = h[k] if top is None else top
        bottom = l[k] if bottom is None else bottom
        mean = (top + bottom) / 2 if mean is None else mean
        t, f, b = _life(h, l, c, known_pos, top, bottom, mean, kind == "bull", s.max_age)
        rows.append([typ, kind, top, bottom, mean, o[k], idx[k], brk_time, unicorn, idx[known_pos], known_pos]
                    + [idx[e] if e >= 0 else pd.NaT for e in (t, f, b)])
        return t, f

    for brk in st.breaks.itertuples(index=False):
        d, i = int(brk.direction), int(brk.known_pos)
        kind = "bull" if d > 0 else "bear"
        j = int(idx.get_loc(brk.move_start))
        # 1. order block: last opposite candle before the move
        k = _last_opposite(o, c, j - 1, d, s.search_back)
        if k >= 0:
            t, f = add("ob", kind, k, i, brk.time)
            # propulsion: on the first touch, a candle inside the OB that pushes away
            if t >= 0 and (f < 0 or f > t):
                top, bottom = h[k], l[k]
                for p in range(t, min(len(c), t + s.propulsion_window)):
                    inside = (l[p] <= top and l[p] >= bottom) if d > 0 else (h[p] >= bottom and h[p] <= top)
                    pushes = (c[p] > o[p]) if d > 0 else (c[p] < o[p])
                    if inside and pushes:
                        add("propulsion", kind, p, p, brk.time, mean=(o[p] + c[p]) / 2)
                        break
        # 2. breaker / mitigation: the flip block at the broken swing
        q = int(idx.get_loc(brk.swing_time))
        k2 = _last_opposite(o, c, q, -d, s.search_back)           # last up candle at a high (bull case)
        if k2 < 0 or pd.isna(brk.origin_time):
            continue
        origin = int(idx.get_loc(brk.origin_time))
        opp = "low" if d > 0 else "high"
        before = np.flatnonzero((sw.kind.to_numpy() == opp) & (sw_pos < q) & (sw.known_pos.to_numpy() <= i))
        if not len(before):
            continue
        prev = sw.price.iat[before[-1]]
        ext = l[origin] if d > 0 else h[origin]
        swept = ext < prev if d > 0 else ext > prev
        if swept:
            move_close = c[j:i + 1].max() if d > 0 else c[j:i + 1].min()
            if not (move_close > h[k2] if d > 0 else move_close < l[k2]):
                continue
            ov = fv[(fv.kind == kind) & (fv.known_pos >= j) & (fv.known_pos <= i)
                    & (fv.bottom <= h[k2]) & (fv.top >= l[k2])]
            add("breaker", kind, k2, i, brk.time, unicorn=not ov.empty)
        else:
            add("mitigation", kind, k2, i, brk.time)

    out = pd.DataFrame(rows, columns=BLOCK_COLUMNS)
    for col in ("candle_time", "break_time", "known_at", "touched_at", "failed_at", "broken_at"):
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
