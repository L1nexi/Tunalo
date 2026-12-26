from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from configurations.profile import Profile
from configurations.profile_compiler import ProfileCompiler
from configurations.runtime_models import ActivityPolicyConfig, MatchingConfig, SeasonPolicyConfig, TimePolicyConfig, WeatherPolicyConfig
from core.models.association import Association
from core.models.context import Context, SunTimesData, WeatherData, WindowData
from core.models.selection import ContextVariable, ItemSignal, PolicyOutput, Selection, SemanticItem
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


def weather_observation(weather_type: WeatherType | None, *, base: datetime, hours: float) -> Context:
    when = base + timedelta(hours=hours)
    return Context(time=when.timetuple(), weather=WeatherData(type=weather_type) if weather_type is not None else None)


def replay(policy: ActivityPolicy, processes: list[str]) -> dict[str, float]:
    for process in processes:
        result = policy.evaluate(observation(process))
    return fits(result, SemanticItem.WORK, SemanticItem.LEISURE)


def activity_config() -> ActivityPolicyConfig:
    return ActivityPolicyConfig(
        matchers=[
            {"source": "process", "match": "exact", "pattern": "code", "tag": "work"},
            {"source": "process", "match": "exact", "pattern": "vlc", "tag": "leisure"},
        ],
    )


def test_activity_builds_gradually_and_locks_out_opposite_activity() -> None:
    policy = ActivityPolicy(activity_config())
    s1 = policy.evaluate(observation("code.exe")).signal_for(SemanticItem.WORK)
    for _ in range(59):
        out60 = policy.evaluate(observation("code.exe"))
    for _ in range(60):
        out120 = policy.evaluate(observation("code.exe"))
    for _ in range(180):
        out300 = policy.evaluate(observation("code.exe"))

    w60 = out60.signal_for(SemanticItem.WORK)
    w120 = out120.signal_for(SemanticItem.WORK)
    w300 = out300.signal_for(SemanticItem.WORK)
    assert 0.0 < s1.fit < w60.fit < 0.5 <= w120.fit < w300.fit <= 1.0
    assert 0.0 < s1.claim < w60.claim < w120.claim < w300.claim < 1.0
    assert out120.signal_for(SemanticItem.LEISURE) == ItemSignal(fit=-1.0, claim=0.0)


def test_activity_short_opposite_glitch_preserves_sfw_while_sustained_switch_reverses() -> None:
    policy = ActivityPolicy(activity_config())
    for _ in range(600):
        policy.evaluate(observation("code.exe"))
    for _ in range(60):
        brief = policy.evaluate(observation("vlc.exe"))
    assert brief.signal_for(SemanticItem.WORK).fit >= 0.5
    assert brief.signal_for(SemanticItem.LEISURE) == ItemSignal(fit=-1.0, claim=0.0)

    for _ in range(120):
        switched = policy.evaluate(observation("vlc.exe"))
    leisure = switched.signal_for(SemanticItem.LEISURE)
    assert leisure.fit >= 0.5
    assert 0.0 < leisure.claim < 1.0
    assert switched.signal_for(SemanticItem.WORK) == ItemSignal(fit=-1.0, claim=0.0)


def test_activity_frequent_switching_dampens_and_settles_near_neutral() -> None:
    from_neutral = ActivityPolicy(activity_config())
    for _ in range(6):
        for process in (["code.exe"] * 20) + (["vlc.exe"] * 20):
            neutral_out = from_neutral.evaluate(observation(process))
    assert neutral_out.signal_for(SemanticItem.WORK).fit < 0.15
    assert neutral_out.signal_for(SemanticItem.LEISURE).fit < 0.15

    from_work = ActivityPolicy(activity_config())
    for _ in range(600):
        from_work.evaluate(observation("code.exe"))
    for _ in range(12):
        for process in (["code.exe"] * 20) + (["vlc.exe"] * 20):
            settled = from_work.evaluate(observation(process))
    assert settled.signal_for(SemanticItem.WORK).fit < 0.15
    assert settled.signal_for(SemanticItem.LEISURE).fit < 0.15


