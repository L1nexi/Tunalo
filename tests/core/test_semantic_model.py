from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from configurations.profile import Profile
from configurations.profile_compiler import ProfileCompiler
from configurations.runtime_models import (
    ActivityEvaluatorConfig,
    MatchingConfig,
    SeasonEvaluatorConfig,
    TimeEvaluatorConfig,
)
from core.evaluators import ActivityEvaluator, SeasonEvaluator, TimeEvaluator, WeatherEvaluator
from core.models.context import Context, SunTimesData, WeatherData, WindowData
from core.models.selection import Activity, Cue, Dimension, DimensionEvaluation, Season, Selection, Signal, TimeOfDay, Weather
from core.models.situation import Situation
from core.models.weather import WeatherType
from core.runtime.selector import Selector


def fits(evaluation: DimensionEvaluation, *cues: Cue) -> dict[str, float]:
    target = cues if cues else tuple(evaluation.signals)
    return {cue.value: evaluation.signal_for(cue).fit for cue in target}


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


def replay(evaluator: ActivityEvaluator, processes: list[str]) -> dict[str, float]:
    for process in processes:
        result = evaluator.evaluate(observation(process))
    return fits(result, Activity.WORK, Activity.LEISURE)


def activity_config() -> ActivityEvaluatorConfig:
    return ActivityEvaluatorConfig(
        matchers=[
            {"source": "process", "pattern": "code", "tag": "work"},
            {"source": "process", "pattern": "vlc", "tag": "leisure"},
        ],
    )


def test_activity_builds_gradually_and_locks_out_opposite_activity() -> None:
    evaluator = ActivityEvaluator(activity_config())
    s1 = evaluator.evaluate(observation("code.exe")).signal_for(Activity.WORK)
    for _ in range(59):
        out60 = evaluator.evaluate(observation("code.exe"))
    for _ in range(60):
        out120 = evaluator.evaluate(observation("code.exe"))
    for _ in range(180):
        out300 = evaluator.evaluate(observation("code.exe"))

    w60 = out60.signal_for(Activity.WORK)
    w120 = out120.signal_for(Activity.WORK)
    w300 = out300.signal_for(Activity.WORK)
    assert 0.0 < s1.fit < w60.fit < 0.5 <= w120.fit < w300.fit <= 1.0
    assert 0.0 < s1.claim < w60.claim < w120.claim < w300.claim < 1.0
    assert out120.signal_for(Activity.LEISURE) == Signal(fit=-1.0, claim=0.0)


def test_activity_short_opposite_glitch_preserves_sfw_while_sustained_switch_reverses() -> None:
    evaluator = ActivityEvaluator(activity_config())
    for _ in range(600):
        evaluator.evaluate(observation("code.exe"))
    for _ in range(60):
        brief = evaluator.evaluate(observation("vlc.exe"))
    assert brief.signal_for(Activity.WORK).fit >= 0.5
    assert brief.signal_for(Activity.LEISURE) == Signal(fit=-1.0, claim=0.0)

    for _ in range(120):
        switched = evaluator.evaluate(observation("vlc.exe"))
    leisure = switched.signal_for(Activity.LEISURE)
    assert leisure.fit >= 0.5
    assert 0.0 < leisure.claim < 1.0
    assert switched.signal_for(Activity.WORK) == Signal(fit=-1.0, claim=0.0)


def test_activity_frequent_switching_dampens_and_settles_near_neutral() -> None:
    from_neutral = ActivityEvaluator(activity_config())
    for _ in range(6):
        for process in (["code.exe"] * 20) + (["vlc.exe"] * 20):
            neutral_out = from_neutral.evaluate(observation(process))
    assert neutral_out.signal_for(Activity.WORK).fit < 0.15
    assert neutral_out.signal_for(Activity.LEISURE).fit < 0.15

    from_work = ActivityEvaluator(activity_config())
    for _ in range(600):
        from_work.evaluate(observation("code.exe"))
    for _ in range(12):
        for process in (["code.exe"] * 20) + (["vlc.exe"] * 20):
            settled = from_work.evaluate(observation(process))
    assert settled.signal_for(Activity.WORK).fit < 0.15
    assert settled.signal_for(Activity.LEISURE).fit < 0.15


def test_activity_export_and_import_state_preserves_subsequent_outputs() -> None:
    evaluator = ActivityEvaluator(activity_config())
    for process in ["code.exe"] * 90 + ["vlc.exe"] * 15:
        evaluator.evaluate(observation(process))

    restored = ActivityEvaluator(activity_config())
    restored.import_state(evaluator.export_state())
    for process in ["vlc.exe"] * 5 + ["chrome.exe"] * 5:
        assert evaluator.evaluate(observation(process)) == restored.evaluate(observation(process))


def test_recent_activity_outweighs_earlier_activity_after_unmatched_gap() -> None:
    old = replay(ActivityEvaluator(activity_config()), ["code.exe"] * 120 + ["chrome.exe"] * 120)
    new = replay(ActivityEvaluator(activity_config()), ["chrome.exe"] * 120 + ["code.exe"] * 120)
    assert new["work"] > old["work"] > 0


