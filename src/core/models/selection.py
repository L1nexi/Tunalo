from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Literal

from core.models.scene import Scenes
from core.models.weather import WeatherType


class ContextVariable(StrEnum):
    SEASON = "season"
    TIME = "time"
    WEATHER = "weather"
    ACTIVITY = "activity"


class SemanticItem(StrEnum):
    SPRING = "spring"
    SUMMER = "summer"
    AUTUMN = "autumn"
    WINTER = "winter"
    DAWN = "dawn"
    DAY = "day"
    SUNSET = "sunset"
    NIGHT = "night"
    CLEAR = "clear"
    CLOUDY = "cloudy"
    RAIN = "rain"
    SNOW = "snow"
    WORK = "work"
    LEISURE = "leisure"


VARIABLE_SEMANTIC_ITEMS: dict[ContextVariable, tuple[SemanticItem, ...]] = {
    ContextVariable.SEASON: (SemanticItem.SPRING, SemanticItem.SUMMER, SemanticItem.AUTUMN, SemanticItem.WINTER),
    ContextVariable.TIME: (SemanticItem.DAWN, SemanticItem.DAY, SemanticItem.SUNSET, SemanticItem.NIGHT),
    ContextVariable.WEATHER: (SemanticItem.CLEAR, SemanticItem.CLOUDY, SemanticItem.RAIN, SemanticItem.SNOW),
    ContextVariable.ACTIVITY: (SemanticItem.WORK, SemanticItem.LEISURE),
}


@dataclass
class ActivityDetails:
    match_source: Literal["title", "process", "idle", "none"] = "none"
    matched_rule: str | None = None
    matched_tag: str | None = None
    window_title: str = ""
    process: str = ""
    observation_counts: dict[str, int] = field(default_factory=dict)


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


type PolicyDetails = ActivityDetails | TimeDetails | SeasonDetails | WeatherDetails


@dataclass(frozen=True)
class ItemSignal:
    fit: float = 0.0
    claim: float = 0.0


@dataclass(frozen=True)
class PolicyOutput:
    variable: ContextVariable
    items: Mapping[SemanticItem, ItemSignal] = field(default_factory=dict)
    details: PolicyDetails | None = None

    def signal_for(self, item: SemanticItem) -> ItemSignal:
        return self.items.get(item, ItemSignal())


@dataclass
class Selection[SceneKey: str = str]:
    probabilities: dict[SceneKey, float]
    policy_outputs: dict[ContextVariable, PolicyOutput] = field(default_factory=dict)
    reason: Literal["cascade", "fallback", "no_safe_scenes"] = "cascade"
    variable_budgets: dict[ContextVariable, float] = field(default_factory=dict)
    excluded_scenes: dict[SceneKey, frozenset[SemanticItem]] = field(default_factory=dict)
    scene_compat: dict[SceneKey, float] = field(default_factory=dict)

    @property
    def scenes(self: Selection[str]) -> Scenes:
        return Scenes.from_distribution(self.probabilities)
