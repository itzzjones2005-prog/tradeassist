"""Make a review chart of the primitives built so far.

    python -m tradeassist.review_chart EURUSD H1 2026-11-02 2026-11-07            (swing points)
    python -m tradeassist.review_chart EURUSD H1 2026-11-02 2026-11-07 --show fvg  (FVGs, step 3)
    python -m tradeassist.review_chart EURUSD H1 2026-11-02 2026-11-07 --show structure  (step 4)
    python -m tradeassist.review_chart EURUSD H1 2026-11-02 2026-11-07 --show blocks  (step 5)
    python -m tradeassist.review_chart EURUSD H1 2026-11-02 2026-11-07 --show zones   (step 6)
    python -m tradeassist.review_chart EURUSD M15 2026-11-02 2026-11-07 --show liquidity  (step 7)
    python -m tradeassist.review_chart EURUSD M15 2026-11-02 2026-11-07 --show sessions   (step 8)
    python -m tradeassist.review_chart EURUSD H4 2026-11-02 2026-11-21 --show crt        (step 9)
    python -m tradeassist.review_chart EURUSD M15 2026-11-02 2026-11-07 --show amd        (step 9)

Writes data/charts/<SYMBOL>_<TF>_<from>_<to>.html. Primitives are computed on a
long run of history before the window (so ATR and swings are warmed up), then
only the window is shown.
"""
from __future__ import annotations

import argparse
import dataclasses
import sys

import numpy as np
import pandas as pd

from .config import ROOT, load_settings
from .data.history import HistoryStore
from .data.timeframes import Timeframe
from .primitives.displacement import displacement
from .primitives.fvg import zones
from .primitives.structure import market_structure
from .primitives.blocks import blocks
from .primitives import liquidity as liq
from .primitives import crt as crtm
from .primitives import sessions as ses
from .primitives.structure import cisd as find_cisd
from .primitives.swings import swings as sized_swings
from .primitives.sd import sd_zones
from .primitives.sr import sr_zones
from .primitives.swings import SwingSettings, swings
from .viz import Box, Layer, Marker, chart_html, save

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


BULL, BEAR, INV_BULL, INV_BEAR = "#2e7d32", "#c62828", "#1565c0", "#ef6c00"


def _end(r, cols, b):
    ts = [r[c] for c in cols if pd.notna(r[c])]
    return min(min(ts), b) if ts else b


def fvg_layers(df: pd.DataFrame, a: pd.Timestamp, b: pd.Timestamp) -> list[Layer]:
    z = zones(df)
    last = df.index[df.index < b][-1]
    win = df[(df.index >= a) & (df.index < b)]
    pad = (win.high - win.low).mean() * 3                 # only zones near this window's prices
    lo, hi = win.low.min() - pad, win.high.max() + pad
    alive = z[(z.known_at < b) & (z.bottom <= hi) & (z.top >= lo)]
    fmt = lambda t: "" if pd.isna(t) else f"{t:%a %d %b %H:%M}"

    def key_box(r):                                # drawn up to the first candle that touches it
        end = _end(r, ["tapped_at"], last)
        return Box(max(r.first_candle, a), end, r.top, r.bottom, BULL if r.kind == "bull" else BEAR, r.ce)

    def key_rows(sub):
        return [{"made (last candle, UTC)": fmt(r.known_at), "type": r.type.upper(),
                 "kind": "BISI (bull)" if r.kind == "bull" else "SIBI (bear)",
                 "top": r.top, "bottom": r.bottom, "CE": round(r.ce, 6), "size (ATR)": round(r.size_atr, 2),
                 "displacement": "yes" if r.displacement else "", "tapped": fmt(r.tapped_at), "CE reached": fmt(r.ce_at),
                 "not respected": fmt(r.not_respected_at), "filled": fmt(r.filled_at), "inverted": fmt(r.inverted_at)}
                for _, r in sub.iterrows()]

    def shown(sub):   # alive inside the window as a key level
        ends = sub.apply(lambda r: _end(r, ["tapped_at"], last), axis=1) if len(sub) else []
        return sub[(pd.Series(ends, index=sub.index) > a) | (sub.known_at >= a)] if len(sub) else sub

    fv = alive[alive.type == "fvg"]
    disp = shown(fv[fv.displacement])
    other = shown(fv[~fv.displacement])
    vig = shown(alive[alive.type != "fvg"])
    inv = alive[alive.inverted_at.notna() & (alive.inverted_at < b)]
    first_stop = inv.apply(lambda r: min([t for t in [r.ifvg_invalid_at] + list(r.ifvg_retests[:1]) if pd.notna(t)],
                                         default=b), axis=1) if len(inv) else []
    inv = inv[pd.Series(first_stop, index=inv.index) > a] if len(inv) else inv
    inv_boxes, inv_marks, inv_rows = [], [], []
    for _, r in inv.iterrows():
        stops = [t for t in [r.ifvg_invalid_at] + list(r.ifvg_retests[:1]) if pd.notna(t)]
        end = min(min(stops), last) if stops else last              # up to the first retest
        color = INV_BEAR if r.kind == "bull" else INV_BULL        # a failed BISI becomes resistance
        inv_boxes.append(Box(max(r.inverted_at, a), end, r.top, r.bottom, color, r.ce, dashed=True))
        for k, t in enumerate(r.ifvg_retests):
            if a <= t < b:
                inv_marks.append(Marker(t, "aboveBar" if r.kind == "bull" else "belowBar", color, "circle",
                                        "R1*" if k == 0 else f"R{k + 1}"))
        if r.inverted_at >= a:
            inv_rows.append({"inverted (UTC)": fmt(r.inverted_at),
                             "now": "resistance" if r.kind == "bull" else "support",
                             "top": r.top, "bottom": r.bottom, "CE": round(r.ce, 6),
                             "retests": ", ".join(fmt(t) for t in r.ifvg_retests),
                             "invalidated (body close past CE)": fmt(r.ifvg_invalid_at)})
    d = displacement(df)
    d = d[(d.index >= a) & (d.index < b)]
    disp_marks = [Marker(t, "aboveBar" if r.direction > 0 else "belowBar", "#6a1b9a", "square",
                         f"D{r.candles}" if r.candles > 1 else "D") for t, r in d.iterrows()]
    return [
        Layer("Displacement FVGs (key levels)", [], key_rows(disp[disp.known_at >= a]), True, [key_box(r) for _, r in disp.iterrows()]),
        Layer("Other FVGs (entry timeframes)", [], key_rows(other[other.known_at >= a]), False, [key_box(r) for _, r in other.iterrows()]),
        Layer("Inversions (IFVG), dashed", inv_marks, inv_rows, True, inv_boxes),
        Layer("Volume imbalances / opening gaps", [], key_rows(vig[vig.known_at >= a]), False, [key_box(r) for _, r in vig.iterrows()]),
        Layer("Displacement candles", disp_marks, [], False),
    ]


FVG_NOTES = ("<b>Green boxes</b> = bullish FVG (BISI), <b>red</b> = bearish FVG (SIBI); the thin middle line is the CE (50%). "
             "Each box runs until the first candle that touches it (mitigation); untouched gaps run to the right edge. "
             "In the engine a touched gap stays usable until a candle <i>body</i> closes past its CE; the table "
             "shows those later events. "
             "<b>Dashed boxes</b> are inversions: a failed BISI turns into resistance (orange), a failed SIBI into support (blue). "
             "Each runs until its first retest, marked <b>R1*</b> (gets a star); later retests R2, R3 are still marked. "
             "Shown by default: gaps made by a displacement move (the ones used as key levels on D1/H4/H1). Tick "
             "<i>Other FVGs</i> to see all gaps above 0.1 x ATR (used for entries on M15 and below), and "
             "<i>Displacement candles</i> to see the strong moves (D = one candle, D2/D3 = a 2-3 candle run). "
             "Only zones near this window's price range are drawn. The tables list when each event happened.")


