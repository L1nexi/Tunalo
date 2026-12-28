from __future__ import annotations

import re
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic_core import PydanticCustomError

from core.models.selection import Dimension
from core.models.situation import Situation


class SceneConfig(BaseModel):
    name: str = Field(min_length=1)
    model_config = ConfigDict(extra="forbid")
    playlist: str = Field(min_length=1)
    situation: Situation
    item_count: int = 0


class EvergreenConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    playlist: str = Field(min_length=1)
    share: float = Field(gt=0.0, le=1.0, allow_inf_nan=False)
    item_count: int = 0


class ActivityMatcherConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: Literal["process", "title"]
    match: Literal["exact", "regex", "contains"]
    pattern: str = Field(min_length=1)
    tag: Literal["work", "leisure"]
    case_sensitive: bool = False

    @model_validator(mode="after")
    def validate_regex_pattern(self) -> Self:
        """Raise ValueError when a regex matcher contains an invalid pattern."""
        if self.match == "regex":
            flags = 0 if self.case_sensitive else re.IGNORECASE
            try:
                re.compile(self.pattern, flags)
            except re.error as exc:
                raise ValueError(f"invalid regex pattern: {exc}") from exc
        return self


class BaseEvaluatorConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ActivityEvaluatorConfig(BaseEvaluatorConfig):
    matchers: list[ActivityMatcherConfig] = Field(default_factory=list)


class TimeEvaluatorConfig(BaseEvaluatorConfig):
    activation_alpha: float = Field(2.0, gt=1, allow_inf_nan=False)


class SeasonEvaluatorConfig(BaseEvaluatorConfig):
    spring_peak: int = 80
    summer_peak: int = 172
    autumn_peak: int = 265
    winter_peak: int = 355
    plateau_half_width: float = Field(7.0, ge=0, lt=365 / 4, allow_inf_nan=False)
    activation_alpha: float = Field(2.0, gt=1, allow_inf_nan=False)


class WeatherEvaluatorConfig(BaseEvaluatorConfig):
    lat: float | None = Field(default=None, ge=-90, le=90, allow_inf_nan=False)
    lon: float | None = Field(default=None, ge=-180, le=180, allow_inf_nan=False)
    fetch_interval: float = Field(600.0, ge=60)
    request_timeout: float = Field(10.0, ge=1)

    @field_validator("lat", "lon", mode="before")
    @classmethod
    def validate_coordinate_input(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, bool) or isinstance(value, str):
            raise PydanticCustomError("float_type", "Input should be a valid number")
        return value


class EvaluatorsConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    activity: ActivityEvaluatorConfig = Field(default_factory=ActivityEvaluatorConfig)
    time: TimeEvaluatorConfig = Field(default_factory=TimeEvaluatorConfig)
    season: SeasonEvaluatorConfig = Field(default_factory=SeasonEvaluatorConfig)
    weather: WeatherEvaluatorConfig = Field(default_factory=WeatherEvaluatorConfig)


class TimingConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    startup_delay: float = Field(30.0, ge=0)
    cycle_interval: float = Field(600.0, ge=0)


class DisturbanceConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    idle_threshold: float = Field(60.0, ge=0)
    cpu_threshold: float = Field(85.0, ge=0, le=100)
    cpu_sample_window: int = Field(10, ge=1)
    pause_on_fullscreen: bool = True


class MatchingConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    preference_tiers: list[list[Dimension]] = Field(default_factory=list)


class SchedulerConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    wallpaper_engine_path: str = ""
    scenes: dict[str, SceneConfig] = Field(default_factory=dict)
    evergreen: dict[str, EvergreenConfig] = Field(default_factory=dict)
    matching: MatchingConfig = Field(default_factory=MatchingConfig)
    evaluators: EvaluatorsConfig = Field(default_factory=EvaluatorsConfig)
    timing: TimingConfig = Field(default_factory=TimingConfig)
    disturbance: DisturbanceConfig = Field(default_factory=DisturbanceConfig)

    def diagnostic_summary(self) -> dict[str, object]:
        return {
            "scenes": {
                scene_id: {"name": scene.name, "playlist": scene.playlist, "situation": scene.situation.to_dict()}
                for scene_id, scene in self.scenes.items()
            },
            "evergreen": {evergreen_id: {"playlist": entry.playlist, "share": entry.share} for evergreen_id, entry in self.evergreen.items()},
            "matching": self.matching.model_dump(mode="json"),
            "timing": self.timing.model_dump(mode="json"),
            "disturbance": self.disturbance.model_dump(mode="json"),
            "activity": {
                "matcher_count": len(self.evaluators.activity.matchers),
                "work_matcher_count": sum(1 for matcher in self.evaluators.activity.matchers if matcher.tag == "work"),
                "leisure_matcher_count": sum(1 for matcher in self.evaluators.activity.matchers if matcher.tag == "leisure"),
            },
            "season": {
                "peaks": {
                    "spring": self.evaluators.season.spring_peak,
                    "summer": self.evaluators.season.summer_peak,
                    "autumn": self.evaluators.season.autumn_peak,
                    "winter": self.evaluators.season.winter_peak,
                },
            },
        }
