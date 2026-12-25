from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from configurations.profile import Profile
from configurations.profile_compiler import ProfileCompiler
from configurations.runtime_models import ActivityPolicyConfig, MatchingConfig, SeasonPolicyConfig, TimePolicyConfig, WeatherPolicyConfig
from core.models.association import Association
from core.models.context import Context, SunTimesData, WeatherData, WindowData
from core.models.selection import Selection, SemanticItem
from core.models.weather import WeatherType
from core.policies import ActivityPolicy, SeasonPolicy, TimePolicy, WeatherPolicy
from core.runtime.selector import Selector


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
    return result.salience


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
    assert a.salience == b.salience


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
    assert evaluation.salience["work"] > 0


def test_non_fullscreen_unattended_idle_decays_established_activity_to_neutral() -> None:
    policy = ActivityPolicy(activity_config())
    for _ in range(600):
        established = policy.evaluate(observation("code.exe"))
    assert established.salience["work"] == 1.0

    idle_context = observation("code.exe")
    idle_context.idle = 900.0
    idle_context.fullscreen = False
    first_idle = policy.evaluate(idle_context)

    assert first_idle.details.match_source == "idle"
    assert first_idle.details.matched_rule is None
    assert first_idle.details.matched_tag is None
    assert first_idle.salience["work"] < 1.0

    for _ in range(599):
        neutral = policy.evaluate(idle_context)
    assert neutral.salience == {"work": 0.0, "leisure": 0.0}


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
    assert evaluation.salience["work"] == 1.0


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
        assert result.salience == {"work": 0, "leisure": 0}
    else:
        assert result.salience[expected] > 0


def test_literal_activity_matching_keeps_unicode_casefolding() -> None:
    config = ActivityPolicyConfig(matchers=[{"source": "title", "match": "contains", "pattern": "STRASSE", "tag": "work"}])
    assert ActivityPolicy(config).evaluate(observation(title="Straße")).salience["work"] > 0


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
    assert results[0].salience == results[1].salience
    assert results[0].probabilities != results[1].probabilities


@pytest.mark.parametrize("item, peak", [("spring", 80), ("summer", 172), ("autumn", 265), ("winter", 355)])
def test_s06_each_season_has_platform_including_both_endpoints(item: str, peak: int) -> None:
    policy = SeasonPolicy(SeasonPolicyConfig())
    assert all(policy.evaluate(observation(day=day)).salience[item] == 1 for day in range(peak - 7, peak + 8))
    assert policy.evaluate(observation(day=peak - 8)).salience[item] < 1
    assert policy.evaluate(observation(day=peak + 8)).salience[item] < 1


def test_s07_opposite_season_negative_and_adjacent_seasons_only_weak_evidence() -> None:
    policy = SeasonPolicy(SeasonPolicyConfig())
    summer = policy.evaluate(observation(day=172)).salience
    winter = policy.evaluate(observation(day=355)).salience
    assert (summer["summer"], summer["winter"]) == (1, -1)
    assert (winter["winter"], winter["summer"]) == (1, -1)
    assert all(abs(result[item]) < 0.1 for result in (summer, winter) for item in ("spring", "autumn"))


def test_s08_season_transitions_monotonic_connected_and_periodic() -> None:
    policy = SeasonPolicy(SeasonPolicyConfig())
    rising = [policy.evaluate(observation(day=day)).salience["summer"] for day in range(87, 166)]
    falling = [policy.evaluate(observation(day=day)).salience["summer"] for day in range(179, 259)]
    assert rising == sorted(rising)
    assert falling == sorted(falling, reverse=True)
    for boundary in [73, 87, 165, 179, 258, 272, 348, 362, 365]:
        before = policy.evaluate(observation(day=boundary - 1)).salience
        current = policy.evaluate(observation(day=boundary)).salience
        assert all(abs(before[item] - current[item]) < 0.03 for item in current)
    leap = Context(time=datetime(2024, 12, 31).timetuple())  # tm_yday=366, same periodic position as day 1
    assert policy.evaluate(leap).salience == policy.evaluate(observation(day=1)).salience


@pytest.mark.parametrize("alpha, expected", [(2, 0.96), (3, 0.9941860465116279)])
def test_time_maps_equal_distance_from_peak_to_equal_salience(alpha: float, expected: float) -> None:
    policy = TimePolicy(TimePolicyConfig(activation_alpha=alpha))
    morning = policy.evaluate(observation(hour=9)).salience
    afternoon = policy.evaluate(observation(hour=15)).salience
    assert morning["day"] == pytest.approx(expected)
    assert afternoon["day"] == pytest.approx(expected)
    assert morning["night"] == pytest.approx(-expected)
    assert afternoon["night"] == pytest.approx(-expected)