def structure_layers(df: pd.DataFrame, a: pd.Timestamp, b: pd.Timestamp) -> list[Layer]:
    st = market_structure(df)
    last = df.index[-1]
    fmt = lambda t: "" if pd.isna(t) else f"{t:%a %d %b %H:%M}"
    inwin = lambda x: x[(x.index >= a) & (x.index < b)]

    sw = inwin(st.swings)
    major = sw[sw.major]
    minor = sw[~sw.major]
    mk = lambda rows, color, txt: [Marker(t, "aboveBar" if r.kind == "high" else "belowBar", color,
                                          "arrowDown" if r.kind == "high" else "arrowUp", txt(r)) for t, r in rows.iterrows()]
    major_rows = [{"swing (UTC)": fmt(t), "type": r.kind, "price": r.price, "why major": r.major_reason,
                   "major from": fmt(r.major_at)} for t, r in major.iterrows()]

    br = inwin(st.breaks)
    br_boxes = [Box(r.swing_time, t, r.level, r.level, "#1565c0" if r.direction > 0 else "#c62828") for t, r in br.iterrows()]
    br_marks = [Marker(t, "aboveBar" if r.direction > 0 else "belowBar", "#1565c0" if r.direction > 0 else "#c62828",
                       "square", r.kind) for t, r in br.iterrows()]
    br_rows = [{"break (UTC)": fmt(t), "type": r.kind, "direction": "up" if r.direction > 0 else "down",
                "level": r.level, "swing broken (UTC)": fmt(r.swing_time), "levels broken": r.levels_broken,
                "move came from (UTC)": fmt(r.origin_time)} for t, r in br.iterrows()]

    sp = inwin(st.sweeps)
    sp = sp[sp.kind == "wick"]
    sp_marks = [Marker(t, "aboveBar" if r.side == "high" else "belowBar", "#ef6c00", "circle", "sweep")
                for t, r in sp.iterrows()]
    sp_boxes = [Box(r.swing_time, t, r.level, r.level, "#ef6c00", dashed=True) for t, r in sp.iterrows()]
    sp_rows = [{"sweep (UTC)": fmt(t), "side": r.side, "level": r.level, "swing (UTC)": fmt(r.swing_time)}
               for t, r in sp.iterrows()]

    cd = inwin(st.cisd)
    cd_boxes = [Box(r.run_start, t, r.level, r.level, "#00897b" if r.direction > 0 else "#8e24aa") for t, r in cd.iterrows()]
    cd_marks = [Marker(t, "belowBar" if r.direction > 0 else "aboveBar", "#00897b" if r.direction > 0 else "#8e24aa",
                       "arrowUp" if r.direction > 0 else "arrowDown", "CISD") for t, r in cd.iterrows()]

    pr = st.protected
    pr = pr[(pr.known_at < b) & (pr.invalidated_at.isna() | (pr.invalidated_at > a))]
    pr_boxes, pr_rows = [], []
    for t, r in pr.iterrows():
        end = r.invalidated_at if pd.notna(r.invalidated_at) and r.invalidated_at < last else last
        pr_boxes.append(Box(max(t, a), end, r.price, r.price, "#2e7d32" if r.kind == "low" else "#b71c1c", dashed=True))
        if r.known_at >= a:
            pr_rows.append({"protected": r.kind, "price": r.price, "swing (UTC)": fmt(t),
                            "confirmed by CISD (UTC)": fmt(r.confirmed_at), "invalidated (UTC)": fmt(r.invalidated_at)})
    return [
        Layer("Major swings", mk(major, "#0d47a1", lambda r: "M"), major_rows, True),
        Layer("Minor swings", mk(minor, "#90a4ae", lambda r: ""), [], False),
        Layer("BOS / CHoCH", br_marks, br_rows, True, br_boxes),
        Layer("Liquidity sweeps", sp_marks, sp_rows, True, sp_boxes),
        Layer("CISD", cd_marks, [], False, cd_boxes),
        Layer("Protected highs / lows", [], pr_rows, False, pr_boxes),
    ]


STRUCTURE_NOTES = ("<b>M arrows</b> = major swings: sized swings (2 × ATR) that also took liquidity or that the move "
                   "came from when structure broke. Tick <i>Minor swings</i> for the rest. "
                   "<b>BOS / CHoCH</b> (blue up, red down): a candle <i>body</i> closed beyond a swing as part of a "
                   "displacement move; the line runs from the swing to the break. BOS = same direction as the last "
                   "break, CHoCH = the first break the other way. <b>Orange 'sweep'</b>: a wick went beyond a swing and "
                   "the candle closed back inside (liquidity taken, not a break). "
                   "<b>CISD</b> (tick to show): a close beyond the open of the run of candles that made the last leg; "
                   "the line is that open. <b>Protected highs / lows</b> (dashed): the extreme a CISD confirmed, kept "
                   "until a body closes beyond it. Every event appears on the candle where it became known.")


BLOCK_LAYERS = [  # (label, filter, bull colour, bear colour, on by default, marker text)
    ("Order blocks at a sweep", lambda x: (x.type == "ob") & (x.why == "sweep"), "#1e88e5", "#e53935", True, "OB"),
    ("Propulsion blocks", lambda x: x.type == "propulsion", "#3949ab", "#d81b60", False, "PB"),
    ("Breakers (★ = unicorn)", lambda x: x.type == "breaker", "#00897b", "#8e24aa", True, "BRK"),
    ("Mitigation blocks", lambda x: x.type == "mitigation", "#7cb342", "#fb8c00", False, "MIT"),
    ("Continuation order blocks", lambda x: (x.type == "ob") & (x.why == "continuation"), "#64b5f6", "#ef9a9a", False, "OB"),
]


def block_layers(df: pd.DataFrame, a: pd.Timestamp, b: pd.Timestamp) -> list[Layer]:
    bl = blocks(df)
    last = df.index[-1]
    fmt = lambda t: "" if pd.isna(t) else f"{t:%a %d %b %H:%M}"
    win = df.loc[a:b]
    pad = 3 * (win.high - win.low).mean()
    bl = bl[(bl.known_at >= a) & (bl.known_at < b) & (bl.top >= win.low.min() - pad) & (bl.bottom <= win.high.max() + pad)]
    layers = []
    for label, pick, cu, cd, on, tag in BLOCK_LAYERS:
        part = bl[pick(bl)]
        boxes, marks, rows = [], [], []
        for _, r in part.iterrows():
            col = cu if r.kind == "bull" else cd
            ends = [e for e in (r.touched_at, r.broken_at) if pd.notna(e)]
            end = min(ends) if ends else last
            if r.type in ("ob", "propulsion"):      # a line at the candle's open
                boxes.append(Box(r.candle_time, end, r.entry, r.entry, col))
            else:                                   # breaker / mitigation: the box, wick to wick, from its candle
                boxes.append(Box(r.candle_time, end, r.top, r.bottom, col))
            marks.append(Marker(r.candle_time, "belowBar" if r.kind == "bull" else "aboveBar", col,
                                "arrowUp" if r.kind == "bull" else "arrowDown", ("★" if r.unicorn else "") + tag))
            rows.append({"block candle (UTC)": fmt(r.candle_time), "side": r.kind, "why": r.why,
                         "entry line": round(r.entry, 5),
                         "far end": round(r.bottom if r.kind == "bull" else r.top, 5),
                         "known (UTC)": fmt(r.known_at), "first touch": fmt(r.touched_at),
                         "failed": fmt(r.failed_at), "broken": fmt(r.broken_at),
                         "off OB (UTC)": fmt(r.parent_time), "unicorn": "★" if r.unicorn else ""})
        layers.append(Layer(label, marks, rows, on, boxes))
    return layers


BLOCK_NOTES = ("<b>Order block (OB)</b>: an opposite candle that a later candle closed past "
               "the open of (bullish = a down candle, then a close above its open), here at a sweep of a small swing. "
               "<b>The line</b> = the candle's open (entry line). <b>Propulsion (PB)</b>: a new OB that forms when price "
               "trades into an earlier OB. <b>Breaker (BRK)</b>: Low, High, a lower low that sweeps "
               "the Low, then a candle closes above the High; the box is the up candle just before the High candle, "
               "wick to wick (bearish: mirror). <b>★</b> = unicorn (breaker overlaps an FVG from the same move). "
               "<b>Mitigation (MIT)</b>: the same but the second low is higher (no sweep). Tick <i>Continuation order "
               "blocks</i> for OBs with the trend but without a sweep. Lines and boxes end at the first touch (only "
               "that touch is tradable) or when broken. The engine also keeps each block's 50% level (not drawn).")

