"""Timeframes used by the engine, as plain names and minute lengths."""
from enum import Enum


class Timeframe(str, Enum):
    M1 = "M1"
    M5 = "M5"
    M15 = "M15"
    M30 = "M30"
    H1 = "H1"
    H4 = "H4"
    D1 = "D1"
    W1 = "W1"

    @property
    def minutes(self) -> int:
        return _MINUTES[self]

    @classmethod
    def parse(cls, value: "str | Timeframe") -> "Timeframe":
        try:
            return cls(value)
        except ValueError:
            raise ValueError(f"unknown timeframe {value!r}; use one of {[t.value for t in cls]}") from None


_MINUTES = {
    Timeframe.M1: 1, Timeframe.M5: 5, Timeframe.M15: 15, Timeframe.M30: 30,
    Timeframe.H1: 60, Timeframe.H4: 240, Timeframe.D1: 1440, Timeframe.W1: 10080,
}
