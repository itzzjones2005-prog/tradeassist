"""Higher-timeframe bias (Phase 3 step 2; spec 1.1-1.4, 1.6, 7.8, 7.9).

Per timeframe (W1, D1, H4), after each candle closes:
1. The most recent **active CRT** sets the direction (active = known, not failed, TP2 not reached).
2. Otherwise the last **BOS / CHoCH** sets it, while it still holds: a body close back beyond the
   swing the break came from (its origin) cancels it.
3. Otherwise the timeframe is **neutral** (0).

H4 exception (your call 2026-12-29): an H4 CRT against D1 flips H4 only once an H4 BOS / CHoCH in
its direction holds. Until then H4 keeps D1's direction and the CRT is a pullback
(`h4_pullback_crt`), which step 3 turns into a counter-trend alert.

Combining them (D1 is the primary bias, H4 refines it, W1 is context):

| state            | when                                   | setups                                   |
|------------------|----------------------------------------|------------------------------------------|
| full alignment   | W1 = D1 = H4                            | signals; needed for A+                   |
| weekly neutral   | W1 neutral, D1 = H4                     | signals, normal grading                  |
| weekly against   | W1 against D1 = H4                      | alert with entries (your call 2026-12-29) |
| waiting for H4   | D1 clear, H4 neutral                    | none (wait for H4 to realign)            |
| counter-trend    | H4 against D1                           | H4-direction setups: alert only          |
| no context       | D1 neutral                              | symbol skipped                           |

No lookahead: a timeframe's value is used only once its candle has closed (`bias_at`).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..data.timeframes import Timeframe
from ..primitives import crt as crtm
from ..primitives.structure import market_structure

STATES = ("full alignment", "weekly neutral", "weekly against", "waiting for H4", "counter-trend", "no context")
SIGNAL_STATES = ("full alignment", "weekly neutral")       # normal signals
ALERT_STATES = ("weekly against", "counter-trend")         # alerts only


def tf_direction(df: pd.DataFrame, tf: str | Timeframe) -> pd.DataFrame:
    """One row per candle of `df`: the direction known once that candle closed. Columns: direction,
    source ('CRT C2 closure', 'CRT C3 closure', 'BOS', 'CHoCH' or ''), since (when that source became
    known), level (the CRT's protected swing, or the price that cancels the break), known_at (close)."""
    tf = Timeframe.parse(tf)
    n, idx = len(df), df.index
    c = df.close.to_numpy(float)
    z = crtm.crt(df).reset_index(drop=True)
    pos_of = lambda t: n if pd.isna(t) else int(idx.get_indexer([t])[0])
    # each CRT is active from its known candle until the candle that hit TP2 or failed (exclusive of later)
    crt_iv = [(int(r.known_pos), min(pos_of(r.tp2_at), pos_of(r.failed_at)), int(r.direction),
               f"CRT {r.formation}", r.known_at, float(r.protected)) for r in z.itertuples()]
    ms = market_structure(df)
    sw = ms.swings
    brk = []
    for r in ms.breaks.itertuples():
        if pd.isna(r.origin_time):
            continue
        kind = "low" if r.direction > 0 else "high"
        o = sw[(sw.index == r.origin_time) & (sw.kind == kind)]
        if not len(o):
            continue
        lvl = float(o.price.iloc[0])
        kp = int(r.known_pos)
        later = (c[kp + 1:] < lvl) if r.direction > 0 else (c[kp + 1:] > lvl)
        k = np.flatnonzero(later)
        brk.append((kp, kp + 1 + int(k[0]) if len(k) else n, int(r.direction), r.kind, r.known_at, lvl))

    dirs, srcs, since, lvls = np.zeros(n, int), [""] * n, [pd.NaT] * n, np.full(n, np.nan)
    crt_dir, st_dir, st_src, st_since = np.zeros(n, int), np.zeros(n, int), [""] * n, [pd.NaT] * n
    for i in range(n):
        # active CRT known by candle i's close; the most recent one wins
        cb = None
        for iv in crt_iv:
            if iv[0] <= i and i < iv[1] and (cb is None or iv[0] >= cb[0]):
                cb = iv
        # the latest break known by i, if it still holds at i
        known_b = [b for b in brk if b[0] <= i]
        sb = known_b[-1] if known_b and i < known_b[-1][1] else None
        if cb is not None:
            crt_dir[i] = cb[2]
        if sb is not None:
            st_dir[i], st_src[i], st_since[i] = sb[2], sb[3], sb[4]
        best = cb if cb is not None else sb
        if best is not None:
            dirs[i], srcs[i], since[i], lvls[i] = best[2], best[3], best[4], best[5]
    step = pd.Timedelta(minutes=tf.minutes)
    out = pd.DataFrame({"direction": dirs, "source": srcs,
                        "since": pd.to_datetime(pd.Series(since, dtype="object"), utc=True).to_numpy(),
                        "level": lvls}, index=idx)
    out["since"] = pd.to_datetime(out.since, utc=True)
    out["crt_dir"], out["structure_dir"], out["structure_source"] = crt_dir, st_dir, st_src
    out["structure_since"] = pd.to_datetime(pd.Series(st_since, dtype="object"), utc=True).to_numpy()
    out["known_at"] = idx + step
    return out


def bias_at(tfd: pd.DataFrame, at: pd.DatetimeIndex) -> pd.DataFrame:
    """The row of `tf_direction` known at each moment in `at` (its candle had closed by then)."""
    left = pd.DataFrame({"at": at}).sort_values("at")
    right = tfd.reset_index(drop=True).sort_values("known_at")
    m = pd.merge_asof(left, right, left_on="at", right_on="known_at", direction="backward")
    m.index = pd.DatetimeIndex(m.pop("at"))
    for col in ("direction", "crt_dir", "structure_dir"):
        m[col] = m[col].fillna(0).astype(int)
    m["structure_source"] = m.structure_source.fillna("")
    m["source"] = m.source.fillna("")
    return m.reindex(at)


def combine(w: int, d: int, h: int) -> tuple[str, int]:
    """(state, direction): the direction is the side signals may be taken on (0 = none)."""
    if d == 0:
        return "no context", 0
    if h == 0:
        return "waiting for H4", 0
    if h != d:
        return "counter-trend", h
    if w == d:
        return "full alignment", d
    if w == 0:
        return "weekly neutral", d
    return "weekly against", d


def htf_bias(at: pd.DatetimeIndex, w1: pd.DataFrame, d1: pd.DataFrame, h4: pd.DataFrame) -> pd.DataFrame:
    """Bias at each moment in `at`. Columns: w1 / d1 / h4 (direction), w1_source ... , state,
    direction, alert_only, aligned (W1 = D1 = H4, the A+ requirement)."""
    parts, raw = {}, {}
    for name, df, tf in (("w1", w1, "W1"), ("d1", d1, "D1"), ("h4", h4, "H4")):
        b = raw[name] = bias_at(tf_direction(df, tf), at)
        parts[name], parts[name + "_source"], parts[name + "_since"] = b.direction, b.source, b.since
    out = pd.DataFrame(parts, index=at)
    # H4 rule (your call 2026-12-29): an H4 CRT against D1 flips H4 only once an H4 BOS / CHoCH in its
    # direction holds; until then H4 keeps D1's direction and the CRT is a pullback (counter-trend alert).
    h = raw["h4"]
    against = (h.crt_dir != 0) & (h.crt_dir == -out.d1) & (out.d1 != 0)
    confirmed = h.structure_dir == h.crt_dir
    pull = against & ~confirmed
    out["h4_pullback_crt"] = pull
    out.loc[pull, "h4"] = out.d1[pull]
    out.loc[pull, "h4_source"] = np.where(h.structure_dir[pull] == out.d1[pull],
                                          h.structure_source[pull] + " (CRT against D1 not confirmed)",
                                          "D1 (CRT against D1 not confirmed)")
    out.loc[pull, "h4_since"] = h.structure_since[pull]
    st = [combine(w, d, h) for w, d, h in zip(out.w1, out.d1, out.h4)]
    out["state"] = [s for s, _ in st]
    out["direction"] = [x for _, x in st]
    out["alert_only"] = out.state.isin(ALERT_STATES)
    out["aligned"] = out.state == "full alignment"
    return out
