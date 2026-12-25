from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from configurations.profile import Profile
from configurations.profile_compiler import ProfileCompiler
from configurations.runtime_models import ActivityMatcherConfig, SchedulerConfig


def compiled_profile() -> SchedulerConfig:
    return ProfileCompiler.compile(
        Profile.model_validate(
            {
                "wallpaper_engine_path": "C:/Users/Someone/Private/wallpaper64.exe",
                "weather": {"location": {"name": "上海", "latitude": 31.2304, "longitude": 121.4737}},
                "scenes": {
                    "day_work": {"name": "日间工作", "associations": {"time": ["day"], "activity": ["work"]}, "playlist": "WORK"},
                    "rain": {"name": "雨天", "associations": {"weather": ["snow", "rain"]}, "playlist": "RAIN"},
                },
                "matching": {"preference_tiers": [["weather"], ["activity", "time"]]},
                "disturbance": {"startup_grace_seconds": 30, "idle_before_switch_seconds": 45, "cycle_interval_minutes": 20},
                "activity": {"work_processes": ["SecretProject"], "leisure_title_keywords": ["YouTube"]},
            }
        )
    )


def test_diagnostic_summary_describes_the_parameters_a_tick_depends_on() -> None:
    summary = json.loads(json.dumps(compiled_profile().diagnostic_summary()))

    assert summary == {
        "scenes": {
            "day_work": {"name": "日间工作", "playlist": "WORK", "associations": {"time": ["day"], "activity": ["work"]}},
            "rain": {"name": "雨天", "playlist": "RAIN", "associations": {"weather": ["rain", "snow"]}},
        },
        "matching": {
            "preference_tiers": [["weather"], ["activity", "time"]],
            "positive_boundary": 0.9,
            "negative_boundary": 0.1,
            "variable_temperature": 1.4,
            "scene_temperature": 1.5,
        },
        "timing": {"startup_delay": 30.0, "cycle_interval": 1200.0},
        "disturbance": {"idle_threshold": 45.0, "cpu_threshold": 85.0, "cpu_sample_window": 10, "pause_on_fullscreen": True},
        "activity": {"age_scale": 300.0, "matcher_count": 2, "work_matcher_count": 1, "leisure_matcher_count": 1},
        "season": {"peaks": {"spring": 80, "summer": 172, "autumn": 265, "winter": 355}},
    }


def test_diagnostic_summary_keeps_local_paths_location_and_activity_rules_out_of_the_event_log() -> None:
    summary = json.dumps(compiled_profile().diagnostic_summary())

    assert [private for private in ("Private/wallpaper64.exe", "31.2304", "121.4737", "SecretProject") if private in summary] == []


def test_activity_matcher_config_validates_regex_patterns() -> None:
    valid_regex = ActivityMatcherConfig(source="title", match="regex", pattern=r"foo\s+bar", tag="work")
    contains_bracket = ActivityMatcherConfig(source="title", match="contains", pattern="[unclosed", tag="leisure")

    assert valid_regex.pattern == r"foo\s+bar"
    assert contains_bracket.pattern == "[unclosed"

    with pytest.raises(ValidationError):
        ActivityMatcherConfig(source="title", match="regex", pattern="[unclosed", tag="work")
