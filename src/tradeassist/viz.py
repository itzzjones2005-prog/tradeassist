"""Review charts: candles plus marked-up primitives, as a standalone HTML page.

Uses TradingView Lightweight Charts 4.2.3 (Apache-2.0), kept in vendor/ (checked
byte-for-byte against the official npm package) and embedded in each page, so the
charts open offline and need no website. Times are UTC, which is Deriv's MT5 server time, so a candle on this
chart has the same time label as on your MT5 chart.
"""
from __future__ import annotations

import html
import json
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

LWC_FILE = (Path(__file__).resolve().parents[2] / "vendor" / "lightweight-charts-4.2.3"
            / "lightweight-charts.standalone.production.js")
LWC_SHA256 = "c7dda807d662a95b3d257119ed315cec669e3bdf5aaece75c480a39307f23540"


def _library() -> str:
    import hashlib
    code = LWC_FILE.read_bytes()
    if hashlib.sha256(code).hexdigest() != LWC_SHA256:
        raise RuntimeError(f"{LWC_FILE} has changed: it no longer matches the checked copy")
    return code.decode("utf-8").replace("</script", "<\\/script")


@dataclass
class Marker:
    time: pd.Timestamp
    position: str           # aboveBar / belowBar
    color: str
    shape: str              # arrowUp / arrowDown / circle / square
    text: str = ""


@dataclass
class Box:
    """A price zone drawn from `start` to `end`: top and bottom lines, plus an optional middle line."""
    start: pd.Timestamp
    end: pd.Timestamp
    top: float
    bottom: float
    color: str
    mid: float | None = None
    dashed: bool = False
    label: str | None = None        # text at the right end (fib levels)
    fill: bool = True               # False = lines only, no background
    width: float = 1.0
    label_below: bool = False       # True = label under the box's lower right corner
    strip: int | None = None        # draw as a fixed-height band at the chart's bottom (row 0 = lowest); prices ignored


@dataclass
class Layer:
    """One togglable group of markers and boxes, with rows for the table under the chart."""
    name: str
    markers: list[Marker] = field(default_factory=list)
    rows: list[dict] = field(default_factory=list)
    on: bool = True
    boxes: list[Box] = field(default_factory=list)


def _t(ts: pd.Timestamp) -> int:
    return int(pd.Timestamp(ts).timestamp())


