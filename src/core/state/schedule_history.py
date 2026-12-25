from __future__ import annotations

import threading
from collections import deque

from core.models.trace import TickTrace


class ScheduleHistoryStore:
    def __init__(self, capacity: int = 7200) -> None:
        self._lock = threading.Lock()
        self._ticks: deque[TickTrace] = deque(maxlen=capacity)

    def update(self, trace: TickTrace) -> None:
        with self._lock:
            self._ticks.append(trace)

    def read_window(self) -> tuple[TickTrace, ...]:
        with self._lock:
            return tuple(self._ticks)
