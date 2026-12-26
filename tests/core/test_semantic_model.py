from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from configurations.profile import Profile
from configurations.profile_compiler import ProfileCompiler
from configurations.runtime_models import ActivityPolicyConfig, MatchingConfig, SeasonPolicyConfig, TimePolicyConfig, WeatherPolicyConfig
from core.models.association import Association
from core.models.context import Context, SunTimesData, WeatherData, WindowData
from core.models.selection import ContextVariable, PolicyOutput, Selection, SemanticItem
from core.models.weather import WeatherType
from core.policies import ActivityPolicy, SeasonPolicy, TimePolicy, WeatherPolicy
from core.runtime.selector import Selector


def fits(output: PolicyOutput, *items: SemanticItem) -> dict[str, float]:
    target = items if items else tuple(output.items)
    return {item.value: output.signal_for(item).fit for item in target}


def observation(process: str = "", title: str = "", *, day: int = 172, hour: float = 12, sunrise: float = 6, sunset: float = 18) -> Context:
    date = datetime(2025, 1, 1) + timedelta(days=day - 1, minutes=round(hour * 60))
    midnight = date.replace(hour=0, minute=0)
    return Context(
        window=WindowData(process=process, title=title),
        time=date.timetuple(),
        weather=WeatherData(type=WeatherType.CLEAR),
        sun_times=SunTimesData(
            sunrise=int((midnight + timedelta(hours=sunrise)).timestamp()),
            sunset=int((midnight + timedelta(hours=sunset)).timestamp()),
        ),
    )


def replay(policy: ActivityPolicy, processes: list[str]) -> dict[str, float]:
    for process in processes:
        result = policy.evaluate(observation(process))
    return fits(result, SemanticItem.WORK, SemanticItem.LEISURE)


def activity_config(**parameters: float) -> ActivityPolicyConfig:
    return ActivityPolicyConfig(
        matchers=[
            {"source": "process", "match": "exact", "pattern": "code", "tag": "work"},
            {"source": "process", "match": "exact", "pattern": "vlc", "tag": "leisure"},
        ],
        **parameters,
    )


@pytest.mark.parametrize("slots, expected", [(1, 0.003327787), (60, 0.198914147), (120, 0.392275167), (180, 0.571668849), (600, 1)])
def test_s05_startup_uses_weighted_evidence_with_full_window_denominator(slots: int, expected: float) -> None:
    policy = ActivityPolicy(activity_config(age_scale=300))
    result = replay(policy, ["code.exe"] * slots)
    assert result["work"] == pytest.approx(expected, abs=1e-9)
    assert result["leisure"] == pytest.approx(-expected, abs=1e-9)


def test_s02_new_observation_has_more_effect_than_same_direction_at_oldest_slot() -> None:
    old = replay(ActivityPolicy(activity_config()), ["code.exe"] + ["chrome.exe"] * 599)
    new = replay(ActivityPolicy(activity_config()), ["chrome.exe"] * 599 + ["code.exe"])
    assert new["work"] > old["work"] > 0


def test_s02_sampling_intervals_do_not_change_slot_weights() -> None:
    fast, slow = ActivityPolicy(activity_config()), ActivityPolicy(activity_config())
    for index, process in enumerate(["code.exe"] * 100 + ["chrome.exe"] * 50 + ["vlc.exe"] * 20):
        a = fast.evaluate(observation(process, hour=12))
        b = slow.evaluate(observation(process, day=1 + index, hour=3))
    assert fits(a) == fits(b)


def test_s03_last_600_observations_completely_replace_previous_activity() -> None:
    policy = ActivityPolicy(activity_config())
    replay(policy, ["code.exe"] * 900)
    result = replay(policy, ["vlc.exe"] * 600)
    assert result == {"work": -1, "leisure": 1}


def test_s04_swap_work_and_leisure_reverses_weighted_evidence() -> None:
    first = replay(ActivityPolicy(activity_config()), ["code.exe"] * 120 + ["chrome.exe"] * 20 + ["vlc.exe"] * 80)
    second = replay(ActivityPolicy(activity_config()), ["vlc.exe"] * 120 + ["chrome.exe"] * 20 + ["code.exe"] * 80)
    assert first["work"] == pytest.approx(second["leisure"])
    assert first["leisure"] == pytest.approx(second["work"])


