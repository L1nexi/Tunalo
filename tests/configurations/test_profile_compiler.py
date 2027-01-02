from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from configurations.profile import Profile, SceneProfile, SituationProfile
from configurations.profile_compiler import ProfileCompiler
from configurations.profile_store import ProfileStore
from core.evaluators import ActivityEvaluator, SeasonEvaluator, TimeEvaluator, WeatherEvaluator
from core.models.context import Context, WeatherData, WindowData
from core.models.selection import Activity, Dimension, DimensionEvaluation, Season, Signal, TimeOfDay, Weather
from core.models.situation import Situation
from core.models.weather import WeatherType
from core.runtime.selector import Selector


def profile(**overrides) -> Profile:
    values = {
        "wallpaper_engine_path": "C:/fixture/wallpaper64.exe",
        "language": "zh",
        "weather": {"location": {"latitude": 31.23, "longitude": 121.47}},
        "scenes": {
            "day_work": {"name": "日间工作", "situation": {"time": ["day"], "activity": ["work"]}, "playlist": "WORK"},
            "rain": {"name": "雨天", "situation": {"weather": ["rain"]}, "playlist": "RAIN"},
            "summer": {"name": "夏季", "situation": {"season": ["summer"]}, "playlist": "SUMMER"},
        },
    }
    return Profile.model_validate(values | overrides)


def selector_for(user_profile: Profile) -> Selector:
    config = ProfileCompiler.compile(user_profile)
    evaluators = [
        ActivityEvaluator(config.evaluators.activity),
        TimeEvaluator(config.evaluators.time),
        SeasonEvaluator(config.evaluators.season),
        WeatherEvaluator(),
    ]
    return Selector({scene_id: scene.situation for scene_id, scene in config.scenes.items()}, evaluators, config.matching)


@pytest.mark.parametrize("tiers", [[[]], [["activity"], ["activity"]], [["time", "time"]], [["unknown"]]])
def test_profile_rejects_empty_repeated_or_unknown_preference_variables(tiers):
    with pytest.raises(ValidationError):
        profile(matching={"preference_tiers": tiers})


@pytest.mark.parametrize("field", ["avoid_fullscreen", "high_load_threshold_percent", "preset", "overrides"])
def test_profile_rejects_hidden_or_presentation_disturbance_fields(field):
    with pytest.raises(ValidationError):
        profile(disturbance={field: 1})


def test_profile_allows_empty_scenes_and_null_location() -> None:
    user_profile = profile(scenes={}, evergreen={}, weather={"location": None})
    assert user_profile.scenes == {}
    assert user_profile.evergreen == {}
    assert user_profile.weather.location is None
    compiled = ProfileCompiler.compile(user_profile)
    assert compiled.scenes == {}
    assert compiled.evergreen == {}
    assert compiled.evaluators.weather.lat is None
    assert compiled.evaluators.weather.lon is None


def test_compiled_preference_changes_distribution_using_real_policies():
    base = {"activity": {"work_processes": ["code"]}}
    unpreferred = selector_for(profile(**base))
    preferred = selector_for(profile(**base, matching={"preference_tiers": [["weather"], ["activity", "season"]]}))
    context = Context(window=WindowData(process="code.exe"), weather=WeatherData(type=WeatherType.HEAVY_RAIN))
    for _ in range(600):
        ordinary = unpreferred.select(context)
        weather_first = preferred.select(context)
    assert weather_first.probabilities["rain"] > ordinary.probabilities["rain"]
    assert ordinary.probabilities["day_work"] > 0
    assert ordinary.evaluations == weather_first.evaluations


def test_m20_playlist_name_and_many_to_one_binding_do_not_change_scene_probabilities():
    first_profile = profile(activity={"work_processes": ["code"]})
    del first_profile.scenes["summer"]
    second_profile = first_profile.model_copy(deep=True)
    for scene in second_profile.scenes.values():
        scene.playlist = "SHARED"
    first = selector_for(first_profile)
    second = selector_for(second_profile)
    context = Context(window=WindowData(process="code.exe"), weather=WeatherData(type=WeatherType.HEAVY_RAIN))
    for _ in range(600):
        a, b = first.select(context), second.select(context)
    assert a.probabilities == b.probabilities
    assert a.probabilities["rain"] > 0
    assert a.probabilities["day_work"] > 0


def test_profile_compiler_maps_runtime_fields_directly():
    user_profile = profile(
        disturbance={"startup_grace_seconds": 30, "idle_before_switch_seconds": 45, "cycle_interval_minutes": 10},
        activity={"work_processes": ["code"], "leisure_title_keywords": ["YouTube"]},
    )
    compiled = ProfileCompiler.compile(user_profile)

    assert compiled.timing.startup_delay == 30.0
    assert compiled.timing.cycle_interval == 600.0
    assert compiled.disturbance.idle_threshold == 45.0
    assert compiled.evaluators.weather.lat == 31.23
    assert compiled.evaluators.weather.lon == 121.47
    assert [(m.source, m.pattern, m.tag) for m in compiled.evaluators.activity.matchers] == [
        ("process", "code", "work"),
        ("title", "YouTube", "leisure"),
    ]


