"""Check every stored candle series and write a report.

    python -m tradeassist.validate_history [--symbols EURUSD XAUUSD] [--timeframes M1 H1]

The report is printed and saved to data/reports/validation_<date>.md.
Exit code 1 if anything FAILs.
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone

from .config import ROOT, load_settings
from .data.history import HistoryStore
from .data.symbols import SymbolMap
from .data.timeframes import Timeframe
from .data.validate import REBUILD_FROM, holiday_dates, load_known_holes, load_reviewed_spikes, validate

ORDER = [Timeframe.M1, Timeframe.M5, Timeframe.M15, Timeframe.H1, Timeframe.H4, Timeframe.D1, Timeframe.W1]


def main(argv=None) -> int:
    settings = load_settings()
    symbols = SymbolMap.from_settings(settings)
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--symbols", nargs="+", default=list(symbols.all))
    ap.add_argument("--timeframes", nargs="+", default=[t.value for t in ORDER])
    args = ap.parse_args(argv)
    tfs = [Timeframe.parse(t) for t in args.timeframes]
    store = HistoryStore(ROOT / settings["history"]["folder"])
    holidays = holiday_dates(datetime(2009, 1, 1).date(), datetime.now(timezone.utc).date())

    lines, n_fail, n_warn = [f"# Data validation report, {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC", ""], 0, 0
    for sym in args.symbols:
        cache = {}
        load = lambda tf: cache.setdefault(tf, store.load(sym, tf))  # noqa: E731
        exc = ROOT / "config" / "data_exceptions.yaml"
        holes = load_known_holes(exc, sym)
        lines.append(f"## {sym}")
        for tf in tfs:
            df = load(tf)
            lower = (REBUILD_FROM[tf], load(REBUILD_FROM[tf])) if tf in REBUILD_FROM else None
            rep = validate(sym, tf, df, lower, holidays, holes, load_reviewed_spikes(exc, sym, tf))
            n_fail += rep.status == "FAIL"
            n_warn += rep.status == "WARN"
            span = f"{rep.first:%Y-%m-%d} -> {rep.last:%Y-%m-%d}" if rep.rows else "empty"
            head = f"{rep.status:4}  {sym:7} {tf.value:3} {rep.rows:>10,} candles  {span}"
            print(head)
            lines.append(f"### {tf.value}: {rep.status} ({rep.rows:,} candles, {span})")
            for f in rep.findings:
                lines.append(f"- **{f.severity}** {f.check}: {f.message}")
                lines += [f"  - {e}" for e in f.examples]
                if f.severity != "INFO":
                    print(f"        {f.severity} {f.check}: {f.message}")
                    for e in f.examples[:3]:
                        print(f"            {e}")
        lines.append("")
        cache.clear()

    out = ROOT / "data" / "reports" / f"validation_{datetime.now(timezone.utc):%Y-%m-%d}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n{n_fail} FAIL, {n_warn} WARN. Full report: {out}")
    return 1 if n_fail else 0


if __name__ == "__main__":
    sys.exit(main())
