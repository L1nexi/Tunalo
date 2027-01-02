from __future__ import annotations

import time

from core.sensors.base import Sensor


class TimeSensor(Sensor):
    key = "time"

    def collect(self) -> time.struct_time:
        """Returns the current local time as a struct_time."""
        return time.localtime()