@pytest.mark.parametrize("bad_value", [True, False, "31.23"])
def test_profile_weather_location_rejects_bool_and_string_coordinates(bad_value: object) -> None:
    with pytest.raises(ValidationError):
        profile(weather={"location": {"latitude": bad_value, "longitude": 121.47}})
    with pytest.raises(ValidationError):
        profile(weather={"location": {"latitude": 31.23, "longitude": bad_value}})


def test_product_defaults_satisfy_stronger_rain_budget_constraint():
    from core.runtime.selector import calculate_distribution

    config = ProfileCompiler.compile(profile(matching={"preference_tiers": [["weather", "activity", "time"]]}))
    evaluations = [
        DimensionEvaluation(dimension=Dimension.WEATHER, signals={Weather.RAIN: Signal(fit=1.0, claim=0.95)}),
        DimensionEvaluation(dimension=Dimension.ACTIVITY, signals={Activity.WORK: Signal(fit=1.0, claim=0.4)}),
        DimensionEvaluation(dimension=Dimension.TIME, signals={TimeOfDay.DAY: Signal(fit=1.0, claim=0.4)}),
    ]
    result = calculate_distribution(
        evaluations,
        {scene_id: scene.situation for scene_id, scene in config.scenes.items()},
        config.matching.preference_tiers,
    )
    assert result.probabilities["rain"] > result.probabilities["day_work"]


@pytest.mark.parametrize(
    "activity, process, title, expected",
    [
        ({"work_processes": ["custom.EXE"]}, "CUSTOM.exe", "", "work"),
        ({"leisure_processes": ["code"]}, "code.exe", "", "leisure"),
        ({"work_title_keywords": ["YouTube"]}, "chrome.exe", "YouTube - watch", "work"),
        ({"leisure_title_keywords": ["GitHub"]}, "chrome.exe", "GitHub - review", "leisure"),
    ],
)
def test_user_activity_rules_replace_defaults_and_classify_all_four_groups(
    activity: dict[str, list[str]], process: str, title: str, expected: str
) -> None:
    selector = selector_for(profile(activity=activity))
    result = selector.select(Context(window=WindowData(process=process, title=title)))
    assert result.evaluations[Dimension.ACTIVITY].signal_for(Activity(expected)).fit > 0
    # Product-only rules must not sneak into a custom classifier.
    unrelated = selector_for(profile(activity=activity)).select(Context(window=WindowData(process="vlc.exe")))
    activity_eval = unrelated.evaluations[Dimension.ACTIVITY]
    assert activity_eval.signal_for(Activity.WORK).fit == 0
    assert activity_eval.signal_for(Activity.LEISURE).fit == 0


@pytest.mark.parametrize(
    "activity",
    [
        {"work_processes": ["CODE.EXE"], "leisure_processes": ["code"]},
        {"work_title_keywords": ["Straße"], "leisure_title_keywords": ["STRASSE"]},
        {"work_processes": [" "]},
    ],
)
def test_user_activity_rules_reject_normalized_conflicts_and_empty_targets(activity: dict[str, list[str]]) -> None:
    with pytest.raises(ValidationError):
        profile(activity=activity)


@pytest.mark.parametrize("activity, supported_item", [({"work_processes": ["code"]}, "work"), ({"leisure_processes": ["code.exe"]}, "leisure")])
def test_custom_activity_rules_survive_profile_store_round_trip(tmp_path: Path, activity: dict[str, list[str]], supported_item: str) -> None:
    current = profile(activity=activity)
    store = ProfileStore(str(tmp_path))
    store.commit(current)
    restored = store.load()
    assert restored is not None
    context = Context(window=WindowData(process="code.exe"))
    before = selector_for(current).select(context)
    after = selector_for(restored).select(context)
    assert after.evaluations[Dimension.ACTIVITY].signals == before.evaluations[Dimension.ACTIVITY].signals
    assert after.evaluations[Dimension.ACTIVITY].signal_for(Activity(supported_item)).fit > 0


@pytest.mark.parametrize(
    "overrides",
    [
        {},
        {"activity": None},
        {"activity": {}},
        {"activity": {"work_processes": [], "leisure_processes": [], "work_title_keywords": [], "leisure_title_keywords": []}},
    ],
)
def test_absent_or_empty_activity_rules_classify_nothing_after_reload(tmp_path: Path, overrides: dict[str, object]) -> None:
    store = ProfileStore(str(tmp_path))
    store.commit(profile(**overrides))
    restored = store.load()
    assert restored is not None
    selector = selector_for(restored)
    for window in [WindowData(process="code.exe", title="Visual Studio Code"), WindowData(process="vlc.exe", title="YouTube")]:
        result = selector.select(Context(window=window))
        activity_eval = result.evaluations[Dimension.ACTIVITY]
        assert activity_eval.signal_for(Activity.WORK).fit == 0
        assert activity_eval.signal_for(Activity.LEISURE).fit == 0


