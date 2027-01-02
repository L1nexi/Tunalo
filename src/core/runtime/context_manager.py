from __future__ import annotations

import copy
import dataclasses
import logging
from typing import TYPE_CHECKING, Any

from core.models.context import Context

if TYPE_CHECKING:
    from core.sensors import Sensor

logger = logging.getLogger("Tunalo.Context")

_CONTEXT_FIELD_NAMES: frozenset[str] = frozenset(f.name for f in dataclasses.fields(Context))


class ContextManager:
    def __init__(self) -> None:
        self._sensors: list[tuple[str, Sensor]] = []
        self._context: Context = Context()

    def register_sensor(self, sensor: Sensor) -> None:
        """Register a sensor whose ``key`` matches a field on :class:`Context`.

        Raises:
            ValueError: If the sensor's ``key`` does not match any field on ``Context``.
        """
        key = sensor.key
        if key not in _CONTEXT_FIELD_NAMES:
            raise ValueError(f"Sensor key {key!r} has no corresponding field on Context. Add the field to core/models/context.py before registering.")
        self._sensors.append((key, sensor))

    def export_state(self) -> dict[str, dict[str, Any]]:
        return {key: sensor.export_state() for key, sensor in self._sensors}

    def import_state(self, state: dict[str, dict[str, Any]]) -> None:
        for key, sensor in self._sensors:
            if key in state:
                sensor.import_state(state[key])

    def refresh(self) -> Context:
        """Poll all registered sensors and update the context snapshot."""
        for key, sensor in self._sensors:
            try:
                value = sensor.collect()
                setattr(self._context, key, value)
            except Exception as e:
                logger.warning("Error collecting from sensor '%s': %s", key, e)
        return self._context

    def sense(self) -> Context:
        return copy.deepcopy(self.refresh())
