from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass(frozen=True)
class FlagDefinition:
    name: str
    value_type: str
    description: str
    category: str
    choices: List[Any] = field(default_factory=list)
    minimum: int | None = None
    maximum: int | None = None
    warning: str = ""

    def validate(self, value: Any) -> tuple[bool, str]:
        if self.value_type == "bool":
            if not isinstance(value, bool):
                return False, "Der Wert muss true oder false sein."
            return True, ""
        if self.value_type == "int":
            if isinstance(value, bool) or not isinstance(value, int):
                return False, "Der Wert muss eine ganze Zahl sein."
            if self.minimum is not None and value < self.minimum:
                return False, f"Der Wert muss mindestens {self.minimum} sein."
            if self.maximum is not None and value > self.maximum:
                return False, f"Der Wert darf höchstens {self.maximum} sein."
            if self.choices and value not in self.choices:
                return False, f"Erlaubte Werte: {', '.join(map(str, self.choices))}."
            return True, ""
        return False, "Unbekannter Flag-Typ."


@dataclass
class SoberConfig:
    settings: Dict[str, Any] = field(default_factory=dict)
    fflags: Dict[str, Any] = field(default_factory=dict)

    def to_json(self) -> Dict[str, Any]:
        data = dict(self.settings)
        if self.fflags:
            data["fflags"] = dict(self.fflags)
        return data

    @classmethod
    def from_json(cls, data: Dict[str, Any]) -> "SoberConfig":
        fflags = data.get("fflags", {})
        settings = {key: value for key, value in data.items() if key != "fflags"}
        return cls(
            settings=settings, fflags=dict(fflags) if isinstance(fflags, dict) else {}
        )
