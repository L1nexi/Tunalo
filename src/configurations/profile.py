from __future__ import annotations

import math
from typing import Annotated, Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_serializer, model_validator

from configurations.runtime_models import reject_non_numeric_coordinate
from core.models.context import normalize_match_text, normalize_process_name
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


class EvergreenProfile(ProfileModel):
    playlist: NonEmptyText
    share: float = Field(gt=0.0, le=1.0, allow_inf_nan=False)


class WeatherLocationProfile(ProfileModel):
    latitude: float = Field(ge=-90, le=90, allow_inf_nan=False)
    longitude: float = Field(ge=-180, le=180, allow_inf_nan=False)

    @field_validator("latitude", "longitude", mode="before")
    @classmethod
    def validate_coordinate_input(cls, value: Any) -> Any:
        return reject_non_numeric_coordinate(value)


class WeatherProfile(ProfileModel):
    location: WeatherLocationProfile | None = None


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
        process_conflicts = {normalize_process_name(value) for value in self.work_processes} & {
            normalize_process_name(value) for value in self.leisure_processes
        }
        title_conflicts = {normalize_match_text(value) for value in self.work_title_keywords} & {
            normalize_match_text(value) for value in self.leisure_title_keywords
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
    weather: WeatherProfile = Field(default_factory=WeatherProfile)
    scenes: dict[NonEmptyText, SceneProfile] = Field(default_factory=dict)
    evergreen: dict[NonEmptyText, EvergreenProfile] = Field(default_factory=dict)
    matching: MatchingProfile = Field(default_factory=MatchingProfile)
    disturbance: DisturbanceProfile = Field(default_factory=DisturbanceProfile)
    activity: ActivityProfile | None = None

    @model_validator(mode="after")
    def validate_schedulable_targets(self) -> Self:
        """Raise ValueError when target ids overlap, playlists repeat, or evergreen share exceeds 1.0."""
        overlap = sorted(set(self.scenes) & set(self.evergreen))
        if overlap:
            raise ValueError(f"evergreen ids cannot overlap with scene ids: {', '.join(overlap)}")
        seen: set[str] = set()
        duplicates: set[str] = set()
        for entry in self.evergreen.values():
            if entry.playlist in seen:
                duplicates.add(entry.playlist)
            seen.add(entry.playlist)
        if duplicates:
            raise ValueError(f"evergreen playlists must not repeat: {', '.join(sorted(duplicates))}")
        total_share = math.fsum(entry.share for entry in self.evergreen.values())
        if total_share > 1.0 + 1e-9:
            raise ValueError("total evergreen share must not exceed 1.0")
        return self
