from __future__ import annotations

import math
from datetime import datetime, timedelta

import pytest

from configurations.runtime_models import (
    ActivityEvaluatorConfig,
    MatchingConfig,
    SeasonEvaluatorConfig,
    TimeEvaluatorConfig,
)
from core.evaluators import ActivityEvaluator, SeasonEvaluator, TimeEvaluator, WeatherEvaluator
from core.models.context import Context, WeatherData, WindowData
from core.models.selection import Activity, Cue, Dimension, DimensionEvaluation, Season, Selection, Signal, TimeOfDay, Weather
from core.models.situation import Situation
from core.models.weather import WeatherType
from core.runtime.selector import Selector, apply_evergreen, calculate_distribution

RAIN = "rain"
SNOW = "snow"
CLEAR = "clear"
WORK = "work"
DAY = "day"
SUNSET = "sunset"
SUMMER = "summer"
RAIN_WORK = "rain_work"
CLEAR_WORK = "clear_work"
DAY_WORK = "day_work"
WINTER_WORK = "winter_work"
SUMMER_WORK = "summer_work"
PRECIP = "precipitation"

_CUE_INDEX: dict[str, tuple[Dimension, Cue]] = {
    **{cue.value: (Dimension.SEASON, cue) for cue in Season},
    **{cue.value: (Dimension.TIME, cue) for cue in TimeOfDay},
    **{cue.value: (Dimension.WEATHER, cue) for cue in Weather},
    **{cue.value: (Dimension.ACTIVITY, cue) for cue in Activity},
}


def make_situation(raw_cues: set[str]) -> Situation:
    season: list[Season] = []
    time: list[TimeOfDay] = []
    weather: list[Weather] = []
    activity: list[Activity] = []
    for raw in raw_cues:
        dimension, cue = _CUE_INDEX[raw]
        match dimension:
            case Dimension.SEASON:
                assert isinstance(cue, Season)
                season.append(cue)
            case Dimension.TIME:
                assert isinstance(cue, TimeOfDay)
                time.append(cue)
            case Dimension.WEATHER:
                assert isinstance(cue, Weather)
                weather.append(cue)
            case Dimension.ACTIVITY:
                assert isinstance(cue, Activity)
                activity.append(cue)
    return Situation(season=season, time=time, weather=weather, activity=activity)


def make_evaluations(spec: dict[str, tuple[float, float] | float]) -> list[DimensionEvaluation]:
    grouped: dict[Dimension, dict[Cue, Signal]] = {}
    for raw_cue, raw_signal in spec.items():
        dimension, cue = _CUE_INDEX[raw_cue]
        if isinstance(raw_signal, tuple):
            signal = Signal(fit=raw_signal[0], claim=raw_signal[1])
        elif raw_signal > 0.0:
            signal = Signal(fit=raw_signal, claim=raw_signal)
        else:
            signal = Signal(fit=raw_signal, claim=0.0)
        grouped.setdefault(dimension, {})[cue] = signal
    return [DimensionEvaluation(dimension=dimension, signals=signals) for dimension, signals in grouped.items()]


def choose[SceneKey: str](
    signals: dict[str, tuple[float, float] | float],
    scenes: dict[SceneKey, set[str]],
    tiers: list[list[str]] | None = None,
) -> Selection[SceneKey]:
    situations = {scene_id: make_situation(cues) for scene_id, cues in scenes.items()}
    tier_dims = [[Dimension(dim) for dim in tier] for tier in (tiers or [])]
    return calculate_distribution(make_evaluations(signals), situations, tier_dims)


def test_dimension_evaluation_defaults_missing_cues_to_neutral() -> None:
    evaluation = DimensionEvaluation(dimension=Dimension.WEATHER, signals={Weather.RAIN: Signal(fit=0.8, claim=0.6)})
    assert evaluation.signal_for(Weather.RAIN) == Signal(fit=0.8, claim=0.6)
    assert evaluation.signal_for(Weather.SNOW) == Signal()
    assert evaluation.details is None


