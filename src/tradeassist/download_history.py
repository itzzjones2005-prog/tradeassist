"""Download / update all price history.   Run:  python -m tradeassist.download_history

Safe to re-run any time: complete periods already on disk are skipped.
Options:  --symbols EURUSD XAUUSD   --timeframes M1 H1   --quiet
M5 and M15 are then built from M1 (only when M1 is part of the run).
"""
import argparse
import time
from datetime import datetime, timezone

from .config import ROOT, load_settings
from .data.history import HistoryStore, download
from .data.mt5_connector import MT5Connector, MT5Error
from .data.ny_candles import build_ny
from .data.resample import DERIVED, build_derived
from .data.symbols import SymbolMap


def main(argv=None):
    s = load_settings()
    sm = SymbolMap.from_settings(s)
    plan = s["history"]["download"]
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--symbols", nargs="*", default=list(sm.all))
    ap.add_argument("--timeframes", nargs="*", default=list(plan))
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)

    store = HistoryStore(ROOT / s["history"]["folder"])
    t0 = time.time()
    rows, failed = [], []
    with MT5Connector(sm, s["server_utc_offset_hours"]) as conn:
        info = conn.terminal_info()
        print(f"Connected: {info.server} ({info.account_type}). Saving to {store.folder}\n")
        for sym in a.symbols:
            for tf in a.timeframes:
                start = datetime.fromisoformat(plan[tf]).replace(tzinfo=timezone.utc)
                try:
                    r = download(conn, store, sym, tf, start, progress=None if a.quiet else print)
                except MT5Error as e:
                    failed.append(f"{sym} {tf}: {e}")
                    print(f"  {sym:<7} {tf:<3}  FAILED after retries: {e}  (re-run later to resume)")
                    continue
                rows.append(r)
                span = f"{r.first:%Y-%m-%d} -> {r.last:%Y-%m-%d %H:%M}" if r.first is not None else "no data"
                print(f"  {sym:<7} {tf:<3}  new periods {r.fetched:>3}  skipped {r.skipped:>3}  "
                      f"candles written {r.candles:>9,}   stored: {span}")
            if "M1" in a.timeframes:
                for tf in DERIVED:                       # M5 / M15 are built from M1, not downloaded
                    b = build_derived(store, sym, tf)
                    print(f"  {sym:<7} {tf.value:<3}  built from M1: {b.built:>3} months rebuilt, "
                          f"{b.skipped:>3} up to date, candles written {b.candles:>9,}")
            if "H1" in a.timeframes:                     # New York H4 / D1 / W1 (spec 8.1) from H1
                n = build_ny(store, sym)
                print(f"  {sym:<7} NY   built from H1: " + ", ".join(f"{k} {v:,}" for k, v in n.items()))
    print(f"\nDone in {time.time() - t0:.0f}s." + (f" {len(failed)} failed: re-run to resume." if failed else " Everything up to date."))
    return rows


if __name__ == "__main__":
    main()