def test_activity_depends_on_observation_sequence_not_clock_timestamps() -> None:
    fast, slow = ActivityEvaluator(activity_config()), ActivityEvaluator(activity_config())
    for index, process in enumerate(["code.exe"] * 100 + ["chrome.exe"] * 50 + ["vlc.exe"] * 20):
        a = fast.evaluate(observation(process, hour=12))
        b = slow.evaluate(observation(process, day=1 + index, hour=3))
    assert fits(a) == fits(b)


def test_sustained_opposite_activity_replaces_previous_activity() -> None:
    evaluator = ActivityEvaluator(activity_config())
    replay(evaluator, ["code.exe"] * 900)
    result = replay(evaluator, ["vlc.exe"] * 600)
    assert result["leisure"] > 0.99
    assert result["work"] == -1.0


def test_swapping_work_and_leisure_mirrors_activity_signals() -> None:
    first_eval = ActivityEvaluator(activity_config())
    second_eval = ActivityEvaluator(activity_config())
    for process in ["code.exe"] * 120 + ["chrome.exe"] * 20 + ["vlc.exe"] * 80:
        first = first_eval.evaluate(observation(process))
    for process in ["vlc.exe"] * 120 + ["chrome.exe"] * 20 + ["code.exe"] * 80:
        second = second_eval.evaluate(observation(process))
    assert first.signal_for(Activity.WORK) == pytest.approx(second.signal_for(Activity.LEISURE))
    assert first.signal_for(Activity.LEISURE) == pytest.approx(second.signal_for(Activity.WORK))


def test_unmatched_window_decays_established_activity_gradually_to_neutral() -> None:
    evaluator = ActivityEvaluator(activity_config())
    established = replay(evaluator, ["code.exe"] * 180)
    one_unknown = replay(evaluator, ["chrome.exe"])
    no_history = replay(evaluator, ["chrome.exe"] * 600)
    assert established["work"] > one_unknown["work"] > 0
    assert no_history == {"work": 0, "leisure": 0}


def test_non_fullscreen_idle_below_threshold_still_matches_activity() -> None:
    evaluator = ActivityEvaluator(activity_config())
    context = observation("code.exe")
    context.idle = 899.0
    context.fullscreen = False

    evaluation = evaluator.evaluate(context)

    assert evaluation.details.match_source == "process"
    assert evaluation.details.matched_rule == "code"
    assert evaluation.details.matched_tag == "work"
    assert evaluation.signal_for(Activity.WORK).fit > 0


def test_non_fullscreen_unattended_idle_decays_established_activity_to_neutral() -> None:
    evaluator = ActivityEvaluator(activity_config())
    for _ in range(600):
        established = evaluator.evaluate(observation("code.exe"))
    established_fit = established.signal_for(Activity.WORK).fit
    assert established_fit > 0.99

    idle_context = observation("code.exe")
    idle_context.idle = 900.0
    idle_context.fullscreen = False
    first_idle = evaluator.evaluate(idle_context)

    assert first_idle.details.match_source == "idle"
    assert first_idle.details.matched_rule is None
    assert first_idle.details.matched_tag is None
    assert first_idle.signal_for(Activity.WORK).fit < established_fit

    for _ in range(599):
        neutral = evaluator.evaluate(idle_context)
    assert fits(neutral, Activity.WORK, Activity.LEISURE) == {"work": 0.0, "leisure": 0.0}


def test_fullscreen_unattended_idle_preserves_activity_matching() -> None:
    evaluator = ActivityEvaluator(activity_config())
    for _ in range(600):
        before = evaluator.evaluate(observation("code.exe"))
    before_fit = before.signal_for(Activity.WORK).fit
    assert before_fit > 0.99

    fullscreen_context = observation("code.exe")
    fullscreen_context.idle = 3600.0
    fullscreen_context.fullscreen = True
    evaluation = evaluator.evaluate(fullscreen_context)

    assert evaluation.details.match_source == "process"
    assert evaluation.details.matched_tag == "work"
    assert evaluation.signal_for(Activity.WORK).fit >= before_fit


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
        scenes={"day_work": {"name": "日间工作", "situation": {"time": ["day"], "activity": ["work"]}, "playlist": "WORK"}},
        activity={
            "work_processes": ["code", "winword"],
            "leisure_processes": ["dota2"],
            "work_title_keywords": ["GitHub", "腾讯文档"],
            "leisure_title_keywords": ["bilibili", "YouTube"],
        },
    )
    config = ProfileCompiler.compile(profile)
    result = ActivityEvaluator(config.evaluators.activity).evaluate(observation(process, title))
    if expected is None:
        assert fits(result, Activity.WORK, Activity.LEISURE) == {"work": 0, "leisure": 0}
    else:
        assert result.signal_for(Activity(expected)).fit > 0


def test_literal_activity_matching_keeps_unicode_casefolding() -> None:
    config = ActivityEvaluatorConfig(matchers=[{"source": "title", "pattern": "STRASSE", "tag": "work"}])
    assert ActivityEvaluator(config).evaluate(observation(title="Straße")).signal_for(Activity.WORK).fit > 0


