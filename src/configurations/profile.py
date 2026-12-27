from __future__ import annotations

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_serializer, model_validator

from core.models.activity_target import normalize_match_text, normalize_process_name
from core.models.selection import Activity, Dimension, Season, TimeOfDay, Weather


class ProfileModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


NonEmptyText = Annotated[str, Field(min_length=1)]
PROFILE_VERSION: Literal[5] = 5


class SituationProfile(ProfileModel):
    season: list[Season] = Field(default_factory=list, min_length=1)
    time: list[TimeOfDay] = Field(default_factory=list, min_length=1)
    weather: list[Weather] = Field(default_factory=list, min_length=1)
    activity: list[Activity] = Field(default_factory=list, min_length=1)

    @model_validator(mode="after")
    def normalize_and_require_cues(self) -> Self:
        """Raise ValueError when no cues are provided in any dimension."""
        self.season = sorted(set(self.season))
        self.time = sorted(set(self.time))
        self.weather = sorted(set(self.weather))
        self.activity = sorted(set(self.activity))
        if not (self.season or self.time or self.weather or self.activity):
            raise ValueError("situation must contain at least one cue")
        return self

    @model_serializer(mode="plain")
    def serialize_non_empty(self) -> dict[str, list[str]]:
        groups = (
            ("season", self.season),
            ("time", self.time),
            ("weather", self.weather),
            ("activity", self.activity),
        )
        return {name: [cue.value for cue in cues] for name, cues in groups if cues}


class SceneProfile(ProfileModel):
    name: NonEmptyText
    situation: SituationProfile
    playlist: NonEmptyText


class WeatherLocationProfile(ProfileModel):
    name: str = ""
    latitude: float = Field(ge=-90, le=90, allow_inf_nan=False)
    longitude: float = Field(ge=-180, le=180, allow_inf_nan=False)


class WeatherProfile(ProfileModel):
    location: WeatherLocationProfile


class DisturbanceProfile(ProfileModel):
    startup_grace_seconds: int = Field(default=15, ge=0)
    idle_before_switch_seconds: int = Field(default=20, ge=0)
    cycle_interval_minutes: int = Field(default=15, ge=0)


class MatchingProfile(ProfileModel):
    preference_tiers: list[list[Dimension]] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_tiers(self) -> Self:
        """Raise ValueError for empty tiers or repeated dimensions."""
        if any(not tier for tier in self.preference_tiers):
            raise ValueError("preference tiers must not be empty")
        dimensions = [dimension for tier in self.preference_tiers for dimension in tier]
        if len(set(dimensions)) != len(dimensions):
            raise ValueError("preference dimensions must not repeat")
        return self


class ActivityProfile(ProfileModel):
    work_processes: list[NonEmptyText] = Field(default_factory=list)
    leisure_processes: list[NonEmptyText] = Field(default_factory=list)
    work_title_keywords: list[NonEmptyText] = Field(default_factory=list)
    leisure_title_keywords: list[NonEmptyText] = Field(default_factory=list)

    @model_validator(mode="after")
    def reject_conflicting_targets(self) -> Self:
        """Raise ValueError for targets classified as both work and leisure."""
        process_conflicts = {normalize_process_name(value, case_sensitive=False) for value in self.work_processes} & {
            normalize_process_name(value, case_sensitive=False) for value in self.leisure_processes
        }
        title_conflicts = {normalize_match_text(value, case_sensitive=False) for value in self.work_title_keywords} & {
            normalize_match_text(value, case_sensitive=False) for value in self.leisure_title_keywords
        }
        conflicts = sorted(process_conflicts | title_conflicts)
        if conflicts:
            raise ValueError(f"activity targets cannot be both work and leisure: {', '.join(conflicts)}")
        return self


class Profile(ProfileModel):
    version: Literal[5] = PROFILE_VERSION
    setup_complete: Literal[True] = True
    wallpaper_engine_path: NonEmptyText
    language: Literal["zh", "en"] | None = None
    weather: WeatherProfile
    scenes: dict[NonEmptyText, SceneProfile] = Field(min_length=1)
    matching: MatchingProfile = Field(default_factory=MatchingProfile)
    disturbance: DisturbanceProfile = Field(default_factory=DisturbanceProfile)
    activity: ActivityProfile | None = None
