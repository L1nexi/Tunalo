from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Protocol

from core.models.context import Context
from core.models.selection import ContextVariable, ItemSignal, PolicyOutput, SemanticItem


def salience_to_items(raw: Mapping[SemanticItem, float]) -> dict[SemanticItem, ItemSignal]:
    items: dict[SemanticItem, ItemSignal] = {}
    for item, value in raw.items():
        if value > 0.0:
            clamped = min(1.0, value)
            items[item] = ItemSignal(fit=clamped, claim=clamped)
        elif value < 0.0:
            items[item] = ItemSignal(fit=max(-1.0, value), claim=0.0)
    return items


class Policy(Protocol):
    variable: ContextVariable

    def evaluate(self, context: Context) -> PolicyOutput: ...

    def export_state(self) -> dict[str, Any]:
        return {}

    def import_state(self, state: dict[str, Any]) -> None:
        pass
