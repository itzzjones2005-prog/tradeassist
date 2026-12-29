"""CRT setups (model M1: C2 closures and C3 closures; model M1b: AMD), graded and starred.
Phase 3 step 3; spec 1.5-1.8, 7.2, 7.3, 7.7, 7.10, 7.11, 8.3, 8.4.

Every formation from `primitives.crt` becomes a `Signal` (without an entry yet: entries, stops and the
2R check are step 5; the filters are step 6):

Bias (step 2) at the moment the formation is known:
* in the bias direction, bias "full alignment" / "weekly neutral"  -> a setup
* in the bias direction, bias "weekly against"                      -> alert with entries (your call)
* against D1 (incl. an H4 pullback CRT), or with H4 against D1      -> counter-trend alert
* "no context" (D1 neutral), "waiting for H4", or the D1 direction while H4 has broken against it
  -> skipped (no setup)

Grade (1.7 C):  B = valid CRT with protected swing and no timeframe conflict;
                A = B + a lower-timeframe CISD in time (8.4; late or missing = stays B);
                A+ = A + SMT divergence + full W1 -> D1 -> H4 alignment.
50% hold (1.7 E): when the next candle closes on the wrong side of the formation candle's 50%, the grade
drops one level at that close (`downgrade_at`), unless lower-TF structure is intact (no opposing CISD
since the confirmation). The grade on the signal is what was known when it was sent.

Stars (1.7 F, never change the grade; at most one per kind):
  C2 past C1's 50% · key level at the sweep (FVG / IFVG / OB family / breaker / S&D / S/R on the structure
  TF, known before C2 opened) · psychological level (within 0.1 x ATR) · RSI at the sweep (≤30 / ≥70 or
  divergence over 30 confirmation candles) and MFI agreeing (≤20 / ≥80 or the same divergence) · PSP ·
  killzone (7.11, at the confirmation) · 7-hour profile in the setup's direction (New York, 7.10; against
  an active profile = alert only) · time-level open (8.3, the confirmation price vs the midnight open,
  indices also the 08:30 open) · AMD: manipulation beyond the day's open.
  OTE, projection band, candle EQ and the displacement FVG need the entry: step 5. SOT: step 5 too.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ..data.timeframes import Timeframe
from ..primitives import blocks as blk
from ..primitives import crt as crtm
from ..primitives import fvg as fvgm
from ..primitives import sd as sdm
from ..primitives import sessions as ses
from ..primitives import sr as srm
from ..primitives.indicators import atr as _atr
from ..primitives.indicators import mfi as _mfi
from ..primitives.indicators import rsi as _rsi
from ..primitives.liquidity import daily_context, near_round
from ..primitives.structure import cisd as find_cisd
from . import bias as biasm
from . import plan as planm
from .signal import EngineSettings, Grade, Signal

CONFIRM_TF = {"D1": "H1", "H4": "M15", "H1": "M5"}       # 1.7 A / 7.12 pairs used for the CISD
SIDE = {1: "bull", -1: "bear"}


@dataclass
class Inputs:
    """Everything one symbol needs. `stf` = the structure timeframe of the formations."""
    symbol: str
    stf: str
    df: pd.DataFrame                    # structure TF candles
    ltf: pd.DataFrame                   # confirmation TF candles
    w1: pd.DataFrame
    d1: pd.DataFrame
    h4: pd.DataFrame
    h1: pd.DataFrame
    partners: dict[str, pd.DataFrame] = field(default_factory=dict)

    @classmethod
    def load(cls, store, symbol: str, stf: str, start: pd.Timestamp, end: pd.Timestamp) -> "Inputs":
        tf = Timeframe.parse(stf)
        warm = pd.Timedelta(minutes=tf.minutes * 400)
        get = lambda name, back: store.load(symbol, Timeframe.parse(name), start=start - back, end=end)
        ltf_name = CONFIRM_TF.get(tf.value, tf.value)
        parts = {}
        for name, _ in crtm.PARTNERS.get(symbol.upper(), []):
            try:
                parts[name] = store.load(name, tf, start=start - warm, end=end)
            except Exception:
                pass
        return cls(symbol, tf.value, get(tf.value, warm), get(ltf_name, pd.Timedelta(days=10)),
                   get("W1", pd.Timedelta(days=900)), get("D1", pd.Timedelta(days=250)),
                   get("H4", pd.Timedelta(days=60)), get("H1", pd.Timedelta(days=20)), parts)


# ---- stars --------------------------------------------------------------------------------------
BLOCK_NAMES = {"ob": "order block", "breaker": "breaker", "mitigation": "mitigation block",
               "propulsion": "propulsion block"}


def _key_level(zs: dict, d: int, c2_time: pd.Timestamp, wick_lo: float, wick_hi: float) -> str:
    """The first PD array on the structure TF, known before C2 opened, that C2's sweep wick traded into."""
    before = c2_time - pd.Timedelta(seconds=1)
    hit = lambda top, bot: (bot <= wick_hi) & (top >= wick_lo)
    f = fvgm.zone_state(zs["fvg"], before) if len(zs["fvg"]) else None
    if f is not None and len(f):
        side = np.where(f.ifvg_active, np.where(f.kind == "bull", -1, 1), np.where(f.kind == "bull", 1, -1))
        ok = (f.key_level | f.ifvg_active) & (side == d) & hit(f.top, f.bottom)
        if ok.any():
            r = f[ok].iloc[-1]
            return {"fvg": "FVG", "vi": "volume imbalance", "gap": "opening gap"}.get(r.type, r.type) \
                if not r.ifvg_active else "IFVG"
    b = blk.block_state(zs["blocks"], before) if len(zs["blocks"]) else None
    if b is not None and len(b):
        ok = b.tradable & (b.kind == SIDE[d]) & hit(b.top, b.bottom)
        if ok.any():
            r = b[ok].iloc[-1]
            return BLOCK_NAMES.get(r.type, r.type) + (" (unicorn)" if r.unicorn else "")
    s = sdm.sd_state(zs["sd"], before) if len(zs["sd"]) else None
    if s is not None and len(s):
        ok = s.tradable & (s.kind == ("demand" if d == 1 else "supply")) & hit(s.top, s.bottom)
        if ok.any():
            return "demand zone" if d == 1 else "supply zone"
    r_ = srm.sr_state(zs["sr"], before) if len(zs["sr"]) else None
    if r_ is not None and len(r_):
        ok = (r_.role_now == ("support" if d == 1 else "resistance")) & hit(r_.top, r_.bottom)
        if ok.any():
            return "support" if d == 1 else "resistance"
    return ""