def zone_layers(df: pd.DataFrame, a: pd.Timestamp, b: pd.Timestamp) -> list[Layer]:
    last = df.index[-1]
    fmt = lambda t: "" if pd.isna(t) else f"{t:%a %d %b %H:%M}"
    win = df.loc[a:b]
    pad = 3 * (win.high - win.low).mean()
    lo, hi = win.low.min() - pad, win.high.max() + pad
    near = lambda z: (z.top >= lo) & (z.bottom <= hi)
    lvl_near = lambda z: (z.level >= lo) & (z.level <= hi)

    sr = sr_zones(df)
    sr = sr[(sr.valid_at < b) & (sr.removed_at.isna() | (sr.removed_at > a)) & lvl_near(sr)]
    sr_boxes, sr_marks, sr_rows = [], [], []
    for _, r in sr.iterrows():
        end = r.removed_at if pd.notna(r.removed_at) else last
        col = "#c62828" if r.role == "resistance" else "#2e7d32"
        if pd.notna(r.flipped_at):                         # one line at the level; dashed once flipped
            sr_boxes.append(Box(r.first_time, r.flipped_at, r.level, r.level, col))
            new = "#2e7d32" if r.role == "resistance" else "#c62828"
            sr_boxes.append(Box(r.flipped_at, end, r.level, r.level, new, dashed=True))
        else:
            sr_boxes.append(Box(r.first_time, end, r.level, r.level, col))
        for t in r.touches:
            if a <= t < b:
                sr_marks.append(Marker(t, "aboveBar" if (r.role == "resistance") != (pd.notna(r.flipped_at) and t > r.flipped_at)
                                       else "belowBar", col, "circle", "T"))
        sr_rows.append({"level": r.role, "price": r.level, "valid because": r.why,
                        "first touch (UTC)": fmt(r.first_time), "valid from (UTC)": fmt(r.valid_at),
                        "touches": len(r.touches), "flipped (UTC)": fmt(r.flipped_at), "removed (UTC)": fmt(r.removed_at)})

    sd = sd_zones(df)
    sd = sd[(sd.known_at < b) & near(sd)]
    layers = [Layer("Support / resistance levels (dashed = flipped)", sr_marks, sr_rows, True, sr_boxes)]
    for label, why, on in (("Supply & demand zones", "base", True),):
        part = sd[sd.why == why]
        boxes, rows = [], []
        for _, r in part.iterrows():
            ends = [e for e in (r.test2_at, r.broken_at) if pd.notna(e)]
            end = min(ends) if ends else last
            if end <= a:
                continue
            col = "#1565c0" if r.kind == "demand" else "#ef6c00"
            boxes.append(Box(r.first_time, end, r.top, r.bottom, col))
            if r.known_at >= a:
                rows.append({"zone": r.kind, "pattern": r.pattern, "proximal": r.proximal, "distal": r.distal,
                             "base candles": r.candles, "first candle (UTC)": fmt(r.first_time), "known (UTC)": fmt(r.known_at),
                             "1st test": fmt(r.test1_at), "2nd test": fmt(r.test2_at), "broken": fmt(r.broken_at)})
        layers.append(Layer(label, [], rows, on, boxes))
    return layers


ZONE_NOTES = ("<b>Support / resistance</b> (red = resistance, green = support): a level price has not been able to close "
              "through. A touch (T) is a candle that turns into a small swing, whose wick reaches the level and which "
              "closes back on its side; touches at least 5 candles apart. Valid after 2 touches, or 1 touch at a major "
              "swing. The line is at the highest wick (resistance) or lowest wick (support). A body close through it "
              "flips it (dashed, new colour); a close back through removes it. <b>Supply & demand</b> (blue = demand, "
              "orange = supply): a price range left by a brief consolidation (2-6 small-body candles) that price moved "
              "away from sharply (the move leaves an FVG). The box runs from the nearest body in the base to the far "
              "wick, until the 2nd test or a body close past the far edge. No ATR is used.")


def liquidity_layers(df: pd.DataFrame, a: pd.Timestamp, b: pd.Timestamp, symbol: str, store, tf) -> list[Layer]:
    fmt = lambda t: "" if pd.isna(t) else f"{t:%a %d %b %H:%M}"
    last = df.index[-1]
    win = df.loc[a:b]
    pad = 2 * (win.high - win.low).mean()
    lo, hi = win.low.min() - pad, win.high.max() + pad
    start = a - pd.Timedelta(days=120)
    d1 = store.load(symbol, Timeframe.parse("D1"), start=start - pd.Timedelta(days=400), end=b)
    w1 = store.load(symbol, Timeframe.parse("W1"), start=start, end=b)

    def lines(lv, color, label_fn, dashed=False):
        lv = lv[(lv.known_at < b) & (lv.taken_at.isna() | (lv.taken_at > a)) & (lv.price >= lo) & (lv.price <= hi)]
        boxes, marks = [], []
        for _, r in lv.iterrows():
            end = r.taken_at if pd.notna(r.taken_at) else last
            boxes.append(Box(max(r.known_at, a), end, r.price, r.price, color, dashed=dashed))
            t0 = max(r.known_at, a)
            marks.append(Marker(df.index[df.index.searchsorted(t0)], "aboveBar" if r.side == "high" else "belowBar",
                                color, "circle", label_fn(r)))
        rows = [{"level": label_fn(r), "price": r.price, "known (UTC)": fmt(r.known_at), "taken (UTC)": fmt(r.taken_at)}
                for _, r in lv.iterrows()]
        return marks, rows, boxes

    pl = liq.period_levels(df, d1, w1)
    layers = []
    for name, kinds, color, on in (("Previous day high / low", ("PDH", "PDL"), "#1565c0", True),
                                   ("Previous week high / low", ("PWH", "PWL"), "#6a1b9a", True),
                                   ("Previous month high / low", ("PMH", "PML"), "#000000", True)):
        m, r, bx = lines(pl[pl.kind.isin(kinds)], color, lambda x: x.kind)
        layers.append(Layer(name, m, r, on, bx))
    if tf.minutes < 240:
        sl = liq.session_levels(df)
        m, r, bx = lines(sl, "#ef6c00", lambda x: x.kind.replace("london", "LON").replace("asia", "AS").replace("ny", "NY")
                         .replace(" high", "H").replace(" low", "L"), dashed=True)
        layers.append(Layer("Session highs / lows (Asia, London, NY)", m, r, False, bx))
    eq = liq.equal_levels(df)
    m, r, bx = lines(eq, "#c62828", lambda x: x.kind)
    layers.append(Layer("Equal highs / lows", m, r, True, bx))

    days, sw = liq.daily_context(d1)
    rel = sw[~sw.failure]
    rel_rows, rel_boxes, rel_marks = [], [], []
    for title, part, color, dashed, on in (("D1 relevant swings", sw[~sw.failure], "#2e7d32", False, False),
                                           ("D1 failure swings (targets)", sw[sw.failure], "#8e24aa", True, True)):
        boxes, rows = [], []
        for t, r in part.iterrows():
            known = days.end.iloc[int(r.known_pos)]
            gone = r.taken_day if pd.notna(r.taken_day) else None
            end = days.start.loc[gone] if gone is not None else last
            if pd.isna(known) or known >= b or end <= a or not (lo <= r.price <= hi):
                continue
            boxes.append(Box(max(known, a), min(end, last), r.price, r.price, color, dashed=dashed))
            rows.append({"swing day": f"{t:%a %d %b}", "side": r.kind, "price": r.price,
                         "failure of": "" if pd.isna(r.failure_of) else f"{r.failure_of:%a %d %b}",
                         "taken": "" if pd.isna(r.taken_day) else f"{r.taken_day:%a %d %b}"})
        layers.append(Layer(title, [], rows, on, boxes))

    rl = liq.round_levels(symbol, lo, hi)
    rb = [Box(a, last, p, p, "#9e9e9e" if not mj else "#424242", dashed=not mj) for p, mj in zip(rl.price, rl.major)]
    layers.append(Layer("Round numbers (solid = major)", [], [], False, rb))

    dd = days[(days.index >= a.normalize()) & (days.index < b)]
    dmarks, drows = [], []
    for t, r in dd.iterrows():
        pos = df.index.searchsorted(r.start)
        if pos >= len(df):
            continue
        tag = {"small-wick reversal": "SWR", "continuation": "CONT"}.get(r.day_type, "")
        if tag:
            up = r.day_dir > 0
            dmarks.append(Marker(df.index[pos], "belowBar" if up else "aboveBar", "#00897b" if up else "#d81b60",
                                 "arrowUp" if up else "arrowDown", tag))
        drows.append({"day": f"{t:%a %d %b}", "day type": r.day_type + ("" if not tag else (" (bull)" if r.day_dir > 0 else " (bear)")),
                      "manipulation": {1: "bull", -1: "bear"}.get(int(r.manipulation), ""),
                      "ADR (5 days)": round(r.adr, 5) if pd.notna(r.adr) else "", "range": round(r.high - r.low, 5),
                      "weekly profile so far": r.weekly_profile})
    layers.append(Layer("Day types (SWR / CONT)", dmarks, drows, True))
    return layers