def test_season_alpha_strengthens_partial_support_without_moving_peak() -> None:
    mild = SeasonPolicy(SeasonPolicyConfig(activation_alpha=1.5))
    steep = SeasonPolicy(SeasonPolicyConfig(activation_alpha=3))
    assert 0 < mild.evaluate(observation(day=126)).salience["spring"] < steep.evaluate(observation(day=126)).salience["spring"] < 1
    assert mild.evaluate(observation(day=80)).salience["spring"] == steep.evaluate(observation(day=80)).salience["spring"] == 1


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
    opposites = {"dawn": "sunset", "day": "night", "sunset": "dawn", "night": "day"}
    for hour, item in peaks:
        result = policy.evaluate(observation(hour=hour, sunrise=sunrise, sunset=sunset)).salience
        assert result[item] == 1
        assert result[opposites[item]] == -1
        assert all(value == 0 for other, value in result.items() if other not in {item, opposites[item]})
        neighbor = policy.evaluate(observation(hour=hour + 1 / 60, sunrise=sunrise, sunset=sunset)).salience[item]
        assert 0 < neighbor < 1


def test_time_uses_sun_times_even_when_weather_has_never_been_available() -> None:
    policy = TimePolicy(TimePolicyConfig())
    context = observation(hour=12)
    context.weather = None
    assert policy.evaluate(context).salience == {"dawn": 0, "day": 1, "sunset": 0, "night": -1}


def test_time_preference_can_select_a_day_scene_without_weather() -> None:
    selector = Selector(
        {"day": Association(SemanticItem.DAY), "night": Association(SemanticItem.NIGHT)},
        [TimePolicy(TimePolicyConfig()), WeatherPolicy(WeatherPolicyConfig())],
        MatchingConfig(preference_tiers=[["time"]]),
    )
    context = observation(hour=12)
    context.weather = None
    result = selector.select(context)
    assert result.sources == ["time"]
    assert result.probabilities == {"day": 1, "night": 0}


def test_missing_sun_times_are_neutral_and_clear_previous_anchors() -> None:
    policy = TimePolicy(TimePolicyConfig())
    context = observation(hour=12)
    missing = Context(time=context.time, weather=context.weather)
    neutral = {"dawn": 0, "day": 0, "sunset": 0, "night": 0}
    assert policy.evaluate(missing).salience == neutral
    assert policy.evaluate(context).salience["day"] == 1
    result = policy.evaluate(missing)
    assert result.salience == neutral
    assert result.details.peaks == {}
    assert result.details.day_start_hour is None


def test_time_broadens_day_and_narrows_sunset_with_mirror_phase_mapping() -> None:
    policy = TimePolicy(TimePolicyConfig())
    morning = policy.evaluate(observation(hour=9)).salience
    evening = policy.evaluate(observation(hour=19.5)).salience
    assert morning["day"] == pytest.approx(0.96)
    assert morning["dawn"] == pytest.approx(0.4705882352941177)
    assert evening["sunset"] == pytest.approx(0.8545994065281899)
    assert evening["night"] == pytest.approx(0.7344262295081968)


def test_time_mirror_mapping_keeps_opposing_pairs_symmetric_and_closes_across_midnight() -> None:
    policy = TimePolicy(TimePolicyConfig())
    for half_hour in range(48):
        result = policy.evaluate(observation(hour=half_hour / 2)).salience
        assert result["day"] == pytest.approx(-result["night"], abs=1e-12, rel=0)
        assert result["dawn"] == pytest.approx(-result["sunset"], abs=1e-12, rel=0)
    before = policy.evaluate(observation(hour=23 + 59 / 60)).salience
    after = policy.evaluate(observation(hour=1 / 60)).salience
    assert before["night"] == pytest.approx(after["night"], abs=1e-12, rel=0)
    assert all(abs(before[item] - after[item]) < 0.0001 for item in before)
    midnight = policy.evaluate(observation(hour=0)).salience
    next_midnight = policy.evaluate(observation(hour=24)).salience
    assert midnight == next_midnight


def test_time_priority_cascades_after_early_sunset_instead_of_recalling_sunset_two_hours_later() -> None:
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
    assert result.sources == ["season"]
    assert result.probabilities == {"sunset": 0, "night_work": 0, "winter": 1}


