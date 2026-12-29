"""Blind review (Phase 3 step 7): you judge chart moments without seeing the engine's answer, then the
two are compared.

    python -m tradeassist.blind_review build              # pick the moments, write the page and the key
    python -m tradeassist.blind_review compare answers.txt  # compare your answers with the engine's
    python -m tradeassist.blind_review explain answers.txt  # the answer page: the engine's view and what happened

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


def outcome(ltf: pd.DataFrame, v: dict, t: pd.Timestamp, days: int = 3) -> str:
    """What price did after the moment, for a planned trade (est., for learning only: not a backtest).
    The limit fills when price trades through the entry; then the first of stop / TP1 counts (a candle
    that touches both counts as the stop); after TP1, whether TP2 came before the stop."""
    e, sl, t1, t2 = v.get("entry"), v.get("stop"), v.get("tp1"), v.get("tp2")
    if e is None or sl is None or t1 is None:
        return ""
    d = 1 if v.get("side") == "buy" else -1
    seg = ltf[(ltf.index >= t) & (ltf.index < t + pd.Timedelta(days=days))]
    hit = lambda r, p, up: (r.high >= p) if up else (r.low <= p)
    filled = None
    for ts, r in seg.iterrows():
        if filled is None:
            if hit(r, e, d == -1):
                filled = ts
            else:
                if hit(r, t1, d == 1):
                    return f"not filled: price ran to TP1 without coming back to the entry"
                continue
        if hit(r, sl, d == -1):
            return f"filled {filled:%a %H:%M}, then the stop was hit {ts:%a %H:%M} (-1R)"
        if hit(r, t1, d == 1):
            rr = abs(t1 - e) / abs(e - sl)
            rest = seg[seg.index > ts]
            tp2 = ""
            if t2 is not None:
                for ts2, r2 in rest.iterrows():
                    if hit(r2, sl, d == -1):
                        tp2 = "; the stop came before TP2"
                        break
                    if hit(r2, t2, d == 1):
                        tp2 = f"; TP2 hit {ts2:%a %H:%M} ({abs(t2 - e) / abs(e - sl):.1f}R)"
                        break
            return f"filled {filled:%a %H:%M}, TP1 hit {ts:%a %H:%M} (+{rr:.1f}R){tp2}"
    return "not filled within 3 days" if filled is None else "filled, neither stop nor TP1 within 3 days"


def explain(store: HistoryStore, answers: str) -> Path:
    """The answer page: per moment your call, the engine's (re-run with today's code), its reasons and
    plan drawn on the chart, and what price did next."""
    key = json.loads((OUT / "key.json").read_text(encoding="utf-8"))
    you = {r["moment"]: r for r in compare(answers).to_dict("records")}
    fresh = {}
    for sym, stf in MARKETS:
        print(f"re-running the engine on {sym} {stf} ...", flush=True)
        inp = cm.Inputs.load(store, sym, stf, START, END + pd.Timedelta(days=4))
        sigs = engine.signals(store, sym, stf, START, END, inp=inp)
        fresh[sym] = (inp, {(s.known_at, s.model, "buy" if s.side == 1 else "sell"): s for s in sigs})
    page = []
    for mid, v in key.items():
        inp, by_t = fresh[v["symbol"]]
        t = pd.Timestamp(v["time"])
        k = (t, v.get("model"), v.get("side"))
        if k in by_t:                       # same setup, graded with today's code
            v = {**v, **_verdict(by_t[k])}
        stf, ltf = inp.df, inp.ltf
        sstep, lstep = stf.index[1] - stf.index[0], ltf.index[1] - ltf.index[0]
        sv = _candles(stf[(stf.index + sstep > t - 70 * sstep) & (stf.index < t + 25 * sstep)])
        lv = _candles(ltf[(ltf.index + lstep > t - 160 * lstep) & (ltf.index < t + 120 * lstep)])
        y = you.get(mid)
        lines = [(n, v.get(k), c) for n, k, c in (("entry", "entry", "#1e88e5"), ("stop", "stop", "#e53935"),
                                                   ("TP1", "tp1", "#43a047"), ("TP2", "tp2", "#2e7d32"))
                 if v.get(k) is not None]
        page.append({"id": mid, "symbol": v["symbol"], "stf": v["structure_tf"], "ltf": cm.ltf_name(inp),
                     "time": f"{t:%a %d %b %Y %H:%M} UTC ({t.tz_convert(NY):%H:%M} New York)", "t": int(t.timestamp()),
                     "stfc": sv, "ltfc": lv, "digits": 2 if v["symbol"] in ("XAUUSD", "NAS100") else 5,
                     "you": y["you"] if y else "-", "your_why": y["your why"] if y else "", "engine": v["engine"],
                     "agree": y["agree"] if y else "?", "side": v.get("side", ""), "model": v.get("model", ""),
                     "grade": v.get("grade", ""), "why_not": v.get("why_not", ""), "rr": v.get("rr_tp1"),
                     "reasons": v.get("reasons", []) or [], "stars": v.get("stars", []) or [],
                     "warnings": v.get("warnings", []) or [], "lines": lines,
                     "outcome": outcome(ltf, v, t)})
    path = OUT / "answers.html"
    path.write_text(_answers_page(page), encoding="utf-8")
    return path


def _answers_page(moments: list[dict]) -> str:
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Blind review: the answers</title>
<style>
 body {{ font-family: system-ui, sans-serif; margin: 16px; background:#fafafa; color:#222 }}
 h1 {{ font-size: 18px; margin: 0 0 4px }} .sub {{ color:#555; font-size:13px; max-width: 980px; line-height:1.45 }}
 .row {{ display:flex; gap:10px }} .chart {{ flex:1; height: 440px; border:1px solid #ddd; background:#fff }}
 #head {{ font-size:16px; font-weight:600; margin: 10px 0 6px }} .box {{ font-size:13px; line-height:1.5; max-width: 1100px }}
 .yes {{ color:#2e7d32; font-weight:600 }} .no {{ color:#c62828; font-weight:600 }} .q {{ color:#777; font-weight:600 }}
 ul {{ margin: 2px 0 6px 18px; padding:0 }} .nav button {{ margin-right:6px }} .cap {{ font-size:12px; color:#666 }}
</style></head><body>
<h1>Blind review: the answers</h1>
<div class="sub">The same moments, now with the model's answer. The grey dashed line on each chart marks the moment;
candles after it show what price did next. Lines: entry (blue), stop (red), TP1 / TP2 (green). "What happened"
is a rough check on these few moments only (a limit fills when price trades through it; a candle touching stop
and TP1 counts as the stop), not a backtest. Times are UTC. Charts by TradingView Lightweight Charts.</div>
<div class="nav" style="margin:8px 0"><button id="prev">&larr; Previous</button><button id="next">Next &rarr;</button>
 <span id="prog" style="font-size:13px"></span></div>
<div id="head"></div>
<div class="cap" id="cap"></div>
<div class="row"><div class="chart" id="a"></div><div class="chart" id="b"></div></div>
<div class="box" id="txt"></div>
<script>{_library()}</script>
<script>
const M = {json.dumps(moments, default=str)};
let i = 0, charts = [];
const esc = s => String(s).replace(/[&<>]/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;'}}[c]));
function mk(el, m, data) {{
  const c = LightweightCharts.createChart(el, {{ layout: {{ background: {{ color:'#fff' }}, textColor:'#333' }},
    grid: {{ vertLines: {{ color:'#f2f2f2' }}, horzLines: {{ color:'#f2f2f2' }} }},
    timeScale: {{ timeVisible:true, secondsVisible:false }}, crosshair: {{ mode: 0 }} }});
  const s = c.addCandlestickSeries({{ upColor:'#26a69a', downColor:'#ef5350', borderVisible:false,
    wickUpColor:'#26a69a', wickDownColor:'#ef5350', priceFormat: {{ type:'price', precision: m.digits, minMove: Math.pow(10, -m.digits) }} }});
  s.setData(data);
  m.lines.forEach(([n, p, col]) => s.createPriceLine({{ price: p, color: col, lineWidth: 1, lineStyle: n === 'stop' ? 2 : 0,
    axisLabelVisible: true, title: n }}));
  let k = data.findIndex(d => d.time >= m.t); if (k < 0) k = data.length - 1;
  s.setMarkers([{{ time: data[Math.max(k - 1, 0)].time, position: 'aboveBar', color: '#616161', shape: 'arrowDown', text: 'moment' }}]);
  c.timeScale().setVisibleLogicalRange({{ from: Math.max(k - 60, 0), to: k + 40 }});
  return c;
}}
function show() {{
  charts.forEach(c => c.remove()); charts = [];
  const m = M[i];
  document.getElementById('head').textContent = m.id + ' - ' + m.symbol + ' - ' + m.time;
  document.getElementById('cap').textContent = 'Left: ' + m.stf + ' (structure).  Right: ' + m.ltf + ' (confirmation).';
  charts.push(mk(document.getElementById('a'), m, m.stfc), mk(document.getElementById('b'), m, m.ltfc));
  const cls = m.agree === 'yes' ? 'yes' : m.agree === 'no' ? 'no' : 'q';
  const word = m.agree === 'yes' ? 'you agree' : m.agree === 'no' ? 'you differ' : 'you were unsure';
  let h = '<p><b>You:</b> ' + esc(m.you) + (m.your_why ? ' (' + esc(m.your_why) + ')' : '') + ' &nbsp; <b>Model:</b> ' + esc(m.engine)
    + ' &nbsp; <span class="' + cls + '">' + word + '</span></p>';
  if (m.model) {{
    h += '<p><b>What the model saw:</b> a ' + esc(m.side) + ' ' + esc(m.model) + ' setup, ' + esc(m.grade)
      + (m.rr !== null ? ', ' + m.rr + 'R to TP1' : '') + '.'
      + (m.engine === 'skip' ? ' <b>Not a signal because:</b> ' + esc(m.why_not) : '') + '</p>';
    h += '<b>Reasons</b><ul>' + m.reasons.map(r => '<li>' + esc(r) + '</li>').join('') + '</ul>';
    if (m.stars.length) h += '<b>Stars</b><ul>' + m.stars.map(r => '<li>' + esc(r) + '</li>').join('') + '</ul>';
    if (m.warnings.length) h += '<b>Warnings and filters</b><ul>' + m.warnings.map(r => '<li>' + esc(r) + '</li>').join('') + '</ul>';
    if (m.outcome) h += '<p><b>What happened' + (m.engine === 'skip' ? ' if it had been taken' : '') + ':</b> ' + esc(m.outcome) + '</p>';
  }} else {{
    h += '<p><b>What the model saw:</b> nothing: no confirmed setup (A or better with a lower-timeframe CISD) within 12 hours of this moment, so no trade.</p>';
  }}
  document.getElementById('txt').innerHTML = h;
  document.getElementById('prog').textContent = (i + 1) + ' of ' + M.length;
}}
document.getElementById('prev').onclick = () => {{ i = (i + M.length - 1) % M.length; show(); }};
document.getElementById('next').onclick = () => {{ i = (i + 1) % M.length; show(); }};
show();
</script></body></html>"""


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build")
    c = sub.add_parser("compare")
    c.add_argument("answers", type=Path)
    x = sub.add_parser("explain")
    x.add_argument("answers", type=Path)
    a = ap.parse_args(argv)
    if a.cmd == "build":
        print(build(HistoryStore(ROOT / "data" / "history")))
    elif a.cmd == "explain":
        print(explain(HistoryStore(ROOT / "data" / "history"), a.answers.read_text(encoding="utf-8")))
    else:
        df = compare(a.answers.read_text(encoding="utf-8"))
        out = OUT / "comparison.csv"
        df.to_csv(out, index=False)
        sure = df[df.agree != "?"]
        print(f"{len(df)} answers, {int((sure.agree == 'yes').sum())} of {len(sure)} agree with the engine; table: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