def chart_html(df: pd.DataFrame, title: str, layers: list[Layer], notes: str = "", bottom_margin: float = 0.1) -> str:
    candles = [{"time": _t(t), "open": r.open, "high": r.high, "low": r.low, "close": r.close}
               for t, r in df.iterrows()]
    lay = [{"name": l.name, "on": l.on,
            "markers": [{"time": _t(m.time), "position": m.position, "color": m.color,
                         "shape": m.shape, "text": m.text} for m in l.markers],
            "boxes": [_box(df, b) for b in l.boxes]}
           for l in layers]
    for l in lay:
        l["boxes"] = [b for b in l["boxes"] if b is not None]
    tables = "".join(_table(l) for l in layers if l.rows)
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>{html.escape(title)}</title>
<style>
 body {{ font-family: system-ui, sans-serif; margin: 16px; background:#fafafa; color:#222 }}
 h1 {{ font-size: 18px; margin: 0 0 4px }} .sub {{ color:#666; font-size:13px; margin-bottom:8px }}
 #chart {{ height: 620px; border:1px solid #ddd; background:#fff }}
 .bar label {{ margin-right:14px; font-size:13px; cursor:pointer }}
 table {{ border-collapse: collapse; font-size: 12px; margin: 10px 0 18px }}
 td, th {{ border:1px solid #ddd; padding:3px 8px; text-align:right }} th {{ background:#f0f0f0 }}
 details {{ margin-top: 10px }} .notes {{ font-size:13px; max-width: 900px; line-height:1.45 }}
</style></head><body>
<h1>{html.escape(title)}</h1>
<div class="sub">Times are UTC (= Deriv MT5 server time). Scroll to zoom, drag to pan. Charts by TradingView Lightweight Charts.</div>
<div class="bar" id="toggles"></div>
<div id="chart"></div>
<div class="notes">{notes}</div>
{tables}
<script>{_library()}</script>
<script>
const candles = {json.dumps(candles)};
const layers = {json.dumps(lay)};
const chart = LightweightCharts.createChart(document.getElementById('chart'), {{
  layout: {{ background: {{ color: '#ffffff' }}, textColor: '#333' }},
  grid: {{ vertLines: {{ color: '#f2f2f2' }}, horzLines: {{ color: '#f2f2f2' }} }},
  timeScale: {{ timeVisible: true, secondsVisible: false }},
  crosshair: {{ mode: 0 }},
}});
const series = chart.addCandlestickSeries({{ upColor:'#26a69a', downColor:'#ef5350', borderVisible:false,
  wickUpColor:'#26a69a', wickDownColor:'#ef5350', priceFormat: {{ type:'price', precision: {_precision(df)}, minMove: {10 ** -_precision(df)} }} }});
series.setData(candles);
series.priceScale().applyOptions({{ scaleMargins: {{ top: 0.1, bottom: {bottom_margin} }} }});
// Zones are drawn on a transparent canvas laid over the chart, by candle position.
const host = document.getElementById('chart');
host.style.position = 'relative';
const cv = document.createElement('canvas');
cv.style.cssText = 'position:absolute;left:0;top:0;pointer-events:none;z-index:3';
host.appendChild(cv);
function drawBoxes() {{
  // Sit exactly on the chart's main drawing area (its first canvas), whatever its offset.
  const pane = host.querySelector('canvas');
  if (!pane || pane === cv) return;
  const hr = host.getBoundingClientRect(), pr = pane.getBoundingClientRect();
  const left = pr.left - hr.left - host.clientLeft, top = pr.top - hr.top - host.clientTop;
  const w = pr.width, h = pr.height, dpr = window.devicePixelRatio || 1;
  if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) {{
    cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr);
  }}
  cv.style.left = left + 'px'; cv.style.top = top + 'px'; cv.style.width = w + 'px'; cv.style.height = h + 'px';
  const g = cv.getContext('2d');
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.clearRect(0, 0, w, h);
  const ts = chart.timeScale();
  g.save(); g.beginPath(); g.rect(0, 0, w, h); g.clip();
  layers.filter(l => l.on).forEach(l => l.boxes.forEach(b => {{
    const half = ts.options().barSpacing * 0.45;          // logicalToCoordinate only takes whole candles
    const xa = ts.logicalToCoordinate(b.a), xb = ts.logicalToCoordinate(b.b);
    if (xa === null || xb === null) return;
    const x1 = xa - half, x2 = xb + half;
    if (b.strip !== null && b.strip !== undefined) {{     // a band in pixels at the bottom of the chart
      const yb = h - 34 - b.strip * 16;      // clear of the TradingView logo
      g.globalAlpha = 0.55; g.fillStyle = b.color; g.fillRect(x1, yb - 12, x2 - x1, 12);
      if (b.label) {{ g.globalAlpha = 1; g.fillStyle = '#212121'; g.font = 'bold 10px sans-serif';
        g.textBaseline = 'middle'; g.textAlign = 'left'; g.fillText(b.label, 4, yb - 6); }}
      return;
    }}
    const y1 = series.priceToCoordinate(b.top), y2 = series.priceToCoordinate(b.bottom);
    if (x1 === null || x2 === null || y1 === null || y2 === null) return;
    if (b.fill !== false) {{ g.globalAlpha = 0.16; g.fillStyle = b.color; g.fillRect(x1, y1, x2 - x1, y2 - y1); }}
    g.globalAlpha = 0.9; g.strokeStyle = b.color; g.lineWidth = b.width || 1; g.setLineDash(b.dashed ? [5, 3] : []);
    if (b.top === b.bottom) {{ g.beginPath(); g.moveTo(x1, y1); g.lineTo(x2, y1); g.stroke(); }}
    else g.strokeRect(x1, y1, x2 - x1, y2 - y1);
    if (b.label) {{ g.globalAlpha = 1; g.fillStyle = b.color; g.font = '11px sans-serif'; g.textBaseline = 'middle';
      g.textAlign = 'right';
      // a box label that doesn't fit under its box shows only its first letter (zoom in for the full word)
      const txt = (b.below && g.measureText(b.label).width > (x2 - x1) * 2.0) ? b.label[0] : b.label;
      if (b.below) g.fillText(txt, x2, Math.max(y1, y2) + 9); else g.fillText(txt, x2 - 2, y1 - 6);
      g.textAlign = 'left'; }}
    if (b.mid !== null) {{
      const ym = series.priceToCoordinate(b.mid);
      g.globalAlpha = 0.7; g.setLineDash([2, 3]); g.beginPath(); g.moveTo(x1, ym); g.lineTo(x2, ym); g.stroke();
    }}
  }}));
  g.restore();
}}
(function loop() {{ drawBoxes(); requestAnimationFrame(loop); }})();
function redraw() {{
  const m = layers.filter(l => l.on).flatMap(l => l.markers).sort((a, b) => a.time - b.time);
  series.setMarkers(m);
}}
const bar = document.getElementById('toggles');
layers.forEach((l, i) => {{
  const lab = document.createElement('label');
  lab.innerHTML = `<input type="checkbox" ${{l.on ? 'checked' : ''}}> ${{l.name}} (${{l.markers.length + l.boxes.length}})`;
  lab.querySelector('input').onchange = e => {{ layers[i].on = e.target.checked; redraw(); }};
  bar.appendChild(lab);
}});
redraw();
chart.timeScale().fitContent();
// Re-fit when the page settles (the width can change once the toggles and tables are laid out).
new ResizeObserver(() => {{ chart.applyOptions({{ width: document.getElementById('chart').clientWidth }});
  chart.timeScale().fitContent(); }}).observe(document.getElementById('chart'));
window.addEventListener('load', () => setTimeout(() => chart.timeScale().fitContent(), 50));
</script></body></html>"""


def _box(df: pd.DataFrame, b: Box) -> dict | None:
    """A box in candle positions: from the first candle at/after start to the last candle at/before end."""
    i = int(df.index.searchsorted(b.start, side="left"))
    j = int(df.index.searchsorted(b.end, side="right")) - 1
    if i >= len(df) or j < i:
        return None
    return {"a": i, "b": j, "top": b.top, "bottom": b.bottom, "mid": b.mid, "color": b.color, "dashed": b.dashed,
            "label": b.label, "fill": b.fill, "width": b.width, "below": b.label_below, "strip": b.strip}


def _precision(df: pd.DataFrame) -> int:
    p = df.close.iloc[-1] if len(df) else 1
    return 5 if p < 20 else 3 if p < 200 else 2


def _table(layer: Layer) -> str:
    cols = list(layer.rows[0])
    head = "".join(f"<th>{html.escape(c)}</th>" for c in cols)
    body = "".join("<tr>" + "".join(f"<td>{html.escape(str(r[c]))}</td>" for c in cols) + "</tr>"
                   for r in layer.rows)
    return f"<details><summary>{html.escape(layer.name)}: {len(layer.rows)} rows</summary><table><tr>{head}</tr>{body}</table></details>"


def save(page: str, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(page, encoding="utf-8")
    return path