def test_activity_export_and_import_state_preserves_subsequent_outputs() -> None:
    policy = ActivityPolicy(activity_config())
    for process in ["code.exe"] * 90 + ["vlc.exe"] * 15:
        policy.evaluate(observation(process))

    restored = ActivityPolicy(activity_config())
    restored.import_state(policy.export_state())
    for process in ["vlc.exe"] * 5 + ["chrome.exe"] * 5:
        assert policy.evaluate(observation(process)) == restored.evaluate(observation(process))


def test_recent_activity_outweighs_earlier_activity_after_unmatched_gap() -> None:
    old = replay(ActivityPolicy(activity_config()), ["code.exe"] * 120 + ["chrome.exe"] * 120)
    new = replay(ActivityPolicy(activity_config()), ["chrome.exe"] * 120 + ["code.exe"] * 120)
    assert new["work"] > old["work"] > 0


def test_activity_depends_on_observation_sequence_not_clock_timestamps() -> None:
    fast, slow = ActivityPolicy(activity_config()), ActivityPolicy(activity_config())
    for index, process in enumerate(["code.exe"] * 100 + ["chrome.exe"] * 50 + ["vlc.exe"] * 20):
        a = fast.evaluate(observation(process, hour=12))
        b = slow.evaluate(observation(process, day=1 + index, hour=3))
    assert fits(a) == fits(b)


def test_sustained_opposite_activity_replaces_previous_activity() -> None:
    policy = ActivityPolicy(activity_config())
    replay(policy, ["code.exe"] * 900)
    result = replay(policy, ["vlc.exe"] * 600)
    assert result["leisure"] > 0.99
    assert result["work"] == -1.0


def test_swapping_work_and_leisure_mirrors_activity_signals() -> None:
    first_policy = ActivityPolicy(activity_config())
    second_policy = ActivityPolicy(activity_config())
    for process in ["code.exe"] * 120 + ["chrome.exe"] * 20 + ["vlc.exe"] * 80:
        first = first_policy.evaluate(observation(process))
    for process in ["vlc.exe"] * 120 + ["chrome.exe"] * 20 + ["code.exe"] * 80:
        second = second_policy.evaluate(observation(process))
    assert first.signal_for(SemanticItem.WORK) == pytest.approx(second.signal_for(SemanticItem.LEISURE))
    assert first.signal_for(SemanticItem.LEISURE) == pytest.approx(second.signal_for(SemanticItem.WORK))


def test_unmatched_window_decays_established_activity_gradually_to_neutral() -> None:
    policy = ActivityPolicy(activity_config())
    established = replay(policy, ["code.exe"] * 180)
    one_unknown = replay(policy, ["chrome.exe"])
    no_history = replay(policy, ["chrome.exe"] * 600)
    assert established["work"] > one_unknown["work"] > 0
    assert no_history == {"work": 0, "leisure": 0}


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
    established_fit = established.signal_for(SemanticItem.WORK).fit
    assert established_fit > 0.99

    idle_context = observation("code.exe")
    idle_context.idle = 900.0
    idle_context.fullscreen = False
    first_idle = policy.evaluate(idle_context)

    assert first_idle.details.match_source == "idle"
    assert first_idle.details.matched_rule is None
    assert first_idle.details.matched_tag is None
    assert first_idle.signal_for(SemanticItem.WORK).fit < established_fit

    for _ in range(599):
        neutral = policy.evaluate(idle_context)
    assert fits(neutral, SemanticItem.WORK, SemanticItem.LEISURE) == {"work": 0.0, "leisure": 0.0}


def test_fullscreen_unattended_idle_preserves_activity_matching() -> None:
    policy = ActivityPolicy(activity_config())
    for _ in range(600):
        before = policy.evaluate(observation("code.exe"))
    before_fit = before.signal_for(SemanticItem.WORK).fit
    assert before_fit > 0.99

    fullscreen_context = observation("code.exe")
    fullscreen_context.idle = 3600.0
    fullscreen_context.fullscreen = True
    evaluation = policy.evaluate(fullscreen_context)

    assert evaluation.details.match_source == "process"
    assert evaluation.details.matched_tag == "work"
    assert evaluation.signal_for(SemanticItem.WORK).fit >= before_fit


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
        assert all(abs(before[item] - current[item]) < 0.05 for item in current)
    leap = Context(time=datetime(2024, 12, 31).timetuple())
    assert fits(policy.evaluate(leap), *season_items) == fits(policy.evaluate(observation(day=1)), *season_items)