def test_other_adds_zero_direction_without_immediately_clearing_existing_history() -> None:
    policy = ActivityPolicy(activity_config())
    established = replay(policy, ["code.exe"] * 180)
    one_unknown = replay(policy, ["chrome.exe"])
    no_history = replay(policy, ["chrome.exe"] * 600)
    assert established["work"] > one_unknown["work"] > 0
    assert no_history == {"work": 0, "leisure": 0}


def test_activity_details_report_how_many_slots_each_kind_occupies() -> None:
    policy = ActivityPolicy(activity_config())
    for process in ["code.exe"] * 3 + ["vlc.exe"] * 2 + ["chrome.exe"]:
        evaluation = policy.evaluate(observation(process))

    assert evaluation.details.observation_counts == {"work": 3, "leisure": 2, "other": 1}


def test_observation_counts_cover_only_the_most_recent_600_slots() -> None:
    policy = ActivityPolicy(activity_config())
    for process in ["code.exe"] * 300 + ["vlc.exe"] * 400:
        evaluation = policy.evaluate(observation(process))

    assert evaluation.details.observation_counts == {"work": 200, "leisure": 400}


def test_non_fullscreen_idle_below_threshold_still_matches_activity() -> None:
    policy = ActivityPolicy(activity_config())
    context = observation("code.exe")
    context.idle = 899.0
    context.fullscreen = False

    evaluation = policy.evaluate(context)

    assert evaluation.details.match_source == "process"
    assert evaluation.details.matched_rule == "code"
    assert evaluation.details.matched_tag == "work"
    assert evaluation.signal_for(SemanticItem.WORK).fit > 0


def test_non_fullscreen_unattended_idle_decays_established_activity_to_neutral() -> None:
    policy = ActivityPolicy(activity_config())
    for _ in range(600):
        established = policy.evaluate(observation("code.exe"))
    assert established.signal_for(SemanticItem.WORK).fit == 1.0

    idle_context = observation("code.exe")
    idle_context.idle = 900.0
    idle_context.fullscreen = False
    first_idle = policy.evaluate(idle_context)

    assert first_idle.details.match_source == "idle"
    assert first_idle.details.matched_rule is None
    assert first_idle.details.matched_tag is None
    assert first_idle.signal_for(SemanticItem.WORK).fit < 1.0

    for _ in range(599):
        neutral = policy.evaluate(idle_context)
    assert fits(neutral, SemanticItem.WORK, SemanticItem.LEISURE) == {"work": 0.0, "leisure": 0.0}


def test_fullscreen_unattended_idle_preserves_activity_matching() -> None:
    policy = ActivityPolicy(activity_config(age_scale=300))
    for _ in range(600):
        policy.evaluate(observation("code.exe"))

    fullscreen_context = observation("code.exe")
    fullscreen_context.idle = 3600.0
    fullscreen_context.fullscreen = True
    evaluation = policy.evaluate(fullscreen_context)

    assert evaluation.details.match_source == "process"
    assert evaluation.details.matched_tag == "work"
    assert evaluation.signal_for(SemanticItem.WORK).fit == 1.0


@pytest.mark.parametrize(
    "process,title,expected",
    [
        ("CODE.EXE", "", "work"),
        ("winword", "", "work"),
        ("dota2.exe", "", "leisure"),
        ("chrome.exe", "GitHub - pull request", "work"),
        ("msedge.exe", "bilibili", "leisure"),
        ("code.exe", "YouTube", "leisure"),
        ("Unknown", "腾讯文档", "work"),
        ("steam.exe", "", None),
        ("chrome.exe", "unknown website", None),
        ("", "", None),
    ],
)
def test_user_window_rules_and_title_priority(process: str, title: str, expected: str | None) -> None:
    profile = Profile(
        wallpaper_engine_path="C:/fixture/wallpaper64.exe",
        weather={"location": {"latitude": 0, "longitude": 0}},
        scenes={"day_work": {"name": "日间工作", "associations": {"time": ["day"], "activity": ["work"]}, "playlist": "WORK"}},
        activity={
            "work_processes": ["code", "winword"],
            "leisure_processes": ["dota2"],
            "work_title_keywords": ["GitHub", "腾讯文档"],
            "leisure_title_keywords": ["bilibili", "YouTube"],
        },
    )
    config = ProfileCompiler.compile(profile)
    result = ActivityPolicy(config.policies.activity).evaluate(observation(process, title))
    if expected is None:
        assert fits(result, SemanticItem.WORK, SemanticItem.LEISURE) == {"work": 0, "leisure": 0}
    else:
        assert result.signal_for(SemanticItem(expected)).fit > 0


