from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.version import VERSION
from core.runtime.profile_manager import ProfileManager
from core.state.tick_history import TickHistoryStore
from ui.tick_history import build_tick_window_response

_REDACTED = "[REDACTED]"
_SENSITIVE_KEYS = {
    "api_key",
    "apikey",
    "lat",
    "latitude",
    "location",
    "lon",
    "longitude",
}
_EXPORT_DIRECTORY = "tick-history"


class TickHistoryExporter:
    """Own writing the retained ticks and the current scene catalog to a file."""

    def __init__(self, store: TickHistoryStore, data_dir: str, profile_manager: ProfileManager) -> None:
        self._store = store
        self._data_dir = data_dir
        self._profile_manager = profile_manager

    def export(self, *, now: datetime | None = None, version: str = VERSION) -> str:
        """Write all currently retained ticks to a timestamped file.

        Raises:
            OSError: If the export directory or file cannot be written.
            TypeError: If a trace carries an unsupported policy evaluation.
        """
        profile = self._profile_manager.get_profile()
        payload = build_tick_window_response(
            self._store.read_window(),
            version=version,
            scenes=profile.scene_catalog() if profile is not None else {},
        )
        exported_at = (now or datetime.now(UTC)).astimezone(UTC)
        directory = Path(self._data_dir) / _EXPORT_DIRECTORY
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"tick-history-{exported_at.strftime('%Y%m%dT%H%M%S.%fZ')}.json"
        path.write_text(
            json.dumps(redact_tick_history_payload(payload), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        return str(path)


def redact_tick_history_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Return a copy with credentials and geographic location removed."""

    return _redact_value(payload)


def _redact_value(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _REDACTED if key.casefold() in _SENSITIVE_KEYS else _redact_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_redact_value(item) for item in value]
    return value
