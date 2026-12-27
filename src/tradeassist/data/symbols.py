"""Map standard symbol names (EURUSD, US30, ...) to the broker's MT5 names and back."""
from dataclasses import dataclass, field


class UnknownSymbolError(KeyError):
    """A symbol is not on the configured watchlist or partner list."""


@dataclass(frozen=True)
class SymbolMap:
    traded: tuple[str, ...]
    partners: tuple[str, ...] = ()
    broker_names: dict[str, str] = field(default_factory=dict)

    def __post_init__(self):
        overlap = set(self.traded) & set(self.partners)
        if overlap:
            raise ValueError(f"symbols listed as both traded and partner: {sorted(overlap)}")
        names = [self.to_broker(s) for s in self.all]
        if len(set(names)) != len(names):
            raise ValueError("two standard names map to the same broker name")

    @classmethod
    def from_settings(cls, settings: dict) -> "SymbolMap":
        return cls(
            traded=tuple(settings["symbols"]),
            partners=tuple(settings.get("partners") or ()),
            broker_names=dict(settings.get("symbol_map") or {}),
        )

    @property
    def all(self) -> tuple[str, ...]:
        return self.traded + self.partners

    def is_traded(self, std: str) -> bool:
        return std in self.traded

    def to_broker(self, std: str) -> str:
        if std not in self.traded and std not in self.partners:
            raise UnknownSymbolError(std)
        return self.broker_names.get(std, std)

    def to_standard(self, broker: str) -> str:
        for std in self.all:
            if self.to_broker(std) == broker:
                return std
        raise UnknownSymbolError(broker)
