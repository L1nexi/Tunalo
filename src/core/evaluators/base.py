from __future__ import annotations

from typing import Any, Protocol

from core.models.context import Context
from core.models.selection import Dimension, DimensionEvaluation


class Evaluator(Protocol):
    dimension: Dimension

    def evaluate(self, context: Context) -> DimensionEvaluation: ...

    def export_state(self) -> dict[str, Any]:
        return {}

    def import_state(self, state: dict[str, Any]) -> None:
        pass