def test_season_claim_stays_ambient_and_scales_with_support() -> None:
    season_policy = SeasonPolicy(SeasonPolicyConfig())
    time_policy = TimePolicy(TimePolicyConfig())
    peak_day_claim = time_policy.evaluate(observation(hour=12)).signal_for(SemanticItem.DAY).claim

    peak = season_policy.evaluate(observation(day=355))
    winter_peak = peak.signal_for(SemanticItem.WINTER)
    assert winter_peak.fit == 1.0
    assert 0.0 < winter_peak.claim < peak_day_claim
    assert peak.signal_for(SemanticItem.SUMMER).claim == 0.0

    transition = season_policy.evaluate(observation(day=60))
    partial_winter = transition.signal_for(SemanticItem.WINTER)
    assert 0.0 < partial_winter.fit < 1.0
    assert 0.0 < partial_winter.claim < winter_peak.claim
    assert transition.signal_for(SemanticItem.SUMMER).claim == 0.0


def test_season_hard_excludes_opposite_season_through_mid_season_and_fades_in_transition() -> None:
    policy = SeasonPolicy(SeasonPolicyConfig())
    for day in (15, 32):
        assert policy.evaluate(observation(day=day)).signal_for(SemanticItem.SUMMER) == ItemSignal(fit=-1.0, claim=0.0)

    summer_transition = policy.evaluate(observation(day=60)).signal_for(SemanticItem.SUMMER)
    assert -1.0 < summer_transition.fit < 0.0
    assert summer_transition.claim == 0.0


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


def test_time_maps_equal_distance_from_peak_to_equal_salience() -> None:
    mild = TimePolicy(TimePolicyConfig(activation_alpha=2))
    steep = TimePolicy(TimePolicyConfig(activation_alpha=3))
    morning_mild = mild.evaluate(observation(hour=9))
    afternoon_mild = mild.evaluate(observation(hour=15))
    morning_steep = steep.evaluate(observation(hour=9))
    afternoon_steep = steep.evaluate(observation(hour=15))

    assert morning_mild.signal_for(SemanticItem.DAY) == pytest.approx(afternoon_mild.signal_for(SemanticItem.DAY))
    assert morning_steep.signal_for(SemanticItem.DAY) == pytest.approx(afternoon_steep.signal_for(SemanticItem.DAY))
    assert 0.0 < morning_mild.signal_for(SemanticItem.DAY).fit < morning_steep.signal_for(SemanticItem.DAY).fit < 1.0
    assert morning_mild.signal_for(SemanticItem.NIGHT) == ItemSignal(fit=-1.0, claim=0.0)
    assert afternoon_mild.signal_for(SemanticItem.NIGHT) == ItemSignal(fit=-1.0, claim=0.0)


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
        neighbor = policy.evaluate(observation(hour=hour + 5 / 60, sunrise=sunrise, sunset=sunset)).signal_for(SemanticItem(item)).fit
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


def test_time_broadens_day_and_night_relative_to_dawn_and_sunset() -> None:
    policy = TimePolicy(TimePolicyConfig())
    morning = policy.evaluate(observation(hour=9))
    evening = policy.evaluate(observation(hour=19.5))

    assert morning.signal_for(SemanticItem.DAY).fit > morning.signal_for(SemanticItem.DAWN).fit > 0.0
    assert evening.signal_for(SemanticItem.NIGHT).fit > evening.signal_for(SemanticItem.SUNSET).fit > 0.0


