"""S/R (model M2) and S&D (model M3) setups. Phase 3 step 4; spec 1.12, 2.1, 2.2, 3.2.

A setup = a lower-timeframe CISD in the zone's direction whose run went into a live zone of the zone
timeframe: support / demand for buys, resistance / supply for sells. The zone must have existed before
that run started, and must still be valid when the CISD closes (S/R: not broken or removed; S&D: not
broken, 1st or 2nd test). The run's extreme may poke past the zone's outer edge by up to one zone
height (a sweep of it); further than that, it isn't a reaction at that zone.

* One setup per visit: after a setup, the same zone gives another only once a zone-TF candle has
  traded fully clear of it on the reaction side (price left and came back).
* When an S&D zone and an S/R zone both fit, the setup is M3 (S&D) and the S/R level is listed in the
  reasons.
* Bias gate as for CRT (step 3): setup, alert or skipped.
* Grade (3.2): the CISD is the required confirmation, so a setup is **A**; **A+** with swing SMT (our run
  took the last confirmed swing before it, or the zone's outer edge, while a partner failed to take its
  own matching swing over the same candles) and full W1-D1-H4 alignment. A touch without a CISD is not listed (it would be grade B).
* Stars: sweep at the zone (the run went past the outer edge and closed back) · rejection candle in the
  run on the confirmation TF (pin bar: wick ≥ 2 x body and close in the outer third; or engulfing) ·
  RSI / MFI (1.8) · round number at the run's extreme · killzone, 7-hour profile, midnight / 08:30 open.

Targets (nearest DOL or opposing zone), entries and stops are step 5.
Timeframes: S/R on H4 and H1, S&D on D1, H4 and H1 (M15 S&D only refines entries: step 5). Confirmation
pairs as for CRT: D1 -> H1, H4 -> M15, H1 -> M5.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..data.timeframes import Timeframe
from ..primitives import crt as crtm
from ..primitives import sd as sdm
from ..primitives import sessions as ses
from ..primitives import sr as srm
from ..primitives.indicators import atr as _atr
from ..primitives.indicators import mfi as _mfi
from ..primitives.indicators import rsi as _rsi
from ..primitives.liquidity import near_round
from ..primitives.structure import cisd as find_cisd
from ..primitives.swings import fractals
from . import bias as biasm
from . import plan as planm
from .crt_model import SIDE, Inputs, _bias_gate, _context, _rsi_mfi, ltf_name, plan_columns, time_stars
from .signal import EngineSettings, Grade, Signal



def rejection(ltf: pd.DataFrame, d: int, a: pd.Timestamp, b: pd.Timestamp) -> str:
    """A pin bar or an engulfing candle in direction d on the confirmation TF between a and b."""
    w = ltf[(ltf.index >= a) & (ltf.index <= b)]
    o, h, l, c = (w[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    for i in range(len(w)):
        rng, body = h[i] - l[i], abs(c[i] - o[i])
        if rng <= 0:
            continue
        wick = (min(o[i], c[i]) - l[i]) if d == 1 else (h[i] - max(o[i], c[i]))
        outer = (c[i] >= h[i] - rng / 3) if d == 1 else (c[i] <= l[i] + rng / 3)
        if wick >= 2 * body and outer:
            return "pin bar"
        if i and (c[i] > o[i] if d == 1 else c[i] < o[i]) and (c[i - 1] < o[i - 1] if d == 1 else c[i - 1] > o[i - 1]):
            if (c[i] > o[i - 1] and o[i] <= c[i - 1]) if d == 1 else (c[i] < o[i - 1] and o[i] >= c[i - 1]):
                return "engulfing candle"
    return ""


def last_swing(fr, kind: str, before: pd.Timestamp) -> float | None:
    """Price of the last raw 2-candle fractal of `kind` that was confirmed before `before`. `fr` is a
    fractals() frame, or the {kind: (known_at, price)} arrays made by _swing_index (fast path)."""
    if isinstance(fr, dict):
        known, price = fr[kind]
        j = int(np.searchsorted(known, before.asm8 if hasattr(before, "asm8") else before, side="left")) - 1
        return float(price[j]) if j >= 0 else None
    k = fr[(fr.kind == kind) & (fr.known_at < before)]
    return float(k.price.iloc[-1]) if len(k) else None


def _swing_index(df: pd.DataFrame) -> dict:
    """Fractals of `df` as sorted arrays per kind, for fast last_swing lookups."""
    fr = fractals(df, 2, 2)
    out = {}
    for kind in ("high", "low"):
        k = fr[fr.kind == kind].sort_values("known_at", kind="stable")
        out[kind] = (k.known_at.to_numpy(dtype="datetime64[ns]"), k.price.to_numpy(float))
    return out


def smt_run(ltf: pd.DataFrame, parts: dict[str, pd.DataFrame], symbol: str, d: int, run_start: pd.Timestamp,
            end: pd.Timestamp, zone_edge: float | None = None, frs: dict | None = None) -> list[str]:
    """Swing SMT at a zone (your call 2026-12-29). Our run must take real liquidity: the last confirmed
    swing low before the run (high for sells), or the zone's outer edge. A partner diverges when, over
    the same candles, it fails to take its own last confirmed swing on the matching side (the other side
    for an inverse partner such as DXY). `frs` caches fractals per frame name ('' = ours)."""
    frs = {} if frs is None else frs
    def get(name, df):              # computed once per frame (setdefault would rebuild it every call)
        if name not in frs:
            frs[name] = _swing_index(df)
        return frs[name]
    run = ltf[(ltf.index >= run_start) & (ltf.index <= end)]
    if run.empty:
        return []
    side = "low" if d == 1 else "high"
    ours = last_swing(get("", ltf), side, run_start)
    ext = run.low.min() if d == 1 else run.high.max()
    beyond = lambda lvl: lvl is not None and ((ext < lvl) if d == 1 else (ext > lvl))
    if not (beyond(ours) or beyond(zone_edge)):
        return []
    out = []
    for name, inverse in crtm.PARTNERS.get(symbol.upper(), []):
        p = parts.get(name)
        if p is None or p.empty:
            continue
        pr = p[(p.index >= run_start) & (p.index <= end)]
        if pr.empty:
            continue
        pside = side if not inverse else ("high" if side == "low" else "low")
        lvl = last_swing(get(name, p), pside, run_start)
        if lvl is None:
            continue
        took = (pr.low.min() < lvl) if pside == "low" else (pr.high.max() > lvl)
        if not took:
            out.append(name)
    return out


def _load_ltf_partners(store, inp: Inputs, start, end) -> dict[str, pd.DataFrame]:
    out = {}
    tf = Timeframe.parse(ltf_name(inp))
    for name, _ in crtm.PARTNERS.get(inp.symbol.upper(), []):
        try:
            out[name] = store.load(name, tf, start=start - pd.Timedelta(days=10), end=end)
        except Exception:
            pass
    return out


def zone_setups(inp: Inputs, start: pd.Timestamp, end: pd.Timestamp, ltf_partners: dict | None = None,
                settings: EngineSettings = EngineSettings(), models=("S&D", "S/R"), plan=True) -> tuple[list[Signal], pd.DataFrame]:
    """S/R and S&D setups on the zone timeframe `inp.stf`, known between start and end."""
    tf = Timeframe.parse(inp.stf)
    zstep = pd.Timedelta(minutes=tf.minutes)
    df, ltf, sym = inp.df, inp.ltf, inp.symbol
    lstep = ltf.index[1] - ltf.index[0] if len(ltf) > 1 else pd.Timedelta(minutes=1)
    use_sr = "S/R" in models and tf.value in ("H4", "H1")
    use_sd = "S&D" in models and tf.value in ("D1", "H4", "H1")
    srz = srm.sr_zones(df).reset_index(drop=True) if use_sr else pd.DataFrame()
    sdz = sdm.sd_zones(df).reset_index(drop=True) if use_sd else pd.DataFrame()
    cis = find_cisd(ltf)
    cis = cis[((cis.known_at + lstep) >= start) & ((cis.known_at + lstep) < end)]
    if cis.empty:
        return [], pd.DataFrame()
    moments = pd.DatetimeIndex(cis.known_at + lstep)
    bz = biasm.htf_bias(moments, inp.w1, inp.d1, inp.h4).reset_index(drop=True)
    rsi, mfi = _rsi(ltf.close), _mfi(ltf)
    a14 = _atr(ltf)
    opens = ses.time_opens(ltf, sym)
    profiles = ses.daily_profile(ses.seven_hour(inp.h1), inp.h1) if len(inp.h1) else pd.DataFrame()
    zhi, zlo, zidx = df.high.to_numpy(float), df.low.to_numpy(float), df.index
    parts = ltf_partners or {}
    cache: dict = {}
    frs: dict = {}                  # fractals per frame, for the swing SMT
    P = _context(plan, inp)

    def states(at):
        if at not in cache:
            s1 = srm.sr_state(srz, at) if len(srz) else pd.DataFrame()
            s2 = sdm.sd_state(sdz, at) if len(sdz) else pd.DataFrame()
            cache[at] = (s1, s2)
        return cache[at]

    last_setup: dict = {}           # (model, zone row, d) -> moment of the last setup there
    signals, rows = [], []
    for k, c in enumerate(cis.itertuples()):
        d, t = int(c.direction), moments[k]
        zpos = int(zidx.searchsorted(t - zstep, side="right")) - 1     # last zone-TF candle closed by t
        if zpos < 0:
            continue
        at = zidx[zpos]
        s1, s2 = states(at)
        found = []
        if len(s2):
            want = "demand" if d == 1 else "supply"
            m = s2[s2.tradable & (s2.kind == want) & (s2.known_at + zstep <= c.run_start)]
            hgt = m.top - m.bottom
            inside = ((c.extreme <= m.top) & (c.extreme >= m.bottom - hgt)) if d == 1 else \
                     ((c.extreme >= m.bottom) & (c.extreme <= m.top + hgt))
            for zi, zr in m[inside].iterrows():
                found.append(("S&D", zi, zr.top, zr.bottom, f"{tf.value} {zr.pattern} {want} zone "
                              f"({zr.bottom:g}-{zr.top:g}, test {int(zr.tests_so_far) or 1})"))
        if len(s1):
            want = "support" if d == 1 else "resistance"
            m = s1[(s1.role_now == want) & (s1.valid_at + zstep <= c.run_start)]
            hgt = m.top - m.bottom
            inside = ((c.extreme <= m.top) & (c.extreme >= m.bottom - hgt)) if d == 1 else \
                     ((c.extreme >= m.bottom) & (c.extreme <= m.top + hgt))
            for zi, zr in m[inside].iterrows():
                found.append(("S/R", zi, zr.top, zr.bottom, f"{tf.value} {want} {zr.level:g} ({zr.why}"
                              + (", flipped" if zr.flipped else "") + ")"))
        # one setup per visit
        fresh = []
        for f in found:
            key = (f[0], f[1], d)
            prev = last_setup.get(key)
            if prev is not None:
                a_, b_ = zidx.searchsorted(prev), zidx.searchsorted(c.run_start)
                left = (zlo[a_:b_] > f[2]).any() if d == 1 else (zhi[a_:b_] < f[3]).any()
                if not left:
                    continue
            fresh.append(f)
        if not fresh:
            continue
        fresh.sort(key=lambda f: (f[0] != "S&D",))
        model, zi, top, bot, desc = fresh[0]
        for f in fresh:
            last_setup[(f[0], f[1], d)] = t
        b = bz.iloc[k]
        keep, alert, why = _bias_gate(d, b)
        base = {"known (UTC)": t, "model": model, "side": SIDE[d], "bias": b.state, "zone": desc}
        if not keep:
            rows.append({**base, "result": f"skipped: {why}"})
            continue
        smt_with = smt_run(ltf, parts, sym, d, c.run_start, c.known_at, bot if d == 1 else top, frs)
        grade = Grade.A_PLUS if smt_with and b.state == "full alignment" and d == b.direction else Grade.A
        reasons = [f"{model}: {desc}", f"bias: {b.state} (W1 {b.w1:+d}, D1 {b.d1:+d}, H4 {b.h4:+d})" + ("" if d == b.direction else ", against this trade"),
                   f"{ltf_name(inp)} CISD at {c.known_at:%a %d %b %H:%M} (level {c.level:g}, run extreme {c.extreme:g})"]
        reasons += [f"also at {f[4]}" for f in fresh[1:]]
        if smt_with:
            reasons.append("SMT divergence with " + ", ".join(smt_with))
        stars = []
        if (c.extreme < bot) if d == 1 else (c.extreme > top):
            stars.append("sweep at the zone (past its outer edge and back)")
        rj = rejection(ltf, d, c.run_start, c.known_at)
        if rj:
            stars.append(f"{rj} at the zone")
        rs, ms = _rsi_mfi(ltf, rsi, mfi, d, c.run_start, c.known_at)
        if rs:
            stars.append(rs)
            if ms:
                stars.append(ms + " (agrees)")
        tol = 0.1 * a14.get(c.extreme_time, np.nan)
        rl = near_round(c.extreme, sym, tol) if np.isfinite(tol) else None
        if rl:
            stars.append(f"run's extreme at a {'major ' if rl[1] else ''}round number {rl[0]:g}")
        ts, why_t = time_stars(sym, c.known_at, c.level, d, profiles, opens)
        stars += ts
        if why_t and not alert:
            alert, why = True, why_t
        sig = Signal(symbol=sym, side=d, model=model, structure_tf=inp.stf, confirm_tf=ltf_name(inp), known_at=t,
                     grade=grade, stars=stars, reasons=reasons, alert_only=alert, alert_reason=why if alert else "")
        if P is not None:
            zero = ltf.high.at[c.run_start] if d == 1 else ltf.low.at[c.run_start]
            ctx = {"anchor_time": c.extreme_time, "start_time": c.known_at, "setup_at": t, "sweep_from": c.run_start,
                   "proj": crtm.projection_levels(c.extreme, zero), "eq": None}
            if not planm.attach(sig, P, ctx):
                rows.append({**base, "result": "no signal: the OTE leg never formed (anchor broke first)"})
                continue
        sig.check(settings)
        signals.append(sig)
        rows.append({**base, **plan_columns(sig), "grade": str(grade), "stars": len(sig.stars), "label": sig.label,
                     "result": ("alert: " + sig.alert_reason) if sig.alert_only else "setup",
                     "star list": "; ".join(sig.stars), "SMT": ", ".join(smt_with), "zone top": top, "zone bottom": bot,
                     "run start": c.run_start, "extreme": c.extreme, "cisd level": c.level, "direction": d})
    return signals, pd.DataFrame(rows)