def test_literal_activity_matching_keeps_unicode_casefolding() -> None:
    config = ActivityPolicyConfig(matchers=[{"source": "title", "match": "contains", "pattern": "STRASSE", "tag": "work"}])
    assert ActivityPolicy(config).evaluate(observation(title="Straße")).signal_for(SemanticItem.WORK).fit > 0


def test_s01_semantics_independent_of_preference_scene_catalog_and_playlists() -> None:
    selectors = [
        Selector(
            {"rain": Association(SemanticItem.RAIN)},
            [ActivityPolicy(activity_config()), WeatherPolicy(WeatherPolicyConfig())],
            MatchingConfig(),
        ),
        Selector(
            {"day_work": Association(SemanticItem.WORK, SemanticItem.DAY)},
            [ActivityPolicy(activity_config()), WeatherPolicy(WeatherPolicyConfig())],
            MatchingConfig(preference_tiers=[["activity"], ["weather"]]),
        ),
    ]
    for _ in range(180):
        results = [selector.select(observation("code.exe")) for selector in selectors]
    assert results[0].policy_outputs == results[1].policy_outputs
    assert results[0].probabilities != results[1].probabilities


@pytest.mark.parametrize("item, peak", [("spring", 80), ("summer", 172), ("autumn", 265), ("winter", 355)])
def test_s06_each_season_has_platform_including_both_endpoints(item: str, peak: int) -> None:
    policy = SeasonPolicy(SeasonPolicyConfig())
    semantic_item = SemanticItem(item)
    assert all(policy.evaluate(observation(day=day)).signal_for(semantic_item).fit == 1 for day in range(peak - 7, peak + 8))
    assert policy.evaluate(observation(day=peak - 8)).signal_for(semantic_item).fit < 1
    assert policy.evaluate(observation(day=peak + 8)).signal_for(semantic_item).fit < 1


def test_s07_opposite_season_negative_and_adjacent_seasons_only_weak_evidence() -> None:
    policy = SeasonPolicy(SeasonPolicyConfig())
    summer = fits(policy.evaluate(observation(day=172)), SemanticItem.SPRING, SemanticItem.SUMMER, SemanticItem.AUTUMN, SemanticItem.WINTER)
    winter = fits(policy.evaluate(observation(day=355)), SemanticItem.SPRING, SemanticItem.SUMMER, SemanticItem.AUTUMN, SemanticItem.WINTER)
    assert (summer["summer"], summer["winter"]) == (1, -1)
    assert (winter["winter"], winter["summer"]) == (1, -1)
    assert all(abs(result[item]) < 0.1 for result in (summer, winter) for item in ("spring", "autumn"))


def test_s08_season_transitions_monotonic_connected_and_periodic() -> None:
    policy = SeasonPolicy(SeasonPolicyConfig())
    rising = [policy.evaluate(observation(day=day)).signal_for(SemanticItem.SUMMER).fit for day in range(87, 166)]
    falling = [policy.evaluate(observation(day=day)).signal_for(SemanticItem.SUMMER).fit for day in range(179, 259)]
    assert rising == sorted(rising)
    assert falling == sorted(falling, reverse=True)
    season_items = (SemanticItem.SPRING, SemanticItem.SUMMER, SemanticItem.AUTUMN, SemanticItem.WINTER)
    for boundary in [73, 87, 165, 179, 258, 272, 348, 362, 365]:
        before = fits(policy.evaluate(observation(day=boundary - 1)), *season_items)
        current = fits(policy.evaluate(observation(day=boundary)), *season_items)
        assert all(abs(before[item] - current[item]) < 0.03 for item in current)
    leap = Context(time=datetime(2024, 12, 31).timetuple())  # tm_yday=366, same periodic position as day 1
    assert fits(policy.evaluate(leap), *season_items) == fits(policy.evaluate(observation(day=1)), *season_items)


