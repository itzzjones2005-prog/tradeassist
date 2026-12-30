"""In-sample exploration of the core (Phase 4 step 5 refinement). Not a model change: it measures, for each
entry option, how far each filled setup ran in its favour before the stop, and from that the result of any
fixed target. Run only on in-sample months.

Entry options:
- plan   : the engine's entry (a PD array inside 0.62-0.79, else 0.705), re-anchoring at 0.705
- 0.62 / 0.705 / 0.79 : that OTE level of the leg, ignoring PD arrays; re-anchoring at the same level
- market : at the open of the first minute after the signal (the confirmation close), with slippage
Same stop as the plan (the protected swing). Order lifetime as the simulator: until the leg ends (re-anchored
legs follow), 2 days, or Friday 12:00 NY. An order is void for target k if price reached k R before the fill
(as "price reached TP1 first"). The trade then runs until the stop or 5 days.

For each target k: +k if price reached it before the stop (a stop and the target in the same minute = the stop),
else the stop's result (gaps and slippage included), else the close after 5 days.

    python -m tradeassist.backtest.explore            (all forex and gold, D1 / H4 / H1, in-sample)
"""
from __future__ import annotations

import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from ..strategy.plan import point_size
from . import runner, split
from .portfolio import FOREX, TFS, full_model, in_core
from .simulator import SimSettings, Trade, _friday_noon, order_windows

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "data" / "backtest" / "explore"
MODES = ("plan", "0.62", "0.705", "0.79", "market")
TARGETS = (1.0, 1.5, 2.0, 2.5, 3.0, 4.0)


def _first(mask: np.ndarray, a: int, b: int) -> int:
    """First index in [a, b) where mask is true, else -1."""
    if b <= a:
        return -1
    j = int(np.argmax(mask[a:b]))
    return a + j if mask[a + j] else -1


def arrays(m1: pd.DataFrame, pt: float, spread_floor_pts: float = 0.0) -> dict:
    """The M1 candles as numpy arrays, with the ask side precomputed. spread_floor_pts: the spread is at
    least this many points (to test at today's spreads)."""
    A = {"t": m1.index.as_unit("ns").asi8,
         **{k: m1[col].to_numpy(float) for k, col in (("o", "open"), ("h", "high"), ("l", "low"), ("c", "close"))}}
    A["spr"] = np.maximum(m1.spread.to_numpy(float), spread_floor_pts) * pt
    A["ask_lo"], A["ask_hi"], A["ask_o"] = A["l"] + A["spr"], A["h"] + A["spr"], A["o"] + A["spr"]
    return A


