from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Literal

from core.models.scene import Scenes
from core.models.weather import WeatherType


class Dimension(StrEnum):
    SEASON = "season"
    TIME = "time"
    WEATHER = "weather"
    ACTIVITY = "activity"


class Season(StrEnum):
    SPRING = "spring"
    SUMMER = "summer"
    AUTUMN = "autumn"
    WINTER = "winter"


class TimeOfDay(StrEnum):
    DAWN = "dawn"
    DAY = "day"
    SUNSET = "sunset"
    NIGHT = "night"


class Weather(StrEnum):
    CLEAR = "clear"
    CLOUDY = "cloudy"
    RAIN = "rain"
    SNOW = "snow"


class Activity(StrEnum):
    WORK = "work"
    LEISURE = "leisure"


type Cue = Season | TimeOfDay | Weather | Activity


@dataclass
class ActivityDetails:
    match_source: Literal["title", "process", "idle", "none"] = "none"
    matched_rule: str | None = None
    matched_tag: str | None = None
    window_title: str = ""
    process: str = ""
    intent: float = 0.0
    belief: float = 0.0


@dataclass
class TimeDetails:
    hour: float = 0.0
    virtual_hour: float | None = None
    day_start_hour: float | None = None
    night_start_hour: float | None = None
    peaks: dict[str, float] = field(default_factory=dict)


@dataclass
class SeasonDetails:
    day_of_year: int = 0
    peaks: dict[str, int] = field(default_factory=dict)


@dataclass
class WeatherDetails:
    weather_type: WeatherType | None = None
    available: bool = False
    mapped: bool = False


type DimensionDetails = ActivityDetails | TimeDetails | SeasonDetails | WeatherDetails


@dataclass(frozen=True)
class Signal:
    fit: float = 0.0
    claim: float = 0.0


@dataclass(frozen=True)
class DimensionEvaluation:
    dimension: Dimension
    signals: Mapping[Cue, Signal] = field(default_factory=dict)
    details: DimensionDetails | None = None

    def signal_for(self, cue: Cue) -> Signal:
        return self.signals.get(cue, Signal())


@dataclass
class Selection[SceneKey: str = str]:
    probabilities: dict[SceneKey, float]
    evaluations: dict[Dimension, DimensionEvaluation] = field(default_factory=dict)
    reason: Literal["cascade", "fallback", "no_safe_scenes", "evergreen_only"] = "cascade"
    dimension_budgets: dict[Dimension, float] = field(default_factory=dict)
    evergreen_budget: float = 0.0
    excluded_scenes: dict[SceneKey, frozenset[Cue]] = field(default_factory=dict)
    scene_compat: dict[SceneKey, float] = field(default_factory=dict)

    @property
    def scenes(self: Selection[str]) -> Scenes:
        return Scenes.from_distribution(self.probabilities)