def _rsi_mfi(ltf: pd.DataFrame, rsi: pd.Series, mfi: pd.Series, d: int, start, end, lookback=30) -> tuple[str, str]:
    """(RSI reason, MFI reason) at the sweep on the confirmation TF ('' = none)."""
    w = ltf[(ltf.index >= start) & (ltf.index <= end)]
    if w.empty:
        return "", ""
    t = w.low.idxmin() if d == 1 else w.high.idxmax()
    price = w.low.min() if d == 1 else w.high.max()
    prior = ltf[ltf.index < start].iloc[-lookback:]
    out = []
    for ind, (lo, hi) in ((rsi, (30, 70)), (mfi, (20, 80))):
        seg = ind[(ind.index >= start) & (ind.index <= end)]
        name = "RSI" if ind is rsi else "MFI"
        if len(seg) and ((seg.min() <= lo) if d == 1 else (seg.max() >= hi)):
            out.append(f"{name} {'oversold' if d == 1 else 'overbought'} at the sweep")
            continue
        if len(prior):
            pt = prior.low.idxmin() if d == 1 else prior.high.idxmax()
            pp = prior.low.min() if d == 1 else prior.high.max()
            if ((price < pp and ind.get(t, np.nan) > ind.get(pt, np.nan)) if d == 1 else
                    (price > pp and ind.get(t, np.nan) < ind.get(pt, np.nan))):
                out.append(f"{name} divergence at the sweep")
                continue
        out.append("")
    return out[0], out[1]