def test_s01_semantics_independent_of_preference_scene_catalog_and_playlists() -> None:
    selectors = [
        Selector(
            {"rain": Situation(weather=[Weather.RAIN])},
            [ActivityEvaluator(activity_config()), WeatherEvaluator()],
            MatchingConfig(),
        ),
        Selector(
            {"day_work": Situation(activity=[Activity.WORK], time=[TimeOfDay.DAY])},
            [ActivityEvaluator(activity_config()), WeatherEvaluator()],
            MatchingConfig(preference_tiers=[["activity"], ["weather"]]),
        ),
    ]
    for _ in range(180):
        results = [selector.select(observation("code.exe")) for selector in selectors]
    assert results[0].evaluations == results[1].evaluations
    assert results[0].probabilities != results[1].probabilities


@pytest.mark.parametrize("season, peak", [(Season.SPRING, 80), (Season.SUMMER, 172), (Season.AUTUMN, 265), (Season.WINTER, 355)])
def test_s06_each_season_has_platform_including_both_endpoints(season: Season, peak: int) -> None:
    evaluator = SeasonEvaluator(SeasonEvaluatorConfig())
    assert all(evaluator.evaluate(observation(day=day)).signal_for(season).fit == 1 for day in range(peak - 7, peak + 8))
    assert evaluator.evaluate(observation(day=peak - 8)).signal_for(season).fit < 1
    assert evaluator.evaluate(observation(day=peak + 8)).signal_for(season).fit < 1


def test_s07_opposite_season_negative_and_adjacent_seasons_only_weak_evidence() -> None:
    evaluator = SeasonEvaluator(SeasonEvaluatorConfig())
    summer = fits(evaluator.evaluate(observation(day=172)), *Season)
    winter = fits(evaluator.evaluate(observation(day=355)), *Season)
    assert (summer["summer"], summer["winter"]) == (1, -1)
    assert (winter["winter"], winter["summer"]) == (1, -1)
    assert all(abs(result[name]) < 0.1 for result in (summer, winter) for name in ("spring", "autumn"))


def test_s08_season_transitions_monotonic_connected_and_periodic() -> None:
    evaluator = SeasonEvaluator(SeasonEvaluatorConfig())
    rising = [evaluator.evaluate(observation(day=day)).signal_for(Season.SUMMER).fit for day in range(87, 166)]
    falling = [evaluator.evaluate(observation(day=day)).signal_for(Season.SUMMER).fit for day in range(179, 259)]
    assert rising == sorted(rising)
    assert falling == sorted(falling, reverse=True)
    for boundary in [73, 87, 165, 179, 258, 272, 348, 362, 365]:
        before = fits(evaluator.evaluate(observation(day=boundary - 1)), *Season)
        current = fits(evaluator.evaluate(observation(day=boundary)), *Season)
        assert all(abs(before[name] - current[name]) < 0.05 for name in current)
    leap = Context(time=datetime(2024, 12, 31).timetuple())
    assert fits(evaluator.evaluate(leap), *Season) == fits(evaluator.evaluate(observation(day=1)), *Season)


def test_season_claim_stays_ambient_and_scales_with_support() -> None:
    season_eval = SeasonEvaluator(SeasonEvaluatorConfig())
    time_eval = TimeEvaluator(TimeEvaluatorConfig())
    peak_day_claim = time_eval.evaluate(observation(hour=12)).signal_for(TimeOfDay.DAY).claim

    peak = season_eval.evaluate(observation(day=355))
    winter_peak = peak.signal_for(Season.WINTER)
    assert winter_peak.fit == 1.0
    assert 0.0 < winter_peak.claim < peak_day_claim
    assert peak.signal_for(Season.SUMMER).claim == 0.0

    transition = season_eval.evaluate(observation(day=60))
    partial_winter = transition.signal_for(Season.WINTER)
    assert 0.0 < partial_winter.fit < 1.0
    assert 0.0 < partial_winter.claim < winter_peak.claim
    assert transition.signal_for(Season.SUMMER).claim == 0.0


def test_season_hard_excludes_opposite_season_through_mid_season_and_fades_in_transition() -> None:
    evaluator = SeasonEvaluator(SeasonEvaluatorConfig())
    for day in (15, 32):
        assert evaluator.evaluate(observation(day=day)).signal_for(Season.SUMMER) == Signal(fit=-1.0, claim=0.0)

    summer_transition = evaluator.evaluate(observation(day=60)).signal_for(Season.SUMMER)
    assert -1.0 < summer_transition.fit < 0.0
    assert summer_transition.claim == 0.0


def test_season_alpha_strengthens_partial_support_without_moving_peak() -> None:
    mild = SeasonEvaluator(SeasonEvaluatorConfig(activation_alpha=1.5))
    steep = SeasonEvaluator(SeasonEvaluatorConfig(activation_alpha=3))
    assert (
        0 < mild.evaluate(observation(day=126)).signal_for(Season.SPRING).fit < steep.evaluate(observation(day=126)).signal_for(Season.SPRING).fit < 1
    )
    assert mild.evaluate(observation(day=80)).signal_for(Season.SPRING).fit == steep.evaluate(observation(day=80)).signal_for(Season.SPRING).fit == 1


