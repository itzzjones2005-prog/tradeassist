"""Supply & demand zones (spec 2.2 as changed 2026-12-28: no ATR).

Demand shown; supply is the mirror image.

A zone is a price range left by a brief consolidation that price moved away from sharply.

* Base + departure ('base'): a base of 2-6 candles (a brief consolidation), each with a body at most
  half its own range, then a sharp move away (departure): up to `depart_within` up candles right after the base, one of which leaves a
  bullish FVG and closes above the base's highest high. No size rule.
  Pattern from the move into the base (the `lead` candles before it): up -> RBR (continuation),
  down -> DBR (reversal). Supply: DBD / RBD.
* Last opposite candle ('candle', off by default: `include_candle`): the last down candle before such
  a departure, wick to wick. It is not a consolidation and order blocks (2.3) already cover it.
* Edges: proximal (near) = the highest body in the base; distal (far) = the lowest wick.
* Tests: a test = price trades into the proximal edge after having been away from it. Tradable on
  the 1st and 2nd test only. Broken = a body close below the distal edge.

No lookahead: a zone exists once the FVG's third candle has closed (`known_at`). Event columns look
forward; use `sd_state(z, at)`.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

SD_COLUMNS = ["kind", "why", "pattern", "proximal", "distal", "top", "bottom", "first_time", "candles",
              "known_at", "known_pos", "test1_at", "test2_at", "broken_at"]


@dataclass(frozen=True)
class SDSettings:
    base_min: int = 2               # fewest candles in a base (a consolidation, not one candle)
    base_max: int = 6               # most candles in a base
    include_candle: bool = False    # also the single last-opposite-candle zones
    base_body: float = 0.5          # base candle: body at most this share of its range
    depart_within: int = 3          # departure candles in which the FVG must appear
    lead: int = 3                   # candles before the base that tell RBR from DBR
    max_age: int = 2000             # candles a zone is followed for


def _first(mask, offset):
    if not len(mask):
        return -1
    k = int(np.argmax(mask))
    return offset + k if mask[k] else -1


def sd_zones(df: pd.DataFrame, settings: SDSettings = SDSettings()) -> pd.DataFrame:
    s = settings
    idx = df.index
    o, h, l, c = (df[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    n = len(df)
    rng = h - l
    with np.errstate(divide="ignore", invalid="ignore"):
        small = np.where(rng > 0, np.abs(c - o) / rng <= s.base_body, True)
    bt, bb = np.maximum(o, c), np.minimum(o, c)
    rows = []
    seen = set()
    for d in (1, -1):
        up = (c > o) if d > 0 else (c < o)
        opp = (c < o) if d > 0 else (c > o)
        for e in range(1, n - 2):                         # e = last candle before the departure
            if not up[e + 1]:
                continue
            # departure: up candles e+1..m, an FVG with middle candle m (candles m-1, m, m+1)
            m = -1
            for k in range(e + 1, min(n - 1, e + 1 + s.depart_within)):
                if not up[k]:
                    break
                gap = (l[k + 1] > h[k - 1]) if d > 0 else (h[k + 1] < l[k - 1])
                if gap:
                    m = k
                    break
            if m < 0:
                continue
            if small[e]:                                   # base ending at e
                b0 = e
                while b0 - 1 >= 0 and e - b0 + 1 < s.base_max and small[b0 - 1]:
                    b0 -= 1
                why = "base"
                if e - b0 + 1 < s.base_min:
                    continue
            elif s.include_candle and opp[e]:
                b0, why = e, "candle"
            else:
                continue
            hi_b, lo_b = h[b0:e + 1].max(), l[b0:e + 1].min()
            if not ((c[m] > hi_b) if d > 0 else (c[m] < lo_b)):
                continue
            if (d, b0, e) in seen:
                continue
            seen.add((d, b0, e))
            if why == "base":
                proximal = bt[b0:e + 1].max() if d > 0 else bb[b0:e + 1].min()
            else:
                proximal = hi_b if d > 0 else lo_b
            distal = lo_b if d > 0 else hi_b
            a0 = max(0, b0 - s.lead)
            into = c[b0 - 1] - o[a0] if b0 > 0 else 0.0
            if d > 0:
                pattern = "RBR" if into > 0 else "DBR"
            else:
                pattern = "DBD" if into < 0 else "RBD"
            kp = m + 1
            j0, j1 = kp + 1, min(n, kp + 1 + s.max_age)
            ll, hh, cc = l[j0:j1], h[j0:j1], c[j0:j1]
            inside = (ll <= proximal) if d > 0 else (hh >= proximal)
            broke = _first((cc < distal) if d > 0 else (cc > distal), j0)
            tests, away = [], True                        # the departure has left the zone
            stop = (broke - j0 + 1) if broke >= 0 else len(inside)
            for t in range(stop):
                if inside[t]:
                    if away:
                        tests.append(j0 + t)
                        away = False
                        if len(tests) == 2:
                            break
                else:
                    away = True
            top, bottom = (proximal, distal) if d > 0 else (distal, proximal)
            rows.append(["demand" if d > 0 else "supply", why, pattern, proximal, distal, top, bottom, idx[b0],
                         e - b0 + 1, idx[kp], kp,
                         idx[tests[0]] if len(tests) > 0 else pd.NaT,
                         idx[tests[1]] if len(tests) > 1 else pd.NaT,
                         idx[broke] if broke >= 0 else pd.NaT])
    out = pd.DataFrame(rows, columns=SD_COLUMNS)
    for col in ("first_time", "known_at", "test1_at", "test2_at", "broken_at"):
        out[col] = pd.to_datetime(out[col], utc=True)
    out.index = pd.DatetimeIndex(out.known_at, name="time")
    return out.sort_index(kind="stable")


def sd_state(z: pd.DataFrame, at: pd.Timestamp) -> pd.DataFrame:
    """Zones known at `at`, with tests so far, broken, and tradable (fewer than 2 tests, not broken)."""
    k = z[z.known_at <= at].copy()
    seen = lambda col: (k[col].notna() & (k[col] <= at)).to_numpy()
    k["tests_so_far"] = seen("test1_at").astype(int) + seen("test2_at").astype(int)
    k["broken"] = seen("broken_at")
    k["tradable"] = ~k.broken & (k.tests_so_far < 2)
    return k
