"""Fair value gaps, volume imbalances and opening gaps: TTrades' model (spec 2.4).

Three zone types, all with the same reference points and lifecycle:
* FVG: 3 candles; candle 1's wick and candle 3's wick don't overlap. BISI (bullish): candle 3's
  low is above candle 1's high. SIBI (bearish): candle 3's high is below candle 1's low.
* VI (volume imbalance): 2 candles whose bodies don't overlap while their wicks do.
  Zone = candle 1's body edge to candle 2's body edge.
* Gap (opening gap): 2 candles whose wicks don't overlap either. Zone = wick to wick.

Reference points: start (near edge, reached first on a return), CE (50%), fill (far edge).
For a bullish zone (support) start = top, fill = bottom; a bearish zone is the mirror image.

Lifecycle events (each is the open time of the candle where it first happens, or NaT):
* tapped_at:         price trades into the zone (wick reaches the start).
* ce_at:             price trades to the CE.
* not_respected_at:  a candle BODY closes beyond the CE (against the zone). From then on the zone
                     is no longer a key level / booster / entry; it stays a target until filled.
* filled_at:         price trades to the far edge.
* inverted_at:       a body closes beyond the far edge: the zone flips into an inversion (IFVG).
Inversion: a bullish zone that inverts becomes resistance (and the reverse). Retests are counted
each time price comes back into it after having left it; it stays valid until a body closes back
beyond its CE (ifvg_invalid_at). The first retest gets a star (handled by the strategy).

Engine filters (ours): minimum size 0.1 x ATR(14); `displacement` = the move that made the zone
was a displacement move (1.11). Which timeframes use which zones is decided by the strategy.

No lookahead: a zone exists once its last candle has closed (known_at = that candle's open time).
Event columns look forward in time; strategy code must only use them through `zone_state(…, at)`,
which ignores every event after `at`. Zones are followed for at most `max_age` candles.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .displacement import DisplacementSettings, displacement, displacement_candles
from .indicators import atr as _atr

EVENTS = ["tapped_at", "ce_at", "not_respected_at", "filled_at", "inverted_at"]
ZONE_COLUMNS = (["type", "kind", "top", "bottom", "ce", "start_price", "fill_price", "size_atr",
                 "displacement", "first_candle", "known_at", "known_pos"] + EVENTS
                + ["ifvg_retests", "ifvg_invalid_at"])


@dataclass(frozen=True)
class FVGSettings:
    min_size_atr: float = 0.1
    atr_period: int = 14
    max_age: int = 2000               # candles a zone is followed for
    max_retests: int = 5              # inversion retests recorded
    include_vi: bool = True
    include_gaps: bool = True
    displacement: DisplacementSettings = DisplacementSettings()


def _first(mask: np.ndarray, offset: int) -> int:
    """Position of the first True (as an absolute index), or -1."""
    if not mask.size:
        return -1
    k = int(np.argmax(mask))
    return offset + k if mask[k] else -1


def _candidates(df: pd.DataFrame, a: np.ndarray, s: FVGSettings) -> list[tuple]:
    o, h, l, c = (df[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    out = []                                   # (type, kind, top, bottom, first_pos, last_pos)
    n = len(df)
    for i in range(2, n):                      # FVG: candles i-2, i-1, i
        if l[i] > h[i - 2]:
            out.append(("fvg", "bull", l[i], h[i - 2], i - 2, i))
        elif h[i] < l[i - 2]:
            out.append(("fvg", "bear", l[i - 2], h[i], i - 2, i))
    if s.include_vi or s.include_gaps:
        bt, bb = np.maximum(o, c), np.minimum(o, c)
        for i in range(1, n):                  # VI / gap: candles i-1, i
            if l[i] > h[i - 1]:
                if s.include_gaps:
                    out.append(("gap", "bull", l[i], h[i - 1], i - 1, i))
            elif h[i] < l[i - 1]:
                if s.include_gaps:
                    out.append(("gap", "bear", l[i - 1], h[i], i - 1, i))
            elif s.include_vi and bb[i] > bt[i - 1]:
                out.append(("vi", "bull", bb[i], bt[i - 1], i - 1, i))
            elif s.include_vi and bt[i] < bb[i - 1]:
                out.append(("vi", "bear", bb[i - 1], bt[i], i - 1, i))
    return out


def zones(df: pd.DataFrame, settings: FVGSettings = FVGSettings(), atr: pd.Series | None = None) -> pd.DataFrame:
    """All FVGs / VIs / gaps above the minimum size, with their lifecycle events.

    Indexed by known_at (the open time of the zone's last candle). One row per zone.
    """
    s = settings
    a = (_atr(df, s.atr_period) if atr is None else atr).to_numpy()
    h, l, c = (df[k].to_numpy(float) for k in ("high", "low", "close"))
    disp = displacement_candles(df, displacement(df, s.displacement, atr=None if atr is None else atr))
    idx = df.index
    n = len(df)
    rows = []
    for typ, kind, top, bottom, p1, p3 in _candidates(df, a, s):
        size = top - bottom
        if not np.isfinite(a[p3]) or a[p3] <= 0 or size < s.min_size_atr * a[p3]:
            continue
        ce = (top + bottom) / 2
        bull = kind == "bull"
        mid = p3 - 1 if typ == "fvg" else p3   # the candle that made the move
        made_by_disp = bool(disp[mid] == (1 if bull else -1))
        j0, j1 = p3 + 1, min(n, p3 + 1 + s.max_age)
        hh, ll, cc = h[j0:j1], l[j0:j1], c[j0:j1]
        if bull:
            ev = [_first(ll <= top, j0), _first(ll <= ce, j0), _first(cc < ce, j0),
                  _first(ll <= bottom, j0), _first(cc < bottom, j0)]
        else:
            ev = [_first(hh >= bottom, j0), _first(hh >= ce, j0), _first(cc > ce, j0),
                  _first(hh >= top, j0), _first(cc > top, j0)]
        retests, invalid = [], -1
        k = ev[4]
        if k >= 0:                              # inversion: bull zone -> resistance, bear -> support
            m0, m1 = k + 1, min(n, k + 1 + s.max_age)
            hi, lo, cl = h[m0:m1], l[m0:m1], c[m0:m1]
            inside = (hi >= bottom) if bull else (lo <= top)
            broken = (cl > ce) if bull else (cl < ce)
            invalid = _first(broken, m0)
            stop = (invalid - m0 + 1) if invalid >= 0 else len(inside)
            away = False
            for t in range(stop):
                if not inside[t]:
                    away = True
                elif away:
                    retests.append(idx[m0 + t])
                    away = False
                    if len(retests) >= s.max_retests:
                        break
        rows.append([typ, kind, top, bottom, ce, top if bull else bottom, bottom if bull else top,
                     size / a[p3], made_by_disp, idx[p1], idx[p3], p3]
                    + [idx[e] if e >= 0 else pd.NaT for e in ev]
                    + [retests, idx[invalid] if invalid >= 0 else pd.NaT])
    out = pd.DataFrame(rows, columns=ZONE_COLUMNS)
    for col in EVENTS + ["ifvg_invalid_at", "first_candle", "known_at"]:
        out[col] = pd.to_datetime(out[col], utc=True)
    out.index = pd.DatetimeIndex(out["known_at"], name="time")
    return out.sort_index(kind="stable")


def zone_state(z: pd.DataFrame, at: pd.Timestamp) -> pd.DataFrame:
    """Zones known once the candle opening at `at` has closed, with their state at that moment.

    Adds: state ('open' / 'tapped' / 'ce' / 'not_respected' / 'filled' / 'inverted'),
    key_level (usable as key level / booster / entry), target (still a draw on liquidity),
    ifvg_active (an inversion that has not been invalidated), ifvg_retests_so_far.
    Every event after `at` is ignored, so this never looks ahead.
    """
    k = z[z.known_at <= at].copy()
    seen = {e: k[e].notna() & (k[e] <= at) for e in EVENTS + ["ifvg_invalid_at"]}
    names = ["tapped", "ce", "not_respected", "filled", "inverted"]
    state, latest = np.array(["open"] * len(k), dtype=object), np.full(len(k), np.datetime64("NaT"), "datetime64[ns]")
    for e, name in zip(EVENTS, names):       # the latest event wins; on a tie the later stage wins
        t = k[e].where(seen[e]).dt.tz_convert(None).to_numpy("datetime64[ns]")
        newer = ~np.isnat(t) & (np.isnat(latest) | (t >= latest))
        state[newer], latest[newer] = name, t[newer]
    k["state"] = state
    k["key_level"] = ~(seen["not_respected_at"] | seen["filled_at"] | seen["inverted_at"])
    k["target"] = ~(seen["filled_at"] | seen["inverted_at"])
    k["ifvg_active"] = seen["inverted_at"] & ~seen["ifvg_invalid_at"]
    k["ifvg_retests_so_far"] = [sum(t <= at for t in r) for r in k.ifvg_retests]
    return k