def test_four_equal_single_cue_scenes_without_preferences_are_uniform() -> None:
    selection = choose(
        {"rain": (1.0, 0.5), "work": (1.0, 0.5), "day": (1.0, 0.5), "summer": (1.0, 0.5)},
        {RAIN: {"rain"}, WORK: {"work"}, DAY: {"day"}, SUMMER: {"summer"}},
    )
    assert selection.reason == "cascade"
    assert selection.probabilities == pytest.approx({RAIN: 0.25, WORK: 0.25, DAY: 0.25, SUMMER: 0.25})
    assert selection.dimension_budgets == pytest.approx(
        {Dimension.WEATHER: 0.25, Dimension.ACTIVITY: 0.25, Dimension.TIME: 0.25, Dimension.SEASON: 0.25}
    )


def test_scene_count_changes_internal_allocation_not_dimension_budget() -> None:
    signals = {"rain": (1.0, 0.6), "work": (1.0, 0.6)}
    base = {RAIN: {"rain"}, WORK: {"work"}}
    expanded = {**base, SNOW: {"rain", "cloudy"}}
    p = choose(signals, base, [["weather", "activity"]])
    q = choose(signals, expanded, [["weather", "activity"]])
    assert p.dimension_budgets == pytest.approx(q.dimension_budgets)
    assert p.probabilities[RAIN] == pytest.approx(q.probabilities[RAIN] + q.probabilities[SNOW])
    assert p.probabilities[WORK] == pytest.approx(q.probabilities[WORK])


def test_hard_excluded_single_cue_scene_gets_zero_probability() -> None:
    selection = choose(
        {"summer": 1.0, "winter": -1.0, "work": 1.0},
        {SUMMER_WORK: {"summer", "work"}, WINTER_WORK: {"winter", "work"}},
    )
    assert selection.probabilities == {SUMMER_WORK: 1.0, WINTER_WORK: 0.0}
    assert selection.excluded_scenes == {WINTER_WORK: frozenset({Season.WINTER})}
    assert selection.scene_compat[WINTER_WORK] == 0.0


def test_or_group_stays_safe_until_every_alternative_is_hard_excluded() -> None:
    partial = choose({"rain": -1.0, "snow": -0.5}, {PRECIP: {"rain", "snow"}, WORK: {"work"}})
    assert partial.reason == "fallback"
    assert partial.excluded_scenes == {}
    assert partial.scene_compat[PRECIP] == pytest.approx(0.5)
    assert partial.probabilities[PRECIP] > 0.0

    full = choose({"rain": -1.0, "snow": -1.0, "work": 0.5}, {PRECIP: {"rain", "snow"}, WORK: {"work"}})
    assert full.excluded_scenes == {PRECIP: frozenset({Weather.RAIN, Weather.SNOW})}
    assert full.probabilities == {PRECIP: 0.0, WORK: 1.0}


def test_cross_dimension_exclusion_overrides_strong_support_on_other_dimensions() -> None:
    selection = choose(
        {"winter": -1.0, "rain": 1.0, "snow": -1.0, "work": 1.0},
        {WINTER_WORK: {"winter", "rain", "snow"}, WORK: {"work"}},
        [["weather"], ["activity"]],
    )
    assert selection.probabilities == {WINTER_WORK: 0.0, WORK: 1.0}
    assert selection.excluded_scenes == {WINTER_WORK: frozenset({Season.WINTER})}


def test_returns_no_safe_scenes_when_catalog_is_empty_or_all_scenes_excluded() -> None:
    all_excluded = choose({"rain": -1.0, "snow": -1.0}, {PRECIP: {"rain", "snow"}})
    assert all_excluded.reason == "no_safe_scenes"
    assert all_excluded.probabilities == {}
    assert all_excluded.excluded_scenes == {PRECIP: frozenset({Weather.RAIN, Weather.SNOW})}

    empty = choose({"rain": 1.0}, {})
    assert empty.reason == "no_safe_scenes"
    assert empty.probabilities == {}