def test_time_highlights_dawn_and_sunset_above_day_and_night_without_full_lock_in() -> None:
    policy = TimePolicy(TimePolicyConfig())
    dawn = policy.evaluate(observation(hour=6)).signal_for(SemanticItem.DAWN)
    day = policy.evaluate(observation(hour=12)).signal_for(SemanticItem.DAY)
    sunset = policy.evaluate(observation(hour=18)).signal_for(SemanticItem.SUNSET)
    night = policy.evaluate(observation(hour=0)).signal_for(SemanticItem.NIGHT)

    assert day.claim == pytest.approx(night.claim)
    assert dawn.claim == pytest.approx(sunset.claim)
    assert 0.0 < day.claim < sunset.claim < 1.0

    twilight = policy.evaluate(observation(hour=18.25))
    assert 0.0 < twilight.signal_for(SemanticItem.SUNSET).claim < sunset.claim
    assert twilight.signal_for(SemanticItem.DAY).claim == 0.0


def test_time_twilight_suppresses_then_hard_excludes_opposite_phase() -> None:
    policy = TimePolicy(TimePolicyConfig())
    day_twilight = policy.evaluate(observation(hour=18.25)).signal_for(SemanticItem.DAY)
    assert -1.0 < day_twilight.fit < 0.0
    assert day_twilight.claim == 0.0

    assert policy.evaluate(observation(hour=19.0)).signal_for(SemanticItem.DAY) == ItemSignal(fit=-1.0, claim=0.0)


def test_time_opposing_pairs_exclude_each_other_and_wrap_continuously_across_midnight() -> None:
    policy = TimePolicy(TimePolicyConfig())
    time_items = (SemanticItem.DAWN, SemanticItem.DAY, SemanticItem.SUNSET, SemanticItem.NIGHT)
    for half_hour in range(48):
        output = policy.evaluate(observation(hour=half_hour / 2))
        for first, second in ((SemanticItem.DAY, SemanticItem.NIGHT), (SemanticItem.DAWN, SemanticItem.SUNSET)):
            sig_a = output.signal_for(first)
            sig_b = output.signal_for(second)
            if sig_a.fit > 0.0:
                assert sig_b.fit < 0.0 and sig_b.claim == 0.0
                if sig_a.fit >= 0.5:
                    assert sig_b.fit == -1.0
            elif sig_b.fit > 0.0:
                assert sig_a.fit < 0.0 and sig_a.claim == 0.0
                if sig_b.fit >= 0.5:
                    assert sig_a.fit == -1.0
            else:
                assert sig_a == ItemSignal()
                assert sig_b == ItemSignal()
    before = fits(policy.evaluate(observation(hour=23 + 59 / 60)), *time_items)
    after = fits(policy.evaluate(observation(hour=1 / 60)), *time_items)
    assert before["night"] == pytest.approx(after["night"], abs=1e-12, rel=0)
    assert all(abs(before[item] - after[item]) < 0.001 for item in before)
    assert fits(policy.evaluate(observation(hour=0)), *time_items) == fits(policy.evaluate(observation(hour=24)), *time_items)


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


def test_drizzle_severity_increases_rain_claim_with_full_fit() -> None:
    policy = WeatherPolicy(WeatherPolicyConfig())
    light = policy.evaluate(Context(weather=WeatherData(type=WeatherType.LIGHT_DRIZZLE))).signal_for(SemanticItem.RAIN)
    ordinary = policy.evaluate(Context(weather=WeatherData(type=WeatherType.DRIZZLE))).signal_for(SemanticItem.RAIN)
    heavy = policy.evaluate(Context(weather=WeatherData(type=WeatherType.DENSE_DRIZZLE))).signal_for(SemanticItem.RAIN)
    assert light.fit == ordinary.fit == heavy.fit == 1.0
    assert 0.0 < light.claim < ordinary.claim < heavy.claim < 1.0


