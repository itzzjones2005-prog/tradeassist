"""Chart review of divergence setups (Phase 4 step 5, in-sample only).

Variant A: divergence at the sweep required, 0.79 entry, the plan's stop, 2R target, today's spreads. A mix of
H4 winners (reached 2R) and losers (stopped) from 2020-2023, shuffled, the result hidden until you click.
Each chart is the confirmation TF (M15) with an RSI pane:
- the dotted lines join the prior extreme (the highest / lowest of the 30 candles before the sweep) and the
  sweep's extreme, on price and on RSI: price made the new extreme, RSI did not;
- entry (blue), stop (red), 2R target (green); markers at the signal, the fill and the exit.

    python -m tradeassist.backtest.setup_review     -> data/backtest/explore/setup_review.html
"""
from __future__ import annotations

import html
import re
import math
import json
import random
import sys
from pathlib import Path

import pandas as pd

from ..data.history import HistoryStore
from ..primitives.indicators import mfi as mfi_ind
from ..primitives.indicators import rsi as rsi_ind
from ..strategy.plan import point_size
from . import explore, runner
from .portfolio import in_core
from .simulator import order_windows

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "data" / "backtest" / "explore" / "setup_review.html"
LOOKBACK = 30


def pick(n_each: int = 8, seed: int = 11) -> pd.DataFrame:
    df = pd.read_pickle(ROOT / "data" / "backtest" / "explore" / "variants_in_sample.pkl")
    g = df[(df.stop_rule == "plan") & (df.spreads == "2026 spreads") & (df.tf == "H4")].copy()
    g["r"] = explore.result(g, 2.0)
    g = g.dropna(subset=["r"])
    g = g[(g.r >= 2) | g.stopped]
    rng = random.Random(seed)
    out = []
    for won in (True, False):
        pool = g[(g.r >= 2) == won]
        # spread over markets and models: one at a time from each (symbol, model) group in turn
        groups = [list(x.index) for _, x in pool.groupby(["symbol", "model"])]
        for gr in groups:
            rng.shuffle(gr)
        rng.shuffle(groups)
        while len([i for i in out if (g.loc[i, "r"] >= 2) == won]) < n_each and any(groups):
            for gr in groups:
                if gr and len([i for i in out if (g.loc[i, "r"] >= 2) == won]) < n_each:
                    out.append(gr.pop())
    sel = g.loc[out].copy()
    return sel.sample(frac=1, random_state=seed).reset_index(drop=True)


def _ts(t) -> int:
    return int(pd.Timestamp(t).timestamp())