def test_distribution_is_continuous_across_zero_fit() -> None:
    scenes = {DAY: {"day"}, DAY_WORK: {"day", "work"}}
    at_zero = choose({"day": (1.0, 0.75), "work": (0.0, 0.0)}, scenes).probabilities
    tiny_pos = choose({"day": (1.0, 0.75), "work": (0.001, 0.001)}, scenes).probabilities
    assert max(abs(at_zero[k] - tiny_pos[k]) for k in scenes) < 0.005


def test_distribution_is_continuous_approaching_hard_exclusion() -> None:
    cross_fade = {WINTER_WORK: {"winter", "rain"}, DAY: {"day"}}
    almost_gone = choose({"winter": (-0.999, 0.0), "rain": (1.0, 0.8), "day": (0.5, 0.5)}, cross_fade, [["weather"], ["time"]]).probabilities
    gone = choose({"winter": (-1.0, 0.0), "rain": (1.0, 0.8), "day": (0.5, 0.5)}, cross_fade, [["weather"], ["time"]]).probabilities
    assert max(abs(almost_gone[k] - gone[k]) for k in cross_fade) < 0.005

    fade_scenes = {RAIN: {"rain"}, WORK: {"work"}}
    near_excl = choose({"rain": (-0.999, 0.0), "work": (0.001, 0.001)}, fade_scenes).probabilities
    assert near_excl[WORK] == pytest.approx(1.0)


def test_plain_scene_beats_compound_scene_when_secondary_dimension_is_neutral() -> None:
    probabilities = choose({"day": (1.0, 0.75)}, {DAY: {"day"}, DAY_WORK: {"day", "work"}}).probabilities
    assert probabilities[DAY] == pytest.approx(2.0 / 3.0)
    assert probabilities[DAY_WORK] == pytest.approx(1.0 / 3.0)


def test_compound_scene_beats_plain_scene_when_all_associated_dimensions_fit() -> None:
    probabilities = choose({"day": (1.0, 0.75), "work": (1.0, 0.8)}, {DAY: {"day"}, DAY_WORK: {"day", "work"}}).probabilities
    assert probabilities[DAY_WORK] > probabilities[DAY] > 0.0


def test_ambient_high_fit_low_claim_compound_scene_beats_plain_scene() -> None:
    probabilities = choose(
        {"clear": (1.0, 0.25), "work": (1.0, 0.8)},
        {WORK: {"work"}, CLEAR_WORK: {"clear", "work"}},
        [["activity"], ["weather"]],
    ).probabilities
    assert probabilities[CLEAR_WORK] > probabilities[WORK] > 0.0


def test_strong_storm_compound_scene_beats_plain_rain_scene() -> None:
    probabilities = choose(
        {"rain": (1.0, 0.98), "work": (1.0, 0.8)},
        {RAIN: {"rain"}, RAIN_WORK: {"rain", "work"}},
        [["weather"], ["activity"]],
    ).probabilities
    assert probabilities[RAIN_WORK] > probabilities[RAIN] > 0.0


def test_weak_transition_cue_cannot_borrow_other_dimension_to_overtake_strong_peer() -> None:
    probabilities = choose(
        {"day": (0.05, 0.04), "sunset": (1.0, 0.85), "work": (1.0, 0.0)},
        {DAY_WORK: {"day", "work"}, SUNSET: {"sunset"}},
        [["time"]],
    ).probabilities
    assert probabilities[SUNSET] > probabilities[DAY_WORK] > 0.0


def test_unbound_high_claim_cue_does_not_claim_dimension_budget() -> None:
    selection = choose(
        {"dawn": (1.0, 0.85), "summer": (1.0, 0.35)},
        {DAY: {"day"}, SUMMER: {"summer"}},
        [["time"], ["season"]],
    )
    assert selection.dimension_budgets == pytest.approx({Dimension.SEASON: 1.0})
    assert selection.probabilities == {DAY: 0.0, SUMMER: 1.0}