@pytest.mark.parametrize("alpha, expected", [(2, 0.96), (3, 0.9941860465116279)])
def test_time_maps_equal_distance_from_peak_to_equal_salience(alpha: float, expected: float) -> None:
    policy = TimePolicy(TimePolicyConfig(activation_alpha=alpha))
    morning = policy.evaluate(observation(hour=9))
    afternoon = policy.evaluate(observation(hour=15))
    assert morning.signal_for(SemanticItem.DAY).fit == pytest.approx(expected)
    assert afternoon.signal_for(SemanticItem.DAY).fit == pytest.approx(expected)
    assert morning.signal_for(SemanticItem.NIGHT).fit == pytest.approx(-expected)
    assert afternoon.signal_for(SemanticItem.NIGHT).fit == pytest.approx(-expected)


def test_season_alpha_strengthens_partial_support_without_moving_peak() -> None:
    mild = SeasonPolicy(SeasonPolicyConfig(activation_alpha=1.5))
    steep = SeasonPolicy(SeasonPolicyConfig(activation_alpha=3))
    assert (
        0
        < mild.evaluate(observation(day=126)).signal_for(SemanticItem.SPRING).fit
        < steep.evaluate(observation(day=126)).signal_for(SemanticItem.SPRING).fit
        < 1
    )
    assert (
        mild.evaluate(observation(day=80)).signal_for(SemanticItem.SPRING).fit
        == steep.evaluate(observation(day=80)).signal_for(SemanticItem.SPRING).fit
        == 1
    )


@pytest.mark.parametrize(
    "sunrise,sunset,peaks",
    [
        (6, 18, [(6, "dawn"), (12, "day"), (18, "sunset"), (0, "night")]),
        (5, 19, [(5, "dawn"), (12, "day"), (19, "sunset"), (0, "night")]),
        (7, 17, [(7, "dawn"), (12, "day"), (17, "sunset"), (0, "night")]),
        (8, 16, [(8, "dawn"), (12, "day"), (16, "sunset"), (0, "night")]),
    ],
)
def test_s09_time_anchors_follow_sun_times_and_day_night_midpoints(sunrise: float, sunset: float, peaks: list[tuple[float, str]]) -> None:
    policy = TimePolicy(TimePolicyConfig())
    time_items = (SemanticItem.DAWN, SemanticItem.DAY, SemanticItem.SUNSET, SemanticItem.NIGHT)
    opposites = {"dawn": "sunset", "day": "night", "sunset": "dawn", "night": "day"}
    for hour, item in peaks:
        result = fits(policy.evaluate(observation(hour=hour, sunrise=sunrise, sunset=sunset)), *time_items)
        assert result[item] == 1
        assert result[opposites[item]] == -1
        assert all(value == 0 for other, value in result.items() if other not in {item, opposites[item]})
        neighbor = policy.evaluate(observation(hour=hour + 1 / 60, sunrise=sunrise, sunset=sunset)).signal_for(SemanticItem(item)).fit
        assert 0 < neighbor < 1


def test_time_uses_sun_times_even_when_weather_has_never_been_available() -> None:
    policy = TimePolicy(TimePolicyConfig())
    context = observation(hour=12)
    context.weather = None
    assert fits(policy.evaluate(context), SemanticItem.DAWN, SemanticItem.DAY, SemanticItem.SUNSET, SemanticItem.NIGHT) == {
        "dawn": 0,
        "day": 1,
        "sunset": 0,
        "night": -1,
    }


def test_time_preference_can_select_a_day_scene_without_weather() -> None:
    selector = Selector(
        {"day": Association(SemanticItem.DAY), "night": Association(SemanticItem.NIGHT)},
        [TimePolicy(TimePolicyConfig()), WeatherPolicy(WeatherPolicyConfig())],
        MatchingConfig(preference_tiers=[["time"]]),
    )
    context = observation(hour=12)
    context.weather = None
    result = selector.select(context)
    assert result.variable_budgets == {ContextVariable.TIME: 1.0}
    assert result.probabilities == {"day": 1, "night": 0}