LIQ_NOTES = ("Lines are liquidity levels; each runs from when it became known until price trades through it (taken). "
             "<b>PDH/PDL</b> (blue), <b>PWH/PWL</b> (purple), <b>PMH/PML</b> (black): previous day / week / month. Deriv's "
             "short Sunday candle counts as part of Monday. <b>EQH/EQL</b> (red): equal highs / lows, two swing points "
             "within 0.1 x ATR. Tick <i>Session highs / lows</i> for Asia (AS), London (LON) and New York (NY) in "
             "New York time. <b>D1 failure swings</b> (dashed purple): a daily low that ran back to an earlier low "
             "without taking it; never trade away from them, they are targets. Tick <i>D1 relevant swings</i> for "
             "the rest. <b>SWR</b> = small-wick reversal day, <b>CONT</b> = continuation day (7.9); other days are "
             "alert only. The day table also lists manipulation days, the 5-day ADR and the weekly profile so far. "
             "ATR is used only as the 'how close' tolerance.")


KZ_COLORS = {"london": "#1565c0", "ny am": "#2e7d32", "london close": "#ef6c00", "ny pm": "#00897b",
             "silver bullet": "#c62828", "asia": "#9e9e9e"}
OPEN_COLORS = {"midnight open": "#000000", "18:00 open": "#6a1b9a", "02:00 open": "#5d4037",
               "08:30 open": "#1565c0", "09:30 open": "#00838f", "10:00 open": "#ef6c00"}


def session_layers(df: pd.DataFrame, a: pd.Timestamp, b: pd.Timestamp, symbol: str, store, tf) -> list[Layer]:
    fmt = lambda t: "" if pd.isna(t) else f"{t:%a %d %b %H:%M}"
    last = df.index[-1]
    m1 = store.load(symbol, Timeframe.parse("M1"), start=a - pd.Timedelta(days=1), end=b) if tf.minutes > 15 else None
    h1 = df if tf.minutes == 60 else store.load(symbol, Timeframe.parse("H1"), start=a - pd.Timedelta(days=10), end=b)
    d1 = store.load(symbol, Timeframe.parse("D1"), start=a - pd.Timedelta(days=20), end=b)
    layers = []

    # killzones: one box per window, its high to its low
    kl = ses.killzone_levels(df, symbol)
    kl = kl[(kl.start >= a) & (kl.start < b)]
    for name, on in (("london", True), ("ny am", True), ("london close", False), ("ny pm", False),
                     ("silver bullet", False), ("asia", False)):
        part = kl[kl.kind.str.startswith(name + " ")]
        boxes, rows = [], []
        for start, g in part.groupby("start"):
            hi, lo = g[g.side == "high"].iloc[0], g[g.side == "low"].iloc[0]
            boxes.append(Box(start, hi.known_at, hi.price, lo.price, KZ_COLORS[name], dashed=name == "silver bullet"))
            rows.append({"window": name, "from (UTC)": fmt(start), "high": hi.price, "low": lo.price,
                         "high taken": fmt(hi.taken_at), "low taken": fmt(lo.taken_at)})
        if boxes:
            star = "" if name == "asia" else " ★"
            layers.append(Layer(f"Killzone: {name}{star}", [], rows, on, boxes))

    # time-level opens
    op = ses.time_opens(df, symbol, m1)
    op = op[(op.time < b) & (op.end > a)]
    for kind, color in OPEN_COLORS.items():
        part = op[op.kind == kind]
        if part.empty:
            continue
        boxes = [Box(r.time, min(r.end, last), r.price, r.price, color, dashed=kind != "midnight open")
                 for r in part.itertuples()]
        marks = [Marker(df.index[min(r.known_pos, len(df) - 1)], "aboveBar", color, "square", kind.replace(" open", ""))
                 for r in part.itertuples()]
        rows = [{"open": kind, "time (UTC)": fmt(r.time), "price": r.price} for r in part.itertuples()]
        layers.append(Layer(f"Open: {kind}", marks, rows, kind == "midnight open", boxes))

    # 7-hour candles and the daily profile
    c7 = ses.seven_hour(h1)
    dp = ses.daily_profile(c7, df)
    c7 = c7[(c7.index >= a) & (c7.index < b)]
    c7_boxes = [Box(t, min(r.end, last), r.high, r.low, {"18": "#9e9e9e", "01": "#1565c0", "08": "#2e7d32"}[r.block])
                for t, r in c7.iterrows()]
    layers.append(Layer("7-hour candles (18:00 grey, 01:00 blue, 08:00 green)", [], [], False, c7_boxes))
    boxes, marks, rows = [], [], []
    for day, r in dp.iterrows():
        if not (a <= r.known_at < b):
            continue
        tag = r.profile if r.direction == 0 else f"{r.profile} ({'bull' if r.direction > 0 else 'bear'})"
        if r.direction:
            marks.append(Marker(r.known_at, "belowBar" if r.direction > 0 else "aboveBar",
                                "#00897b" if r.direction > 0 else "#d81b60",
                                "arrowUp" if r.direction > 0 else "arrowDown", tag.replace(" reversal", "R")))
        if pd.notna(r.line):
            boxes.append(Box(r.known_at, min(r.known_at + pd.Timedelta(hours=7), last), r.line, r.line, "#d81b60", dashed=True))
        rows.append({"NY day": f"{day:%a %d %b}", "profile": tag, "labelled (UTC)": fmt(r.known_at),
                     "invalidation line": "" if pd.isna(r.line) else round(r.line, 5),
                     "invalidated": fmt(r.invalidated_at)})
    layers.append(Layer("Daily profile (arrow at 08:00, dashed = New York must hold)", marks, rows, True, boxes))

    # OTE: one fib, on the most recent leg (older, used legs are taken off the chart; listed in the table)
    st = market_structure(df)
    br = st.breaks[(st.breaks.known_at >= a) & (st.breaks.known_at < b)]
    legs = []
    for r in br.itertuples():
        leg = ses.ote_leg(df, int(df.index.get_indexer([r.origin_time])[0]), r.direction)
        if leg is not None and leg["fixed_at"] < b:
            legs.append(leg)
    legs.sort(key=lambda x: x["fixed_at"])
    boxes, marks, rows = [], [], []
    for leg in legs:
        lv = leg["levels"]
        rows.append({"leg": "bull" if leg["direction"] > 0 else "bear", "anchor (UTC)": fmt(leg["anchor_time"]),
                     "anchor": leg["anchor"], "extreme (UTC)": fmt(leg["extreme_time"]), "extreme": leg["extreme"],
                     "fixed": fmt(leg["fixed_at"]), "0.705": round(lv[0.705], 5), "zone reached": fmt(leg["zone_at"]),
                     "0.705 reached": fmt(leg["ote_705_at"]), "ended": fmt(leg["ended_at"]), "why": leg["end_reason"]})
    if legs:
        leg = legs[-1]
        lv = leg["levels"]
        xp = int(df.index.get_indexer([leg["extreme_time"]])[0])
        end = leg["ended_at"] if pd.notna(leg["ended_at"]) else last
        end = max(end, df.index[min(xp + 20, len(df) - 1)])
        style = {1.0: ("#9e9e9e", 1), 0.79: ("#212121", 1.5), 0.705: ("#f9a825", 1.5), 0.62: ("#212121", 1.5),
                 0.5: ("#9e9e9e", 1), 0.0: ("#9e9e9e", 1)}
        for ratio, (color, width) in style.items():
            start = leg["anchor_time"] if ratio == 1.0 else leg["extreme_time"]
            boxes.append(Box(start, end, lv[ratio], lv[ratio], color, fill=False, width=width,
                             label=f"{ratio:g}".lstrip("0") if ratio not in (0.0, 1.0) else f"{ratio:g}"))
        up = leg["direction"] > 0
        marks += [Marker(leg["anchor_time"], "belowBar" if up else "aboveBar", "#e53935", "circle", ""),
                  Marker(leg["extreme_time"], "aboveBar" if up else "belowBar", "#e53935", "circle", "")]
    layers.append(Layer("OTE fib (most recent leg; red dots = the swings it is drawn from)", marks, rows, True, boxes))

    # dealing range from the higher timeframe's swings
    htf = Timeframe.parse("H4" if tf.minutes < 240 else "D1")
    hd = store.load(symbol, htf, start=a - pd.Timedelta(days=200), end=b)
    dr = ses.dealing_range(df.index, sized_swings(hd)).loc[a:b]
    boxes, seg_start = [], None
    vals = dr.equilibrium.to_numpy()
    for i in range(len(dr)):
        if seg_start is None:
            seg_start = i
        if i == len(dr) - 1 or vals[i + 1] != vals[i]:
            if not np.isnan(vals[i]):
                boxes.append(Box(dr.index[seg_start], dr.index[i], vals[i], vals[i], "#455a64", dashed=True))
            seg_start = None
    layers.append(Layer(f"Dealing range 50% ({htf.value} swings; above = premium)", [], [], False, boxes))

    # yesterday's 50% bias line
    bl = ses.bias_line(h1, d1)
    bl = bl[(bl.known_at < b) & (bl.end.isna() | (bl.end > a))]
    boxes = [Box(r.known_at, min(r.end, last) if pd.notna(r.end) else last, r.level, r.level, "#8e24aa")
             for r in bl.itertuples()]
    rows = [{"day": f"{d:%a %d %b}", "yesterday's 50%": round(r.level, 5), "first H1 close above": fmt(r.first_close_above),
             "first H1 close below": fmt(r.first_close_below)} for d, r in bl.iterrows()]
    layers.append(Layer("Yesterday's 50% (bias line)", [], rows, True, boxes))
    for ly in layers:                      # keep everything inside the week shown
        ly.boxes = [dataclasses.replace(x, start=max(x.start, a)) for x in ly.boxes if x.end > a and x.start < b]
        ly.markers = [m for m in ly.markers if a <= m.time < b]
    return layers