def test_zero_evidence_dimension_claims_no_budget_when_other_dimensions_are_active() -> None:
    selection = choose(
        {"day": (0.8, 0.6), "summer": (0.8, 0.3)},
        {RAIN: {"rain"}, DAY: {"day"}, SUMMER: {"summer"}},
    )
    assert Dimension.WEATHER not in selection.dimension_budgets
    assert selection.probabilities[RAIN] == 0.0


def test_zero_positive_evidence_falls_back_weighted_by_scene_compatibility() -> None:
    selection = choose(
        {"rain": (-0.5, 0.0), "snow": (-1.0, 0.0)},
        {RAIN: {"rain"}, SNOW: {"snow"}, DAY: {"day"}},
    )
    assert selection.reason == "fallback"
    assert selection.probabilities[SNOW] == 0.0
    assert selection.probabilities[DAY] == pytest.approx(0.5)
    assert selection.probabilities[RAIN] == pytest.approx(0.5)
    assert selection.excluded_scenes == {SNOW: frozenset({Weather.SNOW})}


def test_unassigned_dimensions_form_trailing_equal_tier_and_prevent_lock_in() -> None:
    selection = choose(
        {"rain": (0.55, 0.35), "work": (0.8, 0.8), "day": (0.8, 0.6)},
        {RAIN: {"rain"}, WORK: {"work"}, DAY: {"day"}},
        [["weather"]],
    )
    assert selection.reason == "cascade"
    assert selection.probabilities[RAIN] == pytest.approx(0.35, abs=0.05)
    assert selection.probabilities[WORK] > 0.0
    assert selection.probabilities[DAY] > 0.0
    assert math.fsum(selection.probabilities.values()) == pytest.approx(1.0)


def test_order_invariance_across_evaluations_situations_and_tiers() -> None:
    scenes = {WORK: {"work", "day"}, RAIN_WORK: {"day", "work"}, RAIN: {"rain"}}
    signals = {"work": (1.0, 0.8), "day": (1.0, 0.6), "rain": (1.0, 0.7)}
    p = choose(signals, scenes, [["activity", "weather", "time"]]).probabilities
    q = choose(
        dict(reversed(list(signals.items()))),
        dict(reversed(list(scenes.items()))),
        [["time", "weather", "activity"]],
    ).probabilities
    assert p == pytest.approx(q)
    assert p[WORK] == pytest.approx(p[RAIN_WORK])


def test_selector_export_and_import_state_preserves_selection_behavior() -> None:
    def make_selector() -> Selector:
        return Selector(
            {RAIN: Situation(weather=[Weather.RAIN]), WORK: Situation(activity=[Activity.WORK])},
            [
                ActivityEvaluator(ActivityEvaluatorConfig(matchers=[{"source": "process", "pattern": "code", "tag": "work"}])),
                TimeEvaluator(TimeEvaluatorConfig()),
                SeasonEvaluator(SeasonEvaluatorConfig()),
                WeatherEvaluator(),
            ],
            MatchingConfig(preference_tiers=[["weather"], ["activity"]]),
        )

    base = datetime(2026, 12, 18, 9, 0)
    original = make_selector()
    for tick in range(90):
        obs_time = (base + timedelta(seconds=tick)).timetuple()
        original.select(Context(time=obs_time, window=WindowData(process="code.exe"), weather=WeatherData(type=WeatherType.LIGHT_DRIZZLE)))

    restored = make_selector()
    restored.import_state(original.export_state())

    later = (base + timedelta(hours=12)).timetuple()
    next_context = Context(time=later, window=WindowData(process="code.exe"), weather=WeatherData(type=WeatherType.LIGHT_DRIZZLE))
    assert original.select(next_context) == restored.select(next_context)