def test_time_maps_equal_distance_from_peak_to_equal_salience() -> None:
    mild = TimeEvaluator(TimeEvaluatorConfig(activation_alpha=2))
    steep = TimeEvaluator(TimeEvaluatorConfig(activation_alpha=3))
    morning_mild = mild.evaluate(observation(hour=9))
    afternoon_mild = mild.evaluate(observation(hour=15))
    morning_steep = steep.evaluate(observation(hour=9))
    afternoon_steep = steep.evaluate(observation(hour=15))

    assert morning_mild.signal_for(TimeOfDay.DAY) == pytest.approx(afternoon_mild.signal_for(TimeOfDay.DAY))
    assert morning_steep.signal_for(TimeOfDay.DAY) == pytest.approx(afternoon_steep.signal_for(TimeOfDay.DAY))
    assert 0.0 < morning_mild.signal_for(TimeOfDay.DAY).fit < morning_steep.signal_for(TimeOfDay.DAY).fit < 1.0
    assert morning_mild.signal_for(TimeOfDay.NIGHT) == Signal(fit=-1.0, claim=0.0)
    assert afternoon_mild.signal_for(TimeOfDay.NIGHT) == Signal(fit=-1.0, claim=0.0)


@pytest.mark.parametrize(
    "sunrise,sunset,peaks",
    [
        (6, 18, [(6, TimeOfDay.DAWN), (12, TimeOfDay.DAY), (18, TimeOfDay.SUNSET), (0, TimeOfDay.NIGHT)]),
        (5, 19, [(5, TimeOfDay.DAWN), (12, TimeOfDay.DAY), (19, TimeOfDay.SUNSET), (0, TimeOfDay.NIGHT)]),
        (7, 17, [(7, TimeOfDay.DAWN), (12, TimeOfDay.DAY), (17, TimeOfDay.SUNSET), (0, TimeOfDay.NIGHT)]),
        (8, 16, [(8, TimeOfDay.DAWN), (12, TimeOfDay.DAY), (16, TimeOfDay.SUNSET), (0, TimeOfDay.NIGHT)]),
    ],
)
def test_s09_time_anchors_follow_sun_times_and_day_night_midpoints(sunrise: float, sunset: float, peaks: list[tuple[float, TimeOfDay]]) -> None:
    evaluator = TimeEvaluator(TimeEvaluatorConfig())
    opposites = {"dawn": "sunset", "day": "night", "sunset": "dawn", "night": "day"}
    for hour, cue in peaks:
        result = fits(evaluator.evaluate(observation(hour=hour, sunrise=sunrise, sunset=sunset)), *TimeOfDay)
        assert result[cue.value] == 1
        assert result[opposites[cue.value]] == -1
        assert all(value == 0 for other, value in result.items() if other not in {cue.value, opposites[cue.value]})
        neighbor = evaluator.evaluate(observation(hour=hour + 5 / 60, sunrise=sunrise, sunset=sunset)).signal_for(cue).fit
        assert 0 < neighbor < 1


def test_time_uses_sun_times_even_when_weather_has_never_been_available() -> None:
    evaluator = TimeEvaluator(TimeEvaluatorConfig())
    context = observation(hour=12)
    context.weather = None
    assert fits(evaluator.evaluate(context), *TimeOfDay) == {
        "dawn": 0,
        "day": 1,
        "sunset": 0,
        "night": -1,
    }


def test_time_preference_can_select_a_day_scene_without_weather() -> None:
    selector = Selector(
        {"day": Situation(time=[TimeOfDay.DAY]), "night": Situation(time=[TimeOfDay.NIGHT])},
        [TimeEvaluator(TimeEvaluatorConfig()), WeatherEvaluator()],
        MatchingConfig(preference_tiers=[["time"]]),
    )
    context = observation(hour=12)
    context.weather = None
    result = selector.select(context)
    assert result.dimension_budgets == {Dimension.TIME: 1.0}
    assert result.probabilities == {"day": 1, "night": 0}


def test_missing_sun_times_are_neutral_and_clear_previous_anchors() -> None:
    evaluator = TimeEvaluator(TimeEvaluatorConfig())
    context = observation(hour=12)
    missing = Context(time=context.time, weather=context.weather)
    neutral = {"dawn": 0, "day": 0, "sunset": 0, "night": 0}
    assert fits(evaluator.evaluate(missing), *TimeOfDay) == neutral
    assert evaluator.evaluate(context).signal_for(TimeOfDay.DAY).fit == 1
    result = evaluator.evaluate(missing)
    assert fits(result, *TimeOfDay) == neutral
    assert result.details.peaks == {}
    assert result.details.day_start_hour is None


def test_time_broadens_day_and_night_relative_to_dawn_and_sunset() -> None:
    evaluator = TimeEvaluator(TimeEvaluatorConfig())
    morning = evaluator.evaluate(observation(hour=9))
    evening = evaluator.evaluate(observation(hour=19.5))

    assert morning.signal_for(TimeOfDay.DAY).fit > morning.signal_for(TimeOfDay.DAWN).fit > 0.0
    assert evening.signal_for(TimeOfDay.NIGHT).fit > evening.signal_for(TimeOfDay.SUNSET).fit > 0.0