def time_stars(sym: str, ct: pd.Timestamp, price: float, d: int, profiles: pd.DataFrame,
               opens: pd.DataFrame) -> tuple[list[str], str]:
    """Killzone (7.11), 7-hour profile (7.10) and time-level open (8.3) stars at the confirmation moment
    `ct` and price. Returns (stars, alert reason): a New York setup against an active profile = alert."""
    stars, why = [], ""
    kz = ses.killzones(pd.DatetimeIndex([ct]), sym).killzone.iloc[0]
    if kz:
        stars.append(f"{kz} killzone")
    if len(profiles):
        p = profiles[(profiles.known_at <= ct) & (profiles.known_at + pd.Timedelta(hours=7) > ct)]
        if len(p) and p.direction.iloc[-1] != 0:
            if int(p.direction.iloc[-1]) == d:
                stars.append(f"7-hour profile: {p.profile.iloc[-1]} the same way")
            else:
                why = f"against today's {p.profile.iloc[-1]} profile (New York)"
    o = ses.opens_state(opens, ct)
    for nm in ["midnight open"] + (["08:30 open"] if ses.is_index(sym) else []):
        hit = o[o.kind == nm]
        if len(hit) and ((price < hit.price.iloc[0]) if d == 1 else (price > hit.price.iloc[0])):
            stars.append(f"{'below' if d == 1 else 'above'} the {nm}")
            break
    return stars, why


# ---- the model ----------------------------------------------------------------------------------
def _bias_gate(d: int, b: pd.Series) -> tuple[bool, bool, str]:
    """(keep, alert_only, why) for a setup of direction d under bias row b."""
    st = b.state
    if st in ("no context", "waiting for H4"):
        return False, False, st
    if st == "counter-trend":
        if d == b.direction:
            return True, True, "counter-trend: H4 broke against D1"
        return False, False, "H4 broke against D1: wait for it to realign"
    if d != b.direction:
        return True, True, "counter-trend: against D1" + (" (H4 pullback CRT)" if b.get("h4_pullback_crt") else "")
    if st == "weekly against":
        return True, True, "weekly against D1 and H4: check the entries yourself"
    return True, False, st


