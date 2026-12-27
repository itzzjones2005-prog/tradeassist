"""Smoke tests: the project is wired up correctly. Real tests arrive with each phase."""
import importlib
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_package_imports():
    import tradeassist
    assert tradeassist.__version__
    for mod in ["data", "primitives", "strategy", "backtest", "risk", "signals"]:
        importlib.import_module(f"tradeassist.{mod}")


def test_settings_match_signed_off_spec():
    cfg = yaml.safe_load((ROOT / "config" / "settings.yaml").read_text())
    r = cfg["risk"]
    assert r["risk_per_trade_pct"] == 1.0
    assert r["max_trades_per_day"] == 3
    assert r["max_consecutive_losses"] == 2
    assert r["daily_loss_cap_pct"] == 2.0
    assert r["weekly_loss_cap_pct"] == 5.0
    assert r["min_rr_to_tp1"] == 2.0


def test_spec_is_signed_off():
    spec = (ROOT / "docs" / "STRATEGY_SPEC.md").read_text(encoding="utf-8")
    for section in range(1, 6):
        assert f"## {section}." in spec
    assert "[OPEN]" not in spec.split("\n", 3)[3], "spec still has open items"