SESSION_NOTES = ("All times of day are New York time; candles are Deriv's. <b>Killzone boxes</b> span each window "
                 "from its high to its low (blue London, green NY AM, orange London close, teal NY PM for indices, "
                 "dashed red Silver Bullet 10:00-11:00); a setup gets at most one killzone ★. <b>Opens</b>: lines from "
                 "the open price at 18:00, midnight, 02:00, 08:30, 10:00 (and 09:30 on indices) until 17:00. "
                 "<b>Daily profile</b> arrow at 08:00 (tick <i>7-hour candles</i> to see them): "
                 "18R / 01R = 18:00 or 01:00 reversal, NY should continue; the dashed pink line is the 01:00 candle's "
                 "50% that New York must hold. 08R is labelled after the fact (15:00). <b>OTE</b>: after each structure "
                 "break; only the most recent leg is drawn, as a plain fib (grey 1 / 0.5 / 0, black 0.62 and 0.79, orange "
                 "0.705), from the two swings marked with red dots. Earlier legs are listed in the table. <b>Purple line</b>: "
                 "yesterday's 50%; the table shows the first H1 close above / below it. Busier layers start unticked. "
                 "No ATR is used in this step.")


def _clip(layers, a, b):
    for ly in layers:
        ly.boxes = [dataclasses.replace(x, start=max(x.start, a)) for x in ly.boxes if x.end > a and x.start < b]
        ly.markers = [m for m in ly.markers if a <= m.time < b]
    return layers


def crt_layers(df: pd.DataFrame, a: pd.Timestamp, b: pd.Timestamp, symbol: str, store, tf) -> list[Layer]:
    fmt = lambda t: "" if pd.isna(t) else f"{t:%a %d %b %H:%M}"
    last = df.index[-1]
    step = pd.Timedelta(minutes=tf.minutes)
    z = crtm.crt(df)
    z = z[(z.known_at >= a) & (z.known_at < b)].reset_index(drop=True)   # two formations can share a candle
    parts = {}
    for name, _ in crtm.PARTNERS.get(symbol.upper(), []):
        try:
            parts[name] = store.load(name, tf, start=a - pd.Timedelta(days=5), end=b)
        except Exception:
            pass
    sm = crtm.smt(z, df, parts, symbol) if len(z) else pd.DataFrame(index=z.index)
    ltf_tf = Timeframe.parse({240: "M15", 60: "M5", 1440: "H1"}.get(tf.minutes, "M15"))
    ltf = store.load(symbol, ltf_tf, start=a - pd.Timedelta(days=2), end=b)
    lc = find_cisd(ltf) if len(ltf) else None
    confs = [crtm.ltf_confirmation(r, ltf, lc, tf.minutes) if lc is not None else {"cisd_at": pd.NaT, "c2_entry": False}
             for _, r in z.iterrows()]
    ok = np.array([pd.notna(c["cisd_at"]) for c in confs], bool)
    partners = [n for n, _ in crtm.PARTNERS.get(symbol.upper(), [])]
    m_ok, m_all, rows = [], [], []
    for t, r in z.iterrows():
        up = r.direction > 0
        tags = ["SMT"] if len(sm) and sm.at[t, "smt"] else []
        txt = ("C2" if r.formation == "C2 closure" else "C3") + (" " + " ".join(tags) if tags else "")
        mk = Marker(r.known_at, "belowBar" if up else "aboveBar", "#00897b" if up else "#d81b60",
                    "arrowUp" if up else "arrowDown", txt)
        (m_ok if ok[t] else m_all).append(mk)
        conf = confs[t]
        rows.append({"known (UTC)": fmt(r.known_at), "formation": r.formation, "side": "bull" if up else "bear",
                     "C1 high": r.c1_high, "C1 low": r.c1_low, "protected": r.protected, "TP1": round(r.tp1, 5),
                     "TP2": round(r.tp2, 5), "C2 past C1 50%": "yes" if r.c2_beyond_mid else "",
                     f"{ltf_tf.value} CISD in time": fmt(conf["cisd_at"]), "C2 entry ok": "yes" if conf.get("c2_entry") else "",
                     "SMT": ", ".join(n for n in partners if len(sm) and bool(sm.at[t, f"smt_{n}"]) ) if len(sm) and partners else "",
                     "PSP": "yes" if len(sm) and sm.at[t, "psp"] else "", "stronger": sm.at[t, "stronger"] if len(sm) else "",
                     "TP1 hit": fmt(r.tp1_at), "TP2 hit": fmt(r.tp2_at), "failed": fmt(r.failed_at),
                     "expanded": "yes" if r.expanded else "", "50% held": "yes" if r.hold_50 else "", "candle 4": r.candle4})
    layers = [Layer(f"CRT confirmed by a {ltf_tf.value} CISD in time", m_ok, rows, True),
              Layer("Other C2 / C3 closures (no confirmation)", m_all, [], False)]

    # lines and projections only for the most recent confirmed formation
    boxes, pboxes = [], []
    done = np.flatnonzero(ok)
    if len(done):
        t = done[-1]
        r, conf = z.iloc[t], confs[t]
        end = r.failed_at if pd.notna(r.failed_at) else (r.tp2_at if pd.notna(r.tp2_at) else last)
        end = max(end, r.known_at + 6 * step)
        boxes += [Box(r.c1_time, end, r.c1_high, r.c1_high, "#616161", fill=False, label="C1 high"),
                  Box(r.c1_time, end, r.c1_low, r.c1_low, "#616161", fill=False, label="C1 low"),
                  Box(r.c1_time, end, r.c1_mid, r.c1_mid, "#9e9e9e", fill=False, dashed=True, label="50%"),
                  Box(r.c2_time, end, r.protected, r.protected, "#e53935", fill=False, dashed=True, label="protected")]
        one, zero = conf["extreme"], conf["zero_anchor"]
        for lab, price, colr in [("1", one, "#9e9e9e"), ("0", zero, "#9e9e9e")] + \
                [(f"{k:g}", v, "#616161") for k, v in conf["proj"].items()]:
            pboxes.append(Box(r.c2_time, end, price, price, colr, fill=False, label=lab))
    layers.append(Layer("Most recent confirmed CRT: C1 range, 50%, protected swing", [], [], True, boxes))
    layers.append(Layer("Projections for it (1 = sweep, 0 = the run's first candle)", [], [], True, pboxes))
    return _clip(layers, a, b)


