"""Blind review (Phase 3 step 7): you judge chart moments without seeing the engine's answer, then the
two are compared.

    python -m tradeassist.blind_review build              # pick the moments, write the page and the key
    python -m tradeassist.blind_review compare answers.txt  # compare your answers with the engine's

Per market, moments are drawn (fixed seed) from Sep-Dec 2026: up to 3 signals, up to 2 alerts or filtered
setups (graded A or better, with a full plan), and 2 quiet moments (a London or New York killzone candle
with no setup of any grade within 12 hours). They are shuffled together.

Each moment shows two clean charts that stop at that moment: the structure timeframe (with the candle
still forming, built from the lower timeframe up to the moment) and the confirmation timeframe. No
markers, no levels: what you would see on MT5 at that time.

The answer key (data/blind_review/key.json) holds the engine's verdict and reasons. Don't open it before
you have answered.
"""
from __future__ import annotations

import argparse
import html
import json
import random
import re
import sys
from pathlib import Path

import pandas as pd

from .data.history import HistoryStore
from .strategy import crt_model as cm
from .strategy import engine
from .viz import _library

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "blind_review"
MARKETS = (("EURUSD", "H4"), ("XAUUSD", "H1"), ("NAS100", "H4"))
START, END = pd.Timestamp("2026-09-01", tz="UTC"), pd.Timestamp("2026-12-19", tz="UTC")
NY = "America/New_York"
N_SIGNAL, N_ALERT, N_QUIET = 3, 2, 2
SEED = 7


def _candles(df: pd.DataFrame) -> list[dict]:
    return [{"time": int(t.timestamp()), "open": float(r.open), "high": float(r.high), "low": float(r.low),
             "close": float(r.close)} for t, r in df.iterrows()]


def _view(inp: cm.Inputs, t: pd.Timestamp, n_stf: int = 70, n_ltf: int = 160) -> tuple[list, list]:
    """Candles visible at moment t: closed ones, plus the structure candle still forming (built from the
    lower timeframe)."""
    stf, ltf = inp.df, inp.ltf
    sstep, lstep = stf.index[1] - stf.index[0], ltf.index[1] - ltf.index[0]
    closed = stf[stf.index + sstep <= t].tail(n_stf)
    lt = ltf[ltf.index + lstep <= t]
    open_t = stf.index[stf.index <= t - pd.Timedelta(seconds=1)]
    s = _candles(closed)
    if len(open_t) and open_t[-1] + sstep > t:
        part = lt[lt.index >= open_t[-1]]
        if len(part):
            s.append({"time": int(open_t[-1].timestamp()), "open": float(part.open.iloc[0]),
                      "high": float(part.high.max()), "low": float(part.low.min()), "close": float(part.close.iloc[-1])})
    return s, _candles(lt.tail(n_ltf))


def _verdict(s) -> dict:
    p = s.plan or {}
    return {"engine": ("buy" if s.side == 1 else "sell") if not s.alert_only else "skip",
            "side": "buy" if s.side == 1 else "sell", "model": s.model, "grade": s.label.strip(),
            "why_not": s.alert_reason, "filters": p.get("filters", []), "entry": s.entry, "stop": s.stop,
            "tp1": s.tp1, "tp2": s.tp2, "rr_tp1": None if s.rr_tp1 is None else round(s.rr_tp1, 2),
            "stars": s.stars, "reasons": s.reasons, "warnings": s.warnings}


def _quiet(inp: cm.Inputs, sigs, rng: random.Random, n: int) -> list[pd.Timestamp]:
    ltf = inp.ltf[(inp.ltf.index >= START) & (inp.ltf.index < END)]
    ny = ltf.index.tz_convert(NY)
    m = ny.hour * 60 + ny.minute
    ok = ((m >= 120) & (m < 300)) | ((m >= 420) & (m < 660))
    cand = list(ltf.index[ok & (ny.day_of_week < 5)])
    busy = [s.plan.get("setup_at", s.known_at) for s in sigs] + [s.known_at for s in sigs]
    rng.shuffle(cand)
    out = []
    for t in cand:
        if all(abs(t - b) > pd.Timedelta(hours=12) for b in busy + out):
            out.append(t + (ltf.index[1] - ltf.index[0]))
        if len(out) == n:
            break
    return out


