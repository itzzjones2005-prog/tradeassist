"""Trade simulator (Phase 4 step 1; spec 4.1-4.3, 7.13, 8.6 Y25).

One planned signal in, one trade out, walked minute by minute on M1 candles (bid prices; the ask is bid +
the candle's spread). Nothing after the moment being simulated is used.

**Entry.** A limit at the plan's entry from the signal time. A buy limit fills when the ask trades down
to it (low + spread <= entry); a sell limit when the bid trades up to it. The order is cancelled when the
OTE leg ends (anchor broken, or a new extreme before the zone), at Friday 12:00 New York (5.3: no new
entries), at the time exit, or after `max_wait` with no fill. If price reaches TP1 first, the order is
cancelled too (the move went without us).

**Exits** (4.3), on the part of the position still open:
- stop: a buy's stop triggers when the bid trades to it, a sell's when the ask does, filled at the stop
  minus slippage (or at the candle's open if it gapped through);
- 50% at TP1 and the stop to breakeven (or breakeven at 1R, an option); 30% at TP2 and the stop to TP1;
  the last 20% at the runner;
- with no runner: 50 / 50 at TP1 / TP2; with no TP2 either: everything at TP1 (est.);
- CRT runner rule by candle 4 (1.7 D): after TP2, when the candle after the expansion candle closes back
  past the expansion candle's 50% against the trade, the runner is closed at that close;
- CRT time exit (8.6 Y25): everything still open is closed at the end of the expansion candle, or at the
  end of the one after it when the expansion candle closes in its outer 25% (est.);
- anything still open after `max_hold` is closed at market.

**Same-candle rule** (conservative): a candle that touches both the stop and a target counts as the
stop; on the candle that fills the entry, the stop can trigger but no target can.

**Costs.** The spread is paid through the bid / ask fills. Slippage (est., in points) on every stop and
market fill; commission (in price units per round turn; 0 on Deriv, confirmed 29 Dec from the MT5 history) taken
off the result. Results are in R: 1R = entry to stop as planned.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ..strategy.plan import point_size
from ..strategy.signal import Signal

NY = "America/New_York"


@dataclass
class SimSettings:
    partials: tuple = (0.5, 0.3, 0.2)        # TP1 / TP2 / runner (4.3); (0.5, 0.5) = 50 / 50
    breakeven: str = "tp1"                    # "tp1", "1R" or "none"
    stop_to_tp1_at_tp2: bool = True
    c4_rule: bool = True
    time_exit: bool = True                    # CRT models only
    targets: str = "plan"                     # "plan", or "2R" = one fixed target at 2R (core test)
    slippage_points: float = 0.0              # est.; on stop and market fills
    commission: float = 0.0                   # price units per round turn (est.)
    max_wait: pd.Timedelta = pd.Timedelta(days=2)
    max_hold: pd.Timedelta = pd.Timedelta(days=5)


@dataclass
class Trade:
    symbol: str
    model: str
    side: int
    grade: str
    stars: int
    signal_at: pd.Timestamp
    entry: float
    stop: float
    status: str = ""                 # filled / not filled: <why>
    filled_at: pd.Timestamp = pd.NaT
    exit_at: pd.Timestamp = pd.NaT
    r: float = 0.0                   # net result in R after costs
    r_gross: float = 0.0
    exits: list = field(default_factory=list)   # (time, portion, price, why)
    alert_only: bool = False

    def to_dict(self) -> dict:
        return {"symbol": self.symbol, "model": self.model, "side": "buy" if self.side == 1 else "sell",
                "grade": self.grade, "stars": self.stars, "signal_at": self.signal_at, "filled_at": self.filled_at,
                "exit_at": self.exit_at, "status": self.status, "entry": self.entry, "stop": self.stop,
                "r": round(self.r, 4), "r_gross": round(self.r_gross, 4), "alert_only": self.alert_only,
                "exits": "; ".join(f"{t:%d %b %H:%M} {p:.0%} @ {x:g} ({w})" for t, p, x, w in self.exits)}


def _friday_noon(t: pd.Timestamp) -> pd.Timestamp:
    """The next Friday 12:00 New York at or after t."""
    ny = t.tz_convert(NY)
    days = (4 - ny.weekday()) % 7
    f = (ny + pd.Timedelta(days=days)).normalize() + pd.Timedelta(hours=12)
    if f <= ny:
        f += pd.Timedelta(days=7)
    return f.tz_convert("UTC")


def simulate(sig: Signal, m1: pd.DataFrame, stf: pd.DataFrame | None = None,
             s: SimSettings = SimSettings()) -> Trade:
    """Simulate one planned signal on M1 candles `m1` (must cover the signal time onwards). `stf` = the
    structure-TF candles, needed for the CRT runner rule and time exit."""
    d, e, sl = sig.side, float(sig.entry), float(sig.stop)
    risk = (e - sl) * d
    p = sig.plan or {}
    tr = Trade(sig.symbol, sig.model, d, str(sig.grade), len(sig.stars), sig.known_at, e, sl,
               alert_only=sig.alert_only)
    if risk <= 0:
        tr.status = "not filled: bad plan"
        return tr
    pt = point_size(sig.symbol, e)
    slip = s.slippage_points * pt
    # targets and portions
    if s.targets == "2R":
        legs = [(e + d * 2 * risk, 1.0, "2R")]
    else:
        t1, t2, run = sig.tp1, sig.tp2, sig.runner
        if t1 is None:
            tr.status = "not filled: no target"
            return tr
        if t2 is None:
            legs = [(t1, 1.0, "TP1")]
        elif run is None or len(s.partials) < 3:
            legs = [(t1, 0.5, "TP1"), (t2, 0.5, "TP2")]
        else:
            a, b, c = s.partials
            legs = [(t1, a, "TP1"), (t2, b, "TP2"), (run, c, "runner")]
    # CRT timing: the expansion candle (C3 for a C2 closure, C4 for a C3 closure)
    exp, htf = p.get("exp_time"), p.get("htf_step")
    crt = exp is not None and htf is not None and stf is not None and sig.model in ("CRT", "C3 closure")
    exp_end = exp + htf if crt else None
    exit_deadline, next_checked = None, False
    # order lifetime
    t0 = sig.known_at
    cancel_at = min(t0 + s.max_wait, _friday_noon(t0))
    leg_end = p.get("leg_ended")
    if leg_end is not None and pd.notna(leg_end):
        cancel_at = min(cancel_at, leg_end)
    if crt and s.time_exit:
        cancel_at = min(cancel_at, exp_end)
    bars = m1[(m1.index >= t0) & (m1.index < t0 + s.max_wait + s.max_hold)]
    if bars.empty:
        tr.status = "not filled: no data"
        return tr
    o, h, l, c = (bars[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    spr = bars.spread.to_numpy(float) * pt if "spread" in bars else np.zeros(len(bars))
    idx = bars.index
    one_min = pd.Timedelta(minutes=1)

    open_part, stop, gross, done = 1.0, sl, 0.0, 0
    filled = None
    be_done = False

    def close(k, frac, price, why):
        nonlocal open_part, gross
        gross += frac * (price - e) * d / risk
        open_part -= frac
        tr.exits.append((idx[k] + one_min, frac, round(price, 10), why))

    for k in range(len(bars)):
        t = idx[k]
        ask_lo, ask_hi, ask_o = l[k] + spr[k], h[k] + spr[k], o[k] + spr[k]
        if filled is None:
            if t >= cancel_at:
                tr.status = "not filled: order cancelled (" + (
                    "leg ended" if leg_end is not None and pd.notna(leg_end) and t >= leg_end else
                    "time exit" if crt and s.time_exit and t >= exp_end else
                    "Friday 12:00 NY" if t >= _friday_noon(t0) else "no fill in time") + ")"
                return tr
            first_tp = legs[0][0]
            if (h[k] >= first_tp) if d == 1 else (ask_lo <= first_tp):
                if not ((ask_lo <= e) if d == 1 else (h[k] >= e)):
                    tr.status = "not filled: price reached TP1 first"
                    return tr
            if (ask_lo <= e) if d == 1 else (h[k] >= e):
                filled = k
                tr.filled_at = t
                # the stop can trigger on the fill candle
                if (l[k] <= stop) if d == 1 else (ask_hi >= stop):
                    close(k, open_part, stop - d * slip, "stop")
                    break
            continue
        # --- open trade ---
        # time-based exits on the structure TF (checked at the start of each structure candle)
        if crt:
            if exit_deadline is None and t >= exp_end:
                r_ = stf.loc[exp] if exp in stf.index else None
                strong = False
                if r_ is not None:
                    rng = r_.high - r_.low
                    strong = rng > 0 and ((r_.close >= r_.high - 0.25 * rng) if d == 1 else (r_.close <= r_.low + 0.25 * rng))
                exit_deadline = exp_end + (htf if strong else pd.Timedelta(0))
            if s.c4_rule and not next_checked and t >= exp_end + htf and done >= 2 and open_part > 1e-9:
                next_checked = True
                nxt, ex = exp + htf, stf.loc[exp] if exp in stf.index else None
                if nxt in stf.index and ex is not None:
                    mid = (ex.high + ex.low) / 2
                    cl = stf.loc[nxt].close
                    if (cl < mid) if d == 1 else (cl > mid):
                        close(k - 1, open_part, (cl if d == 1 else cl + spr[k]) - d * slip, "candle 4 rule")
                        break
            if s.time_exit and exit_deadline is not None and t >= exit_deadline:
                px = (o[k] if d == 1 else ask_o) - d * slip
                close(k, open_part, px, "time exit")
                break
        if t >= tr.filled_at + s.max_hold:
            close(k, open_part, (o[k] if d == 1 else ask_o) - d * slip, "max hold")
            break
        # stop first (conservative)
        if (l[k] <= stop) if d == 1 else (ask_hi >= stop):
            gap = (o[k] < stop) if d == 1 else (ask_o > stop)
            px = (o[k] if d == 1 else ask_o) if gap else stop
            close(k, open_part, px - d * slip, "stop" if stop == sl else "stop at breakeven" if stop == e else "stop at TP1")
            break
        # breakeven at 1R
        if s.breakeven == "1R" and not be_done and ((h[k] >= e + risk) if d == 1 else (ask_lo <= e - risk)):
            stop, be_done = e, True
        # targets in order
        while done < len(legs):
            tp, frac, name = legs[done]
            if not ((h[k] >= tp) if d == 1 else (ask_lo <= tp)):
                break
            close(k, min(frac, open_part), tp, name)
            done += 1
            if name == "TP1" and s.breakeven == "tp1":
                stop, be_done = e, True
            if name == "TP2" and s.stop_to_tp1_at_tp2:
                stop = legs[0][0]
        if open_part <= 1e-9:
            break
    else:
        if filled is None:
            tr.status = "not filled: no fill in time"
            return tr
        close(len(bars) - 1, open_part, c[-1], "end of data")
    tr.status = "filled"
    tr.exit_at = tr.exits[-1][0]
    tr.r_gross = gross
    tr.r = gross - s.commission / risk
    return tr