def test_missing_sun_times_are_neutral_and_clear_previous_anchors() -> None:
    policy = TimePolicy(TimePolicyConfig())
    time_items = (SemanticItem.DAWN, SemanticItem.DAY, SemanticItem.SUNSET, SemanticItem.NIGHT)
    context = observation(hour=12)
    missing = Context(time=context.time, weather=context.weather)
    neutral = {"dawn": 0, "day": 0, "sunset": 0, "night": 0}
    assert fits(policy.evaluate(missing), *time_items) == neutral
    assert policy.evaluate(context).signal_for(SemanticItem.DAY).fit == 1
    result = policy.evaluate(missing)
    assert fits(result, *time_items) == neutral
    assert result.details.peaks == {}
    assert result.details.day_start_hour is None


def test_time_broadens_day_and_narrows_sunset_with_mirror_phase_mapping() -> None:
    policy = TimePolicy(TimePolicyConfig())
    morning = policy.evaluate(observation(hour=9))
    evening = policy.evaluate(observation(hour=19.5))
    assert morning.signal_for(SemanticItem.DAY).fit == pytest.approx(0.96)
    assert morning.signal_for(SemanticItem.DAWN).fit == pytest.approx(0.4705882352941177)
    assert evening.signal_for(SemanticItem.SUNSET).fit == pytest.approx(0.8545994065281899)
    assert evening.signal_for(SemanticItem.NIGHT).fit == pytest.approx(0.7344262295081968)


def test_time_mirror_mapping_keeps_opposing_pairs_symmetric_and_closes_across_midnight() -> None:
    policy = TimePolicy(TimePolicyConfig())
    time_items = (SemanticItem.DAWN, SemanticItem.DAY, SemanticItem.SUNSET, SemanticItem.NIGHT)
    for half_hour in range(48):
        result = fits(policy.evaluate(observation(hour=half_hour / 2)), *time_items)
        assert result["day"] == pytest.approx(-result["night"], abs=1e-12, rel=0)
        assert result["dawn"] == pytest.approx(-result["sunset"], abs=1e-12, rel=0)
    before = fits(policy.evaluate(observation(hour=23 + 59 / 60)), *time_items)
    after = fits(policy.evaluate(observation(hour=1 / 60)), *time_items)
    assert before["night"] == pytest.approx(after["night"], abs=1e-12, rel=0)
    assert all(abs(before[item] - after[item]) < 0.0001 for item in before)
    midnight = fits(policy.evaluate(observation(hour=0)), *time_items)
    next_midnight = fits(policy.evaluate(observation(hour=24)), *time_items)
    assert midnight == next_midnight


def test_time_priority_softly_shares_with_season_after_early_sunset() -> None:
    selector = Selector(
        {
            "sunset": Association(SemanticItem.SUNSET),
            "night_work": Association(SemanticItem.NIGHT),
            "winter": Association(SemanticItem.WINTER),
        },
        [TimePolicy(TimePolicyConfig()), SeasonPolicy(SeasonPolicyConfig())],
        MatchingConfig(preference_tiers=[["time"], ["season"]]),
    )
    result = selector.select(observation(day=355, hour=18, sunrise=8, sunset=16))
    assert result.probabilities["winter"] > 0
    assert result.probabilities["sunset"] > 0
    assert result.probabilities["night_work"] > 0


def test_drizzle_strengthening_increases_rain_support() -> None:
    policy = WeatherPolicy(WeatherPolicyConfig())
    light = policy.evaluate(Context(weather=WeatherData(type=WeatherType.LIGHT_DRIZZLE))).signal_for(SemanticItem.RAIN).fit
    ordinary = policy.evaluate(Context(weather=WeatherData(type=WeatherType.DRIZZLE))).signal_for(SemanticItem.RAIN).fit
    heavy = policy.evaluate(Context(weather=WeatherData(type=WeatherType.DENSE_DRIZZLE))).signal_for(SemanticItem.RAIN).fit
    assert 0.9 <= light < ordinary < heavy < 1


