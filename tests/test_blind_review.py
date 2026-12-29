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
