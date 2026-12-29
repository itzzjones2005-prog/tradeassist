"""Trade plans: entry, stop, targets, runner and the 2R check (Phase 3 step 5; spec 1.9, 3.3, 4.1, 4.2,
7.4, 7.6, 8.4, 8.6).

For every graded setup:

1. **OTE leg** (7.4) on the confirmation TF: from the protected swing's wick (the sweep low for buys) to
   the extreme of the confirmation move, tracked from the CISD candle; fixed once a candle closes back
   beyond the low of the candle that made the extreme. No leg (the anchor broke first) = no signal.
2. **Signal timing** (8.4 Y37, est.): the signal fires when the leg is fixed (the retrace has started and
   the protected swing is in place), or when the setup is known if that is later.
3. **Entry** (3.3): a limit at a PD array of the confirmation move inside 0.62-0.79 (its FVG / VI / gap at
   the first of start, CE or fill in the zone, else an order block's mean threshold), else at 0.705.
   The confirmation-close entry (the CISD candle's close) is recorded as the fallback with its RR.
4. **Stop** (4.1): beyond the protected swing by 0.1 x ATR(14) of the confirmation TF, plus the spread on
   sells (spread points x point size, est.).
5. **Targets** (4.2): CRT / C3 closure / AMD keep theirs (step 3). S/R and S&D: TP1 = the nearest untaken
   draw on liquidity or opposing zone edge beyond the entry, TP2 = the next one.
   **Runner**: the next untaken DOL beyond TP2, else the -2 projection (-1 for a large leg, 7.6).
6. **2R** (1.9, 8.4): TP1 under 2R from the entry = alert only (the Signal gate).

Stars that need the entry: OTE confluence (a PD array in the zone), candle EQ (C2's 50% for a C2
closure, C3's for a C3 closure, inside the OTE zone), displacement FVG (the confirmation move left one),
projection band (TP2 or the runner within 0.1 x ATR of the -2 / -2.5 band; -1 for a large leg), ADR reach
(TP2 within one 5-day ADR of today's low / high), the sweep took a higher-order level (PDH / PDL, PWH /
PWL, PMH / PML, a session high / low, EQH / EQL), SOT (the last 3 pushes into the sweep each shorter).
No untaken level beyond the entry on the bias side = one star off (1.9).

Recorded for review and the Phase 4 backtest (never used by the signal itself): whether and when the
entry filled, early / late entry (8.6 Y24) and the CRT time exit (Y25: end of the expansion candle, or the
one after it when it closes in its outer 25%, est.).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ..primitives import blocks as blk
from ..primitives import crt as crtm
from ..primitives import fvg as fvgm
from ..primitives import sd as sdm
from ..primitives import sessions as ses
from ..primitives import sr as srm
from ..primitives.indicators import atr as _atr
from ..primitives.liquidity import daily_context, equal_levels, liquidity_state, period_levels, session_levels
from ..primitives.swings import fractals
from .signal import Signal

OTE_ZONE = (0.62, 0.79)
STOP_BUFFER_ATR = 0.1
BAND_TOL_ATR = 0.1
FORMAL_LEVELS = ("PDH", "PDL", "PWH", "PWL", "PMH", "PML", "EQH", "EQL")


def point_size(symbol: str, price: float) -> float:
    """Size of one broker point (est.: Deriv quotes forex in 5 digits, JPY pairs 3, gold 2, silver 3,
    indices 2)."""
    s = symbol.upper()
    if s.endswith("JPY"):
        return 0.001
    if s in ("XAUUSD",) or s in ses.INDICES or s == "DXY":
        return 0.01
    if s == "XAGUSD":
        return 0.001
    return 0.00001 if price < 20 else 0.01


@dataclass
class PlanContext:
    symbol: str
    ltf: pd.DataFrame
    stf: pd.DataFrame
    lstep: pd.Timedelta
    ltf_atr: pd.Series
    stf_atr: pd.Series
    ltf_fvg: pd.DataFrame
    ltf_blocks: pd.DataFrame | None
    levels: pd.DataFrame
    stf_sd: pd.DataFrame
    stf_sr: pd.DataFrame
    days: pd.DataFrame
    stf_fr: pd.DataFrame
    _zcache: dict = field(default_factory=dict)

    def zone_state(self, kind: str, at: pd.Timestamp) -> pd.DataFrame:
        """S&D / S-R zone states at a structure candle, computed once per candle."""
        k = (kind, at)
        if k not in self._zcache:
            self._zcache[k] = sdm.sd_state(self.stf_sd, at) if kind == "sd" else srm.sr_state(self.stf_sr, at)
        return self._zcache[k]

    @classmethod
    def build(cls, inp, with_blocks: bool = True) -> "PlanContext":
        ltf, stf = inp.ltf, inp.df
        lstep = ltf.index[1] - ltf.index[0] if len(ltf) > 1 else pd.Timedelta(minutes=1)
        lv = [period_levels(ltf, inp.d1, inp.w1), equal_levels(stf)]
        if lstep < pd.Timedelta(days=1):
            lv.append(session_levels(ltf))
        levels = pd.concat([x for x in lv if len(x)], ignore_index=False) if any(len(x) for x in lv) else pd.DataFrame()
        days, _ = daily_context(inp.d1) if len(inp.d1) else (pd.DataFrame(), None)
        return cls(inp.symbol, ltf, stf, lstep, _atr(ltf), _atr(stf), fvgm.zones(ltf),
                   blk.blocks(ltf) if with_blocks else None, levels,
                   sdm.sd_zones(stf).reset_index(drop=True), srm.sr_zones(stf).reset_index(drop=True),
                   days, fractals(stf))


def _pos(index: pd.DatetimeIndex, t: pd.Timestamp) -> int:
    """Position of the candle containing moment t (the last one opening at or before it)."""
    return int(index.searchsorted(t, side="right")) - 1


def _pd_array(P: PlanContext, d: int, since: pd.Timestamp, at: pd.Timestamp, lo: float, hi: float) -> tuple[float, str] | None:
    """The first PD array of the confirmation move (formed from `since`, known by `at`) with a price in [lo, hi]."""
    f = P.ltf_fvg
    if len(f):
        k = f[(f.first_candle >= since) & (f.known_at < at) & (f.kind == ("bull" if d == 1 else "bear"))]
        for r in k.itertuples():
            for name, price in (("start", r.start_price), ("CE", r.ce), ("fill", r.fill_price)):
                if lo <= price <= hi:
                    kind = {"fvg": "FVG", "vi": "volume imbalance", "gap": "opening gap"}.get(r.type, r.type)
                    return float(price), f"{kind} {name}"
    b = P.ltf_blocks
    if b is not None and len(b):
        k = b[(b.candle_time >= since) & (b.known_at < at) & (b.kind == ("bull" if d == 1 else "bear"))]
        for r in k.itertuples():
            if lo <= r.mid <= hi:
                return float(r.mid), f"{r.type} mean threshold"
    return None


def _targets_beyond(P: PlanContext, d: int, price: float, at: pd.Timestamp) -> list[tuple[float, str]]:
    """Untaken DOL levels and opposing zone near edges beyond `price` in direction d, known at `at`,
    nearest first."""
    out = []
    if len(P.levels):
        lv = liquidity_state(P.levels, at)
        lv = lv[lv.untaken & (lv.side == ("high" if d == 1 else "low"))]
        lv = lv[(lv.price > price) if d == 1 else (lv.price < price)]
        out += [(float(r.price), r.kind) for r in lv.itertuples()]
    zpos = _pos(P.stf.index, at - pd.Timedelta(seconds=1))
    if zpos >= 0:
        zat = P.stf.index[zpos]
        if len(P.stf_sd):
            s = P.zone_state("sd", zat)
            s = s[s.tradable & (s.kind == ("supply" if d == 1 else "demand"))]
            edge = s.bottom if d == 1 else s.top
            out += [(float(e), "supply zone" if d == 1 else "demand zone")
                    for e in edge[(edge > price) if d == 1 else (edge < price)]]
        if len(P.stf_sr):
            s = P.zone_state("sr", zat)
            s = s[s.role_now == ("resistance" if d == 1 else "support")]
            edge = s.bottom if d == 1 else s.top
            out += [(float(e), "resistance" if d == 1 else "support")
                    for e in edge[(edge > price) if d == 1 else (edge < price)]]
    out.sort(key=lambda x: abs(x[0] - price))
    return out


def _sot(P: PlanContext, d: int, before: pd.Timestamp) -> bool:
    """Shortening of the thrust (1.7 F 4): the last 3 pushes into the sweep, on the structure TF, each
    extended less than the one before (buys: 4 falling swing lows, each step down smaller)."""
    fr = P.stf_fr[(P.stf_fr.kind == ("low" if d == 1 else "high")) & (P.stf_fr.known_at < before)]
    p = fr.price.to_numpy(float)[-4:]
    if len(p) < 4:
        return False
    steps = (p[:-1] - p[1:]) if d == 1 else (p[1:] - p[:-1])
    return bool((steps > 0).all() and steps[0] > steps[1] > steps[2])


def attach(sig: Signal, P: PlanContext, ctx: dict) -> bool:
    """Fill sig's entry, stop, targets and plan; add the entry stars. Returns False when no leg formed
    (no signal). ctx: anchor_time, start_time (the CISD candle), setup_at, sweep_from, proj (dict or None),
    and for CRT: c1/c2/c3 times, htf step, formation."""
    ltf, d = P.ltf, sig.side
    ap, sp = _pos(ltf.index, ctx["anchor_time"]), _pos(ltf.index, ctx["start_time"])
    if ap < 0 or sp < ap:
        return False
    leg = ses.ote_leg(ltf, ap, d, start_pos=max(sp, ap + 1))
    if leg is None:
        return False
    signal_at = max(ctx["setup_at"], leg["fixed_at"] + P.lstep)
    lv = leg["levels"]
    lo, hi = sorted((lv[OTE_ZONE[0]], lv[OTE_ZONE[1]]))
    pa = _pd_array(P, d, ctx["start_time"], signal_at, lo, hi)
    entry, etype = (pa[0], f"OTE at the {pa[1]}") if pa else (lv[0.705], "OTE 0.705")
    atr_l = float(P.ltf_atr.iloc[max(_pos(ltf.index, signal_at - P.lstep), 0)])
    spread = 0.0
    if d == -1 and "spread" in ltf:
        spread = float(ltf.spread.iloc[max(_pos(ltf.index, signal_at - P.lstep), 0)]) * point_size(P.symbol, entry)
    stop = leg["anchor"] - d * (STOP_BUFFER_ATR * atr_l + spread)
    if (entry - stop) * d <= 0:
        return False
    # targets
    beyond = _targets_beyond(P, d, entry, signal_at)
    if sig.tp1 is None:
        if not beyond:
            sig.warnings.append("no target beyond the entry")
            if not sig.alert_only:                     # no TP1 = the 2R check can't pass
                sig.alert_only, sig.alert_reason = True, "no target beyond the entry (2R can't be checked)"
        else:
            sig.tp1 = beyond[0][0]
            sig.reasons.append(f"TP1 = {beyond[0][1]} {beyond[0][0]:g}")
            if len(beyond) > 1:
                sig.tp2 = beyond[1][0]
                sig.reasons.append(f"TP2 = {beyond[1][1]} {beyond[1][0]:g}")
    runner, runner_why = None, ""
    ref = sig.tp2 if sig.tp2 is not None else sig.tp1
    if ref is not None:
        past = [x for x in beyond if ((x[0] > ref) if d == 1 else (x[0] < ref))]
        past = [x for x in past if abs(x[0] - ref) > 1e-12]
        if past:
            runner, runner_why = past[0][0], past[0][1]
    proj, large = ctx.get("proj"), False
    if proj:
        day = P.days[P.days.index <= signal_at.normalize()].tail(1) if len(P.days) else pd.DataFrame()
        if len(day) and np.isfinite(day.atr.iloc[0]):
            large = crtm.large_leg(proj, float(day.open.iloc[0]), float(day.atr.iloc[0]))
        if runner is None:
            runner, runner_why = proj[-1.0 if large else -2.0], f"projection {'-1 (large leg)' if large else '-2'}"
    sig.entry, sig.entry_type, sig.stop, sig.runner = float(entry), etype, float(stop), \
        (None if runner is None else float(runner))
    sig.known_at = signal_at
    # stars that need the entry
    stars = sig.stars
    if pa:
        stars.append(f"OTE confluence: {pa[1]} in the 0.62-0.79 zone")
    if ctx.get("eq") is not None and lo <= ctx["eq"][0] <= hi:
        stars.append(f"candle EQ: {ctx['eq'][1]} inside the OTE zone")
    f = P.ltf_fvg
    if len(f) and ((f.first_candle >= ctx["anchor_time"]) & (f.known_at < signal_at)
                   & (f.kind == ("bull" if d == 1 else "bear"))).any():
        stars.append("the confirmation move left an FVG")
    if proj:
        a_s = float(P.stf_atr.iloc[max(_pos(P.stf.index, signal_at) - 1, 0)])
        keys = (-1.0,) if large else (-2.0, -2.5)
        band = (min(proj[k] for k in keys) - BAND_TOL_ATR * a_s, max(proj[k] for k in keys) + BAND_TOL_ATR * a_s)
        for name, x in (("TP2", sig.tp2), ("runner", None if "projection" in runner_why else runner)):
            if x is not None and band[0] <= x <= band[1]:
                stars.append(f"{name} in the projection band")
                break
    if len(P.days) and sig.tp2 is not None:
        day = P.days[P.days.index <= signal_at.normalize()].tail(1)
        if len(day) and np.isfinite(day.adr.iloc[0]):
            today = ltf[(ltf.index >= signal_at.normalize()) & (ltf.index < signal_at)]
            if len(today):
                base = today.low.min() if d == 1 else today.high.max()
                if abs(sig.tp2 - base) <= float(day.adr.iloc[0]):
                    stars.append("TP2 within today's ADR")
                else:
                    sig.warnings.append("target outside ADR")
    if len(P.levels):
        sw_from = ctx["sweep_from"]
        lvst = liquidity_state(P.levels, sw_from - pd.Timedelta(seconds=1))
        side = "low" if d == 1 else "high"
        took = lvst[lvst.untaken & (lvst.side == side) & lvst.kind.str.split().str[0].isin(
            FORMAL_LEVELS + ("asia", "london", "ny", "new"))]
        took = took[(took.price > leg["anchor"]) if d == 1 else (took.price < leg["anchor"])]
        took = took[(took.taken_at >= sw_from) & (took.taken_at < signal_at)]
        if len(took):
            stars.append(f"the sweep took {took.kind.iloc[0]} {took.price.iloc[0]:g}")
    if _sot(P, d, ctx["sweep_from"] + pd.Timedelta(minutes=1)):
        stars.append("shortening of the thrust into the sweep")
    if not beyond:
        if stars:
            stars.pop()
        sig.warnings.append("no untaken liquidity beyond the entry: one star off")
    # fallback and review-only facts
    cpos = sp
    close_entry = float(ltf.close.iloc[cpos])
    rr_close = ((sig.tp1 - close_entry) * d / ((close_entry - stop) * d)) if sig.tp1 is not None and (close_entry - stop) * d > 0 else None
    after = ltf[ltf.index >= signal_at]
    fill = after.index[(after.low <= entry) if d == 1 else (after.high >= entry)]
    filled_at = fill[0] if len(fill) else pd.NaT
    if pd.notna(leg["ended_at"]) and pd.notna(filled_at) and filled_at > leg["ended_at"]:
        filled_at = pd.NaT
    plan = {"setup_at": ctx["setup_at"], "leg_anchor": leg["anchor"], "leg_extreme": leg["extreme"],
            "leg_from": leg["anchor_time"], "leg_to": leg["extreme_time"], "leg_fixed": leg["fixed_at"],
            "ote": {k: float(v) for k, v in lv.items()}, "fallback_entry": close_entry, "fallback_rr": rr_close,
            "filled_at": filled_at, "leg_ended": leg["ended_at"], "leg_end_reason": leg["end_reason"],
            "runner_why": runner_why, "large_leg": large, "cisd_at": ctx["start_time"],
            "sweep_from": ctx["sweep_from"], "dealing_range": ctx.get("dealing_range")}
    if "c3_time" in ctx and ctx.get("htf_step") is not None:
        exp = ctx["c3_time"] if ctx.get("formation") == "C2 closure" else ctx["c3_time"] + ctx["htf_step"]
        htf = ctx["htf_step"]
        plan["exp_time"], plan["htf_step"] = exp, htf       # the expansion candle, for the simulator
        if pd.notna(filled_at):
            plan["timing"] = crtm.entry_timing(filled_at, exp, int(htf.total_seconds() // 60))
        df = P.stf
        if exp in df.index:
            r = df.loc[exp]
            rng = r.high - r.low
            strong = rng > 0 and ((r.close >= r.high - 0.25 * rng) if d == 1 else (r.close <= r.low + 0.25 * rng))
            plan["time_exit"] = exp + (2 * htf if strong else htf)
    sig.plan = plan
    if rr_close is not None:
        sig.reasons.append(f"fallback: confirmation close {close_entry:g} ({rr_close:.1f}R to TP1)")
    return True