CRT_NOTES = ("Candles are Deriv's. Arrows = CRT formations when they became known: <b>C2</b> = C2 closure (C2's wick "
             "beyond C1, close back inside), <b>C3</b> = C3 closure (C2 closed beyond C1, C3 held C2's extreme and closed "
             "back over C2's body). Grey lines = C1 high / low (dashed = 50%), red dashed = the protected swing, drawn "
             "for the most recent one. <b>SMT</b> on the arrow = a partner didn't take its C1 extreme. The table "
             "shows the lower-timeframe CISD that confirmed it in time (before C2 closes; for a C3 closure before C3 "
             "closes and C3 closing past its line), whether a C2 entry was allowed, PSP, the stronger asset, and the "
             "outcome. Only the most recent confirmed CRT gets lines and its projection fib; tick <i>Other closures</i> to "
             "see every raw C2 / C3 closure (about 1.5 a day on H4: the key-level, alignment and grade filters that "
             "make them rare are Phase 3).")


def amd_layers(df: pd.DataFrame, a: pd.Timestamp, b: pd.Timestamp, symbol: str, store, tf) -> list[Layer]:
    fmt = lambda t: "" if pd.isna(t) else f"{t:%a %d %b %H:%M}"
    am = crtm.amd(df)
    am = am[(am.known_at >= a) & (am.known_at < b)]
    boxes, rows = [], []
    step = pd.Timedelta(minutes=tf.minutes)
    for t, r in am.iterrows():
        up = r.direction > 0
        man_top, man_bot = (r.range_low, r.extreme) if up else (r.extreme, r.range_high)
        dist_top, dist_bot = (r.dist_extreme, r.range_low) if up else (r.range_high, r.dist_extreme)
        dist_end = max(r.dist_end, r.known_at + step)
        boxes += [Box(r.range_start, r.range_end, r.range_high, r.range_low, "#78909c", label="Accumulation", label_below=True),
                  Box(r.sweep_at, r.known_at, man_top, man_bot, "#fb8c00", label="Manipulation", label_below=True),
                  Box(r.known_at, dist_end, dist_top, dist_bot, "#26a69a" if up else "#ef5350",
                      label="Distribution", label_below=True)]
        rows.append({"side": "bull" if up else "bear", "accumulation (UTC)": f"{fmt(r.range_start)} - {fmt(r.range_end)}",
                     "range high": r.range_high, "range low": r.range_low, "manipulation from (UTC)": fmt(r.sweep_at),
                     "manipulation extreme": r.extreme, "beyond day open ★": "yes" if r.beyond_open else "",
                     "back inside (UTC)": fmt(r.known_at),
                     "distribution reached": r.dist_extreme, "TP1 (50%) hit": fmt(r.tp1_at),
                     "TP2 (other side) hit": fmt(r.tp2_at), "failed": fmt(r.failed_at)})
    layers = [Layer("AMD: accumulation, manipulation, distribution", [], rows, True, boxes)]
    d1 = store.load(symbol, Timeframe.parse("D1"), start=a - pd.Timedelta(days=20), end=b)
    lr = crtm.london_reversals(df, d1, find_cisd(df))
    lr = lr[(lr.known_at >= a) & (lr.known_at < b)]
    marks = [Marker(r.cisd_at, "belowBar" if r.direction > 0 else "aboveBar", "#1565c0",
                    "circle", "LR") for _, r in lr.iterrows()]
    rows = [{"day": f"{d:%a %d %b}", "side": "bull" if r.direction > 0 else "bear", "London took": r.level,
             "CISD (UTC)": fmt(r.cisd_at)} for d, r in lr.iterrows()]
    layers.append(Layer("London-reversal days (LR)", marks, rows, True))
    c3 = crtm.d1_c3_days(d1)
    c3 = c3[(c3.index >= a.normalize()) & (c3.index < b)]
    rows = [{"day": f"{d:%a %d %b}", "D1 C3 direction": "bull" if v > 0 else "bear"} for d, v in c3.items()]
    layers.append(Layer("Asia rule: days D1 is in C3 (Asia signals allowed that way only)", [], rows, False))
    return _clip(layers, a, b)


AMD_NOTES = ("<b>AMD</b>: grey box = <b>accumulation</b> (a consolidation of at least 8 candles); orange = "
             "<b>manipulation</b> (the false break out of it, until a displacement candle closes back inside; ★ in "
             "the table when it also went beyond the day's open); green / red = <b>distribution</b> (the move the other way, to the furthest price reached "
             "before a close back past the manipulation extreme). TP1 = the range's 50%, TP2 = the other side. "
             "<b>LR</b> = London-reversal day: London took the previous day's high or low, a CISD printed inside London, "
             "and New York closed beyond London's close (labelled after the day). The last table lists the days the "
             "Asia rule allows signals. The consolidation rule uses 1.5 x the swing size unit (ATR-based, spec 7.3).")


BIAS_COLOURS = {1: "#26a69a", -1: "#ef5350", 0: "#bdbdbd"}
STATE_COLOURS = {"full alignment": None, "weekly neutral": None, "weekly against": "#fb8c00",
                 "counter-trend": "#fb8c00", "waiting for H4": "#bdbdbd", "no context": "#bdbdbd"}


def bias_layers(df: pd.DataFrame, a: pd.Timestamp, b: pd.Timestamp, symbol: str, store, tf) -> list[Layer]:
    from .strategy import bias as biasm
    fmt = lambda t: "" if pd.isna(t) else f"{t:%a %d %b %H:%M}"
    load = lambda name, days: store.load(symbol, Timeframe.parse(name), start=a - pd.Timedelta(days=days), end=b)
    view = df[(df.index >= a) & (df.index < b)]
    bz = biasm.htf_bias(view.index, load("W1", 900), load("D1", 250), load("H4", 60))
    step = pd.Timedelta(minutes=tf.minutes)
    boxes, rows = [], []
    side = {1: "bull", -1: "bear", 0: "neutral"}

    def runs(values):
        key = (values != values.shift()).cumsum()
        for _, g in values.groupby(key, sort=False):
            yield g.index[0], g.index[-1], g.iloc[0]

    for row, col in ((1, "h4"), (2, "d1"), (3, "w1")):
        for s0, s1, v in runs(bz[col]):
            boxes.append(Box(s0, s1, 0, 0, BIAS_COLOURS[int(v)], strip=row, label=col.upper()))
    for s0, s1, st in runs(bz.state):
        d = int(bz.direction.at[s0])
        colr = STATE_COLOURS[st] or BIAS_COLOURS[d]
        boxes.append(Box(s0, s1, 0, 0, colr, strip=0, label="bias"))
        r = bz.loc[s0]
        rows.append({"from (UTC)": fmt(s0), "to (UTC)": fmt(s1 + step), "state": st, "trade side": side[d],
                     "W1": f"{side[int(r.w1)]} ({r.w1_source})" if r.w1 else "neutral",
                     "D1": f"{side[int(r.d1)]} ({r.d1_source})" if r.d1 else "neutral",
                     "H4": f"{side[int(r.h4)]} ({r.h4_source})" if r.h4 else "neutral"})
    return [Layer("Bias strips (bottom: bias, H4, D1, W1)", [], rows, True, boxes)]