@pytest.mark.parametrize(
    "weather_type, strength",
    [
        (WeatherType.LIGHT_RAIN, 0.96),
        (WeatherType.RAIN, 1.0),
        (WeatherType.HEAVY_RAIN, 1.0),
        (WeatherType.VIOLENT_RAIN_SHOWER, 1.0),
    ],
)
def test_rain_levels_map_within_bounded_item_signal_range(weather_type: WeatherType, strength: float) -> None:
    result = WeatherPolicy(WeatherPolicyConfig()).evaluate(Context(weather=WeatherData(type=weather_type)))
    assert result.signal_for(SemanticItem.RAIN).fit == strength
    assert result.signal_for(SemanticItem.RAIN).claim == strength


@pytest.mark.parametrize(
    "weather_type",
    [WeatherType.LIGHT_DRIZZLE, WeatherType.LIGHT_FREEZING_DRIZZLE, WeatherType.LIGHT_SNOW, WeatherType.SNOW_GRAINS],
)
def test_light_precipitation_dominates_weather_tier_without_hard_zeroing_winter(weather_type: WeatherType) -> None:
    selector = Selector(
        {
            "rain_snow": Association(SemanticItem.RAIN, SemanticItem.SNOW),
            "winter": Association(SemanticItem.WINTER),
        },
        [WeatherPolicy(WeatherPolicyConfig()), SeasonPolicy(SeasonPolicyConfig())],
        MatchingConfig(preference_tiers=[["weather"], ["season"]]),
    )
    context = observation(day=355)
    context.weather = WeatherData(type=weather_type)

    result = selector.select(context)

    assert result.reason == "cascade"
    assert result.probabilities["rain_snow"] == pytest.approx(0.92)
    assert result.probabilities["winter"] == pytest.approx(0.08)


@pytest.mark.parametrize(
    "weather_type",
    [WeatherType.THUNDERSTORM, WeatherType.THUNDERSTORM_WITH_HAIL, WeatherType.STRONG_THUNDERSTORM, WeatherType.STRONG_THUNDERSTORM_WITH_HAIL],
)
def test_thunderstorm_is_strong_rain_scene_evidence_without_explicit_rain(weather_type: WeatherType) -> None:
    result = fits(
        WeatherPolicy(WeatherPolicyConfig()).evaluate(Context(weather=WeatherData(type=weather_type))),
        SemanticItem.CLEAR,
        SemanticItem.CLOUDY,
        SemanticItem.RAIN,
        SemanticItem.SNOW,
    )
    assert result["rain"] == 1.0
    assert result["clear"] == -1.0
    assert -0.5 < result["cloudy"] < 0
    assert result["snow"] == 0


def test_thunderstorm_severity_saturates_bounded_rain_signal() -> None:
    policy = WeatherPolicy(WeatherPolicyConfig())
    signals = [
        policy.evaluate(Context(weather=WeatherData(type=weather_type))).signal_for(SemanticItem.RAIN).fit
        for weather_type in [WeatherType.HEAVY_RAIN, WeatherType.VIOLENT_RAIN_SHOWER, WeatherType.THUNDERSTORM, WeatherType.STRONG_THUNDERSTORM]
    ]
    assert signals == [1.0, 1.0, 1.0, 1.0]


