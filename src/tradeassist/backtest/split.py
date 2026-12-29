"""The data split and the pass / fail bar (Phase 4 step 4). Both live in config/settings.yaml under
backtest.split and backtest.bar, fixed on 29 Dec 2026 before any backtest result was seen.

- in_sample: values marked "est." may be tuned here, then frozen.
- out_of_sample: the test. Every out-of-sample run is written to data/backtest/oos_log.csv (when, what was
  run, the result), so the number of looks at the test data is on record: each extra look makes a pass
  less believable.
- walk_forward: the out-of-sample period in three windows, rules frozen throughout.
- excluded: Sep-Dec 2026, already seen while building Phase 3; used by neither.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
OOS_LOG = ROOT / "data" / "backtest" / "oos_log.csv"


def _cfg(cfg: dict | None = None) -> dict:
    from ..config import load_settings
    return (cfg if cfg is not None else load_settings())["backtest"]


def period(name: str, cfg: dict | None = None) -> tuple[str, str]:
    """(first month, last month) of 'in_sample', 'out_of_sample' or 'wf1' / 'wf2' / 'wf3'."""
    sp = _cfg(cfg)["split"]
    if name.startswith("wf"):
        a, b = sp["walk_forward"][int(name[2:]) - 1]
        return a, b
    a, b = sp[name]
    return a, b


def in_period(t: pd.Timestamp, first: str, last: str) -> bool:
    return pd.Period(first, "M") <= pd.Period(t.tz_convert(None) if t.tzinfo else t, "M") <= pd.Period(last, "M")


@dataclass
class Check:
    name: str
    value: object
    need: str
    ok: bool


def verdict(trades: list, cfg: dict | None = None) -> list[Check]:
    """The bar applied to out-of-sample trades (taken by the account). All must be ok to pass."""
    from .portfolio import metrics
    bt = _cfg(cfg)
    bar, sp = bt["bar"], bt["split"]
    m = metrics(trades)
    n = m["trades"]
    out = [Check("out-of-sample trades", n, f">= {bar['min_trades']}", n >= bar["min_trades"])]
    if n == 0:
        return out
    pf = m["profit factor"]
    out += [Check("average R per trade (after costs)", m["average R"], f">= {bar['min_expectancy_r']}",
                  m["average R"] >= bar["min_expectancy_r"]),
            Check("profit factor", pf, f">= {bar['min_profit_factor']}", pf is not None and pf >= bar["min_profit_factor"]),
            Check("max drawdown (R)", m["max drawdown R"], f"<= {bar['max_drawdown_r']}",
                  m["max drawdown R"] <= bar["max_drawdown_r"])]
    wins = []
    for i, (a, b) in enumerate(sp["walk_forward"], 1):
        r = sum(t.r for t in trades if in_period(t.filled_at, a, b))
        wins.append(r > 0)
        out.append(Check(f"walk-forward window {i} ({a} to {b}) total R", round(r, 2), "> 0 counts", r > 0))
    k = sum(wins)
    out.append(Check("positive walk-forward windows", k, f">= {bar['min_positive_windows']} of {len(wins)}",
                     k >= bar["min_positive_windows"]))
    if bar.get("no_single_symbol", True):
        by = {}
        for t in trades:
            by[t.symbol] = by.get(t.symbol, 0.0) + t.r
        best = max(by, key=by.get)
        rest = sum(v for s, v in by.items() if s != best)
        out.append(Check(f"total R without the best symbol ({best})", round(rest, 2), "> 0", rest > 0))
    return out


def passed(checks: list[Check]) -> bool:
    return all(c.ok for c in checks)


def log_oos_look(what: str, checks: list[Check]) -> None:
    """Record one look at the out-of-sample data."""
    OOS_LOG.parent.mkdir(parents=True, exist_ok=True)
    new = not OOS_LOG.exists()
    with OOS_LOG.open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["when", "what was run", "passed", "checks"])
        w.writerow([pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%d %H:%M"), what, passed(checks),
                    "; ".join(f"{c.name}={c.value}" for c in checks)])


def looks() -> int:
    if not OOS_LOG.exists():
        return 0
    with OOS_LOG.open(encoding="utf-8") as f:
        return max(0, sum(1 for _ in f) - 1)
