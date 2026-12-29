"""Portfolio run and metrics (Phase 4 step 3; spec 5.4).

1. Every saved signal (not alerts) of the chosen markets and structure timeframes is simulated on M1
   (simulator.py), each on its own.
2. The filled trades are then taken in the order they filled, as one account:
   - the 5.4 limits: at most 3 new trades a day, no new trade after 2 losses in a row that day, and the
     -2% daily / -5% weekly loss caps (1% risk per trade, from config);
   - one open trade per symbol at a time (est.): a fill on a symbol that is already in a trade is skipped,
     so the same move found on H4 and on H1 isn't taken twice.
   Days and weeks are New York days. A skipped trade counts as an order cancelled before it filled.
3. Metrics on the trades taken: number of trades, win rate, average R (= expectancy per trade), profit
   factor, total R, maximum drawdown in R, longest losing streak, average hold; and the same per symbol,
   structure timeframe, model, grade, session, side and year.

    python -m tradeassist.backtest.portfolio 2026-09 2026-12 [--markets EURUSD:H4,XAUUSD:H1] [--name test]
"""
from __future__ import annotations

import argparse
import html
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from ..strategy.filters import Limits
from . import runner
from ..strategy.crt_model import CONFIRM_TF
from .simulator import SimSettings, Trade, simulate

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / "data" / "backtest" / "reports"
NY = "America/New_York"
FOREX = ("EURUSD", "GBPUSD", "USDJPY", "XAUUSD")
INDICES = ("US30", "NAS100")
TFS = ("D1", "H4", "H1")
INDEX_START = "2024-04"          # index data starts 22 Jan 2024; months before April lack warm-up


def all_markets() -> list[tuple[str, str]]:
    return [(s, tf) for s in FOREX + INDICES for tf in TFS]


@dataclass
class PortfolioSettings:
    risk_pct: float = 1.0
    one_per_symbol: bool = True
    limits: bool = True


# ---- simulation -------------------------------------------------------------------------------

def in_core(s) -> bool:
    """The core test (step 5) takes every setup with an entry, alerts included (no filter, bias, grade, star or
    TP1 rule), but not a duplicate of the same setup."""
    return s.entry is not None and not s.alert_reason.startswith("duplicate of")


def full_model(t: Trade) -> str:
    """What the full model would have done with this trade: 'signal', or the kind of alert."""
    if not t.alert_only:
        return "signal (full model takes it)"
    r = t.alert_reason
    for k, name in (("counter-trend", "alert: counter-trend"), ("weekly against", "alert: weekly against"),
                    ("TP1 is", "alert: TP1 under 2R"), ("no target", "alert: no target"),
                    ("continuation blocked", "alert: continuation blocked"), ("reversal profile", "alert: reversal profile"),
                    ("in discount", "alert: wrong dealing-range half"), ("in premium", "alert: wrong dealing-range half"),
                    ("Asia", "alert: Asia rule"), ("Friday", "alert: Friday afternoon"), ("holiday", "alert: bank holiday"),
                    ("news", "alert: news"), ("grade", "alert: grade"), ("bias line", "alert: bias line")):
        if k in r:
            return name
    return "alert: other"


def _simulate_symbol(symbol: str, tfs: list[str], first: str, last: str, sim: SimSettings,
                     core: bool = False) -> list[Trade]:
    from ..data.history import HistoryStore
    store = HistoryStore(ROOT / "data" / "history")
    a = pd.Period(first, "M").start_time.tz_localize("UTC")
    b = (pd.Period(last, "M") + 1).start_time.tz_localize("UTC")
    m1 = store.load(symbol, "M1", start=a, end=b + pd.Timedelta(days=10))
    out = []
    for tf in tfs:
        sigs = [s for s in runner.load(symbol, tf, first, last)
                if (in_core(s) if core else (not s.alert_only and s.entry is not None))]
        if not sigs:
            continue
        stf = store.load(symbol, tf, start=a - pd.Timedelta(days=30), end=b + pd.Timedelta(days=10))
        ltf = store.load(symbol, CONFIRM_TF.get(tf, tf), start=a - pd.Timedelta(days=30), end=b + pd.Timedelta(days=10))
        out += [simulate(s, m1, stf, sim, ltf) for s in sigs]
    return out


def simulate_all(markets: list[tuple[str, str]], first: str, last: str, sim: SimSettings = SimSettings(),
                 workers: int = 6, core: bool = False) -> list[Trade]:
    by_sym: dict[str, list[str]] = {}
    for s, tf in markets:
        by_sym.setdefault(s, []).append(tf)
    out = []
    with ProcessPoolExecutor(max_workers=min(workers, len(by_sym))) as ex:
        futs = [ex.submit(_simulate_symbol, s, tfs, max(first, INDEX_START) if s in INDICES else first, last, sim, core)
                for s, tfs in by_sym.items()
                if s not in INDICES or pd.Period(last, "M") >= pd.Period(INDEX_START, "M")]
        for f in futs:
            out += f.result()
    return out


# ---- the account ------------------------------------------------------------------------------