def test_time_highlights_dawn_and_sunset_above_day_and_night_without_full_lock_in() -> None:
    evaluator = TimeEvaluator(TimeEvaluatorConfig())
    dawn = evaluator.evaluate(observation(hour=6)).signal_for(TimeOfDay.DAWN)
    day = evaluator.evaluate(observation(hour=12)).signal_for(TimeOfDay.DAY)
    sunset = evaluator.evaluate(observation(hour=18)).signal_for(TimeOfDay.SUNSET)
    night = evaluator.evaluate(observation(hour=0)).signal_for(TimeOfDay.NIGHT)

    assert day.claim == pytest.approx(night.claim)
    assert dawn.claim == pytest.approx(sunset.claim)
    assert 0.0 < day.claim < sunset.claim < 1.0

    twilight = evaluator.evaluate(observation(hour=18.25))
    assert 0.0 < twilight.signal_for(TimeOfDay.SUNSET).claim < sunset.claim
    assert twilight.signal_for(TimeOfDay.DAY).claim == 0.0


def test_time_twilight_suppresses_then_hard_excludes_opposite_phase() -> None:
    evaluator = TimeEvaluator(TimeEvaluatorConfig())
    day_twilight = evaluator.evaluate(observation(hour=18.25)).signal_for(TimeOfDay.DAY)
    assert -1.0 < day_twilight.fit < 0.0
    assert day_twilight.claim == 0.0

    assert evaluator.evaluate(observation(hour=19.0)).signal_for(TimeOfDay.DAY) == Signal(fit=-1.0, claim=0.0)


def test_time_opposing_pairs_exclude_each_other_and_wrap_continuously_across_midnight() -> None:
    evaluator = TimeEvaluator(TimeEvaluatorConfig())
    for half_hour in range(48):
        evaluation = evaluator.evaluate(observation(hour=half_hour / 2))
        for first, second in ((TimeOfDay.DAY, TimeOfDay.NIGHT), (TimeOfDay.DAWN, TimeOfDay.SUNSET)):
            sig_a = evaluation.signal_for(first)
            sig_b = evaluation.signal_for(second)
            if sig_a.fit > 0.0:
                assert sig_b.fit < 0.0 and sig_b.claim == 0.0
                if sig_a.fit >= 0.5:
                    assert sig_b.fit == -1.0
            elif sig_b.fit > 0.0:
                assert sig_a.fit < 0.0 and sig_a.claim == 0.0
                if sig_b.fit >= 0.5:
                    assert sig_a.fit == -1.0
            else:
                assert sig_a == Signal()
                assert sig_b == Signal()
    before = fits(evaluator.evaluate(observation(hour=23 + 59 / 60)), *TimeOfDay)
    after = fits(evaluator.evaluate(observation(hour=1 / 60)), *TimeOfDay)
    assert before["night"] == pytest.approx(after["night"], abs=1e-12, rel=0)
    assert all(abs(before[name] - after[name]) < 0.001 for name in before)
    assert fits(evaluator.evaluate(observation(hour=0)), *TimeOfDay) == fits(evaluator.evaluate(observation(hour=24)), *TimeOfDay)


def test_time_priority_softly_shares_with_season_after_early_sunset() -> None:
    selector = Selector(
        {
            "sunset": Situation(time=[TimeOfDay.SUNSET]),
            "night_work": Situation(time=[TimeOfDay.NIGHT]),
            "winter": Situation(season=[Season.WINTER]),
        },
        [TimeEvaluator(TimeEvaluatorConfig()), SeasonEvaluator(SeasonEvaluatorConfig())],
        MatchingConfig(preference_tiers=[["time"], ["season"]]),
    )
    result = selector.select(observation(day=355, hour=18, sunrise=8, sunset=16))
    assert result.probabilities["winter"] > 0
    assert result.probabilities["sunset"] > 0
    assert result.probabilities["night_work"] > 0


def test_drizzle_severity_increases_rain_claim_with_full_fit() -> None:
    evaluator = WeatherEvaluator()
    light = evaluator.evaluate(Context(weather=WeatherData(type=WeatherType.LIGHT_DRIZZLE))).signal_for(Weather.RAIN)
    ordinary = evaluator.evaluate(Context(weather=WeatherData(type=WeatherType.DRIZZLE))).signal_for(Weather.RAIN)
    heavy = evaluator.evaluate(Context(weather=WeatherData(type=WeatherType.DENSE_DRIZZLE))).signal_for(Weather.RAIN)
    assert light.fit == ordinary.fit == heavy.fit == 1.0
    assert 0.0 < light.claim < ordinary.claim < heavy.claim < 1.0


