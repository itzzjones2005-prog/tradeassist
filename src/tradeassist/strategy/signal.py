"""The standard Signal object every setup model produces (Phase 3 step 1).

A signal carries everything the alert, the backtester and the journal need: what, where, why and how
good. Grades follow spec 1.7 C (B < A < A+); stars rank setups inside a grade (1.7 F) and never change it.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import IntEnum

import pandas as pd

from ..config import load_settings


class Grade(IntEnum):
    B = 1
    A = 2
    A_PLUS = 3

    def __str__(self) -> str:
        return "A+" if self is Grade.A_PLUS else self.name

    @classmethod
    def parse(cls, text: str) -> "Grade":
        return cls.A_PLUS if text.strip().upper() == "A+" else cls[text.strip().upper()]

    def down(self) -> "Grade":
        """One level lower (the 50% hold penalty, 1.7 E); B stays B."""
        return Grade(max(self.value - 1, Grade.B.value))


@dataclass(frozen=True)
class EngineSettings:
    min_grade: Grade = Grade.A
    min_rr_tp1: float = 2.0
    stop_buffer_atr: float = 0.1

    @classmethod
    def from_config(cls, cfg: dict | None = None) -> "EngineSettings":
        st = (cfg if cfg is not None else load_settings()).get("strategy", {}) or {}
        return cls(min_grade=Grade.parse(str(st.get("min_grade", "A"))),
                   min_rr_tp1=float(st.get("min_rr_tp1", 2.0)),
                   stop_buffer_atr=float(st.get("stop_buffer_atr", 0.1)))


@dataclass
class Signal:
    symbol: str
    side: int                          # +1 buy, -1 sell
    model: str                         # "CRT", "C3 closure", "AMD", "S/R", "S&D"
    structure_tf: str                  # where the setup formed, e.g. "H4"
    confirm_tf: str                    # where it was confirmed, e.g. "M15"
    known_at: pd.Timestamp             # the moment the engine could have sent it (no lookahead)
    grade: Grade
    entry: float | None = None
    entry_type: str = ""               # "OTE", "confirmation close", "aggressive"
    stop: float | None = None
    tp1: float | None = None
    tp2: float | None = None
    runner: float | None = None
    stars: list[str] = field(default_factory=list)      # names of the boosters that fired
    reasons: list[str] = field(default_factory=list)    # why it is a setup, in plain words
    warnings: list[str] = field(default_factory=list)   # flags that don't change the grade (e.g. 66% pullback)
    alert_only: bool = False           # counter-trend, aggressive entry or below the minimum grade
    alert_reason: str = ""
    plan: dict = field(default_factory=dict)            # trade-plan details (step 5): leg, OTE levels, fill, exits

    def __post_init__(self):
        if self.side not in (1, -1):
            raise ValueError("side must be +1 (buy) or -1 (sell)")
        if self.stop is not None and self.entry is not None and (self.entry - self.stop) * self.side <= 0:
            raise ValueError("the stop must be on the losing side of the entry")

    # ---- derived ---------------------------------------------------------------------------------
    @property
    def risk(self) -> float | None:
        if self.entry is None or self.stop is None:
            return None
        return abs(self.entry - self.stop)

    def rr(self, target: float | None) -> float | None:
        """Reward : risk to a target (negative if the target is on the wrong side)."""
        if target is None or not self.risk:
            return None
        return (target - self.entry) * self.side / self.risk

    @property
    def rr_tp1(self) -> float | None:
        return self.rr(self.tp1)

    @property
    def score(self) -> int:
        """Sort key: grade first, then stars (A ★★★ < A+)."""
        return int(self.grade) * 100 + len(self.stars)

    @property
    def label(self) -> str:
        return f"{self.grade}" + (" " + "★" * len(self.stars) if self.stars else "")

    # ---- the gate --------------------------------------------------------------------------------
    def check(self, settings: EngineSettings = EngineSettings()) -> "Signal":
        """Mark the signal alert-only if it misses the minimum grade or the minimum RR to TP1.
        Returns self, so models can write `return Signal(...).check(settings)`."""
        if self.alert_only:
            return self
        if self.grade < settings.min_grade:
            self.alert_only, self.alert_reason = True, f"grade {self.grade} is below the minimum {settings.min_grade}"
        elif self.rr_tp1 is not None and round(self.rr_tp1, 6) < settings.min_rr_tp1:   # round: float noise
            self.alert_only, self.alert_reason = True, f"TP1 is {self.rr_tp1:.2f}R, below {settings.min_rr_tp1:g}R"
        return self

    def to_dict(self) -> dict:
        d = asdict(self)
        d.update(grade=str(self.grade), side="buy" if self.side == 1 else "sell", rr_tp1=self.rr_tp1,
                 score=self.score, label=self.label)
        return d


def to_frame(signals: list[Signal]) -> pd.DataFrame:
    """Signals as a table, best first within each moment."""
    if not signals:
        return pd.DataFrame()
    df = pd.DataFrame([s.to_dict() for s in signals])
    return df.sort_values(["known_at", "score"], ascending=[True, False], kind="stable").reset_index(drop=True)
