from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from configurations.profile import Profile
from configurations.profile_compiler import ProfileCompiler
from configurations.runtime_models import ActivityMatcherConfig, SchedulerConfig, WeatherEvaluatorConfig


def compiled_profile() -> SchedulerConfig:
    return ProfileCompiler.compile(
        Profile.model_validate(
            {
                "wallpaper_engine_path": "C:/Users/Someone/Private/wallpaper64.exe",
                "weather": {"location": {"latitude": 31.2304, "longitude": 121.4737}},
                "scenes": {
                    "day_work": {"name": "日间工作", "situation": {"time": ["day"], "activity": ["work"]}, "playlist": "WORK"},
                    "rain": {"name": "雨天", "situation": {"weather": ["snow", "rain"]}, "playlist": "RAIN"},
                },
                "evergreen": {"ev_ambient": {"playlist": "AMBIENT", "share": 0.2}},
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
            "day_work": {"name": "日间工作", "playlist": "WORK", "situation": {"time": ["day"], "activity": ["work"]}},
            "rain": {"name": "雨天", "playlist": "RAIN", "situation": {"weather": ["rain", "snow"]}},
        },
        "evergreen": {"ev_ambient": {"playlist": "AMBIENT", "share": 0.2}},
        "matching": {
            "preference_tiers": [["weather"], ["activity", "time"]],
        },
        "timing": {"startup_delay": 30.0, "cycle_interval": 1200.0},
        "disturbance": {"idle_threshold": 45.0, "cpu_threshold": 85.0, "cpu_sample_window": 10, "pause_on_fullscreen": True},
        "activity": {"matcher_count": 2, "work_matcher_count": 1, "leisure_matcher_count": 1},
        "season": {"peaks": {"spring": 80, "summer": 172, "autumn": 265, "winter": 355}},
    }


def test_diagnostic_summary_keeps_local_paths_location_and_activity_rules_out_of_the_event_log() -> None:
    summary = json.dumps(compiled_profile().diagnostic_summary())

    assert [private for private in ("Private/wallpaper64.exe", "31.2304", "121.4737", "SecretProject") if private in summary] == []


def test_activity_matcher_config_forbids_legacy_fields() -> None:
    matcher = ActivityMatcherConfig(source="title", pattern="[unclosed", tag="leisure")
    assert matcher.pattern == "[unclosed"

    with pytest.raises(ValidationError):
        ActivityMatcherConfig.model_validate({"source": "title", "match": "regex", "pattern": "foo", "tag": "work"})
    with pytest.raises(ValidationError):
        ActivityMatcherConfig.model_validate({"source": "process", "pattern": "code", "tag": "work", "case_sensitive": True})


@pytest.mark.parametrize("bad_value", [True, False, "31.23", ""])
def test_weather_evaluator_config_rejects_bool_and_string_coordinates(bad_value: object) -> None:
    with pytest.raises(ValidationError):
        WeatherEvaluatorConfig.model_validate({"lat": bad_value, "lon": 121.0})
    with pytest.raises(ValidationError):
        WeatherEvaluatorConfig.model_validate({"lat": 31.0, "lon": bad_value})