def excursion(sig, A: dict, ltf: pd.DataFrame, mode: str, slip_pts: float,
              max_wait=pd.Timedelta(days=2), max_hold=pd.Timedelta(days=5),
              stop: float | None = None, wins: list | None = None) -> dict | None:
    """A = arrays(); stop = a different stop price (else the plan's); wins = precomputed order windows."""
    d, sl = sig.side, float(sig.stop if stop is None else stop)
    pt = point_size(sig.symbol, float(sig.entry))
    slip = slip_pts * pt
    t = A["t"]
    t0 = sig.known_at
    i0 = int(np.searchsorted(t, t0.value))
    iend = int(np.searchsorted(t, (t0 + max_wait + max_hold).value))
    if i0 >= len(t) - 1:
        return None
    o, h, l, c, sp = A["o"], A["h"], A["l"], A["c"], A["spr"]
    if "ask_lo" in A:
        ask_lo, ask_hi, ask_o = A["ask_lo"], A["ask_hi"], A["ask_o"]
    else:
        ask_lo, ask_hi, ask_o = l + sp, h + sp, o + sp
    # ---- the fill
    if mode == "market":
        f, ent = i0, (o[i0] if d == -1 else ask_o[i0]) + d * slip
    else:
        p = sig.plan or {}
        lvl = 0.705 if mode == "plan" else float(mode)
        wins = list(wins) if wins is not None else order_windows(sig, ltf, level=lvl)
        if mode != "plan":
            ote = p.get("ote") or {}
            if lvl not in ote:
                return None
            wins[0] = (wins[0][0], wins[0][1], float(ote[lvl]), wins[0][3])
        cancel = min(t0 + max_wait, _friday_noon(t0))
        f, ent = -1, None
        for a, b, price, _ in wins:
            if price is None:
                break
            ia = int(np.searchsorted(t, a.value))
            ib = int(np.searchsorted(t, min(b, cancel).value)) if b is not None else int(np.searchsorted(t, cancel.value))
            ia = max(ia, i0)
            mask = (ask_lo[ia:ib] <= price) if d == 1 else (h[ia:ib] >= price)
            if mask.any():
                f, ent = ia + int(np.argmax(mask)), price
                break
            if b is None or b >= cancel:
                break
        if f < 0:
            return None
    risk = (ent - sl) * d
    if risk <= 0:
        return None
    fav = h if d == 1 else -ask_lo                   # where a take-profit limit fills, signed: higher = better
    pre = ((fav[i0:f].max() - ent * d) / risk) if f > i0 else 0.0
    # ---- after the fill
    ih = min(int(np.searchsorted(t, (pd.Timestamp(t[f], tz="UTC") + max_hold).value)), len(t))
    stop_mask = (l[f:ih] <= sl) if d == 1 else (ask_hi[f:ih] >= sl)
    js = f + int(np.argmax(stop_mask)) if stop_mask.any() else -1
    if js >= 0:
        seg = fav[f + 1:js]
        gap = (o[js] < sl) if d == 1 else (ask_o[js] > sl)
        px = (o[js] if d == 1 else ask_o[js]) if gap and js > f else sl
        end_r = (px - d * slip - ent) * d / risk
        stopped = True
    else:
        seg = fav[f + 1:ih]
        last = ih - 1
        end_r = (((c[last]) if d == 1 else (c[last] + sp[last])) - ent) * d / risk
        stopped = False
    mfe = float((seg.max() - ent * d) / risk) if len(seg) else 0.0
    tr = Trade(sig.symbol, sig.model, d, str(sig.grade), len(sig.stars), sig.known_at, ent, sl,
               alert_only=sig.alert_only, structure_tf=sig.structure_tf, alert_reason=sig.alert_reason)
    hit2 = np.flatnonzero(seg >= ent * d + 2 * risk)
    t2 = pd.Timestamp(t[f + 1 + hit2[0]], tz="UTC") if len(hit2) else pd.NaT
    return {"symbol": sig.symbol, "tf": sig.structure_tf, "model": sig.model, "side": d, "signal_at": t0,
            "entry": float(ent), "stop": sl, "stop_at": pd.Timestamp(t[js], tz="UTC") if js >= 0 else pd.NaT,
            "t2r_at": t2,
            "filled_at": pd.Timestamp(t[f], tz="UTC"), "mode": mode, "risk_pts": risk / pt,
            "pre_r": float(pre), "mfe_r": mfe, "stopped": stopped, "end_r": float(end_r),
            "full_model": full_model(tr)}


def result(df: pd.DataFrame, k: float) -> pd.Series:
    """R of each row for a fixed target k (NaN = order void: price reached k first)."""
    r = np.where(df.mfe_r >= k, k, np.minimum(df.end_r, k))
    return pd.Series(np.where(df.pre_r >= k, np.nan, r), index=df.index)


def _run_symbol(symbol: str, first: str, last: str, slip_pts: float) -> pd.DataFrame:
    from ..data.history import HistoryStore
    from ..strategy.crt_model import CONFIRM_TF
    st = HistoryStore(ROOT / "data" / "history")
    a = pd.Period(first, "M").start_time.tz_localize("UTC")
    b = (pd.Period(last, "M") + 1).start_time.tz_localize("UTC") + pd.Timedelta(days=10)
    m1 = st.load(symbol, "M1", start=a, end=b)
    pt = point_size(symbol, float(m1.close.iloc[0]))
    A = arrays(m1, pt)
    rows = []
    for tf in TFS:
        sigs = [s for s in runner.load(symbol, tf, first, last) if in_core(s)]
        ltf = st.load(symbol, CONFIRM_TF.get(tf, tf), start=a - pd.Timedelta(days=30), end=b)
        for s in sigs:
            for mode in MODES:
                x = excursion(s, A, ltf, mode, slip_pts)
                if x:
                    rows.append(x)
    return pd.DataFrame(rows)