def crt_setups(inp: Inputs, start: pd.Timestamp, end: pd.Timestamp,
               settings: EngineSettings = EngineSettings(), plan=True) -> tuple[list[Signal], pd.DataFrame]:
    """CRT and C3-closure setups known between start and end. Returns (signals, table): the table has
    one row per formation with how it was graded, including skipped ones."""
    tf = Timeframe.parse(inp.stf)
    step = pd.Timedelta(minutes=tf.minutes)
    df, ltf, sym = inp.df, inp.ltf, inp.symbol
    z = crtm.crt(df)
    z = z[((z.known_at + step) >= start) & ((z.known_at + step) < end)].reset_index(drop=True)
    if z.empty:
        return [], pd.DataFrame()
    moments = pd.DatetimeIndex(z.known_at + step)
    bz = biasm.htf_bias(moments, inp.w1, inp.d1, inp.h4).reset_index(drop=True)
    sm = crtm.smt(z, df, inp.partners, sym) if inp.partners else pd.DataFrame(
        {"smt": False, "psp": False, "stronger": ""}, index=z.index)
    lc = find_cisd(ltf)
    a14 = _atr(df)
    rsi, mfi = _rsi(ltf.close), _mfi(ltf)
    zs = {"fvg": fvgm.zones(df), "blocks": blk.blocks(df), "sd": sdm.sd_zones(df), "sr": srm.sr_zones(df)}
    P = _context(plan, inp)
    opens = ses.time_opens(ltf, sym)
    profiles = ses.daily_profile(ses.seven_hour(inp.h1), inp.h1) if len(inp.h1) else pd.DataFrame()
    days, _ = daily_context(inp.d1)
    signals, rows = [], []
    for k, r in z.iterrows():
        d, t = int(r.direction), moments[k]
        b = bz.iloc[k]
        keep, alert, why = _bias_gate(d, b)
        base = {"known (UTC)": t, "formation": r.formation, "side": SIDE[d], "bias": b.state}
        if not keep:
            rows.append({**base, "result": f"skipped: {why}"})
            continue
        conf = crtm.ltf_confirmation(r, ltf, lc, tf.minutes)
        confirmed = pd.notna(conf["cisd_at"])
        grade = Grade.A if confirmed else Grade.B
        smt_ok = bool(sm.at[k, "smt"])
        if grade is Grade.A and smt_ok and b.state == "full alignment" and d == b.direction:
            grade = Grade.A_PLUS
        reasons = [f"{inp.stf} {r.formation} ({SIDE[d]}): swept C1 {'low' if d == 1 else 'high'} "
                   f"{r.c1_low if d == 1 else r.c1_high:g}, protected swing {r.protected:g}",
                   f"bias: {b.state} (W1 {b.w1:+d}, D1 {b.d1:+d}, H4 {b.h4:+d})" + ("" if d == b.direction else ", against this trade")]
        if confirmed:
            reasons.append(f"{ltf_name(inp)} CISD in time at {conf['cisd_at']:%a %d %b %H:%M} (level {conf['level']:g})")
        else:
            reasons.append(f"no {ltf_name(inp)} CISD in time: grade stays B")
        if smt_ok:
            reasons.append("SMT divergence with " + ", ".join(
                n for n, _ in crtm.PARTNERS.get(sym.upper(), []) if sm.get(f"smt_{n}", pd.Series(False)).get(k, False)))
        prev = days[days.index < t.normalize()].tail(1)
        if len(prev) and prev.day_type.iloc[0] != "not tradable":
            reasons.append(f"yesterday: {prev.day_type.iloc[0]} ({SIDE.get(int(prev.day_dir.iloc[0]), '')})")
        stars, warnings = [], []
        if r.formation == "C2 closure" and r.c2_beyond_mid:
            stars.append("C2 closed past C1's 50%")
        c2 = df.loc[r.c2_time]
        wick = (c2.low, min(c2.open, c2.close)) if d == 1 else (max(c2.open, c2.close), c2.high)
        kl = _key_level(zs, d, r.c2_time, *wick)
        if kl:
            stars.append(f"sweep into an {inp.stf} {kl}")
        else:
            warnings.append("no key level")             # 7.2: shown clearly until Phase 4 decides
        tol = 0.1 * a14.get(r.c2_time, np.nan)
        rl = near_round(r.protected, sym, tol) if np.isfinite(tol) else None
        if rl:
            stars.append(f"sweep at a {'major ' if rl[1] else ''}round number {rl[0]:g}")
        sweep_end = conf["cisd_at"] if confirmed else r.c2_time + step
        rs, ms = _rsi_mfi(ltf, rsi, mfi, d, r.c2_time, sweep_end)
        if rs:
            stars.append(rs)
            if ms:
                stars.append(ms + " (agrees)")
        if bool(sm.at[k, "psp"]):
            stars.append("PSP")
        if sm.at[k, "stronger"]:
            reasons.append(f"stronger than {sm.at[k, 'stronger']} (it held its C1 extreme)")
        if confirmed:
            ts, why_t = time_stars(sym, conf["cisd_at"], conf["level"], d, profiles, opens)
            stars += ts
            if why_t and not alert:
                alert, why = True, why_t
        # 50% hold (1.7 E): the next candle after the formation
        downgrade_at, grade_after = pd.NaT, grade
        if r.hold_50 is False or r.hold_50 == False:  # noqa: E712 (None = not known yet)
            last = r.c2_time if r.formation == "C2 closure" else r.c3_time
            nxt = last + step
            if nxt in df.index:
                intact = True
                if confirmed:
                    opp = lc[(lc.direction == -d) & (lc.known_at > conf["cisd_at"]) & (lc.known_at < nxt + step)]
                    intact = opp.empty
                if not intact:
                    downgrade_at, grade_after = nxt + step, grade.down()
        sig = Signal(symbol=sym, side=d, model="CRT" if r.formation == "C2 closure" else "C3 closure",
                     structure_tf=inp.stf, confirm_tf=ltf_name(inp), known_at=t, grade=grade,
                     stop=None, tp1=float(r.tp1), tp2=float(r.tp2), stars=stars, reasons=reasons,
                     warnings=warnings, alert_only=alert, alert_reason=why if alert else "")
        if P is not None and confirmed:
            w = ltf[(ltf.index >= r.c2_time) & (ltf.index < r.c2_time + step)]
            if len(w):
                anchor = w.low.idxmin() if d == 1 else w.high.idxmax()
                last = df.loc[r.c2_time] if r.formation == "C2 closure" else df.loc[r.c3_time]
                ctx = {"anchor_time": anchor, "start_time": conf["cisd_at"], "setup_at": t, "sweep_from": r.c2_time,
                       "proj": conf["proj"], "eq": ((last.high + last.low) / 2,
                                                    "C2's 50%" if r.formation == "C2 closure" else "C3's 50%"),
                       "c3_time": r.c3_time if r.formation == "C2 closure" else r.c3_time, "htf_step": step,
                       "formation": r.formation, "dealing_range": crtm.crt_dealing_range(r, df)}
                if not planm.attach(sig, P, ctx):
                    rows.append({**base, "result": "no signal: the OTE leg never formed (anchor broke first)"})
                    continue
        sig.check(settings)
        signals.append(sig)
        rows.append({**base, **plan_columns(sig), "grade": str(grade), "stars": len(sig.stars), "label": sig.label,
                     "result": ("alert: " + sig.alert_reason) if sig.alert_only else "setup",
                     "LTF CISD": conf["cisd_at"], "SMT": smt_ok, "star list": "; ".join(sig.stars),
                     "warnings": "; ".join(sig.warnings), "grade after 50% check": str(grade_after),
                     "downgraded at": downgrade_at, "protected": r.protected, "TP1": r.tp1, "TP2": r.tp2,
                     "c1_time": r.c1_time, "c2_time": r.c2_time, "direction": d,
                     "TP1 hit": r.tp1_at, "TP2 hit": r.tp2_at, "failed": r.failed_at})
    return signals, pd.DataFrame(rows)