BIAS_NOTES = ("<b>Strips at the bottom</b>, known only once each timeframe's candle has closed: <b>W1 / D1 / H4</b> "
              "green = bullish, red = bearish, grey = neutral. Each timeframe's direction = its most recent "
              "<b>active CRT</b> (not failed, TP2 not reached), else its last <b>BOS / CHoCH</b> while it holds (a body close "
              "back beyond the swing the break came from cancels it), else neutral. An H4 CRT against D1 only flips H4 once "
              "an H4 BOS / CHoCH confirms it (until then it's a pullback). <b>bias</b> = the combination: "
              "green / red = signals allowed that way (full alignment, or W1 neutral); <b>orange</b> = alert only (W1 against "
              "D1 and H4, or H4 against D1: shown with entries for you to judge); grey = no trade (D1 neutral = no context, "
              "or H4 neutral = waiting). The table lists every change and what set each timeframe.")


def setup_layers(df: pd.DataFrame, a: pd.Timestamp, b: pd.Timestamp, symbol: str, store, tf) -> list[Layer]:
    from .strategy import crt_model as cm
    from .strategy import zone_model as zm
    fmt = lambda t: "" if pd.isna(t) else f"{t:%a %d %b %H:%M}"
    inp = cm.Inputs.load(store, symbol, tf.value, a, b)
    amd = tf.minutes < 60
    sigs, tab = (cm.amd_setups if amd else cm.crt_setups)(inp, a, b)
    ztab = pd.DataFrame()
    if not amd:
        zs, ztab = zm.zone_setups(inp, a, b, zm._load_ltf_partners(store, inp, a, b))
        sigs = sorted(sigs + zs, key=lambda x: x.known_at)
    step = pd.Timedelta(minutes=tf.minutes)
    short = {"CRT": "", "C3 closure": "C3 ", "AMD": "", "S/R": "S/R ", "S&D": "S&D "}

    def bar(s):
        """The chart candle the setup's last candle sits in (zone setups confirm on the lower TF)."""
        lstep = pd.Timedelta(minutes=Timeframe.parse(s.confirm_tf).minutes)
        x = s.known_at - (lstep if s.model in ("S/R", "S&D") else step)
        return df.index[max(int(df.index.searchsorted(x, side="right")) - 1, 0)]
    good, zgood, alerts, weak, rows = [], [], [], [], []
    by_time = {}
    for s in sigs:
        up = s.side > 0
        t = bar(s)                                # marker on the formation's last candle
        if s.alert_only and s.grade < cm.Grade.A:
            weak.append(Marker(t, "belowBar" if up else "aboveBar", "#9e9e9e", "circle", "B"))
        elif s.alert_only:
            alerts.append(Marker(t, "belowBar" if up else "aboveBar", "#fb8c00",
                                 "arrowUp" if up else "arrowDown", short[s.model] + s.label))
        else:
            (zgood if s.model in ("S/R", "S&D") else good).append(
                Marker(t, "belowBar" if up else "aboveBar", "#00897b" if up else "#d81b60",
                       "arrowUp" if up else "arrowDown", short[s.model] + s.label))
            by_time[s.known_at] = s
        rows.append({"known (UTC)": fmt(s.known_at), "model": s.model, "side": "buy" if up else "sell",
                     "grade": s.label, "result": ("alert: " + s.alert_reason) if s.alert_only else "SETUP",
                     "TP1": s.tp1, "TP2": s.tp2, "stars": "; ".join(s.stars), "warnings": "; ".join(s.warnings),
                     "reasons": " | ".join(s.reasons)})
    rows = rows[::-1]                             # newest first
    layers = [Layer("CRT / AMD setups (A / A+, in the bias)", good,
                    [r for r in rows if r["result"] == "SETUP" and r["model"] not in ("S/R", "S&D")], True),
              Layer("S/R and S&D setups (A / A+, in the bias)", zgood,
                    [r for r in rows if r["result"] == "SETUP" and r["model"] in ("S/R", "S&D")], bool(zgood)),
              Layer("Alerts (counter-trend, weekly against, against the 7-hour profile)", alerts,
                    [r for r in rows if r["result"].startswith("alert") and not r["grade"].startswith("B")], False),
              Layer("Grade B (no CISD in time: alert only)", weak, [r for r in rows if r["grade"].startswith("B")], False)]
    boxes = []
    last = by_time[max(by_time)] if by_time else None
    if last is not None and last.model in ("S/R", "S&D") and len(ztab):
        r = ztab[(ztab["known (UTC)"] == last.known_at) & (ztab.result == "setup")].iloc[-1]
        t0, t1 = r["run start"] - 12 * step, last.known_at + 12 * step
        if last.model == "S/R":                  # one line at the outer edge, as you draw S/R
            lvl = r["zone bottom"] if last.side > 0 else r["zone top"]
            boxes.append(Box(t0, t1, lvl, lvl, "#5e35b1", fill=False, width=1.5, label="S/R"))
        else:
            boxes.append(Box(t0, t1, r["zone top"], r["zone bottom"], "#00897b" if last.side > 0 else "#d81b60",
                             label="demand" if last.side > 0 else "supply", label_below=True))
    elif last is not None and len(tab):
        t = last.known_at
        r = tab[tab["known (UTC)"] == t].iloc[-1]
        end = r["failed"] if pd.notna(r["failed"]) else (r["TP2 hit"] if pd.notna(r["TP2 hit"]) else df.index[-1])
        end = max(end, t + 6 * step)
        s0 = r["range_start"] if amd else r["c1_time"]
        if amd:
            boxes.append(Box(r["range_start"], r["range_end"], r["range_high"], r["range_low"], "#78909c",
                             label="Accumulation", label_below=True))
        boxes += [Box(s0, end, r["protected"], r["protected"], "#e53935", fill=False, dashed=True, label="protected"),
                  Box(s0, end, r["TP1"], r["TP1"], "#616161", fill=False, label="TP1"),
                  Box(s0, end, r["TP2"], r["TP2"], "#616161", fill=False, label="TP2")]
    layers.append(Layer("Most recent setup: its zone, or protected swing / TP1 / TP2", [], [], True, boxes))
    return _clip(layers, a, b)


SETUP_NOTES = ("<b>Setups</b> (green / red arrows) = CRT, C3-closure or AMD formations, and <b>S/R</b> / <b>S&D</b> "
               "zone reactions (a lower-timeframe CISD whose run went into a live zone: grade A, A+ with SMT and full "
               "alignment; stars for a sweep at the zone, a rejection candle, RSI / MFI, round number, time) in the "
               "bias direction. CRTs are graded "
               "<b>B</b> (valid CRT, no conflict), <b>A</b> (+ a lower-timeframe CISD in time) or <b>A+</b> (+ SMT and full "
               "W1-D1-H4 alignment); stars rank them inside a grade (the table lists each one). Only A and A+ count. "
               "<b>Alerts</b> (orange, off by default): counter-trend, weekly against (your call: check the entries "
               "yourself) or against today's 7-hour profile in New York. <b>Grade B</b> (grey dots, off): no CISD in time. "
               "Lines: the most recent setup's protected swing (red dashed), TP1 and TP2. Entries, stops, the 2R check "
               "and the filters come in steps 5 and 6; the table's 'no key level' warning stays until Phase 4 decides "
               "whether a key level is required (7.2). The arrow sits on the formation's last candle; the setup is known "
               "when that candle closes.")