@pytest.mark.parametrize(
    "weather_type",
    [WeatherType.THUNDERSTORM, WeatherType.THUNDERSTORM_WITH_HAIL, WeatherType.STRONG_THUNDERSTORM, WeatherType.STRONG_THUNDERSTORM_WITH_HAIL],
)
def test_thunderstorm_rain_scene_receives_weather_budget_alongside_established_work(weather_type: WeatherType) -> None:
    config = ProfileCompiler.compile(
        Profile(
            wallpaper_engine_path="C:/wallpaper_engine",
            weather={"location": {"latitude": 31.0, "longitude": 121.0}},
            scenes={
                "rain": {"name": "雨天", "associations": {"weather": ["rain"]}, "playlist": "rain-playlist"},
                "day_work": {"name": "日间工作", "associations": {"time": ["day"], "activity": ["work"]}, "playlist": "work-playlist"},
            },
            activity={"work_processes": ["code"]},
        )
    )
    selector = Selector(
        {scene: settings.associations for scene, settings in config.scenes.items()},
        [
            ActivityPolicy(config.policies.activity),
            WeatherPolicy(config.policies.weather),
            TimePolicy(config.policies.time),
            SeasonPolicy(config.policies.season),
        ],
        config.matching,
    )
    context = observation(process="code.exe", hour=12)
    context.weather.type = weather_type
    for _ in range(600):
        result = selector.select(context)
    assert result.variable_budgets[ContextVariable.WEATHER] == pytest.approx(1.0 / 3.0)
    assert result.probabilities["day_work"] > result.probabilities["rain"] > 0


def test_rain_strength_follows_weather_severity_and_saturates_at_one() -> None:
    policy = WeatherPolicy(WeatherPolicyConfig())
    results = [
        fits(
            policy.evaluate(Context(weather=WeatherData(type=weather_type))),
            SemanticItem.RAIN,
            SemanticItem.SNOW,
        )
        for weather_type in [WeatherType.LIGHT_RAIN, WeatherType.RAIN, WeatherType.HEAVY_RAIN, WeatherType.VIOLENT_RAIN_SHOWER]
    ]
    strengths = [result["rain"] for result in results]
    assert strengths == [0.96, 1.0, 1.0, 1.0]
    assert all(result["snow"] == 0 for result in results)


def test_snow_strength_increases_without_inventing_rain() -> None:
    policy = WeatherPolicy(WeatherPolicyConfig())
    weather_items = (SemanticItem.RAIN, SemanticItem.SNOW)
    light = fits(policy.evaluate(Context(weather=WeatherData(type=WeatherType.LIGHT_SNOW))), *weather_items)
    ordinary = fits(policy.evaluate(Context(weather=WeatherData(type=WeatherType.SNOW))), *weather_items)
    heavy = fits(policy.evaluate(Context(weather=WeatherData(type=WeatherType.HEAVY_SNOW))), *weather_items)
    assert (light["snow"], ordinary["snow"], heavy["snow"]) == (0.92, 1.0, 1.0)
    assert light["rain"] == ordinary["rain"] == heavy["rain"] == 0


@pytest.mark.parametrize(
    "weather_type",
    [WeatherType.LIGHT_FREEZING_DRIZZLE, WeatherType.DENSE_FREEZING_DRIZZLE, WeatherType.LIGHT_FREEZING_RAIN, WeatherType.HEAVY_FREEZING_RAIN],
)
def test_freezing_precipitation_remains_rain_evidence(weather_type: WeatherType) -> None:
    result = WeatherPolicy(WeatherPolicyConfig()).evaluate(Context(weather=WeatherData(type=weather_type)))
    assert result.signal_for(SemanticItem.RAIN).fit > 0
    assert result.signal_for(SemanticItem.SNOW).fit == 0


def test_heavier_rain_opposes_clear_and_keeps_cloudy_weakly_opposed() -> None:
    policy = WeatherPolicy(WeatherPolicyConfig())
    weather_items = (SemanticItem.CLEAR, SemanticItem.CLOUDY)
    moderate = fits(policy.evaluate(Context(weather=WeatherData(type=WeatherType.RAIN))), *weather_items)
    violent = fits(policy.evaluate(Context(weather=WeatherData(type=WeatherType.VIOLENT_RAIN_SHOWER))), *weather_items)
    assert moderate["clear"] == violent["clear"] == -1.0
    assert -0.5 < moderate["cloudy"] < 0
    assert -0.5 < violent["cloudy"] < 0


def test_sunny_sky_supports_clear_and_opposes_precipitation() -> None:
    result = fits(
        WeatherPolicy(WeatherPolicyConfig()).evaluate(Context(weather=WeatherData(type=WeatherType.CLEAR))),
        SemanticItem.CLEAR,
        SemanticItem.CLOUDY,
        SemanticItem.RAIN,
        SemanticItem.SNOW,
    )
    assert result["clear"] >= 0.5
    assert result["rain"] <= -0.5 and result["snow"] <= -0.5
    assert -0.5 < result["cloudy"] < 0


