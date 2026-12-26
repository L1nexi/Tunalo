from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from configurations.profile import Profile
from configurations.profile_compiler import ProfileCompiler
from configurations.profile_store import ProfileStore
from core.models.context import Context, WeatherData, WindowData
from core.models.selection import ContextVariable, ItemSignal, PolicyOutput, SemanticItem
from core.models.weather import WeatherType
from core.policies import ActivityPolicy, SeasonPolicy, TimePolicy, WeatherPolicy
from core.runtime.selector import Selector


def profile(**overrides) -> Profile:
    values = {
        "wallpaper_engine_path": "C:/fixture/wallpaper64.exe",
        "language": "zh",
        "weather": {"location": {"latitude": 31.23, "longitude": 121.47}},
        "scenes": {
            "day_work": {"name": "日间工作", "associations": {"time": ["day"], "activity": ["work"]}, "playlist": "WORK"},
            "rain": {"name": "雨天", "associations": {"weather": ["rain"]}, "playlist": "RAIN"},
            "summer": {"name": "夏季", "associations": {"season": ["summer"]}, "playlist": "SUMMER"},
        },
    }
    return Profile.model_validate(values | overrides)


def selector_for(user_profile: Profile, counts: dict[str, int]) -> Selector:
    config = ProfileCompiler.compile(user_profile, playlist_item_counts=counts)
    policies = [
        ActivityPolicy(config.policies.activity),
        TimePolicy(config.policies.time),
        SeasonPolicy(config.policies.season),
        WeatherPolicy(config.policies.weather),
    ]
    return Selector({scene_id: scene.associations for scene_id, scene in config.scenes.items()}, policies, config.matching)


@pytest.mark.parametrize("tiers", [[[]], [["activity"], ["activity"]], [["time", "time"]], [["unknown"]]])
def test_profile_rejects_empty_repeated_or_unknown_preference_variables(tiers):
    with pytest.raises(ValidationError):
        profile(matching={"preference_tiers": tiers})


@pytest.mark.parametrize("field", ["avoid_fullscreen", "high_load_threshold_percent", "preset", "overrides"])
def test_profile_rejects_hidden_or_presentation_disturbance_fields(field):
    with pytest.raises(ValidationError):
        profile(disturbance={field: 1})


def test_profile_requires_an_enabled_scene():
    with pytest.raises(ValidationError):
        profile(scenes={})


def test_compiled_preference_changes_distribution_using_real_policies():
    base = {"activity": {"work_processes": ["code"]}}
    unpreferred = selector_for(profile(**base), {})
    preferred = selector_for(profile(**base, matching={"preference_tiers": [["weather"], ["activity", "season"]]}), {})
    context = Context(window=WindowData(process="code.exe"), weather=WeatherData(type=WeatherType.HEAVY_RAIN))
    for _ in range(600):
        ordinary = unpreferred.select(context)
        weather_first = preferred.select(context)
    assert weather_first.probabilities["rain"] > ordinary.probabilities["rain"]
    assert ordinary.probabilities["day_work"] > 0
    assert ordinary.policy_outputs == weather_first.policy_outputs


def test_m20_playlist_name_size_and_many_to_one_binding_do_not_change_scene_probabilities():
    first_profile = profile(activity={"work_processes": ["code"]})
    del first_profile.scenes["summer"]
    second_profile = first_profile.model_copy(deep=True)
    for scene in second_profile.scenes.values():
        scene.playlist = "SHARED"
    first = selector_for(first_profile, {"WORK": 1, "RAIN": 9000})
    second = selector_for(second_profile, {"SHARED": 0})
    context = Context(window=WindowData(process="code.exe"), weather=WeatherData(type=WeatherType.HEAVY_RAIN))
    for _ in range(600):
        a, b = first.select(context), second.select(context)
    assert a.probabilities == b.probabilities
    assert a.probabilities["rain"] > 0
    assert a.probabilities["day_work"] > 0


def test_product_defaults_satisfy_stronger_rain_budget_constraint():
    from core.runtime.selector import calculate_distribution

    config = ProfileCompiler.compile(profile(matching={"preference_tiers": [["weather", "activity", "time"]]}))
    outputs = [
        PolicyOutput(variable=ContextVariable.WEATHER, items={SemanticItem.RAIN: ItemSignal(fit=1.0, claim=0.95)}),
        PolicyOutput(variable=ContextVariable.ACTIVITY, items={SemanticItem.WORK: ItemSignal(fit=1.0, claim=0.4)}),
        PolicyOutput(variable=ContextVariable.TIME, items={SemanticItem.DAY: ItemSignal(fit=1.0, claim=0.4)}),
    ]
    result = calculate_distribution(
        outputs,
        {scene_id: scene.associations for scene_id, scene in config.scenes.items()},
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
    selector = selector_for(profile(activity=activity), {})
    result = selector.select(Context(window=WindowData(process=process, title=title)))
    assert result.policy_outputs[ContextVariable.ACTIVITY].signal_for(SemanticItem(expected)).fit > 0
    # Product-only rules must not sneak into a custom classifier.
    unrelated = selector_for(profile(activity=activity), {}).select(Context(window=WindowData(process="vlc.exe")))
    activity_output = unrelated.policy_outputs[ContextVariable.ACTIVITY]
    assert activity_output.signal_for(SemanticItem.WORK).fit == 0
    assert activity_output.signal_for(SemanticItem.LEISURE).fit == 0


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
    before = selector_for(current, {}).select(context)
    after = selector_for(restored, {}).select(context)
    assert after.policy_outputs[ContextVariable.ACTIVITY].items == before.policy_outputs[ContextVariable.ACTIVITY].items
    assert after.policy_outputs[ContextVariable.ACTIVITY].signal_for(SemanticItem(supported_item)).fit > 0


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
    selector = selector_for(restored, {})
    for window in [WindowData(process="code.exe", title="Visual Studio Code"), WindowData(process="vlc.exe", title="YouTube")]:
        result = selector.select(Context(window=window))
        activity_output = result.policy_outputs[ContextVariable.ACTIVITY]
        assert activity_output.signal_for(SemanticItem.WORK).fit == 0
        assert activity_output.signal_for(SemanticItem.LEISURE).fit == 0