@pytest.mark.parametrize(
    "raw_situation",
    [
        {"weather": ["snow", "rain", "rain"], "season": ["winter"]},
        {Dimension.SEASON: frozenset({Season.WINTER}), Dimension.WEATHER: frozenset({Weather.RAIN, Weather.SNOW})},
    ],
)
def test_scene_profile_accepts_and_deduplicates_grouped_cues(raw_situation: object) -> None:
    scene = SceneProfile.model_validate({"name": "Winter rain or snow", "playlist": "Winter", "situation": raw_situation})

    assert scene.situation == SituationProfile(season=[Season.WINTER], weather=[Weather.RAIN, Weather.SNOW])
    assert scene.playlist == "Winter"


@pytest.mark.parametrize(
    "raw_situation",
    [
        {},
        {"weather": []},
        {"weather": "rain"},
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
def test_scene_profile_rejects_empty_null_or_invalid_situations(raw_situation: object) -> None:
    with pytest.raises(ValidationError):
        SceneProfile.model_validate({"name": "Winter rain or snow", "playlist": "Winter", "situation": raw_situation})


def test_scene_profile_serializes_sorted_situation_and_compiles_to_domain_situation() -> None:
    user_profile = profile(
        scenes={
            "winter_precip": {
                "name": "Winter rain or snow",
                "playlist": "Winter",
                "situation": {"season": ["winter"], "weather": ["snow", "rain"]},
            }
        }
    )

    scene_profile = user_profile.scenes["winter_precip"]
    assert scene_profile.model_dump()["situation"] == {"season": ["winter"], "weather": ["rain", "snow"]}
    payload = json.loads(scene_profile.model_dump_json())
    assert payload["situation"] == {"season": ["winter"], "weather": ["rain", "snow"]}
    assert SceneProfile.model_validate_json(json.dumps(payload)) == scene_profile

    compiled = ProfileCompiler.compile(user_profile)
    assert compiled.scenes["winter_precip"].situation == Situation(season=[Season.WINTER], weather=[Weather.RAIN, Weather.SNOW])
    assert compiled.scenes["winter_precip"].situation.cues_for(Dimension.WEATHER) == frozenset({Weather.RAIN, Weather.SNOW})


def test_v5_profile_without_evergreen_defaults_to_empty_evergreen() -> None:
    legacy = profile()
    assert legacy.evergreen == {}
    assert ProfileCompiler.compile(legacy).evergreen == {}


def test_profile_compiler_preserves_evergreen_ids_and_float_sum_one() -> None:
    with_evergreen = profile(
        evergreen={
            "frieren": {"playlist": "FRIEREN", "share": 0.1},
            "photo": {"playlist": "PHOTO", "share": 0.2},
            "anime": {"playlist": "ANIME", "share": 0.7},
        }
    )
    compiled = ProfileCompiler.compile(with_evergreen)
    assert {key: (entry.playlist, entry.share) for key, entry in compiled.evergreen.items()} == {
        "frieren": ("FRIEREN", 0.1),
        "photo": ("PHOTO", 0.2),
        "anime": ("ANIME", 0.7),
    }


def test_profile_allows_evergreen_only_without_scenes() -> None:
    user_profile = profile(scenes={}, evergreen={"ev-1": {"playlist": "FRIEREN", "share": 0.25}})
    compiled = ProfileCompiler.compile(user_profile)
    assert compiled.scenes == {}
    assert compiled.evergreen["ev-1"].playlist == "FRIEREN"
    assert compiled.evergreen["ev-1"].share == 0.25


@pytest.mark.parametrize(
    "overrides",
    [
        pytest.param({"evergreen": {"rain": {"playlist": "FRIEREN", "share": 0.2}}}, id="overlaps_scene_id"),
        pytest.param({"evergreen": {"a": {"playlist": "DUP", "share": 0.2}, "b": {"playlist": "DUP", "share": 0.3}}}, id="duplicate_playlist"),
        pytest.param({"evergreen": {"a": {"playlist": "FRIEREN", "share": 0.0}}}, id="zero_share"),
        pytest.param({"evergreen": {"a": {"playlist": "FRIEREN", "share": -0.1}}}, id="negative_share"),
        pytest.param({"evergreen": {"a": {"playlist": "FRIEREN", "share": 1.01}}}, id="share_above_one"),
        pytest.param({"evergreen": {"a": {"playlist": "A", "share": 0.6}, "b": {"playlist": "B", "share": 0.5}}}, id="total_share_above_one"),
        pytest.param({"evergreen": {"a": {"playlist": "", "share": 0.2}}}, id="empty_playlist"),
        pytest.param({"evergreen": {"": {"playlist": "FRIEREN", "share": 0.2}}}, id="empty_id"),
    ],
)
def test_profile_rejects_invalid_evergreen_configurations(overrides: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        profile(**overrides)