def apply_portfolio(trades: list[Trade], ps: PortfolioSettings = PortfolioSettings()) -> tuple[list[Trade], list[tuple[Trade, str]]]:
    """Take filled trades in fill order under the limits. Returns (taken, [(skipped, why)])."""
    filled = sorted([t for t in trades if t.status == "filled"], key=lambda t: (t.filled_at, t.signal_at))
    L = Limits()
    open_: list[Trade] = []
    taken, skipped = [], []
    for t in filled:
        for o in sorted([o for o in open_ if o.exit_at <= t.filled_at], key=lambda o: o.exit_at):
            L.closed(o.exit_at, o.r * ps.risk_pct)
            open_.remove(o)
        if ps.one_per_symbol and any(o.symbol == t.symbol for o in open_):
            skipped.append((t, f"already in a trade on {t.symbol}"))
            continue
        why = L.blocked(t.filled_at) if ps.limits else ""
        if why:
            skipped.append((t, why))
            continue
        L.opened(t.filled_at)
        open_.append(t)
        taken.append(t)
    return taken, skipped


# ---- metrics ----------------------------------------------------------------------------------

def session(t: pd.Timestamp) -> str:
    ny = t.tz_convert(NY)
    m = ny.hour * 60 + ny.minute
    if m >= 20 * 60 or m < 2 * 60:
        return "Asia"
    if m < 7 * 60:
        return "London"
    if m < 12 * 60:
        return "New York AM"
    return "New York PM"


def metrics(trades: list[Trade]) -> dict:
    if not trades:
        return {"trades": 0}
    tr = sorted(trades, key=lambda t: t.exit_at)
    r = np.array([t.r for t in tr])
    wins, losses = r[r > 0], r[r < 0]
    eq = np.cumsum(r)
    dd = float((np.maximum.accumulate(np.concatenate([[0.0], eq])) - np.concatenate([[0.0], eq])).max())
    streak = best = 0
    for x in r:
        streak = streak + 1 if x < 0 else 0
        best = max(best, streak)
    hold = pd.Series([t.exit_at - t.filled_at for t in tr])
    return {"trades": len(r), "win rate": round(float((r > 0).mean()), 3), "average R": round(float(r.mean()), 3),
            "total R": round(float(r.sum()), 2),
            "profit factor": round(float(wins.sum() / -losses.sum()), 2) if len(losses) and losses.sum() < 0 else None,
            "max drawdown R": round(dd, 2), "longest losing streak": best,
            "average win R": round(float(wins.mean()), 2) if len(wins) else None,
            "average loss R": round(float(losses.mean()), 2) if len(losses) else None,
            "average hold": str(hold.mean().round("min")) if len(hold) else ""}


GROUPS = {"symbol": lambda t: t.symbol, "structure TF": lambda t: t.structure_tf, "model": lambda t: t.model,
          "grade": lambda t: t.grade, "session": lambda t: session(t.filled_at),
          "side": lambda t: "buy" if t.side == 1 else "sell", "year": lambda t: str(t.filled_at.year),
          "full model": full_model}


def breakdown(trades: list[Trade], key: str) -> pd.DataFrame:
    f = GROUPS[key]
    groups: dict = {}
    for t in trades:
        groups.setdefault(f(t), []).append(t)
    rows = [{key: g, **metrics(v)} for g, v in sorted(groups.items())]
    return pd.DataFrame(rows)


# ---- report -----------------------------------------------------------------------------------

def _table(df: pd.DataFrame) -> str:
    if df.empty:
        return "<p>none</p>"
    head = "".join(f"<th>{html.escape(str(c))}</th>" for c in df.columns)
    body = "".join("<tr>" + "".join(f"<td>{html.escape('' if v is None or (isinstance(v, float) and np.isnan(v)) else str(v))}</td>"
                                    for v in r) + "</tr>" for r in df.itertuples(index=False))
    return f"<table><tr>{head}</tr>{body}</table>"


def report(name: str, taken: list[Trade], skipped: list, all_trades: list[Trade], notes: str = "") -> Path:
    from ..viz import _library
    REPORTS.mkdir(parents=True, exist_ok=True)
    m = metrics(taken)
    status = pd.Series([t.status.split(" (")[0] for t in all_trades]).value_counts()
    why = pd.Series([w.split(" on ")[0] for _, w in skipped]).value_counts() if skipped else pd.Series(dtype=int)
    tr = sorted(taken, key=lambda t: t.exit_at)
    eq, total, seen = [], 0.0, set()
    for t in tr:
        total += t.r
        ts = int(t.exit_at.timestamp())
        while ts in seen:
            ts += 1
        seen.add(ts)
        eq.append({"time": ts, "value": round(total, 3)})
    log = pd.DataFrame([t.to_dict() for t in sorted(all_trades, key=lambda t: t.signal_at)])
    log.to_csv(REPORTS / f"{name}_trades.csv", index=False)
    parts = [f"<h2>Summary</h2>{_table(pd.DataFrame([m]))}",
             f"<h2>What happened to the signals</h2>{_table(status.rename_axis('result').reset_index(name='signals'))}",
             f"<h2>Fills skipped by the account rules</h2>{_table(why.rename_axis('reason').reset_index(name='trades'))}"]
    parts += [f"<h2>By {k}</h2>{_table(breakdown(taken, k))}" for k in GROUPS]
    page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Backtest: {html.escape(name)}</title>