def test_drizzle_strengthening_increases_rain_support() -> None:
    policy = WeatherPolicy(WeatherPolicyConfig())
    light = policy.evaluate(Context(weather=WeatherData(type=WeatherType.LIGHT_DRIZZLE))).salience
    ordinary = policy.evaluate(Context(weather=WeatherData(type=WeatherType.DRIZZLE))).salience
    heavy = policy.evaluate(Context(weather=WeatherData(type=WeatherType.DENSE_DRIZZLE))).salience
    assert 0.9 <= light["rain"] < ordinary["rain"] < heavy["rain"] < 1


@pytest.mark.parametrize(
    "weather_type, strength",
    [
        (WeatherType.LIGHT_RAIN, 0.96),
        (WeatherType.RAIN, 1.0),
        (WeatherType.HEAVY_RAIN, 2.0),
        (WeatherType.VIOLENT_RAIN_SHOWER, 4.0),
    ],
)
def test_rain_levels_use_the_decided_salience_anchors(weather_type: WeatherType, strength: float) -> None:
    result = WeatherPolicy(WeatherPolicyConfig()).evaluate(Context(weather=WeatherData(type=weather_type))).salience
    assert result["rain"] == strength


@pytest.mark.parametrize(
    "weather_type",
    [WeatherType.LIGHT_DRIZZLE, WeatherType.LIGHT_FREEZING_DRIZZLE, WeatherType.LIGHT_SNOW, WeatherType.SNOW_GRAINS],
)
def test_light_precipitation_selects_weather_tier_over_peak_winter(weather_type: WeatherType) -> None:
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

    assert result.selected_tier == 0
    assert result.sources == ["weather"]
    assert result.probabilities == {"rain_snow": 1.0, "winter": 0.0}


@pytest.mark.parametrize(
    "weather_type",
    [WeatherType.THUNDERSTORM, WeatherType.THUNDERSTORM_WITH_HAIL, WeatherType.STRONG_THUNDERSTORM, WeatherType.STRONG_THUNDERSTORM_WITH_HAIL],
)
def test_thunderstorm_is_strong_rain_scene_evidence_without_explicit_rain(weather_type: WeatherType) -> None:
    result = WeatherPolicy(WeatherPolicyConfig()).evaluate(Context(weather=WeatherData(type=weather_type))).salience
    assert result["rain"] >= 2
    assert result["clear"] <= -0.5
    assert -0.5 < result["cloudy"] < 0
    assert result["snow"] == 0


def test_thunderstorm_severity_strengthens_rain_scene_support() -> None:
    policy = WeatherPolicy(WeatherPolicyConfig())
    ordinary, heavy = [
        policy.evaluate(Context(weather=WeatherData(type=weather_type))).salience["rain"]
        for weather_type in [WeatherType.THUNDERSTORM, WeatherType.STRONG_THUNDERSTORM]
    ]
    heavy_rain = policy.evaluate(Context(weather=WeatherData(type=WeatherType.HEAVY_RAIN))).salience["rain"]
    violent_rain = policy.evaluate(Context(weather=WeatherData(type=WeatherType.VIOLENT_RAIN_SHOWER))).salience["rain"]
    assert (ordinary, heavy) == (3, 4)
    assert ordinary > heavy_rain
    assert heavy >= violent_rain


@pytest.mark.parametrize(
    "weather_type",
    [WeatherType.THUNDERSTORM, WeatherType.THUNDERSTORM_WITH_HAIL, WeatherType.STRONG_THUNDERSTORM, WeatherType.STRONG_THUNDERSTORM_WITH_HAIL],
)
def test_thunderstorm_rain_scene_outweighs_established_work_without_preferences(weather_type: WeatherType) -> None:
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
    assert result.probabilities["rain"] > result.probabilities["day_work"] > 0


def test_rain_strength_follows_weather_severity_and_can_exceed_one() -> None:
    policy = WeatherPolicy(WeatherPolicyConfig())
    results = [
        policy.evaluate(Context(weather=WeatherData(type=weather_type))).salience
        for weather_type in [WeatherType.LIGHT_RAIN, WeatherType.RAIN, WeatherType.HEAVY_RAIN, WeatherType.VIOLENT_RAIN_SHOWER]
    ]
    strengths = [result["rain"] for result in results]
    assert all(earlier < later for earlier, later in zip(strengths, strengths[1:]))
    assert strengths[-1] > 1
    assert all(result["snow"] == 0 for result in results)


