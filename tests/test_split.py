import pandas as pd

from tradeassist.backtest import split
from tradeassist.backtest.simulator import Trade

CFG = {"backtest": {
    "split": {"in_sample": ["2020-01", "2023-12"], "out_of_sample": ["2024-01", "2026-08"],
              "walk_forward": [["2024-01", "2024-12"], ["2025-01", "2025-12"], ["2026-01", "2026-08"]],
              "excluded": ["2026-09", "2026-12"]},
    "bar": {"min_trades": 6, "min_expectancy_r": 0.2, "min_profit_factor": 1.3, "max_drawdown_r": 15.0,
            "min_positive_windows": 2, "no_single_symbol": True}}}


def tr(when, r, sym="EURUSD"):
    t = pd.Timestamp(when, tz="UTC")
    return Trade(sym, "CRT", 1, "A", 3, t, 1.1, 1.09, status="filled", filled_at=t,
                 exit_at=t + pd.Timedelta(hours=2), r=r)


def test_periods_do_not_overlap():
    a, b = split.period("in_sample", CFG)
    c, d = split.period("out_of_sample", CFG)
    assert pd.Period(b, "M") < pd.Period(c, "M")
    assert split.period("wf1", CFG)[0] == c and split.period("wf3", CFG)[1] == d
    ex = CFG["backtest"]["split"]["excluded"]
    assert pd.Period(ex[0], "M") > pd.Period(d, "M")


def test_pass_and_fail():
    good = [tr("2024-03-01", 2.0), tr("2024-05-01", -1.0, "XAUUSD"), tr("2025-02-01", 2.0, "XAUUSD"),
            tr("2025-06-01", -1.0), tr("2026-02-01", 2.0), tr("2026-03-01", 1.0, "XAUUSD")]
    ch = split.verdict(good, CFG)
    assert split.passed(ch), [c for c in ch if not c.ok]
    # carried by one symbol: XAUUSD makes it all, the rest loses
    one = [tr("2024-03-01", 5.0, "XAUUSD"), tr("2024-05-01", -1.0), tr("2025-02-01", 5.0, "XAUUSD"),
           tr("2025-06-01", -1.0), tr("2026-02-01", 5.0, "XAUUSD"), tr("2026-03-01", -1.0)]
    ch = split.verdict(one, CFG)
    assert not split.passed(ch) and not ch[-1].ok
    # too few trades
    assert not split.passed(split.verdict(good[:3], CFG))
