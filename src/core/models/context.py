from __future__ import annotations

import time
from dataclasses import dataclass, field

from core.models.weather import WeatherType


@dataclass
class WindowData:
    title: str = ""
    process: str = ""


def normalize_match_text(value: str) -> str:
    """Return the case-folded canonical text used by literal activity matchers."""
    return value.casefold()


def normalize_process_name(value: str) -> str:
    """Normalize a process name case-insensitively while stripping an optional ``.exe`` suffix."""
    normalized = normalize_match_text(value)
    return normalized[:-4] if normalized.endswith(".exe") else normalized


@dataclass
class WeatherData:
    type: WeatherType | None = None
    last_success_at: float | None = None
    source_fingerprint: str = ""


@dataclass(frozen=True)
class SunTimesData:
    """Sunrise and sunset for the local date, expressed as UTC Unix seconds."""

    sunrise: int
    sunset: int


@dataclass
class Context:
    """Typed snapshot of all sensor readings for one scheduler tick.

    Field names match registered sensor keys.  Any sensor whose key is not
    listed here will be rejected at registration time; add the field here
    first, then add the sensor.
    """

    window: WindowData = field(default_factory=WindowData)
    idle: float = 0.0
    cpu: float = 0.0
    fullscreen: bool = False
    weather: WeatherData | None = None
    sun_times: SunTimesData | None = None
    time: time.struct_time = field(default_factory=time.localtime)
