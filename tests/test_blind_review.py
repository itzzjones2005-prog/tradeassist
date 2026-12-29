import json

import pandas as pd

from tradeassist import blind_review as br

from test_crt_model import inputs, market


def test_view_never_shows_the_future():
    inp = inputs(market(seed=11))
    t = pd.Timestamp("2026-05-12 10:45", tz="UTC")
    s, l = br._view(inp, t)
    ts = int(t.timestamp())
    assert all(c["time"] + 15 * 60 <= ts for c in l)                 # confirmation candles all closed
    assert all(c["time"] + 4 * 3600 <= ts for c in s[:-1])           # structure candles closed ...
    last = s[-1]                                                      # ... except the one still forming
    seen = inp.ltf[(inp.ltf.index >= pd.Timestamp(last["time"], unit="s", tz="UTC"))
                   & (inp.ltf.index + pd.Timedelta(minutes=15) <= t)]
    assert last["high"] == seen.high.max() and last["close"] == seen.close.iloc[-1]


def test_compare(tmp_path, monkeypatch):
    monkeypatch.setattr(br, "OUT", tmp_path)
    key = {"M01": {"symbol": "EURUSD", "time": "2026-12-01T10:00:00+00:00", "engine": "buy", "model": "CRT"},
           "M02": {"symbol": "XAUUSD", "time": "2026-12-02T10:00:00+00:00", "engine": "skip"},
           "M03": {"symbol": "NAS100", "time": "2026-12-03T10:00:00+00:00", "engine": "sell"}}
    (tmp_path / "key.json").write_text(json.dumps(key))
    df = br.compare("M01 | buy | swept PDL\nM02 | sell | looked weak\nM03 | unsure | \nrubbish")
    assert list(df.agree) == ["yes", "no", "?"]
    assert df["your why"].iloc[0] == "swept PDL"


def test_outcome():
    idx = pd.date_range("2026-12-01 10:00", periods=6, freq="15min", tz="UTC")
    ltf = pd.DataFrame({"open": 1.0, "high": [1.02, 1.01, 1.03, 1.05, 1.07, 1.07],
                        "low": [1.01, 0.99, 1.00, 1.02, 1.04, 1.04], "close": 1.0}, index=idx)
    v = {"side": "buy", "entry": 1.00, "stop": 0.98, "tp1": 1.04, "tp2": 1.06}
    out = br.outcome(ltf, v, idx[0])
    assert out.startswith("filled") and "TP1 hit" in out and "TP2 hit" in out
    assert br.outcome(ltf, {**v, "stop": 0.995}, idx[0]).endswith("(-1R)")
    assert br.outcome(ltf, {**v, "entry": 0.95, "stop": 0.94}, idx[0]).startswith("not filled")
