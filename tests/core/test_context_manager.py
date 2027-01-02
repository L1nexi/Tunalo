from __future__ import annotations

from typing import Any

import pytest

from core.runtime.context_manager import ContextManager
from core.sensors.base import Sensor


class _FakeSensor(Sensor):
    def __init__(self, key: str, values: list[Any]) -> None:
        self.key = key
        self._values = list(values)
        self.state: dict[str, Any] = {"index": 0}

    def collect(self) -> Any:
        value = self._values[self.state["index"]]
        self.state["index"] += 1
        if isinstance(value, Exception):
            raise value
        return value

    def export_state(self) -> dict[str, Any]:
        return dict(self.state)

    def import_state(self, state: dict[str, Any]) -> None:
        self.state = dict(state)


def test_register_sensor_rejects_unknown_key() -> None:
    manager = ContextManager()

    with pytest.raises(ValueError, match="core/models/context.py"):
        manager.register_sensor(_FakeSensor("nonexistent_field", [1]))


def test_refresh_isolates_sensor_errors_and_retains_previous_value() -> None:
    manager = ContextManager()
    manager.register_sensor(_FakeSensor("cpu", [12.5, RuntimeError("boom"), 25.0]))

    assert manager.refresh().cpu == 12.5
    assert manager.refresh().cpu == 12.5
    assert manager.refresh().cpu == 25.0


def test_sense_returns_isolated_deepcopy_snapshot() -> None:
    from core.models.context import WindowData

    manager = ContextManager()
    window = WindowData(title="Editor", process="Code.exe")
    manager.register_sensor(_FakeSensor("window", [window, window]))
    snapshot = manager.sense()
    snapshot.window.title = "Mutated"

    assert manager.refresh().window.title == "Editor"


def test_export_and_import_state_round_trips_registered_sensors() -> None:
    source = ContextManager()
    source.register_sensor(_FakeSensor("idle", [1.0, 2.0, 3.0]))
    source.refresh()
    exported = source.export_state()

    target = ContextManager()
    target.register_sensor(_FakeSensor("idle", [1.0, 2.0, 3.0]))
    target.import_state(exported)
    assert target.refresh().idle == 2.0