def build(store: HistoryStore) -> Path:
    rng = random.Random(SEED)
    moments = []
    for sym, stf in MARKETS:
        print(f"running the engine on {sym} {stf} ...", flush=True)
        inp = cm.Inputs.load(store, sym, stf, START, END)
        sigs = engine.signals(store, sym, stf, START, END, inp=inp)
        good = [s for s in sigs if not s.alert_only]
        alerts = [s for s in sigs if s.alert_only and s.grade >= 2]
        picks = rng.sample(good, min(N_SIGNAL, len(good))) + rng.sample(alerts, min(N_ALERT, len(alerts)))
        for s in picks:
            moments.append((sym, stf, inp, s.known_at, _verdict(s)))
        for t in _quiet(inp, sigs, rng, N_QUIET):
            moments.append((sym, stf, inp, t, {"engine": "skip", "why_not": "no setup of any grade near this time"}))
    rng.shuffle(moments)
    OUT.mkdir(parents=True, exist_ok=True)
    page, key = [], {}
    for k, (sym, stf, inp, t, v) in enumerate(moments, 1):
        mid = f"M{k:02d}"
        s, l = _view(inp, t)
        page.append({"id": mid, "symbol": sym, "stf": stf, "ltf": cm.ltf_name(inp), "time": f"{t:%a %d %b %Y %H:%M} UTC",
                     "ny": f"{t.tz_convert(NY):%H:%M} New York", "stfc": s, "ltfc": l,
                     "digits": 2 if sym in ("XAUUSD", "NAS100") else 5})
        key[mid] = {"symbol": sym, "structure_tf": stf, "time": t.isoformat(), **v}
    (OUT / "key.json").write_text(json.dumps(key, indent=1, default=str), encoding="utf-8")
    path = OUT / "blind_review.html"
    path.write_text(_page(page), encoding="utf-8")
    return path


