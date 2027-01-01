"""Signals over long history (Phase 4 step 2).

The engine is run one calendar month at a time, each month loading its own warm-up history the same way
the live scanner will (Inputs.load: 400 structure candles, 250 days of D1, 900 of W1 ...). Data is loaded
a few days past the month's end so a setup formed on the last day can still get its plan; only setups
formed inside the month are kept. Months run in parallel, and each finished month is saved to
data/backtest/signals/<SYMBOL>_<TF>/<YYYY-MM>.pkl, so a long run can stop and resume, and later steps
reuse the saved signals instead of recomputing them.

    python -m tradeassist.backtest.runner XAUUSD H1 2020-01 2026-12 [--workers 6]
"""
from __future__ import annotations

import argparse
import os
import pickle
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
# TA_HISTORY / TA_SIGNALS switch to another candle store and signals folder (step 7: New York candles)
HISTORY = Path(os.environ.get("TA_HISTORY", ROOT / "data" / "history"))
OUT = Path(os.environ.get("TA_SIGNALS", ROOT / "data" / "backtest" / "signals"))
TAIL = pd.Timedelta(days=5)          # data past the month end, for plans of late setups


def month_path(symbol: str, stf: str, month: pd.Period) -> Path:
    return OUT / f"{symbol}_{stf}" / f"{month}.pkl"


def run_month(symbol: str, stf: str, month: str, history: str | None = None) -> tuple[str, int, float]:
    """Signals for one month, saved to disk. Returns (month, number of signals, seconds)."""
    from ..data.history import HistoryStore
    from ..strategy import crt_model as cm
    from ..strategy import engine

    t = time.time()
    m = pd.Period(month, "M")
    a = m.start_time.tz_localize("UTC")
    b = (m + 1).start_time.tz_localize("UTC")
    store = HistoryStore(Path(history) if history else HISTORY)
    inp = cm.Inputs.load(store, symbol, stf, a, b + TAIL)
    sigs = engine.signals(store, symbol, stf, a, b, inp=inp)
    sigs = [s for s in sigs if a <= s.plan.get("setup_at", s.known_at) < b]
    p = month_path(symbol, stf, m)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_bytes(pickle.dumps(sigs))
    tmp.replace(p)
    return month, len(sigs), time.time() - t


def run(symbol: str, stf: str, first: str, last: str, workers: int = 6, redo: bool = False,
        log=print) -> list:
    """Run every month from `first` to `last` (YYYY-MM) that isn't saved yet; return all signals."""
    months = [str(m) for m in pd.period_range(first, last, freq="M")]
    todo = [m for m in months if redo or not month_path(symbol, stf, pd.Period(m, "M")).exists()]
    if todo:
        log(f"{symbol} {stf}: {len(todo)} of {len(months)} months to run on {workers} workers")
        t0 = time.time()
        with ProcessPoolExecutor(max_workers=workers) as ex:
            futs = {ex.submit(run_month, symbol, stf, m): m for m in todo}
            for k, f in enumerate(as_completed(futs), 1):
                m, n, sec = f.result()
                log(f"  {m}: {n} signals ({sec:.0f} s)  [{k}/{len(todo)}, {time.time() - t0:.0f} s so far]")
    return load(symbol, stf, first, last)


def load(symbol: str, stf: str, first: str, last: str) -> list:
    out = []
    for m in pd.period_range(first, last, freq="M"):
        p = month_path(symbol, stf, m)
        if p.exists():
            out += pickle.loads(p.read_bytes())
    return sorted(out, key=lambda s: s.known_at)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Run the engine month by month and save the signals.")
    ap.add_argument("symbol")
    ap.add_argument("tf")
    ap.add_argument("first", help="first month, YYYY-MM")
    ap.add_argument("last", help="last month, YYYY-MM")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--redo", action="store_true", help="re-run months already saved")
    a = ap.parse_args(argv)
    sigs = run(a.symbol.upper(), a.tf.upper(), a.first, a.last, a.workers, a.redo)
    print(f"{len(sigs)} signals saved under {OUT / (a.symbol.upper() + '_' + a.tf.upper())}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