def plan_columns(sig: Signal) -> dict:
    """The trade plan as table columns."""
    p = sig.plan or {}
    return {"signal at": sig.known_at if p else pd.NaT, "entry": sig.entry, "entry type": sig.entry_type,
            "stop": sig.stop, "runner": sig.runner, "RR to TP1": None if sig.rr_tp1 is None else round(sig.rr_tp1, 2),
            "leg from": p.get("leg_from"), "leg to": p.get("leg_to"), "leg anchor": p.get("leg_anchor"),
            "leg extreme": p.get("leg_extreme"), "filled at": p.get("filled_at"), "timing": p.get("timing", ""),
            "time exit": p.get("time_exit"), "fallback RR": p.get("fallback_rr")}


def _context(plan_arg, inp):
    if plan_arg is False or plan_arg is None:
        return None
    return plan_arg if isinstance(plan_arg, planm.PlanContext) else planm.PlanContext.build(inp)


def ltf_name(inp: Inputs) -> str:
    return CONFIRM_TF.get(inp.stf, inp.stf)


def amd_setups(inp: Inputs, start: pd.Timestamp, end: pd.Timestamp,
               settings: EngineSettings = EngineSettings(), plan=True) -> tuple[list[Signal], pd.DataFrame]:
    """AMD (M1b) on the structure TF itself. The displacement close back inside is its confirmation and
    forms the protected swing, so a valid AMD in the bias direction is grade A. No SMT check for a range
    yet, so A+ is not reachable (Phase 4 can add it)."""
    tf = Timeframe.parse(inp.stf)
    step = pd.Timedelta(minutes=tf.minutes)
    df, sym = inp.df, inp.symbol
    am = crtm.amd(df)
    am = am[((am.known_at + step) >= start) & ((am.known_at + step) < end)]
    if am.empty:
        return [], pd.DataFrame()
    moments = pd.DatetimeIndex(am.known_at + step)
    bz = biasm.htf_bias(moments, inp.w1, inp.d1, inp.h4).reset_index(drop=True)
    a14 = _atr(df)
    opens = ses.time_opens(df, sym)
    P = _context(plan, inp)
    signals, rows = [], []
    for k, (_, r) in enumerate(am.iterrows()):
        d, t, b = int(r.direction), moments[k], bz.iloc[k]
        keep, alert, why = _bias_gate(d, b)
        base = {"known (UTC)": t, "formation": "AMD", "side": SIDE[d], "bias": b.state}
        if not keep:
            rows.append({**base, "result": f"skipped: {why}"})
            continue
        stars = []
        if r.beyond_open:
            stars.append("manipulation beyond the day's open")
        tol = 0.1 * a14.get(r.sweep_at, np.nan)
        rl = near_round(r.extreme, sym, tol) if np.isfinite(tol) else None
        if rl:
            stars.append(f"manipulation at a {'major ' if rl[1] else ''}round number {rl[0]:g}")
        kz = ses.killzones(pd.DatetimeIndex([r.known_at]), sym).killzone.iloc[0]
        if kz:
            stars.append(f"{kz} killzone")
        o = ses.opens_state(opens, r.known_at)
        hit = o[o.kind == "midnight open"]
        price = df.close.at[r.known_at]
        if len(hit) and ((price < hit.price.iloc[0]) if d == 1 else (price > hit.price.iloc[0])):
            stars.append(f"{'below' if d == 1 else 'above'} the midnight open")
        reasons = [f"{inp.stf} AMD ({SIDE[d]}): range {r.range_low:g}-{r.range_high:g} from {r.range_start:%a %H:%M}, "
                   f"manipulation to {r.extreme:g}, back inside at {r.known_at:%a %H:%M}",
                   f"bias: {b.state} (W1 {b.w1:+d}, D1 {b.d1:+d}, H4 {b.h4:+d})" + ("" if d == b.direction else ", against this trade")]
        sig = Signal(symbol=sym, side=d, model="AMD", structure_tf=inp.stf, confirm_tf=inp.stf, known_at=t,
                     grade=Grade.A, tp1=float(r.tp1), tp2=float(r.tp2), stars=stars, reasons=reasons,
                     alert_only=alert, alert_reason=why if alert else "")
        if P is not None:
            w = df[(df.index >= r.sweep_at) & (df.index <= r.known_at)]
            ctx = {"anchor_time": w.low.idxmin() if d == 1 else w.high.idxmax(), "start_time": r.known_at,
                   "setup_at": t, "sweep_from": r.sweep_at, "proj": None, "eq": None}
            if not planm.attach(sig, P, ctx):
                rows.append({**base, "result": "no signal: the OTE leg never formed (anchor broke first)"})
                continue
        sig.check(settings)
        signals.append(sig)
        rows.append({**base, **plan_columns(sig), "grade": "A", "stars": len(sig.stars), "label": sig.label,
                     "result": ("alert: " + sig.alert_reason) if sig.alert_only else "setup",
                     "star list": "; ".join(sig.stars), "protected": r.extreme, "TP1": r.tp1, "TP2": r.tp2,
                     "range_start": r.range_start, "range_end": r.range_end, "range_high": r.range_high,
                     "range_low": r.range_low, "sweep_at": r.sweep_at, "back_inside": r.known_at,
                     "direction": d, "TP1 hit": r.tp1_at, "TP2 hit": r.tp2_at, "failed": r.failed_at})
    return signals, pd.DataFrame(rows)