def build(sel: pd.DataFrame) -> Path:
    from ..viz import _library
    st = HistoryStore(ROOT / "data" / "history")
    cards, data = [], []
    for i, row in sel.iterrows():
        month = f"{row.signal_at:%Y-%m}"
        sig = next(s for s in runner.load(row.symbol, row.tf, month, month)
                   if s.known_at == row.signal_at and s.side == row.side and s.model == row.model and in_core(s))
        p = sig.plan or {}
        t_sweep = p.get("sweep_from") or p.get("setup_at")
        end = row.stop_at if pd.notna(row.stop_at) else row.t2r_at
        ltf = st.load(row.symbol, "M15", start=t_sweep - pd.Timedelta(days=4), end=end + pd.Timedelta(hours=12))
        r = rsi_ind(ltf.close)
        # the divergence points (as the engine measures them)
        w = ltf[(ltf.index >= t_sweep) & (ltf.index <= p.get("cisd_at", sig.known_at))]
        prior = ltf[ltf.index < t_sweep].iloc[-LOOKBACK:]
        d = row.side
        if w.empty or prior.empty:
            continue
        ts_ = w.low.idxmin() if d == 1 else w.high.idxmax()
        tp_ = prior.low.idxmin() if d == 1 else prior.high.idxmax()
        px = lambda t: float(ltf.loc[t].low if d == 1 else ltf.loc[t].high)
        show = ltf[(ltf.index >= prior.index[0] - pd.Timedelta(hours=2)) & (ltf.index <= end + pd.Timedelta(hours=4))]
        rr = r.reindex(show.index)
        target = row.entry + d * 2 * abs(row.entry - row.stop)
        # the M15 entry leg that was filled, its OTE zone (0.62-0.79) and the CISD
        f15 = lambda t: show.index[max(0, show.index.searchsorted(pd.Timestamp(t), side="right") - 1)]
        anc = float(p.get("leg_anchor", row.stop))
        wins = order_windows(sig, ltf, level=0.79)
        used = next((x for x in wins if x[2] is not None and abs(x[2] - row.entry) < 1e-9), wins[0])
        ext = (row.entry - 0.79 * anc) / 0.21                        # entry = extreme + 0.79 (anchor - extreme)
        z62 = ext + 0.62 * (anc - ext)
        lf = pd.Timestamp(p.get("leg_from", t_sweep))
        seg = ltf[(ltf.index >= lf) & (ltf.index < used[0])]
        ext_t = (seg.high.idxmax() if d == 1 else seg.low.idxmin()) if len(seg) else used[0]
        cisd_t = p.get("cisd_at")
        lvl = next((float(m.group(1)) for x in sig.reasons for m in [re.search(r"CISD.*?level ([\d.]+)", x)] if m), None)
        won = row.r >= 2
        ex_t = row.t2r_at if won else row.stop_at
        data.append({
            "candles": [{"time": _ts(t), "open": float(c.open), "high": float(c.high), "low": float(c.low),
                         "close": float(c.close)} for t, c in show.iterrows()],
            "rsi": [{"time": _ts(t), "value": round(float(v), 2)} for t, v in rr.dropna().items()],
            "pdiv": [{"time": _ts(tp_), "value": px(tp_)}, {"time": _ts(ts_), "value": px(ts_)}],
            "rdiv": [{"time": _ts(tp_), "value": round(float(r.get(tp_)), 2)},
                     {"time": _ts(ts_), "value": round(float(r.get(ts_)), 2)}],
            "lines": {"entry": row.entry, "stop": row.stop, "target": target},
            "prec": max(0, round(-math.log10(point_size(row.symbol, row.entry)))),
            "side": int(d), "sig_t": _ts(show.index[show.index.searchsorted(sig.known_at) - 1]),
            "exit_t": _ts(ex_t.floor("15min")),
            "leg": [{"time": _ts(f15(lf)), "value": anc}, {"time": _ts(f15(ext_t)), "value": float(ext)}]
                   if f15(ext_t) > f15(lf) else [],
            "zone": {"from": _ts(f15(used[0])), "lo": float(min(z62, row.entry)), "hi": float(max(z62, row.entry)),
                     "z62": float(z62), "z79": float(row.entry)},
            "cisd": ({"from": _ts(f15(cisd_t)), "to": _ts(f15(sig.known_at)), "level": lvl}
                     if cisd_t is not None and lvl is not None else None),
            "reanchored": used[3] != "first leg",
            "markers": sorted([
                {"time": _ts(show.index[show.index.searchsorted(sig.known_at) - 1]), "position": "aboveBar" if d == -1 else "belowBar",
                 "color": "#555", "shape": "circle", "text": "signal"},
                {"time": _ts(ts_), "position": "belowBar" if d == 1 else "aboveBar", "color": "#8e24aa",
                 "shape": "arrowUp" if d == 1 else "arrowDown", "text": "sweep"},
                *([{"time": _ts(f15(cisd_t)), "position": "aboveBar" if d == 1 else "belowBar", "color": "#fb8c00",
                    "shape": "circle", "text": "CISD"}] if cisd_t is not None else []),
                {"time": _ts(row.filled_at.floor("15min")), "position": "aboveBar" if d == -1 else "belowBar",
                 "color": "#1e88e5", "shape": "arrowUp" if d == 1 else "arrowDown", "text": "fill"},
                {"time": _ts(ex_t.floor("15min")), "position": "aboveBar", "color": "#888", "shape": "square",
                 "text": "exit", "result": True}], key=lambda m: m["time"]),
        })
        stars = "".join(f"<li>{html.escape(s)}</li>" for s in sig.stars)
        reasons = "".join(f"<li>{html.escape(s)}</li>" for s in sig.reasons if not s.startswith(("fallback", "TP")))
        k = len(data) - 1
        cards.append(f"""<div class="card"><h2>R{k + 1:02d} · {row.symbol} H4 {html.escape(row.model)} · {'buy' if d == 1 else 'sell'}
 · signal {sig.known_at:%a %d %b %Y %H:%M} UTC</h2>
<div class="row"><div class="charts"><div id="p{k}" class="price"></div><div id="r{k}" class="rsi"></div></div>
<div class="side"><b>Why it's a setup</b><ul>{reasons}</ul><b>Stars ({len(sig.stars)})</b><ul>{stars}</ul>
<p>Stop {abs(row.entry - row.stop) / point_size(row.symbol, row.entry):.0f} points from the entry.{' <b>Re-anchored leg.</b>' if used[3] != "first leg" else ''}</p>
<button onclick="reveal({k})">Show the result</button>
<p id="res{k}" class="res" style="display:none">{'<span class="w">Reached 2R</span>' if won else '<span class="l">Stopped out</span>'}
 ({row.r:+.2f}R) at {ex_t:%a %d %b %H:%M}</p></div></div></div>""")
    page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Divergence setups: chart review</title>