def test_evergreen_leaves_contextual_selection_unchanged_when_empty() -> None:
    base = choose({"rain": (1.0, 0.5), "work": (1.0, 0.5)}, {RAIN: {"rain"}, WORK: {"work"}})
    result = apply_evergreen(base, {})
    assert result == base
    assert result.evergreen_budget == 0.0


def test_evergreen_reserves_exact_share_when_contextual_scenes_are_compatible() -> None:
    base = choose({"rain": (1.0, 0.5), "work": (1.0, 0.5)}, {RAIN: {"rain"}, WORK: {"work"}})
    mixed = apply_evergreen(base, {"ev_a": 0.2, "ev_b": 0.1})

    assert mixed.reason == "cascade"
    assert mixed.evergreen_budget == pytest.approx(0.3)
    assert mixed.dimension_budgets == pytest.approx({Dimension.WEATHER: 0.35, Dimension.ACTIVITY: 0.35})
    assert mixed.probabilities == pytest.approx({RAIN: 0.35, WORK: 0.35, "ev_a": 0.2, "ev_b": 0.1})


def test_evergreen_keeps_exact_share_when_another_contextual_scene_remains_fully_compatible() -> None:
    base = choose({"day": (-0.5, 0.0), "work": (0.0, 0.0)}, {DAY: {"day"}, WORK: {"work"}})
    mixed = apply_evergreen(base, {"ev": 0.2})

    assert mixed.reason == "fallback"
    assert mixed.evergreen_budget == pytest.approx(0.2)
    assert mixed.probabilities == pytest.approx({DAY: 0.4, WORK: 0.4, "ev": 0.2})


def test_evergreen_smoothly_absorbs_share_as_all_contextual_scenes_approach_exclusion() -> None:
    full = apply_evergreen(choose({"day": (1.0, 0.75)}, {DAY: {"day"}}), {"ev": 0.2})
    half = apply_evergreen(choose({"day": (-0.5, 0.0)}, {DAY: {"day"}}), {"ev": 0.2})
    almost = apply_evergreen(choose({"day": (-0.99, 0.0)}, {DAY: {"day"}}), {"ev": 0.2})
    gone = apply_evergreen(choose({"day": (-1.0, 0.0)}, {DAY: {"day"}}), {"ev": 0.2})

    assert full.probabilities == pytest.approx({DAY: 0.8, "ev": 0.2})
    assert half.probabilities == pytest.approx({DAY: 0.4, "ev": 0.6})
    assert half.evergreen_budget == pytest.approx(0.6)
    assert almost.probabilities == pytest.approx({DAY: 0.008, "ev": 0.992})
    assert gone.reason == "evergreen_only"
    assert gone.probabilities == pytest.approx({"ev": 1.0})
    assert gone.evergreen_budget == pytest.approx(1.0)
    assert gone.dimension_budgets == {}
    assert gone.excluded_scenes == {DAY: frozenset({TimeOfDay.DAY})}
    assert gone.scene_compat == {DAY: 0.0}


def test_evergreen_takes_full_distribution_when_shares_sum_to_one() -> None:
    base = choose({"day": (1.0, 0.75)}, {DAY: {"day"}})
    capped = apply_evergreen(base, {"ev_a": 0.25, "ev_b": 0.75})

    assert capped.reason == "evergreen_only"
    assert capped.probabilities == pytest.approx({DAY: 0.0, "ev_a": 0.25, "ev_b": 0.75})
    assert capped.evergreen_budget == pytest.approx(1.0)
    assert capped.dimension_budgets == {}


def test_selector_normalizes_evergreen_shares_without_contextual_scenes() -> None:
    selector = Selector({}, [TimeEvaluator(TimeEvaluatorConfig())], MatchingConfig(), {"ev_a": 0.2, "ev_b": 0.1})
    evergreen_only = selector.select(Context())

    assert evergreen_only.reason == "evergreen_only"
    assert evergreen_only.probabilities == pytest.approx({"ev_a": 2.0 / 3.0, "ev_b": 1.0 / 3.0})
    assert evergreen_only.evergreen_budget == pytest.approx(1.0)
