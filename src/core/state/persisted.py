from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

logger = logging.getLogger("Tunalo.State")


class PersistedState(BaseModel):
    """Snapshot of scheduler state that persists across process restarts."""

    paused: bool = False
    pause_until: float = 0.0
    engine: dict[str, Any] = Field(default_factory=dict)


class PersistedStateStore:
    """Read and write ``PersistedState`` snapshots at a configured file path."""

    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)

    def load(self) -> PersistedState:
        try:
            with self._path.open(encoding="utf-8") as f:
                return PersistedState.model_validate(json.load(f))
        except FileNotFoundError:
            logger.info("state.json not found, starting with default state.")
            return PersistedState()
        except Exception:
            logger.warning("Invalid state.json", exc_info=True)
            return PersistedState()

    def save(self, state: PersistedState) -> None:
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with self._path.open("w", encoding="utf-8") as f:
                f.write(state.model_dump_json(indent=2))
        except Exception:
            logger.warning("Failed to write state.json", exc_info=True)