def test_rain_and_storm_severity_increase_claim_with_full_fit() -> None:
    evaluator = WeatherEvaluator()
    rain_types = [WeatherType.LIGHT_RAIN, WeatherType.RAIN, WeatherType.HEAVY_RAIN, WeatherType.VIOLENT_RAIN_SHOWER]
    storm_types = [WeatherType.HEAVY_RAIN, WeatherType.THUNDERSTORM, WeatherType.STRONG_THUNDERSTORM]

    rain_evals = [evaluator.evaluate(Context(weather=WeatherData(type=weather_type))) for weather_type in rain_types]
    storm_evals = [WeatherEvaluator().evaluate(Context(weather=WeatherData(type=wt))) for wt in storm_types]

    assert all(out.signal_for(Weather.RAIN).fit == 1.0 for out in (*rain_evals, *storm_evals))
    assert all(out.signal_for(Weather.SNOW) == Signal() for out in (*rain_evals, *storm_evals))
    rain_claims = [out.signal_for(Weather.RAIN).claim for out in rain_evals]
    storm_claims = [out.signal_for(Weather.RAIN).claim for out in storm_evals]
    assert rain_claims == sorted(rain_claims) and len(set(rain_claims)) == len(rain_claims)
    assert storm_claims == sorted(storm_claims) and len(set(storm_claims)) == len(storm_claims)
    assert max(*rain_claims, *storm_claims) < 1.0


def test_snow_severity_increases_claim_without_inventing_rain() -> None:
    evaluator = WeatherEvaluator()
    snow_types = [WeatherType.SNOW_GRAINS, WeatherType.LIGHT_SNOW, WeatherType.LIGHT_SNOW_SHOWER, WeatherType.SNOW, WeatherType.HEAVY_SNOW]
    evals = [evaluator.evaluate(Context(weather=WeatherData(type=weather_type))) for weather_type in snow_types]
    claims = [out.signal_for(Weather.SNOW).claim for out in evals]

    assert all(out.signal_for(Weather.SNOW).fit == 1.0 for out in evals)
    assert all(out.signal_for(Weather.RAIN) == Signal() for out in evals)
    assert claims == sorted(claims) and len(set(claims)) == len(claims)
    assert 0.0 < claims[0] and claims[-1] < 1.0


def test_ambient_sky_claims_stay_below_precipitation() -> None:
    evaluator = WeatherEvaluator()
    clear = evaluator.evaluate(Context(weather=WeatherData(type=WeatherType.CLEAR))).signal_for(Weather.CLEAR)
    overcast = evaluator.evaluate(Context(weather=WeatherData(type=WeatherType.OVERCAST))).signal_for(Weather.CLOUDY)
    drizzle = evaluator.evaluate(Context(weather=WeatherData(type=WeatherType.LIGHT_DRIZZLE))).signal_for(Weather.RAIN)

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
            "rain_snow": Situation(weather=[Weather.RAIN, Weather.SNOW]),
            "winter": Situation(season=[Season.WINTER]),
        },
        [WeatherEvaluator(), SeasonEvaluator(SeasonEvaluatorConfig())],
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
        WeatherEvaluator().evaluate(Context(weather=WeatherData(type=weather_type))),
        *Weather,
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
                "rain": {"name": "雨天", "situation": {"weather": ["rain"]}, "playlist": "rain-playlist"},
                "day_work": {"name": "日间工作", "situation": {"time": ["day"], "activity": ["work"]}, "playlist": "work-playlist"},
            },
            activity={"work_processes": ["code"]},
        )
    )
    selector = Selector(
        {scene: settings.situation for scene, settings in config.scenes.items()},
        [
            ActivityEvaluator(config.evaluators.activity),
            WeatherEvaluator(),
            TimeEvaluator(config.evaluators.time),
            SeasonEvaluator(config.evaluators.season),
        ],
        config.matching,
    )
    context = observation(process="code.exe", hour=12)
    context.weather.type = weather_type
    for _ in range(600):
        result = selector.select(context)
    assert result.dimension_budgets[Dimension.WEATHER] > result.dimension_budgets[Dimension.TIME] > 0.0
    assert result.probabilities["day_work"] > result.probabilities["rain"] > 0.0


@pytest.mark.parametrize(
    "weather_type",
    [WeatherType.LIGHT_FREEZING_DRIZZLE, WeatherType.DENSE_FREEZING_DRIZZLE, WeatherType.LIGHT_FREEZING_RAIN, WeatherType.HEAVY_FREEZING_RAIN],
)
def test_freezing_precipitation_remains_rain_evidence(weather_type: WeatherType) -> None:
    result = WeatherEvaluator().evaluate(Context(weather=WeatherData(type=weather_type)))
    assert result.signal_for(Weather.RAIN).fit > 0
    assert result.signal_for(Weather.SNOW).fit == 0


def test_heavier_rain_opposes_clear_and_keeps_cloudy_weakly_opposed() -> None:
    evaluator = WeatherEvaluator()
    moderate = fits(evaluator.evaluate(Context(weather=WeatherData(type=WeatherType.RAIN))), Weather.CLEAR, Weather.CLOUDY)
    violent = fits(evaluator.evaluate(Context(weather=WeatherData(type=WeatherType.VIOLENT_RAIN_SHOWER))), Weather.CLEAR, Weather.CLOUDY)
    assert moderate["clear"] == violent["clear"] == -1.0
    assert -0.5 < moderate["cloudy"] < 0
    assert -0.5 < violent["cloudy"] < 0