def signal_layers(df: pd.DataFrame, a: pd.Timestamp, b: pd.Timestamp, symbol: str, store, tf) -> list[Layer]:
    from .strategy import crt_model as cm
    from .strategy import plan as pl
    from .strategy import zone_model as zm
    fmt = lambda t: "" if t is None or pd.isna(t) else f"{t:%a %d %b %H:%M}"
    num = lambda x: "" if x is None else round(float(x), 5)
    from .strategy import engine
    sigs = engine.signals(store, symbol, tf.value, a, b)
    short = {"CRT": "CRT", "C3 closure": "C3", "AMD": "AMD", "S/R": "S/R", "S&D": "S&D"}
    pos = lambda t: df.index[max(int(df.index.searchsorted(t, side="right")) - 1, 0)]
    good, alerts, filtered, rows = [], [], [], []
    for x in sigs:
        up = x.side > 0
        rr = "" if x.rr_tp1 is None else f" {x.rr_tp1:.1f}R"
        text = f"{short[x.model]} {x.grade}" + (f" {len(x.stars)}★" if x.stars else "") + rr
        p = x.plan
        filt = x.alert_only and (x.alert_reason in p.get("filters", []) or x.alert_reason.startswith("duplicate"))
        mk = Marker(pos(x.known_at), "belowBar" if up else "aboveBar",
                    "#8e24aa" if filt else "#fb8c00" if x.alert_only else ("#00897b" if up else "#d81b60"),
                    "arrowUp" if up else "arrowDown", text)
        (filtered if filt else alerts if x.alert_only else good).append(mk)
        rows.append({"signal (UTC)": fmt(x.known_at), "model": x.model, "side": "buy" if up else "sell",
                     "grade": x.label, "result": ("alert: " + x.alert_reason) if x.alert_only else "SIGNAL",
                     "filters": "; ".join(p.get("filters", [])),
                     "entry": num(x.entry), "entry type": x.entry_type, "stop": num(x.stop), "TP1": num(x.tp1),
                     "TP2": num(x.tp2), "runner": num(x.runner), "RR to TP1": "" if x.rr_tp1 is None else round(x.rr_tp1, 2),
                     "filled": fmt(p.get("filled_at")), "timing": p.get("timing", ""), "time exit": fmt(p.get("time_exit")),
                     "fallback (close) RR": "" if p.get("fallback_rr") is None else round(p["fallback_rr"], 2),
                     "stars": "; ".join(x.stars), "warnings": "; ".join(x.warnings), "reasons": " | ".join(x.reasons),
                     "_f": filt})
    rows = rows[::-1]
    layers = [Layer("Signals (A / A+, 2R or more, in the bias)", good, [r for r in rows if r["result"] == "SIGNAL"], True),
              Layer("Filtered out (Friday PM, holiday, Asia rule, dealing-range half, continuation blocker, duplicate)",
                    filtered, [r for r in rows if r["result"] != "SIGNAL" and r["_f"]], False),
              Layer("Alerts with a plan (under 2R, counter-trend, weekly against, against the profile)", alerts,
                    [r for r in rows if r["result"] != "SIGNAL" and not r["_f"]], False)]
    for l in layers:
        for r in l.rows:
            r.pop("_f", None)
    boxes = []
    live = [x for x in sigs if not x.alert_only]
    if live:
        x = live[-1]
        step = pd.Timedelta(minutes=tf.minutes)
        t0, t1 = x.known_at, max(x.plan.get("time_exit") or x.known_at, x.known_at) + 8 * step
        for lab, price, colr, dash in (("entry", x.entry, "#1e88e5", False), ("stop", x.stop, "#e53935", True),
                                        ("TP1", x.tp1, "#43a047", False), ("TP2", x.tp2, "#43a047", False),
                                        ("runner", x.runner, "#9e9e9e", True)):
            if price is not None:
                boxes.append(Box(t0, t1, price, price, colr, fill=False, dashed=dash, label=lab))
    layers.append(Layer("Most recent signal: entry, stop, TP1, TP2, runner", [], [], True, boxes))
    return _clip(layers, a, b)


SIGNAL_NOTES = ("<b>Signals</b> = graded setups (A / A+, in the bias) with a full plan and TP1 at least 2R: the arrow sits on "
                "the candle when the signal fires (the OTE leg is fixed: the retrace has started). The label shows the "
                "model, grade, number of stars (listed in the table) and RR to TP1. <b>Entry</b> = a limit at a PD array of the confirmation move inside "
                "0.62-0.79 (its FVG / gap at start, CE or fill, or an order block's mean threshold), else at 0.705. "
                "<b>Stop</b> = beyond the protected swing by 0.1 x ATR(14) of the confirmation timeframe (+ spread on "
                "sells). <b>Targets</b>: CRT / C3 / AMD keep theirs; S/R and S&D take the nearest untaken draw on "
                "liquidity or opposing zone, then the next. <b>Runner</b> = the next untaken DOL beyond TP2, else the -2 "
                "projection (-1 for a large leg). Lines: the most recent signal's entry (blue), stop (red dashed), TP1 / "
                "TP2 (green), runner (grey dashed). The table's 'filled', 'timing' and 'time exit' columns look ahead: "
                "they are for your review and the Phase 4 backtest, never used by the signal itself. Alerts (orange, off) "
                "include setups under 2R. <b>Filtered out</b> (purple, off) = signals that a step 6 filter stopped: "
                "Friday after 12:00 NY, a bank holiday of the pair, the Asia rule, the wrong half of the dealing range, "
                "a continuation blocker, or a duplicate of a better signal on the same setup; the 'filters' column "
                "says which.")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("symbol")
    ap.add_argument("timeframe")
    ap.add_argument("start", help="first day shown, e.g. 2026-11-02")
    ap.add_argument("end", help="day after the last day shown, e.g. 2026-11-07")
    ap.add_argument("--show", choices=["swings", "fvg", "structure", "blocks", "zones", "liquidity", "sessions", "crt", "amd", "bias", "setups", "signals"], default="swings", help="what to mark up")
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
    view = df[(df.index >= a) & (df.index < b)]
    if args.show == "fvg":
        layers, notes, what = fvg_layers(df[df.index < b], a, b), FVG_NOTES, "fair value gaps"
    elif args.show == "blocks":
        layers, notes, what = block_layers(df[df.index < b], a, b), BLOCK_NOTES, "order blocks"
    elif args.show == "liquidity":
        layers, notes, what = (liquidity_layers(df[df.index < b], a, b, args.symbol, store, tf), LIQ_NOTES,
                               "liquidity levels")
    elif args.show == "crt":
        layers, notes, what = crt_layers(df[df.index < b], a, b, args.symbol, store, tf), CRT_NOTES, "CRT"
    elif args.show == "bias":
        layers, notes, what = bias_layers(df[df.index < b], a, b, args.symbol, store, tf), BIAS_NOTES, "higher-timeframe bias"
    elif args.show == "setups":
        layers, notes, what = setup_layers(df[df.index < b], a, b, args.symbol, store, tf), SETUP_NOTES, "graded setups"
    elif args.show == "signals":
        layers, notes, what = signal_layers(df[df.index < b], a, b, args.symbol, store, tf), SIGNAL_NOTES, "signals with trade plans"
    elif args.show == "amd":
        layers, notes, what = amd_layers(df[df.index < b], a, b, args.symbol, store, tf), AMD_NOTES, "AMD and London reversals"
    elif args.show == "sessions":
        layers, notes, what = (session_layers(df[df.index < b], a, b, args.symbol, store, tf), SESSION_NOTES,
                               "sessions, opens, profile, OTE")
    elif args.show == "zones":
        layers, notes, what = zone_layers(df[df.index < b], a, b), ZONE_NOTES, "support & resistance, supply & demand"
    elif args.show == "structure":
        layers, notes, what = structure_layers(df[df.index < b], a, b), STRUCTURE_NOTES, "market structure"
    else:
        layers, what = swing_layers(df, a, b), "swing points"
        notes = ("<b>Proposed rule</b> (blue): a 2-candle fractal that stands out on both sides: the move <i>into</i> it "
                 "(from the last higher high / lower low) and the move <i>out</i> of it (before the level breaks) are both "
                 "at least 2 × the average ATR(14) of the last 100 candles. Tick the other layers to compare 1.5 and 2.5 ATR, "
                 "or the old rule. <b>Grey 'r'</b>: swings removed because the candle opened in the rollover window "
                 "(16:45-18:30 New York). The table lists when each swing became known: the engine cannot use a swing "
                 "before that candle closes.")
    suffix = "" if args.show == "swings" else f"_{args.show}"
    out = ROOT / "data" / "charts" / f"{args.symbol}_{tf.value}_{a:%Y-%m-%d}_{b:%Y-%m-%d}{suffix}.html"
    save(chart_html(view, f"{args.symbol} {tf.value}: {what}, {a:%d %b} - {b:%d %b %Y}", layers, notes,
                    bottom_margin=0.3 if args.show == "bias" else 0.1), out)
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
