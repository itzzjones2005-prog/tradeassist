"""Make a review chart of the primitives built so far.

    python -m tradeassist.review_chart EURUSD H1 2026-11-02 2026-11-07

Writes data/charts/<SYMBOL>_<TF>_<from>_<to>.html. Primitives are computed on a
long run of history before the window (so ATR and swings are warmed up), then
only the window is shown.
"""
from __future__ import annotations

import argparse
import sys

import pandas as pd

from .config import ROOT, load_settings
from .data.history import HistoryStore
from .data.timeframes import Timeframe
from .primitives.swings import SwingSettings, swings
from .viz import Layer, Marker, chart_html, save

WARMUP_CANDLES = 600


VARIANTS = [   # (label, settings, colour, shown at start)
    ("Swings 2.0 ATR (proposed)", SwingSettings(), "#1565c0", True),
    ("Swings 1.5 ATR", SwingSettings(min_size_atr=1.5, min_leg_atr=1.5), "#2e7d32", False),
    ("Swings 2.5 ATR", SwingSettings(min_size_atr=2.5, min_leg_atr=2.5), "#6a1b9a", False),
    ("Old rule (fractal + 0.5 ATR out)", SwingSettings(min_size_atr=0.5, min_leg_atr=0, atr_smooth=1), "#ef6c00", False),
]


def swing_layers(df: pd.DataFrame, a: pd.Timestamp, b: pd.Timestamp) -> list[Layer]:
    def win(x):
        return x[(x.index >= a) & (x.index < b)]

    def mk(rows, color, label=""):
        return [Marker(t, "aboveBar" if r.kind == "high" else "belowBar", color,
                       "arrowDown" if r.kind == "high" else "arrowUp", label) for t, r in rows.iterrows()]

    layers = []
    for name, cfg, color, on in VARIANTS:
        sw = win(swings(df, cfg))
        rows = [{"swing candle (UTC)": f"{t:%a %d %b %H:%M}", "type": r.kind, "price": r.price,
                 "known after candle (UTC)": f"{r.known_at:%a %d %b %H:%M}"} for t, r in sw.iterrows()] if on else []
        layers.append(Layer(name, mk(sw, color), rows, on=on))
    main = swings(df)
    no_roll = swings(df, SwingSettings(skip_rollover=False))
    kept = set(zip(main.index, main.kind))
    dropped = win(no_roll.loc[[(t, k) not in kept for t, k in zip(no_roll.index, no_roll.kind)]])
    layers.append(Layer("Removed: rollover candles (2.0 ATR)", mk(dropped, "#9e9e9e", "r"), on=True))
    return layers


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("symbol")
    ap.add_argument("timeframe")
    ap.add_argument("start", help="first day shown, e.g. 2026-11-02")
    ap.add_argument("end", help="day after the last day shown, e.g. 2026-11-07")
    args = ap.parse_args(argv)
    tf = Timeframe.parse(args.timeframe)
    s = load_settings()
    store = HistoryStore(ROOT / s["history"]["folder"])
    a, b = pd.Timestamp(args.start, tz="UTC"), pd.Timestamp(args.end, tz="UTC")
    warm = a - pd.Timedelta(minutes=tf.minutes * WARMUP_CANDLES * 2)
    df = store.load(args.symbol, tf, start=warm, end=b + pd.Timedelta(days=3))   # +3 days so late swings can confirm
    if df.empty:
        print("No candles stored for that range.")
        return 1
    layers = swing_layers(df, a, b)
    view = df[(df.index >= a) & (df.index < b)]
    notes = ("<b>Proposed rule</b> (blue): a 2-candle fractal that stands out on both sides: the move <i>into</i> it "
             "(from the last higher high / lower low) and the move <i>out</i> of it (before the level breaks) are both "
             "at least 2 × the average ATR(14) of the last 100 candles. Tick the other layers to compare 1.5 and 2.5 ATR, "
             "or the old rule. <b>Grey 'r'</b>: swings removed because the candle opened in the rollover window "
             "(16:45-18:30 New York). The table lists when each swing became known: the engine cannot use a swing "
             "before that candle closes.")
    out = ROOT / "data" / "charts" / f"{args.symbol}_{tf.value}_{a:%Y-%m-%d}_{b:%Y-%m-%d}.html"
    save(chart_html(view, f"{args.symbol} {tf.value}: swing points, {a:%d %b} - {b:%d %b %Y}", layers, notes), out)
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