def test_sunny_sky_supports_clear_and_opposes_precipitation() -> None:
    result = fits(
        WeatherEvaluator().evaluate(Context(weather=WeatherData(type=WeatherType.CLEAR))),
        *Weather,
    )
    assert result["clear"] >= 0.5
    assert result["rain"] <= -0.5 and result["snow"] <= -0.5
    assert -0.5 < result["cloudy"] < 0


def test_overcast_sky_supports_cloudy_but_only_weakly_opposes_clear_and_precipitation() -> None:
    result = fits(
        WeatherEvaluator().evaluate(Context(weather=WeatherData(type=WeatherType.OVERCAST))),
        *Weather,
    )
    assert result["cloudy"] >= 0.5
    assert all(-0.5 < result[name] < 0 for name in ["clear", "rain", "snow"])


def test_cloud_cover_changes_clear_and_cloudy_evidence_gradually() -> None:
    evaluator = WeatherEvaluator()
    results = [
        fits(evaluator.evaluate(Context(weather=WeatherData(type=weather_type))), Weather.CLEAR, Weather.CLOUDY)
        for weather_type in [WeatherType.CLEAR, WeatherType.MAINLY_CLEAR, WeatherType.PARTLY_CLOUDY, WeatherType.OVERCAST]
    ]
    assert all(before["clear"] > after["clear"] for before, after in zip(results, results[1:]))
    assert all(before["cloudy"] < after["cloudy"] for before, after in zip(results, results[1:]))


def test_fog_is_known_but_neutral_weather() -> None:
    result = WeatherEvaluator().evaluate(Context(weather=WeatherData(type=WeatherType.FOG)))
    assert result.signals == {}
    assert result.details.available and result.details.mapped


@pytest.mark.parametrize(
    "weather, available",
    [(None, False), (WeatherData(), False), (WeatherData(type=WeatherType.UNKNOWN), True)],
)
def test_missing_or_unrecognized_weather_has_no_evidence(weather: WeatherData | None, available: bool) -> None:
    result = WeatherEvaluator().evaluate(Context(weather=weather))
    assert result.signals == {}
    assert not result.details.mapped
    assert result.details.available is available


def established_work_selection(weather_type: WeatherType) -> Selection:
    selector = Selector(
        {
            "day_work": Situation(activity=[Activity.WORK]),
            "day_leisure": Situation(activity=[Activity.WORK], weather=[Weather.CLEAR]),
            "night_work": Situation(activity=[Activity.WORK], weather=[Weather.CLOUDY]),
            "rain": Situation(activity=[Activity.WORK], weather=[Weather.RAIN]),
        },
        [ActivityEvaluator(activity_config()), WeatherEvaluator()],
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
    evaluator = WeatherEvaluator()

    fresh = evaluator.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=0)).signal_for(Weather.RAIN)
    still_fresh = evaluator.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=4)).signal_for(Weather.RAIN)
    half_day = evaluator.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=12)).signal_for(Weather.RAIN)
    next_day = evaluator.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=24)).signal_for(Weather.RAIN)
    later = evaluator.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=36)).signal_for(Weather.RAIN)

    assert fresh.fit == still_fresh.fit == half_day.fit == next_day.fit == later.fit == 1.0
    assert fresh.claim == pytest.approx(still_fresh.claim)
    assert 0.0 < next_day.claim < half_day.claim < still_fresh.claim
    assert later.claim == pytest.approx(next_day.claim)


def test_weather_habituation_softens_light_drizzle_proportionally_more_than_heavy_rain() -> None:
    base = datetime(2026, 12, 18, 9, 0)
    drizzle = WeatherEvaluator()
    heavy = WeatherEvaluator()

    d_fresh = drizzle.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=0)).signal_for(Weather.RAIN).claim
    d_aged = drizzle.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=24)).signal_for(Weather.RAIN).claim
    h_fresh = heavy.evaluate(weather_observation(WeatherType.HEAVY_RAIN, base=base, hours=0)).signal_for(Weather.RAIN).claim
    h_aged = heavy.evaluate(weather_observation(WeatherType.HEAVY_RAIN, base=base, hours=24)).signal_for(Weather.RAIN).claim

    assert (d_aged / d_fresh) < (h_aged / h_fresh) < 1.0


def test_weather_habituation_refreshes_on_upgrade_without_ping_pong_reset() -> None:
    base = datetime(2026, 12, 18, 9, 0)
    fresh_drizzle = WeatherEvaluator().evaluate(weather_observation(WeatherType.DRIZZLE, base=base, hours=0)).signal_for(Weather.RAIN)
    evaluator = WeatherEvaluator()

    evaluator.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=0))
    evaluator.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=24))
    upgraded = evaluator.evaluate(weather_observation(WeatherType.DRIZZLE, base=base, hours=24.5)).signal_for(Weather.RAIN)
    assert upgraded.claim == pytest.approx(fresh_drizzle.claim)

    evaluator.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=36))
    bounced = evaluator.evaluate(weather_observation(WeatherType.DRIZZLE, base=base, hours=48.5)).signal_for(Weather.RAIN)
    assert bounced.claim < fresh_drizzle.claim


