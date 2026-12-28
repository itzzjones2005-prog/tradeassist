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


def chart_html(df: pd.DataFrame, title: str, layers: list[Layer], notes: str = "") -> str:
    candles = [{"time": _t(t), "open": r.open, "high": r.high, "low": r.low, "close": r.close}
               for t, r in df.iterrows()]
    lay = [{"name": l.name, "on": l.on,
            "markers": [{"time": _t(m.time), "position": m.position, "color": m.color,
                         "shape": m.shape, "text": m.text} for m in l.markers],
            "boxes": [{"a": _t(b.start), "b": _t(b.end), "top": b.top, "bottom": b.bottom, "mid": b.mid,
                       "color": b.color, "dashed": b.dashed} for b in l.boxes if _t(b.end) > _t(b.start)]}
           for l in layers]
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
layers.forEach(l => {{
  l.series = [];
  l.boxes.forEach(b => {{
    const lines = [[b.top, 2], [b.bottom, 2]];
    if (b.mid !== null) lines.push([b.mid, 1]);
    lines.forEach(([p, w]) => {{
      const s = chart.addLineSeries({{ color: b.color, lineWidth: w, lineStyle: b.dashed ? 2 : 0,
        lastValueVisible: false, priceLineVisible: false, crosshairMarkerVisible: false, visible: l.on }});
      s.setData([{{ time: b.a, value: p }}, {{ time: b.b, value: p }}]);
      l.series.push(s);
    }});
  }});
}});
function redraw() {{
  const m = layers.filter(l => l.on).flatMap(l => l.markers).sort((a, b) => a.time - b.time);
  series.setMarkers(m);
  layers.forEach(l => l.series.forEach(s => s.applyOptions({{ visible: l.on }})));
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
new ResizeObserver(() => chart.applyOptions({{ width: document.getElementById('chart').clientWidth }}))
  .observe(document.getElementById('chart'));
</script></body></html>"""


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