<style> body {{ font-family: system-ui, sans-serif; margin: 16px; background:#fafafa; color:#222 }}
 h1 {{ font-size: 18px }} h2 {{ font-size: 15px; margin: 18px 0 4px }} .sub {{ color:#555; font-size:13px; max-width: 980px; line-height:1.45 }}
 table {{ border-collapse: collapse; font-size: 12px }} td, th {{ border:1px solid #ddd; padding:3px 8px; text-align:right }}
 th {{ background:#f0f0f0 }} #eq {{ height: 360px; border:1px solid #ddd; background:#fff; margin-top:6px }}</style></head><body>
<h1>Backtest: {html.escape(name)}</h1><div class="sub">{notes} Results in R (1R = the planned risk); costs included
(spread, slippage; Deriv charges no commission). The full trade log is in {html.escape(name)}_trades.csv next to this page.
Charts by TradingView Lightweight Charts.</div>
<h2>Equity curve (cumulative R, trades taken)</h2><div id="eq"></div>
{''.join(parts)}
<script>{_library()}</script><script>
const c = LightweightCharts.createChart(document.getElementById('eq'), {{ layout: {{ background: {{ color:'#fff' }}, textColor:'#333' }},
  grid: {{ vertLines: {{ color:'#f2f2f2' }}, horzLines: {{ color:'#f2f2f2' }} }}, timeScale: {{ timeVisible: true }} }});
c.addLineSeries({{ color: '#1e88e5', lineWidth: 2 }}).setData({json.dumps(eq)});
c.timeScale().fitContent();
</script></body></html>"""
    path = REPORTS / f"{name}.html"
    path.write_text(page, encoding="utf-8")
    return path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Simulate saved signals as one account and write a report.")
    ap.add_argument("first", nargs="?", default="", help="first month, or leave out and use --period")
    ap.add_argument("last", nargs="?", default="")
    ap.add_argument("--period", default="", help="in_sample, out_of_sample, wf1, wf2 or wf3 (from config)")
    ap.add_argument("--markets", default="", help="e.g. EURUSD:H4,XAUUSD:H1 (default: every market and TF)")
    ap.add_argument("--name", default="")
    ap.add_argument("--core", action="store_true", help="the core test: every setup, no filters, fixed 2R target")
    a = ap.parse_args(argv)
    from . import split
    if a.period:
        a.first, a.last = split.period(a.period)
    if not a.first or not a.last:
        ap.error("give FIRST LAST or --period")
    oos_a, oos_b = split.period("out_of_sample")
    touches_oos = pd.Period(a.first, "M") <= pd.Period(oos_b, "M") and pd.Period(a.last, "M") >= pd.Period(oos_a, "M")
    mk = [tuple(x.split(":")) for x in a.markets.split(",") if x] or all_markets()
    from ..config import load_settings
    cfg = load_settings()
    sim = SimSettings.from_config(cfg, targets="2R", time_exit=False) if a.core else SimSettings.from_config(cfg)
    trades = simulate_all(mk, a.first, a.last, sim, core=a.core)
    taken, skipped = apply_portfolio(trades, PortfolioSettings(risk_pct=float(cfg["risk"]["risk_per_trade_pct"])))
    name = a.name or f"run_{a.period or a.first + '_' + a.last}"
    notes = (("<b>Core test</b>: every setup the engine finds (alerts included: no filter, bias, grade, star or "
              "TP1 rule; duplicates removed), its own entry and protected-swing stop, one fixed target at 2R, no "
              "time exit; the account rules (5.4 limits, one trade per symbol) still apply. ") if a.core else "") + \
        f"Markets: {', '.join(f'{s} {t}' for s, t in mk)}; {a.first} to {a.last}."
    if a.period == "out_of_sample":
        checks = split.verdict(taken, cfg)
        split.log_oos_look(name, checks)
        notes += (f" <b>Out-of-sample test: {'PASS' if split.passed(checks) else 'FAIL'}</b> (look number "
                  f"{split.looks()} at the test data). " + "; ".join(
                      f"{c.name} {c.value} (need {c.need}) {'ok' if c.ok else 'NO'}" for c in checks) + ".")
        for c in checks:
            print(f"  {'ok ' if c.ok else 'NO '} {c.name}: {c.value} (need {c.need})")
    elif touches_oos:
        split.log_oos_look(f"{name} (part of the out-of-sample period: {a.first} to {a.last})", [])
        notes += f" Note: this run uses out-of-sample months; it is logged (look number {split.looks()})."
    print(report(name, taken, skipped, trades, notes))
    print(metrics(taken))
    return 0


if __name__ == "__main__":
    sys.exit(main())