def test_rain_and_storm_severity_increase_claim_with_full_fit() -> None:
    policy = WeatherPolicy(WeatherPolicyConfig())
    rain_types = [WeatherType.LIGHT_RAIN, WeatherType.RAIN, WeatherType.HEAVY_RAIN, WeatherType.VIOLENT_RAIN_SHOWER]
    storm_types = [WeatherType.HEAVY_RAIN, WeatherType.THUNDERSTORM, WeatherType.STRONG_THUNDERSTORM]

    rain_outputs = [policy.evaluate(Context(weather=WeatherData(type=weather_type))) for weather_type in rain_types]
    storm_outputs = [WeatherPolicy(WeatherPolicyConfig()).evaluate(Context(weather=WeatherData(type=wt))) for wt in storm_types]

    assert all(out.signal_for(SemanticItem.RAIN).fit == 1.0 for out in (*rain_outputs, *storm_outputs))
    assert all(out.signal_for(SemanticItem.SNOW) == ItemSignal() for out in (*rain_outputs, *storm_outputs))
    rain_claims = [out.signal_for(SemanticItem.RAIN).claim for out in rain_outputs]
    storm_claims = [out.signal_for(SemanticItem.RAIN).claim for out in storm_outputs]
    assert rain_claims == sorted(rain_claims) and len(set(rain_claims)) == len(rain_claims)
    assert storm_claims == sorted(storm_claims) and len(set(storm_claims)) == len(storm_claims)
    assert max(*rain_claims, *storm_claims) < 1.0


def test_snow_severity_increases_claim_without_inventing_rain() -> None:
    policy = WeatherPolicy(WeatherPolicyConfig())
    snow_types = [WeatherType.SNOW_GRAINS, WeatherType.LIGHT_SNOW, WeatherType.LIGHT_SNOW_SHOWER, WeatherType.SNOW, WeatherType.HEAVY_SNOW]
    outputs = [policy.evaluate(Context(weather=WeatherData(type=weather_type))) for weather_type in snow_types]
    claims = [out.signal_for(SemanticItem.SNOW).claim for out in outputs]

    assert all(out.signal_for(SemanticItem.SNOW).fit == 1.0 for out in outputs)
    assert all(out.signal_for(SemanticItem.RAIN) == ItemSignal() for out in outputs)
    assert claims == sorted(claims) and len(set(claims)) == len(claims)
    assert 0.0 < claims[0] and claims[-1] < 1.0


def test_ambient_sky_claims_stay_below_precipitation() -> None:
    policy = WeatherPolicy(WeatherPolicyConfig())
    clear = policy.evaluate(Context(weather=WeatherData(type=WeatherType.CLEAR))).signal_for(SemanticItem.CLEAR)
    overcast = policy.evaluate(Context(weather=WeatherData(type=WeatherType.OVERCAST))).signal_for(SemanticItem.CLOUDY)
    drizzle = policy.evaluate(Context(weather=WeatherData(type=WeatherType.LIGHT_DRIZZLE))).signal_for(SemanticItem.RAIN)

    assert clear.fit == overcast.fit == 1.0
    assert 0.0 < clear.claim < drizzle.claim
    assert 0.0 < overcast.claim < drizzle.claim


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
    assert result.probabilities["rain_snow"] > result.probabilities["winter"] > 0.0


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
    assert result.variable_budgets[ContextVariable.WEATHER] > result.variable_budgets[ContextVariable.TIME] > 0.0
    assert result.probabilities["day_work"] > result.probabilities["rain"] > 0.0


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


def test_weather_habituation_stays_fresh_early_then_softens_and_stabilizes_next_day() -> None:
    base = datetime(2026, 12, 18, 9, 0)
    policy = WeatherPolicy(WeatherPolicyConfig())

    fresh = policy.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=0)).signal_for(SemanticItem.RAIN)
    still_fresh = policy.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=4)).signal_for(SemanticItem.RAIN)
    half_day = policy.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=12)).signal_for(SemanticItem.RAIN)
    next_day = policy.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=24)).signal_for(SemanticItem.RAIN)
    later = policy.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=36)).signal_for(SemanticItem.RAIN)

    assert fresh.fit == still_fresh.fit == half_day.fit == next_day.fit == later.fit == 1.0
    assert fresh.claim == pytest.approx(still_fresh.claim)
    assert 0.0 < next_day.claim < half_day.claim < still_fresh.claim
    assert later.claim == pytest.approx(next_day.claim)


