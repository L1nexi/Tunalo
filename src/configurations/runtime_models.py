from __future__ import annotations

import re
from typing import Annotated, Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic_core import PydanticCustomError

from core.models.association import Association
from core.models.selection import ContextVariable

FinitePositive = Annotated[float, Field(gt=0, allow_inf_nan=False)]


class SceneConfig(BaseModel):
    name: str = Field(min_length=1)
    model_config = ConfigDict(extra="forbid")
    playlist: str = Field(min_length=1)
    associations: Association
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


class BasePolicyConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ActivityPolicyConfig(BasePolicyConfig):
    age_scale: FinitePositive = 300.0
    matchers: list[ActivityMatcherConfig] = Field(default_factory=list)


class TimePolicyConfig(BasePolicyConfig):
    activation_alpha: float = Field(2.0, gt=1, allow_inf_nan=False)


class SeasonPolicyConfig(BasePolicyConfig):
    spring_peak: int = 80
    summer_peak: int = 172
    autumn_peak: int = 265
    winter_peak: int = 355
    plateau_half_width: float = Field(7.0, ge=0, lt=365 / 4, allow_inf_nan=False)
    activation_alpha: float = Field(2.0, gt=1, allow_inf_nan=False)


class WeatherPolicyConfig(BasePolicyConfig):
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


class PoliciesConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    activity: ActivityPolicyConfig = Field(default_factory=ActivityPolicyConfig)
    time: TimePolicyConfig = Field(default_factory=TimePolicyConfig)
    season: SeasonPolicyConfig = Field(default_factory=SeasonPolicyConfig)
    weather: WeatherPolicyConfig = Field(default_factory=WeatherPolicyConfig)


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
    preference_tiers: list[list[ContextVariable]] = Field(default_factory=list)
    positive_boundary: FinitePositive = 0.9
    negative_boundary: FinitePositive = 0.1
    variable_temperature: FinitePositive = 1.4
    scene_temperature: FinitePositive = 1.5


class SchedulerConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    wallpaper_engine_path: str = ""
    scenes: dict[str, SceneConfig] = Field(default_factory=dict)
    matching: MatchingConfig = Field(default_factory=MatchingConfig)
    policies: PoliciesConfig = Field(default_factory=PoliciesConfig)
    timing: TimingConfig = Field(default_factory=TimingConfig)
    disturbance: DisturbanceConfig = Field(default_factory=DisturbanceConfig)

    def diagnostic_summary(self) -> dict[str, object]:
        return {
            "scenes": {
                scene_id: {"name": scene.name, "playlist": scene.playlist, "associations": scene.associations.plain_groups()}
                for scene_id, scene in self.scenes.items()
            },
            "matching": self.matching.model_dump(mode="json"),
            "timing": self.timing.model_dump(mode="json"),
            "disturbance": self.disturbance.model_dump(mode="json"),
            "activity": {
                "age_scale": self.policies.activity.age_scale,
                "matcher_count": len(self.policies.activity.matchers),
                "work_matcher_count": sum(1 for matcher in self.policies.activity.matchers if matcher.tag == "work"),
                "leisure_matcher_count": sum(1 for matcher in self.policies.activity.matchers if matcher.tag == "leisure"),
            },
            "season": {
                "peaks": {
                    "spring": self.policies.season.spring_peak,
                    "summer": self.policies.season.summer_peak,
                    "autumn": self.policies.season.autumn_peak,
                    "winter": self.policies.season.winter_peak,
                },
            },
        }
