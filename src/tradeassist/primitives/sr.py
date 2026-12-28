"""Support & resistance zones (spec 2.1 as changed 2026-12-28: no ATR).

Resistance shown; support is the mirror image.

* Touch: a candle that becomes a small swing high (2-candle fractal: the 2 candles on each side don't
  go above it, so price clearly turned there), whose wick reaches the zone and which closes back
  below it. Touches must be at least `min_gap` candles apart (one messy cluster is one touch).
* Zone: outer edge = the highest wick among the touches; inner edge = the nearest body among the
  touches (the highest body top). No fixed width cap, but a touch whose wick goes further past the
  outer edge than the zone is tall is a sweep of it: it counts as a touch, the edge stays. The first
  touch starts a candidate zone.
* Valid when any of:
    - 'touches': a second touch;
    - 'major swing': the first touch is a major swing from step 4 (it took liquidity or led to a
      BOS / CHoCH), valid from when that became known;
    - 'flip': a valid zone a body closed through, then touched in its new role.
* Break: a body close beyond the outer edge (above the top for resistance). A valid zone flips to the
  opposite role straight away (old resistance becomes support); a candidate zone is dropped. A
  flipped zone is removed for good when a body closes back through it.
* `level` = the outer edge (resistance: the highest wick; support: the lowest wick): the price that
  price has not been able to close through. Charts draw this line; the engine keeps both edges.
* H4 / H1 merging (2.1) is done where both timeframes are used (step 9).

No lookahead: a touch is known 2 candles after the touch candle (when its fractal is confirmed).
Edges can widen with later touches; `zone_state(z, at)` uses only what was known at `at`.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .structure import Structure, market_structure
from .swings import fractals

SR_COLUMNS = ["role", "level", "top", "bottom", "why", "first_time", "valid_at", "valid_pos", "touches",
              "flipped_at", "removed_at", "history"]


@dataclass(frozen=True)
class SRSettings:
    fractal_left: int = 2
    fractal_right: int = 2
    min_gap: int = 5               # candles between counted touches
    max_wait: int = 500            # candles a candidate zone waits for its second touch
    max_active: int = 200          # zones tracked at once


def sr_zones(df: pd.DataFrame, settings: SRSettings = SRSettings(), structure: Structure | None = None) -> pd.DataFrame:
    s = settings
    idx = df.index
    o, h, l, c = (df[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    n = len(df)
    bt, bb = np.maximum(o, c), np.minimum(o, c)
    st = structure or market_structure(df)
    sw = st.swings
    major_pos = {}
    for t, r in sw[sw.major].iterrows():
        major_pos[(idx.get_loc(t), r.kind)] = int(idx.get_indexer([r.major_at])[0])
    fr = fractals(df, s.fractal_left, s.fractal_right)
    by_known = {}
    for t, r in fr.iterrows():
        by_known.setdefault(int(r.known_pos), []).append((idx.get_loc(t), r.kind))

    zones, done = [], []
    for t in range(n):
        # 1) breaks on this candle's close
        for z in list(zones):
            res = z["role"] == "resistance"
            if (c[t] > z["top"]) if res else (c[t] < z["bottom"]):
                if z["valid"] < 0 or z["flipped"] >= 0:
                    z["removed"] = t
                    zones.remove(z)
                    done.append(z)
                else:
                    z["flipped"], z["role"], z["last"] = t, ("support" if res else "resistance"), -10**9
        # 2) major swings that became known on this candle make a candidate valid
        for z in zones:
            if z["valid"] < 0 and 0 <= z["major"] <= t:
                z["valid"], z["why"] = t, "major swing"
        # 3) touches confirmed on this candle
        for p, kind in by_known.get(t, []):
            res = kind == "high"
            role = "resistance" if res else "support"
            hit = None
            for z in reversed(zones):
                if z["role"] != role or p - z["last"] < s.min_gap:
                    continue
                if res and h[p] >= z["bottom"] and c[p] < z["bottom"] and bt[p] < z["top"]:
                    hit = z
                    break
                if not res and l[p] <= z["top"] and c[p] > z["top"] and bb[p] > z["bottom"]:
                    hit = z
                    break
            if hit is not None:
                z = hit
                height = z["top"] - z["bottom"]
                far = (h[p] - z["top"]) if res else (z["bottom"] - l[p])
                widen = far <= height                      # a wick far past the zone is a sweep: no new edge
                if res:
                    if widen:
                        z["top"] = max(z["top"], h[p])
                    if z["flipped"] < 0:                   # same role as made: the inner edge moves too
                        z["bottom"] = max(z["bottom"], bt[p])
                else:
                    if widen:
                        z["bottom"] = min(z["bottom"], l[p])
                    if z["flipped"] < 0:
                        z["top"] = min(z["top"], bb[p])
                z["touches"].append(p)
                z["last"] = p
                z["hist"].append((t, z["top"], z["bottom"]))
                if z["valid"] < 0:
                    z["valid"], z["why"] = t, "touches"
                elif z["flipped"] >= 0 and "flip" not in z["why"]:
                    z["why"] += " + flip"
                continue
            top, bottom = (h[p], bt[p]) if res else (bb[p], l[p])
            maj = major_pos.get((p, kind), -1)
            zones.append({"role": role, "orig": role, "top": top, "bottom": bottom, "touches": [p], "last": p,
                          "first": p, "made": t, "valid": -1, "why": "", "major": maj, "flipped": -1,
                          "removed": -1, "hist": [(t, top, bottom)]})
            if len(zones) > s.max_active:
                old = next((z for z in zones if z["valid"] < 0), zones[0])
                zones.remove(old)
                if old["valid"] >= 0:
                    old["removed"] = t
                    done.append(old)
        # 4) candidates that waited too long
        for z in list(zones):
            if z["valid"] < 0 and t - z["made"] > s.max_wait:
                zones.remove(z)

    rows = []
    for z in done + zones:
        if z["valid"] < 0:
            continue
        rows.append([z["orig"], z["top"] if z["orig"] == "resistance" else z["bottom"], z["top"], z["bottom"], z["why"], idx[z["first"]], idx[z["valid"]], z["valid"],
                     [idx[p] for p in z["touches"]], idx[z["flipped"]] if z["flipped"] >= 0 else pd.NaT,
                     idx[z["removed"]] if z["removed"] >= 0 else pd.NaT,
                     [(idx[k], a, b) for k, a, b in z["hist"]]])
    out = pd.DataFrame(rows, columns=SR_COLUMNS)
    for col in ("first_time", "valid_at", "flipped_at", "removed_at"):
        out[col] = pd.to_datetime(out[col], utc=True)
    out.index = pd.DatetimeIndex(out.valid_at, name="time")
    return out.sort_index(kind="stable")


def sr_state(z: pd.DataFrame, at: pd.Timestamp) -> pd.DataFrame:
    """Zones valid and not removed at `at`, with their role and edges as known then."""
    k = z[(z.valid_at <= at) & (z.removed_at.isna() | (z.removed_at > at))].copy()
    flipped = k.flipped_at.notna() & (k.flipped_at <= at)
    swap = {"resistance": "support", "support": "resistance"}
    k["role_now"] = [swap[r] if f else r for r, f in zip(k.role, flipped)]
    k["flipped"] = flipped
    edges = [max((e for e in hist if e[0] <= at), key=lambda e: e[0]) for hist in k.history]
    k["top"] = [e[1] for e in edges]
    k["bottom"] = [e[2] for e in edges]
    k["level"] = [t if r == "resistance" else b for r, t, b in zip(k.role, k.top, k.bottom)]
    k["touches_so_far"] = [sum(1 for e in hist if e[0] <= at) for hist in k.history]   # known touches
    return k