def test_weather_habituation_softens_light_drizzle_proportionally_more_than_heavy_rain() -> None:
    base = datetime(2026, 12, 18, 9, 0)
    drizzle = WeatherPolicy(WeatherPolicyConfig())
    heavy = WeatherPolicy(WeatherPolicyConfig())

    d_fresh = drizzle.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=0)).signal_for(SemanticItem.RAIN).claim
    d_aged = drizzle.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=24)).signal_for(SemanticItem.RAIN).claim
    h_fresh = heavy.evaluate(weather_observation(WeatherType.HEAVY_RAIN, base=base, hours=0)).signal_for(SemanticItem.RAIN).claim
    h_aged = heavy.evaluate(weather_observation(WeatherType.HEAVY_RAIN, base=base, hours=24)).signal_for(SemanticItem.RAIN).claim

    assert (d_aged / d_fresh) < (h_aged / h_fresh) < 1.0


def test_weather_habituation_refreshes_on_upgrade_without_ping_pong_reset() -> None:
    base = datetime(2026, 12, 18, 9, 0)
    fresh_drizzle = (
        WeatherPolicy(WeatherPolicyConfig()).evaluate(weather_observation(WeatherType.DRIZZLE, base=base, hours=0)).signal_for(SemanticItem.RAIN)
    )
    policy = WeatherPolicy(WeatherPolicyConfig())

    policy.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=0))
    policy.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=24))
    upgraded = policy.evaluate(weather_observation(WeatherType.DRIZZLE, base=base, hours=24.5)).signal_for(SemanticItem.RAIN)
    assert upgraded.claim == pytest.approx(fresh_drizzle.claim)

    policy.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=36))
    bounced = policy.evaluate(weather_observation(WeatherType.DRIZZLE, base=base, hours=48.5)).signal_for(SemanticItem.RAIN)
    assert bounced.claim < fresh_drizzle.claim


def test_weather_habituation_survives_brief_dry_fog_and_missing_observations() -> None:
    base = datetime(2026, 12, 18, 9, 0)
    fresh = (
        WeatherPolicy(WeatherPolicyConfig())
        .evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=0))
        .signal_for(SemanticItem.RAIN)
    )
    policy = WeatherPolicy(WeatherPolicyConfig())

    policy.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=0))
    policy.evaluate(weather_observation(WeatherType.OVERCAST, base=base, hours=2))
    policy.evaluate(weather_observation(WeatherType.FOG, base=base, hours=5))
    policy.evaluate(weather_observation(None, base=base, hours=6))
    resumed = policy.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=7)).signal_for(SemanticItem.RAIN)
    assert resumed.claim < fresh.claim


def test_weather_habituation_resets_after_sustained_dry_weather() -> None:
    base = datetime(2026, 12, 18, 9, 0)
    fresh = (
        WeatherPolicy(WeatherPolicyConfig())
        .evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=0))
        .signal_for(SemanticItem.RAIN)
    )
    policy = WeatherPolicy(WeatherPolicyConfig())

    policy.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=0))
    policy.evaluate(weather_observation(WeatherType.CLEAR, base=base, hours=10))
    policy.evaluate(weather_observation(WeatherType.OVERCAST, base=base, hours=16))
    restarted = policy.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=17)).signal_for(SemanticItem.RAIN)
    assert restarted.claim == pytest.approx(fresh.claim)


def test_weather_habituation_preserves_streak_across_overnight_state_transfer() -> None:
    base = datetime(2026, 12, 18, 9, 0)
    policy = WeatherPolicy(WeatherPolicyConfig())
    policy.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=0))
    before = policy.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=7)).signal_for(SemanticItem.RAIN)

    restored = WeatherPolicy(WeatherPolicyConfig())
    restored.import_state(policy.export_state())
    after = restored.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=19)).signal_for(SemanticItem.RAIN)
    assert 0.0 < after.claim < before.claim


def test_weather_habituation_resets_after_long_unobserved_gap() -> None:
    base = datetime(2026, 12, 18, 9, 0)
    fresh = (
        WeatherPolicy(WeatherPolicyConfig())
        .evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=0))
        .signal_for(SemanticItem.RAIN)
    )
    policy = WeatherPolicy(WeatherPolicyConfig())
    policy.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=0))

    after_gap = policy.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=25)).signal_for(SemanticItem.RAIN)
    assert after_gap.claim == pytest.approx(fresh.claim)
