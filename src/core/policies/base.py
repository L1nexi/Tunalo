from __future__ import annotations

from typing import Any, Protocol

from core.models.context import Context
from core.models.selection import ContextVariable, PolicyOutput


class Policy(Protocol):
    variable: ContextVariable

    def evaluate(self, context: Context) -> PolicyOutput: ...

    def export_state(self) -> dict[str, Any]:
        return {}

    def import_state(self, state: dict[str, Any]) -> None:
        pass