def main(argv=None) -> int:
    first, last = split.period("in_sample")
    slip = SimSettings.from_config().slippage_points
    with ProcessPoolExecutor(max_workers=len(FOREX)) as ex:
        dfs = list(ex.map(_run_symbol, FOREX, [first] * 4, [last] * 4, [slip] * 4))
    df = pd.concat(dfs, ignore_index=True)
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_pickle(OUT / "core_in_sample.pkl")
    print(table(df).to_string())
    return 0


def table(df: pd.DataFrame, by: str = "mode") -> pd.DataFrame:
    rows = []
    for key, g in df.groupby(by, sort=False):
        for k in TARGETS:
            r = result(g, k).dropna()
            if len(r):
                rows.append({by: key, "target R": k, "trades": len(r), "win rate": round(float((r >= k).mean()), 3),
                             "average R": round(float(r.mean()), 3),
                             "profit factor": round(float(r[r > 0].sum() / -r[r < 0].sum()), 2) if (r < 0).any() else None})
    return pd.DataFrame(rows)


if __name__ == "__main__":
    sys.exit(main())


# ---- variant run: divergence required, 0.79 entry, stop options, spread floors (Phase 4 step 5) -------------

STOPS = {"plan": None, "stf 0.1 ATR": 0.1, "stf 0.25 ATR": 0.25, "stf 0.5 ATR": 0.5}
FLOOR_2026 = {"EURUSD": 3, "GBPUSD": 3, "USDJPY": 3, "XAUUSD": 15}     # median 2026 spreads, points


def has_divergence(s) -> bool:
    return any("divergence at the sweep" in x for x in s.stars)


def _atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    pc = df.close.shift()
    tr = pd.concat([df.high - df.low, (df.high - pc).abs(), (df.low - pc).abs()], axis=1).max(axis=1)
    return tr.rolling(n).mean()


def _run_variants(symbol: str, first: str, last: str, slip_pts: float) -> pd.DataFrame:
    from ..data.history import HistoryStore
    from ..strategy.crt_model import CONFIRM_TF
    st = HistoryStore(ROOT / "data" / "history")
    a = pd.Period(first, "M").start_time.tz_localize("UTC")
    b = (pd.Period(last, "M") + 1).start_time.tz_localize("UTC") + pd.Timedelta(days=10)
    m1 = st.load(symbol, "M1", start=a, end=b)
    pt = point_size(symbol, float(m1.close.iloc[0]))
    AS = {"data": arrays(m1, pt), "2026 spreads": arrays(m1, pt, FLOOR_2026.get(symbol, 0))}
    rows = []
    for tf in TFS:
        sigs = [s for s in runner.load(symbol, tf, first, last) if in_core(s) and has_divergence(s)]
        ltf = st.load(symbol, CONFIRM_TF.get(tf, tf), start=a - pd.Timedelta(days=30), end=b)
        stf = st.load(symbol, tf, start=a - pd.Timedelta(days=60), end=b)
        atr = _atr(stf)
        step = stf.index[1] - stf.index[0]
        for s in sigs:
            wins = order_windows(s, ltf, level=0.79)
            closed = atr[atr.index + step <= s.known_at]           # structure candles closed by the signal
            if closed.empty or pd.isna(closed.iloc[-1]):
                continue
            anchor = float((s.plan or {}).get("leg_anchor", s.stop))
            for sname, k in STOPS.items():
                stop = None if k is None else anchor - s.side * k * float(closed.iloc[-1])
                for spname, A in AS.items():
                    x = excursion(s, A, ltf, "0.79", slip_pts, stop=stop, wins=wins)
                    if x:
                        x.update(stop_rule=sname, spreads=spname, late=(s.plan or {}).get("timing") == "late")
                        rows.append(x)
    return pd.DataFrame(rows)


def variants(first: str, last: str) -> pd.DataFrame:
    slip = SimSettings.from_config().slippage_points
    with ProcessPoolExecutor(max_workers=len(FOREX)) as ex:
        dfs = list(ex.map(_run_variants, FOREX, [first] * 4, [last] * 4, [slip] * 4))
    return pd.concat(dfs, ignore_index=True)
