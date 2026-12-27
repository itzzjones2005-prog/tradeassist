"""Record live spreads, or summarise what has been recorded.

    python -m tradeassist.record_spreads                 # record until stopped (Ctrl+C)
    python -m tradeassist.record_spreads --hours 120     # record for 5 days, then stop
    python -m tradeassist.record_spreads --summary       # live vs history, per symbol

Read-only: it only reads prices. Closed markets are skipped automatically, so it can
be left running over a weekend.
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta, timezone

import pandas as pd

from .config import ROOT, load_settings
from .data.history import HistoryStore
from .data.mt5_connector import MT5Connector, MT5Error
from .data.spreads import SpreadRecorder, SpreadStore, spread_profile
from .data.symbols import SymbolMap

UTC = timezone.utc
WINDOWS = {"London 07-11": range(7, 11), "New York 13-16": range(13, 16), "Rollover 21": range(21, 22)}


def summary(settings, symbols: SymbolMap, store: SpreadStore) -> None:
    hist = HistoryStore(ROOT / settings["history"]["folder"])
    since = pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=180)
    print(f"{'symbol':8}{'window':16}{'live median':>12}{'live p90':>10}{'history median':>16}{'live samples':>14}")
    for sym in symbols.all:
        live = store.load(sym)
        h = hist.load(sym, "M1", start=since)
        lp, hp = spread_profile(live.spread_points if len(live) else pd.Series(dtype=float)), \
            spread_profile(h.spread.astype(float) if len(h) else pd.Series(dtype=float))
        for name, hours in WINDOWS.items():
            def med(p, col="median"):
                sel = p[p.index.isin(hours)]
                return f"{sel[col].median():.0f}" if len(sel) else "-"
            n = int(lp[lp.index.isin(hours)]["samples"].sum()) if len(lp) else 0
            print(f"{sym:8}{name:16}{med(lp):>12}{med(lp, 'p90'):>10}{med(hp):>16}{n:>14,}")
    print("\nSpreads are in points (EURUSD: 10 points = 1 pip). History = MT5's lowest spread per minute.")


def main(argv=None) -> int:
    settings = load_settings()
    symbols = SymbolMap.from_settings(settings)
    cfg = settings["spreads"]
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--hours", type=float, help="stop after this many hours (default: until Ctrl+C)")
    ap.add_argument("--interval", type=float, default=cfg["interval_seconds"])
    ap.add_argument("--summary", action="store_true")
    args = ap.parse_args(argv)
    store = SpreadStore(ROOT / cfg["folder"])
    if args.summary:
        summary(settings, symbols, store)
        return 0

    until = datetime.now(UTC) + timedelta(hours=args.hours) if args.hours else None
    try:
        with MT5Connector(symbols, settings["server_utc_offset_hours"]) as conn:
            info = conn.terminal_info()
            print(f"Connected: {info.server} ({info.account_type}). Recording every {args.interval:g}s"
                  + (f" until {until:%a %d %b %H:%M} UTC." if until else ". Press Ctrl+C to stop."))
            state = {"last": None}

            def status(res):
                line = f"open: {len(res.recorded)}  closed: {', '.join(res.closed) or '-'}" \
                       + (f"  failed: {', '.join(res.failed)}" if res.failed else "")
                if line != state["last"]:
                    print(f"{datetime.now(UTC):%a %H:%M:%S} UTC  {line}", flush=True)
                    state["last"] = line

            rec = SpreadRecorder(conn, store, list(symbols.all))
            n = rec.run(interval_s=args.interval, until=until, on_status=status)
    except KeyboardInterrupt:
        print("\nStopped.")
        return 0
    except MT5Error as e:
        print(f"MT5 error: {e}")
        return 1
    print(f"Done. {n:,} samples saved to {store.folder}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
