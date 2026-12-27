from __future__ import annotations

import copy
import json

import pytest
from pydantic import ValidationError

from configurations.runtime_models import SceneConfig
from core.models.selection import Activity, Dimension, Season, TimeOfDay, Weather
from core.models.situation import Situation


def test_situation_groups_and_deduplicates_cues_by_dimension() -> None:
    situation = Situation(
        season=[Season.WINTER, Season.WINTER],
        weather=[Weather.SNOW, Weather.RAIN, Weather.RAIN],
    )

    assert situation.dimensions == frozenset({Dimension.SEASON, Dimension.WEATHER})
    assert situation.cues_for(Dimension.SEASON) == frozenset({Season.WINTER})
    assert situation.cues_for(Dimension.WEATHER) == frozenset({Weather.RAIN, Weather.SNOW})
    assert situation.cues_for(Dimension.TIME) == frozenset()
    assert situation.cues_for(Dimension.ACTIVITY) == frozenset()
    assert list(situation.by_dimension()) == [Dimension.SEASON, Dimension.WEATHER]
    assert situation.to_dict() == {"season": ["winter"], "weather": ["rain", "snow"]}


def test_situation_supports_value_equality_hashing_and_deepcopy() -> None:
    first = Situation(activity=[Activity.WORK, Activity.LEISURE, Activity.WORK])
    second = Situation(activity={Activity.LEISURE, Activity.WORK})

    assert first == second
    assert hash(first) == hash(second)
    assert copy.deepcopy(first) == first
    assert first != {Dimension.ACTIVITY: frozenset({Activity.WORK, Activity.LEISURE})}
    assert first != Situation(activity=[Activity.WORK])


def test_situation_requires_at_least_one_cue() -> None:
    with pytest.raises(ValueError):
        Situation()


@pytest.mark.parametrize(
    "kwargs",
    [
        {"weather": "rain"},
        {"weather": b"rain"},
        {"weather": [Season.WINTER]},
        {"season": [Weather.RAIN]},
        {"time": ["day"]},
        {"activity": [TimeOfDay.DAY]},
    ],
)
def test_situation_rejects_strings_and_mismatched_cues(kwargs: dict[str, object]) -> None:
    with pytest.raises(TypeError):
        Situation(**kwargs)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "raw_situation",
    [
        {"weather": ["snow", "rain", "rain"], "season": ["winter"]},
        {Dimension.SEASON: frozenset({Season.WINTER}), Dimension.WEATHER: frozenset({Weather.RAIN, Weather.SNOW})},
        Situation(season=[Season.WINTER], weather=[Weather.RAIN, Weather.SNOW]),
    ],
)
def test_scene_config_accepts_grouped_cues_or_a_situation(raw_situation: object) -> None:
    scene = SceneConfig.model_validate({"name": "Winter rain or snow", "playlist": "Winter", "situation": raw_situation})

    assert scene.situation == Situation(season=[Season.WINTER], weather=[Weather.RAIN, Weather.SNOW])
    assert scene.playlist == "Winter"


@pytest.mark.parametrize(
    "raw_situation",
    [
        {},
        {"weather": []},
        {"weather": ["rain"], "season": []},
        {"weather": ["rain"], "season": None},
        {"weather": ["rain", "unknown"]},
        {"weather": ["rain", None]},
        {"unknown": ["rain"]},
        {"season": ["rain"]},
        {"weather": ["rain", "winter"]},
        ["winter", "rain", "snow"],
    ],
)
def test_scene_config_rejects_empty_null_or_invalid_situations(raw_situation: object) -> None:
    with pytest.raises(ValidationError):
        SceneConfig.model_validate({"name": "Winter rain or snow", "playlist": "Winter", "situation": raw_situation})


def test_scene_config_serializes_sorted_situation_and_round_trips() -> None:
    scene = SceneConfig(
        name="Winter rain or snow",
        playlist="Winter",
        situation=Situation(season=[Season.WINTER], weather=[Weather.SNOW, Weather.RAIN]),
        item_count=7,
    )

    assert scene.model_dump()["situation"] == {"season": ["winter"], "weather": ["rain", "snow"]}
    payload = json.loads(scene.model_dump_json())
    assert payload["situation"] == {"season": ["winter"], "weather": ["rain", "snow"]}
    restored = SceneConfig.model_validate_json(json.dumps(payload))
    assert restored == scene
    assert restored.situation.cues_for(Dimension.WEATHER) == frozenset({Weather.RAIN, Weather.SNOW})
