import pickle

import pandas as pd

from tradeassist.backtest import runner
from tradeassist.strategy.signal import Grade, Signal


def sig(t):
    return Signal(symbol="EURUSD", side=1, model="CRT", structure_tf="H4", confirm_tf="M15",
                  known_at=pd.Timestamp(t, tz="UTC"), grade=Grade.A, entry=1.1, stop=1.09, tp1=1.13)


def test_saved_months_load_in_order(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "OUT", tmp_path)
    for m, ts in (("2026-01", ["2026-01-20", "2026-01-05"]), ("2026-03", ["2026-03-02"])):
        p = runner.month_path("EURUSD", "H4", pd.Period(m, "M"))
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(pickle.dumps([sig(t) for t in ts]))
    out = runner.load("EURUSD", "H4", "2026-01", "2026-03")          # February missing: skipped
    assert [s.known_at.day for s in out] == [5, 20, 2]
    assert runner.load("EURUSD", "H4", "2026-02", "2026-02") == []