def test_weather_habituation_survives_brief_dry_fog_and_missing_observations() -> None:
    base = datetime(2026, 12, 18, 9, 0)
    fresh = WeatherEvaluator().evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=0)).signal_for(Weather.RAIN)
    evaluator = WeatherEvaluator()

    evaluator.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=0))
    evaluator.evaluate(weather_observation(WeatherType.OVERCAST, base=base, hours=2))
    evaluator.evaluate(weather_observation(WeatherType.FOG, base=base, hours=5))
    evaluator.evaluate(weather_observation(None, base=base, hours=6))
    resumed = evaluator.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=7)).signal_for(Weather.RAIN)
    assert resumed.claim < fresh.claim


def test_weather_habituation_resets_after_sustained_dry_weather() -> None:
    base = datetime(2026, 12, 18, 9, 0)
    fresh = WeatherEvaluator().evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=0)).signal_for(Weather.RAIN)
    evaluator = WeatherEvaluator()

    evaluator.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=0))
    evaluator.evaluate(weather_observation(WeatherType.CLEAR, base=base, hours=10))
    evaluator.evaluate(weather_observation(WeatherType.OVERCAST, base=base, hours=16))
    restarted = evaluator.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=17)).signal_for(Weather.RAIN)
    assert restarted.claim == pytest.approx(fresh.claim)


def test_weather_habituation_preserves_streak_across_overnight_state_transfer() -> None:
    base = datetime(2026, 12, 18, 9, 0)
    evaluator = WeatherEvaluator()
    evaluator.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=0))
    before = evaluator.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=7)).signal_for(Weather.RAIN)

    restored = WeatherEvaluator()
    restored.import_state(evaluator.export_state())
    after = restored.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=19)).signal_for(Weather.RAIN)
    assert 0.0 < after.claim < before.claim


def test_weather_habituation_resets_after_long_unobserved_gap() -> None:
    base = datetime(2026, 12, 18, 9, 0)
    fresh = WeatherEvaluator().evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=0)).signal_for(Weather.RAIN)
    evaluator = WeatherEvaluator()
    evaluator.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=0))

    after_gap = evaluator.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=25)).signal_for(Weather.RAIN)
    assert after_gap.claim == pytest.approx(fresh.claim)


def test_activity_evaluator_prefers_longer_title_then_earlier_declaration_and_strips_uppercase_exe() -> None:
    evaluator = ActivityEvaluator(
        ActivityEvaluatorConfig(
            matchers=[
                {"source": "title", "pattern": "Git", "tag": "leisure"},
                {"source": "title", "pattern": "GitHub", "tag": "work"},
                {"source": "title", "pattern": "Focus", "tag": "work"},
                {"source": "title", "pattern": "Break", "tag": "leisure"},
                {"source": "process", "pattern": "CODE.EXE", "tag": "work"},
            ]
        )
    )

    longer = evaluator.evaluate(observation(process="chrome.exe", title="GitHub PR"))
    assert longer.details is not None
    assert (longer.details.matched_rule, longer.details.matched_tag) == ("GitHub", "work")

    tie = evaluator.evaluate(observation(process="chrome.exe", title="Focus Break"))
    assert tie.details is not None
    assert (tie.details.matched_rule, tie.details.matched_tag) == ("Focus", "work")

    upper_exe = evaluator.evaluate(observation(process="CODE.EXE", title="editor"))
    assert upper_exe.details is not None
    assert (upper_exe.details.matched_rule, upper_exe.details.matched_tag) == ("CODE.EXE", "work")


def test_weather_evaluator_export_empty_and_import_rejects_invalid_values() -> None:
    evaluator = WeatherEvaluator()
    assert evaluator.export_state() == {}

    for bad_state in (
        {"fresh_since": True, "peak_claim": 0.9, "last_precip_ts": 1.0},
        {"fresh_since": "100", "peak_claim": 0.9, "last_precip_ts": 1.0},
        {"fresh_since": float("nan"), "peak_claim": 0.9, "last_precip_ts": 1.0},
        {"fresh_since": float("inf"), "peak_claim": 0.9, "last_precip_ts": 1.0},
        {"peak_claim": 0.9, "last_precip_ts": 1.0},
    ):
        evaluator.import_state(bad_state)
        assert evaluator.export_state() == {}


def test_weather_evaluator_resets_after_single_dry_tick_once_dry_window_expires() -> None:
    base = datetime(2026, 12, 18, 9, 0)
    fresh = WeatherEvaluator().evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=0)).signal_for(Weather.RAIN)
    evaluator = WeatherEvaluator()

    evaluator.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=0))
    evaluator.evaluate(weather_observation(WeatherType.CLEAR, base=base, hours=10))
    restarted = evaluator.evaluate(weather_observation(WeatherType.LIGHT_DRIZZLE, base=base, hours=16)).signal_for(Weather.RAIN)

    assert restarted.claim == pytest.approx(fresh.claim)