def test_snow_strength_increases_without_inventing_rain() -> None:
    policy = WeatherPolicy(WeatherPolicyConfig())
    light = policy.evaluate(Context(weather=WeatherData(type=WeatherType.LIGHT_SNOW))).salience
    ordinary = policy.evaluate(Context(weather=WeatherData(type=WeatherType.SNOW))).salience
    heavy = policy.evaluate(Context(weather=WeatherData(type=WeatherType.HEAVY_SNOW))).salience
    assert (light["snow"], ordinary["snow"], heavy["snow"]) == (0.92, 1.0, 1.5)
    assert light["rain"] == ordinary["rain"] == heavy["rain"] == 0


@pytest.mark.parametrize(
    "weather_type",
    [WeatherType.LIGHT_FREEZING_DRIZZLE, WeatherType.DENSE_FREEZING_DRIZZLE, WeatherType.LIGHT_FREEZING_RAIN, WeatherType.HEAVY_FREEZING_RAIN],
)
def test_freezing_precipitation_remains_rain_evidence(weather_type: WeatherType) -> None:
    result = WeatherPolicy(WeatherPolicyConfig()).evaluate(Context(weather=WeatherData(type=weather_type))).salience
    assert result["rain"] > 0
    assert result["snow"] == 0


def test_heavier_rain_strengthens_clear_opposition_but_cloudy_stays_weakly_opposed() -> None:
    policy = WeatherPolicy(WeatherPolicyConfig())
    moderate = policy.evaluate(Context(weather=WeatherData(type=WeatherType.RAIN))).salience
    violent = policy.evaluate(Context(weather=WeatherData(type=WeatherType.VIOLENT_RAIN_SHOWER))).salience
    assert violent["clear"] < moderate["clear"] < 0
    assert -0.5 < moderate["cloudy"] < 0
    assert -0.5 < violent["cloudy"] < 0


def test_sunny_sky_supports_clear_and_opposes_precipitation() -> None:
    result = WeatherPolicy(WeatherPolicyConfig()).evaluate(Context(weather=WeatherData(type=WeatherType.CLEAR))).salience
    assert result["clear"] >= 0.5
    assert result["rain"] <= -0.5 and result["snow"] <= -0.5
    assert -0.5 < result["cloudy"] < 0


def test_overcast_sky_supports_cloudy_but_only_weakly_opposes_clear_and_precipitation() -> None:
    result = WeatherPolicy(WeatherPolicyConfig()).evaluate(Context(weather=WeatherData(type=WeatherType.OVERCAST))).salience
    assert result["cloudy"] >= 0.5
    assert all(-0.5 < result[item] < 0 for item in ["clear", "rain", "snow"])


def test_cloud_cover_changes_clear_and_cloudy_evidence_gradually() -> None:
    policy = WeatherPolicy(WeatherPolicyConfig())
    results = [
        policy.evaluate(Context(weather=WeatherData(type=weather_type))).salience
        for weather_type in [WeatherType.CLEAR, WeatherType.MAINLY_CLEAR, WeatherType.PARTLY_CLOUDY, WeatherType.OVERCAST]
    ]
    assert all(before["clear"] > after["clear"] for before, after in zip(results, results[1:]))
    assert all(before["cloudy"] < after["cloudy"] for before, after in zip(results, results[1:]))


def test_fog_is_known_but_neutral_weather() -> None:
    result = WeatherPolicy(WeatherPolicyConfig()).evaluate(Context(weather=WeatherData(type=WeatherType.FOG)))
    assert result.salience == {"clear": 0, "cloudy": 0, "rain": 0, "snow": 0}
    assert result.details.available and result.details.mapped


@pytest.mark.parametrize(
    "weather, available",
    [(None, False), (WeatherData(), False), (WeatherData(type=WeatherType.UNKNOWN), True)],
)
def test_missing_or_unrecognized_weather_has_no_evidence(weather: WeatherData | None, available: bool) -> None:
    result = WeatherPolicy(WeatherPolicyConfig()).evaluate(Context(weather=weather))
    assert result.salience == {"clear": 0, "cloudy": 0, "rain": 0, "snow": 0}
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


def test_overcast_opposition_excludes_clear_work_and_rain_work_even_when_activity_has_priority() -> None:
    result = established_work_selection(WeatherType.OVERCAST)
    assert result.probabilities["rain"] == 0
    assert result.probabilities["day_leisure"] == 0
    assert result.excluded_scenes == {"rain": {"rain"}, "day_leisure": {"clear"}}
    assert result.probabilities["night_work"] > result.probabilities["day_work"] > 0