def test_overcast_sky_supports_cloudy_but_only_weakly_opposes_clear_and_precipitation() -> None:
    result = fits(
        WeatherPolicy(WeatherPolicyConfig()).evaluate(Context(weather=WeatherData(type=WeatherType.OVERCAST))),
        SemanticItem.CLEAR,
        SemanticItem.CLOUDY,
        SemanticItem.RAIN,
        SemanticItem.SNOW,
    )
    assert result["cloudy"] >= 0.5
    assert all(-0.5 < result[item] < 0 for item in ["clear", "rain", "snow"])


def test_cloud_cover_changes_clear_and_cloudy_evidence_gradually() -> None:
    policy = WeatherPolicy(WeatherPolicyConfig())
    weather_items = (SemanticItem.CLEAR, SemanticItem.CLOUDY)
    results = [
        fits(policy.evaluate(Context(weather=WeatherData(type=weather_type))), *weather_items)
        for weather_type in [WeatherType.CLEAR, WeatherType.MAINLY_CLEAR, WeatherType.PARTLY_CLOUDY, WeatherType.OVERCAST]
    ]
    assert all(before["clear"] > after["clear"] for before, after in zip(results, results[1:]))
    assert all(before["cloudy"] < after["cloudy"] for before, after in zip(results, results[1:]))


def test_fog_is_known_but_neutral_weather() -> None:
    result = WeatherPolicy(WeatherPolicyConfig()).evaluate(Context(weather=WeatherData(type=WeatherType.FOG)))
    assert result.items == {}
    assert result.details.available and result.details.mapped


@pytest.mark.parametrize(
    "weather, available",
    [(None, False), (WeatherData(), False), (WeatherData(type=WeatherType.UNKNOWN), True)],
)
def test_missing_or_unrecognized_weather_has_no_evidence(weather: WeatherData | None, available: bool) -> None:
    result = WeatherPolicy(WeatherPolicyConfig()).evaluate(Context(weather=weather))
    assert result.items == {}
    assert not result.details.mapped
    assert result.details.available is available


def established_work_selection(weather_type: WeatherType) -> Selection:
    selector = Selector(
        {
            "day_work": Association(SemanticItem.WORK),
            "day_leisure": Association(SemanticItem.WORK, SemanticItem.CLEAR),
            "night_work": Association(SemanticItem.WORK, SemanticItem.CLOUDY),
            "rain": Association(SemanticItem.WORK, SemanticItem.RAIN),
        },
        [ActivityPolicy(activity_config()), WeatherPolicy(WeatherPolicyConfig())],
        MatchingConfig(preference_tiers=[["activity"]]),
    )
    context = Context(window=WindowData(process="code.exe"), weather=WeatherData(type=weather_type))
    for _ in range(600):
        result = selector.select(context)
    return result


@pytest.mark.parametrize(
    "weather_type, preferred, excluded",
    [
        (WeatherType.CLEAR, "day_leisure", "rain"),
        (WeatherType.HEAVY_RAIN, "rain", "day_leisure"),
        (WeatherType.THUNDERSTORM, "rain", "day_leisure"),
        (WeatherType.STRONG_THUNDERSTORM, "rain", "day_leisure"),
    ],
)
def test_weather_strong_opposition_excludes_scenes_even_when_activity_has_priority(weather_type: WeatherType, preferred: str, excluded: str) -> None:
    result = established_work_selection(weather_type)
    assert result.probabilities[excluded] == 0
    assert max(result.probabilities, key=result.probabilities.__getitem__) == preferred


def test_overcast_suppresses_clear_work_and_rain_work_even_when_activity_has_priority() -> None:
    result = established_work_selection(WeatherType.OVERCAST)
    assert result.scene_compat["rain"] == pytest.approx(0.75)
    assert result.scene_compat["day_leisure"] == pytest.approx(0.75)
    assert result.probabilities["night_work"] > result.probabilities["day_work"] > result.probabilities["rain"] > 0
    assert result.probabilities["day_leisure"] == pytest.approx(result.probabilities["rain"])