def _page(moments: list[dict]) -> str:
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Blind review: {len(moments)} moments</title>
<style>
 body {{ font-family: system-ui, sans-serif; margin: 16px; background:#fafafa; color:#222 }}
 h1 {{ font-size: 18px; margin: 0 0 4px }} .sub {{ color:#555; font-size:13px; max-width: 980px; line-height:1.45 }}
 .row {{ display:flex; gap:10px }} .chart {{ flex:1; height: 460px; border:1px solid #ddd; background:#fff }}
 .cap {{ font-size:12px; color:#666; margin:6px 0 2px }} .nav button {{ margin-right:6px }}
 .ans label {{ margin-right:16px; font-size:14px; cursor:pointer }} textarea {{ width: 100%; font-size: 13px }}
 #head {{ font-size:16px; font-weight:600; margin: 10px 0 6px }} .done {{ color:#2e7d32 }}
</style></head><body>
<h1>Blind review</h1>
<div class="sub">Each moment stops at a point in time: the last candle on the left chart is still forming. Judge it
as you would live, with your own rules: would you take a trade <b>right now</b> (or put in a limit order
for one), and which way? Answers are saved in this browser as you go. When you've done them all, press
<b>Show my answers</b> and paste the text into the chat. Times are UTC (= Deriv MT5 server time). Scroll to
zoom, drag to pan. Charts by TradingView Lightweight Charts.</div>
<div id="head"></div>
<div class="row"><div><div class="cap" id="c1"></div></div></div>
<div class="row"><div class="chart" id="a"></div><div class="chart" id="b"></div></div>
<div class="ans" style="margin:10px 0">
 <label><input type="radio" name="v" value="buy"> I'd buy</label>
 <label><input type="radio" name="v" value="sell"> I'd sell</label>
 <label><input type="radio" name="v" value="skip"> I'd skip</label>
 <label><input type="radio" name="v" value="unsure"> Not sure</label>
</div>
<textarea id="why" rows="3" placeholder="Why, in a few words (the setup you see, or what's missing). Entry / stop if you'd trade."></textarea>
<div class="nav" style="margin:8px 0"><button id="prev">&larr; Previous</button><button id="next">Next &rarr;</button>
 <span id="prog" style="margin-left:10px;font-size:13px"></span>
 <button id="show" style="margin-left:24px">Show my answers</button></div>
<textarea id="out" rows="10" style="display:none" readonly></textarea>
<script>{_library()}</script>
<script>
const M = {json.dumps(moments)};
const KEY = 'tradeassist-blind-review-v1';
const ans = JSON.parse(localStorage.getItem(KEY) || '{{}}');
let i = 0, charts = [];
function mk(el, data, digits) {{
  const c = LightweightCharts.createChart(el, {{ layout: {{ background: {{ color:'#fff' }}, textColor:'#333' }},
    grid: {{ vertLines: {{ color:'#f2f2f2' }}, horzLines: {{ color:'#f2f2f2' }} }},
    timeScale: {{ timeVisible:true, secondsVisible:false, rightOffset: 6 }}, crosshair: {{ mode: 0 }} }});
  const s = c.addCandlestickSeries({{ upColor:'#26a69a', downColor:'#ef5350', borderVisible:false,
    wickUpColor:'#26a69a', wickDownColor:'#ef5350', priceFormat: {{ type:'price', precision: digits, minMove: Math.pow(10, -digits) }} }});
  s.setData(data); return c;
}}
function save() {{
  const m = M[i], v = document.querySelector('input[name=v]:checked');
  ans[m.id] = {{ v: v ? v.value : (ans[m.id] || {{}}).v, why: document.getElementById('why').value }};
  localStorage.setItem(KEY, JSON.stringify(ans));
}}
function show() {{
  charts.forEach(c => c.remove()); charts = [];
  const m = M[i];
  document.getElementById('head').textContent = m.id + ' - ' + m.symbol + ' - ' + m.time + ' (' + m.ny + ')';
  document.getElementById('c1').textContent = 'Left: ' + m.stf + ' (structure).  Right: ' + m.ltf + ' (confirmation).';
  charts.push(mk(document.getElementById('a'), m.stfc, m.digits), mk(document.getElementById('b'), m.ltfc, m.digits));
  const a = ans[m.id] || {{}};
  document.querySelectorAll('input[name=v]').forEach(r => r.checked = (r.value === a.v));
  document.getElementById('why').value = a.why || '';
  const n = M.filter(x => ans[x.id] && ans[x.id].v).length;
  document.getElementById('prog').innerHTML = (i + 1) + ' of ' + M.length + ' &middot; <span class="done">' + n + ' answered</span>';
}}
document.getElementById('prev').onclick = () => {{ save(); i = (i + M.length - 1) % M.length; show(); }};
document.getElementById('next').onclick = () => {{ save(); i = (i + 1) % M.length; show(); }};
document.querySelectorAll('input[name=v]').forEach(r => r.onchange = save);
document.getElementById('why').oninput = save;
document.getElementById('show').onclick = () => {{
  save();
  const t = M.map(m => {{ const a = ans[m.id] || {{}}; return m.id + ' | ' + (a.v || '-') + ' | ' + (a.why || '').replace(/\\n/g, ' '); }}).join('\\n');
  const o = document.getElementById('out'); o.style.display = 'block'; o.value = t; o.select();
}};
show();
</script></body></html>"""


def compare(answers: str) -> pd.DataFrame:
    key = json.loads((OUT / "key.json").read_text(encoding="utf-8"))
    rows = []
    for line in answers.splitlines():
        m = re.match(r"\s*(M\d+)\s*\|\s*([a-z-]+)\s*\|?\s*(.*)", line, re.I)
        if not m or m.group(1) not in key:
            continue
        k, you, why = m.group(1), m.group(2).lower(), m.group(3).strip()
        e = key[k]
        agree = "?" if you in ("unsure", "-") else ("yes" if you == e["engine"] else "no")
        rows.append({"moment": k, "market": e["symbol"], "time": e["time"][:16], "you": you, "engine": e["engine"],
                     "agree": agree, "your why": why, "engine model": e.get("model", ""),
                     "engine grade": e.get("grade", ""), "engine why not": e.get("why_not", ""),
                     "engine side": e.get("side", ""), "RR": e.get("rr_tp1"),
                     "stars": "; ".join(e.get("stars", []))})
    return pd.DataFrame(rows)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build")
    c = sub.add_parser("compare")
    c.add_argument("answers", type=Path)
    a = ap.parse_args(argv)
    if a.cmd == "build":
        print(build(HistoryStore(ROOT / "data" / "history")))
    else:
        df = compare(a.answers.read_text(encoding="utf-8"))
        out = OUT / "comparison.csv"
        df.to_csv(out, index=False)
        sure = df[df.agree != "?"]
        print(f"{len(df)} answers, {int((sure.agree == 'yes').sum())} of {len(sure)} agree with the engine; table: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