<style> body {{ font-family: system-ui, sans-serif; margin: 16px; background:#fafafa; color:#222 }}
 h1 {{ font-size: 18px }} h2 {{ font-size: 14px; margin: 0 0 6px }} .sub {{ color:#555; font-size:13px; max-width: 1000px; line-height:1.45 }}
 .card {{ background:#fff; border:1px solid #ddd; padding:10px; margin:14px 0 }} .row {{ display:flex; gap:12px }}
 .charts {{ flex: 1; min-width: 0 }} .price {{ height: 360px }} .rsi {{ height: 130px; border-top:1px solid #eee }}
 .side {{ width: 300px; font-size: 12px }} .side ul {{ margin: 2px 0 8px; padding-left: 16px }}
 .w {{ color:#2e7d32; font-weight:600 }} .l {{ color:#c62828; font-weight:600 }} button {{ font-size: 12px }}</style></head><body>
<h1>Divergence setups: chart review (H4, 2020-2023)</h1>
<div class="sub">{len(cards)} setups with RSI or MFI divergence at the sweep, taken as variant A: 0.79 entry, your stop,
2R target, today's spreads. Half reached 2R and half were stopped, in random order, the result hidden until you click.
M15 candles (the confirmation timeframe) with RSI(14) below. Lower-timeframe confirmation, all on M15: the purple arrow is the sweep's extreme, the orange line
the CISD level (from the CISD candle to the signal), the grey dashes the entry leg (from the protected swing to the
leg's extreme), and the blue band its OTE zone from 0.62 to 0.79 (the order sits at 0.79, the band's far edge).
"Re-anchored" means price made a new extreme first, so the leg and zone were redrawn. Each chart opens zoomed on the setup; scroll to zoom out, drag to see what came after.
The position box starts when the signal fires (the
limit order is placed): the blue line is the entry, green up to the 2R target, red down to the stop (flipped for a
sell). Before you click it runs to the end of the chart; after, it stops at the exit. The dotted line joins the prior extreme (of the 30 candles
before the sweep) and the sweep's extreme: price made the new extreme, RSI didn't (when only MFI diverged, the RSI
line may not show it). What would you look for, beyond what the engine checks,
to tell the winners from the losers? Charts by TradingView Lightweight Charts.</div>
{''.join(cards)}
<script>{_library()}</script><script>
const D = {json.dumps(data)};
const charts = [];
function mk(el, h) {{ return LightweightCharts.createChart(el, {{ autoSize: true, layout: {{ background: {{ color:'#fff' }}, textColor:'#333' }},
  grid: {{ vertLines: {{ color:'#f3f3f3' }}, horzLines: {{ color:'#f3f3f3' }} }}, timeScale: {{ timeVisible: true }},
  rightPriceScale: {{ minimumWidth: 70 }} }}); }}
D.forEach((d, k) => {{
  const pc = mk(document.getElementById('p'+k), 360), rc = mk(document.getElementById('r'+k), 130);
  const cs = pc.addCandlestickSeries({{ upColor:'#26a69a', downColor:'#ef5350', wickUpColor:'#26a69a', wickDownColor:'#ef5350', borderVisible:false }});
  const pf = {{ priceFormat: {{ type: 'price', precision: d.prec, minMove: Math.pow(10, -d.prec) }} }};
  cs.applyOptions(pf);
  cs.setData(d.candles);
  [['entry','#1e88e5'],['stop','#e53935'],['target','#43a047']].forEach(([n,c]) =>
    cs.createPriceLine({{ price: d.lines[n], color: c, lineWidth: 1, lineStyle: 2, lineVisible: false, axisLabelVisible: true, title: n }}));
  // long / short position box: green = entry to target, red = entry to stop
  const boxOpts = (c, fill) => ({{ baseValue: {{ type: 'price', price: d.lines.entry }}, lineWidth: 1,
    topLineColor: c, bottomLineColor: c, topFillColor1: fill, topFillColor2: fill, bottomFillColor1: fill, bottomFillColor2: fill,
    lastValueVisible: false, priceLineVisible: false, crosshairMarkerVisible: false }});
  const tpBox = pc.addBaselineSeries(boxOpts('#43a047', 'rgba(67,160,71,0.22)'));
  const slBox = pc.addBaselineSeries(boxOpts('#e53935', 'rgba(229,57,53,0.22)'));
  tpBox.applyOptions(pf); slBox.applyOptions(pf);
  // M15 entry leg (grey dashes), OTE zone 0.62-0.79 (blue band, from when the leg is fixed), CISD level (orange)
  if (d.leg.length) {{ const lg = pc.addLineSeries({{ color:'#424242', lineWidth: 2, lineStyle: 2, lastValueVisible:false, priceLineVisible:false, crosshairMarkerVisible:false }}); lg.setData(d.leg); }}
  const zt = d.candles.map(c => c.time).filter(t => t >= d.zone.from && t <= d.sig_t + 6*3600);
  const zb = pc.addBaselineSeries({{ baseValue: {{ type:'price', price: d.zone.z62 }}, lineWidth: 1, topLineColor:'rgba(30,136,229,0.6)', bottomLineColor:'rgba(30,136,229,0.6)',
    topFillColor1:'rgba(30,136,229,0.16)', topFillColor2:'rgba(30,136,229,0.16)', bottomFillColor1:'rgba(30,136,229,0.16)', bottomFillColor2:'rgba(30,136,229,0.16)',
    lastValueVisible:false, priceLineVisible:false, crosshairMarkerVisible:false }});
  zb.applyOptions(pf); zb.setData(zt.map(t => ({{ time: t, value: d.zone.z79 }})));
  if (d.cisd) {{ const ct = d.candles.map(c => c.time).filter(t => t >= d.cisd.from && t <= d.cisd.to);
    const cl = pc.addLineSeries({{ color:'#fb8c00', lineWidth: 2, lastValueVisible:false, priceLineVisible:false, crosshairMarkerVisible:false }});
    cl.applyOptions(pf); cl.setData(ct.map(t => ({{ time: t, value: d.cisd.level }}))); }}
  const enLine = pc.addLineSeries({{ color: '#1e88e5', lineWidth: 2, lastValueVisible: false, priceLineVisible: false, crosshairMarkerVisible: false }});
  d.drawBox = (until) => {{
    const ts = d.candles.map(c => c.time).filter(t => t >= d.sig_t && t <= until);
    tpBox.setData(ts.map(t => ({{ time: t, value: d.lines.target }})));
    slBox.setData(ts.map(t => ({{ time: t, value: d.lines.stop }})));
    enLine.setData(ts.map(t => ({{ time: t, value: d.lines.entry }})));
  }};
  d.drawBox(d.candles[d.candles.length - 1].time);
  const pm = pc.addLineSeries({{ color:'#8e24aa', lineWidth: 2, lineStyle: 2, lastValueVisible:false, priceLineVisible:false }});
  pm.setData(d.pdiv);
  cs.setMarkers(d.markers.filter(m => !m.result));
  const rs = rc.addLineSeries({{ color:'#7e57c2', lineWidth: 1, lastValueVisible:false, priceLineVisible:false }});
  rs.setData(d.rsi);
  [30,70].forEach(v => rs.createPriceLine({{ price: v, color:'#bbb', lineWidth: 1, lineStyle: 2, axisLabelVisible: false }}));
  const rm = rc.addLineSeries({{ color:'#8e24aa', lineWidth: 2, lineStyle: 2, lastValueVisible:false, priceLineVisible:false }});
  rm.setData(d.rdiv);
  pc.timeScale().subscribeVisibleLogicalRangeChange(r => r && rc.timeScale().setVisibleLogicalRange(r));
  rc.timeScale().subscribeVisibleLogicalRangeChange(r => r && pc.timeScale().setVisibleLogicalRange(r));
  pc.timeScale().fitContent();
  // open zoomed on the setup: from just before the prior extreme to 10 hours after the signal (scroll to see more)
  pc.timeScale().setVisibleRange({{ from: d.pdiv[0].time - 3600, to: Math.min(d.sig_t + 10*3600, d.candles[d.candles.length-1].time) }});
  charts.push([cs, d]);
}});
function reveal(k) {{ document.getElementById('res'+k).style.display = 'block'; const [cs, d] = charts[k]; cs.setMarkers(d.markers); d.drawBox(d.exit_t); }}
</script></body></html>"""
    OUT.write_text(page, encoding="utf-8")
    return OUT


def main(argv=None) -> int:
    print(build(pick()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
