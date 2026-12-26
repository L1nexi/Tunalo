from __future__ import annotations

import math

import pytest

from configurations.runtime_models import ActivityPolicyConfig, MatchingConfig, SeasonPolicyConfig, TimePolicyConfig, WeatherPolicyConfig
from core.models.association import Association
from core.models.selection import VARIABLE_SEMANTIC_ITEMS, ContextVariable, ItemSignal, PolicyOutput, Selection, SemanticItem
from core.policies import ActivityPolicy, SeasonPolicy, TimePolicy, WeatherPolicy
from core.runtime.selector import Selector, calculate_distribution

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


_ITEM_VAR = {item: var for var, items in VARIABLE_SEMANTIC_ITEMS.items() for item in items}


def make_outputs(spec: dict[str, tuple[float, float] | float]) -> list[PolicyOutput]:
    grouped: dict[ContextVariable, dict[SemanticItem, ItemSignal]] = {}
    for raw_item, raw_signal in spec.items():
        item = SemanticItem(raw_item)
        var = _ITEM_VAR[item]
        if isinstance(raw_signal, tuple):
            signal = ItemSignal(fit=raw_signal[0], claim=raw_signal[1])
        elif raw_signal > 0.0:
            signal = ItemSignal(fit=raw_signal, claim=raw_signal)
        else:
            signal = ItemSignal(fit=raw_signal, claim=0.0)
        grouped.setdefault(var, {})[item] = signal
    return [PolicyOutput(variable=var, items=items) for var, items in grouped.items()]


def choose[SceneKey: str](
    signals: dict[str, tuple[float, float] | float],
    scenes: dict[SceneKey, set[str]],
    tiers: list[list[str]] | None = None,
) -> Selection[SceneKey]:
    associations = {scene_id: Association(*(SemanticItem(item) for item in items)) for scene_id, items in scenes.items()}
    tier_vars = [[ContextVariable(var) for var in tier] for tier in (tiers or [])]
    return calculate_distribution(make_outputs(signals), associations, tier_vars)


def test_policy_output_defaults_missing_items_to_neutral() -> None:
    output = PolicyOutput(variable=ContextVariable.WEATHER, items={SemanticItem.RAIN: ItemSignal(fit=0.8, claim=0.6)})
    assert output.signal_for(SemanticItem.RAIN) == ItemSignal(fit=0.8, claim=0.6)
    assert output.signal_for(SemanticItem.SNOW) == ItemSignal()
    assert output.details is None


def test_four_equal_single_item_scenes_without_preferences_are_uniform() -> None:
    selection = choose(
        {"rain": (1.0, 0.5), "work": (1.0, 0.5), "day": (1.0, 0.5), "summer": (1.0, 0.5)},
        {RAIN: {"rain"}, WORK: {"work"}, DAY: {"day"}, SUMMER: {"summer"}},
    )
    assert selection.reason == "cascade"
    assert selection.probabilities == pytest.approx({RAIN: 0.25, WORK: 0.25, DAY: 0.25, SUMMER: 0.25})
    assert selection.variable_budgets == pytest.approx(
        {ContextVariable.WEATHER: 0.25, ContextVariable.ACTIVITY: 0.25, ContextVariable.TIME: 0.25, ContextVariable.SEASON: 0.25}
    )


def test_scene_count_changes_internal_allocation_not_variable_budget() -> None:
    signals = {"rain": (1.0, 0.6), "work": (1.0, 0.6)}
    base = {RAIN: {"rain"}, WORK: {"work"}}
    expanded = {**base, SNOW: {"rain", "cloudy"}}
    p = choose(signals, base, [["weather", "activity"]])
    q = choose(signals, expanded, [["weather", "activity"]])
    assert p.variable_budgets == pytest.approx(q.variable_budgets)
    assert p.probabilities[RAIN] == pytest.approx(q.probabilities[RAIN] + q.probabilities[SNOW])
    assert p.probabilities[WORK] == pytest.approx(q.probabilities[WORK])


def test_hard_exclusion_or_and_groups_and_no_safe_scenes() -> None:
    excluded_single = choose(
        {"summer": 1.0, "winter": -1.0, "work": 1.0},
        {SUMMER_WORK: {"summer", "work"}, WINTER_WORK: {"winter", "work"}},
    )
    assert excluded_single.probabilities == {SUMMER_WORK: 1.0, WINTER_WORK: 0.0}
    assert excluded_single.excluded_scenes == {WINTER_WORK: frozenset({SemanticItem.WINTER})}
    assert excluded_single.scene_compat[WINTER_WORK] == 0.0

    # OR-group stays safe unless every alternative is -1.0.
    partial_or = choose({"rain": -1.0, "snow": -0.5}, {PRECIP: {"rain", "snow"}, WORK: {"work"}})
    assert partial_or.reason == "fallback"
    assert partial_or.excluded_scenes == {}
    assert partial_or.scene_compat[PRECIP] == pytest.approx(0.5)
    assert partial_or.probabilities[PRECIP] > 0.0

    full_or = choose({"rain": -1.0, "snow": -1.0, "work": 0.5}, {PRECIP: {"rain", "snow"}, WORK: {"work"}})
    assert full_or.excluded_scenes == {PRECIP: frozenset({SemanticItem.RAIN, SemanticItem.SNOW})}
    assert full_or.probabilities == {PRECIP: 0.0, WORK: 1.0}

    # AND-group across variables excludes even when another variable is strongly supported.
    cross_var = choose(
        {"winter": -1.0, "rain": 1.0, "snow": -1.0, "work": 1.0},
        {WINTER_WORK: {"winter", "rain", "snow"}, WORK: {"work"}},
        [["weather"], ["activity"]],
    )
    assert cross_var.probabilities == {WINTER_WORK: 0.0, WORK: 1.0}
    assert cross_var.excluded_scenes == {WINTER_WORK: frozenset({SemanticItem.WINTER})}

    all_excluded = choose({"rain": -1.0, "snow": -1.0}, {PRECIP: {"rain", "snow"}})
    assert all_excluded.reason == "no_safe_scenes"
    assert all_excluded.probabilities == {}
    assert all_excluded.excluded_scenes == {PRECIP: frozenset({SemanticItem.RAIN, SemanticItem.SNOW})}

    empty = choose({"rain": 1.0}, {})
    assert empty.reason == "no_safe_scenes"
    assert empty.probabilities == {}


def test_distribution_is_continuous_at_zero_and_exclusion_endpoints() -> None:
    # Crossing fit = 0 for a compound scene's secondary variable produces no step jump.
    scenes = {DAY: {"day"}, DAY_WORK: {"day", "work"}}
    at_zero = choose({"day": (1.0, 0.75), "work": (0.0, 0.0)}, scenes).probabilities
    tiny_pos = choose({"day": (1.0, 0.75), "work": (0.001, 0.001)}, scenes).probabilities
    assert max(abs(at_zero[k] - tiny_pos[k]) for k in scenes) < 0.005

    # Single-scene fade-out approaching -1.0 stays continuous because compat scales effective_claim.
    fade_scenes = {RAIN: {"rain"}, WORK: {"work"}}
    near_excl = choose({"rain": (-0.999, 0.0), "work": (0.001, 0.001)}, fade_scenes).probabilities
    # Even when rain has a positive item being faded out by a cross-variable exclusion:
    cross_fade = {WINTER_WORK: {"winter", "rain"}, DAY: {"day"}}
    almost_gone = choose({"winter": (-0.999, 0.0), "rain": (1.0, 0.8), "day": (0.5, 0.5)}, cross_fade, [["weather"], ["time"]]).probabilities
    gone = choose({"winter": (-1.0, 0.0), "rain": (1.0, 0.8), "day": (0.5, 0.5)}, cross_fade, [["weather"], ["time"]]).probabilities
    assert max(abs(almost_gone[k] - gone[k]) for k in cross_fade) < 0.005
    assert near_excl[WORK] == pytest.approx(1.0)


def test_best_fit_and_monotonicity_across_single_and_compound_scenes() -> None:
    # Neutral activity: plain day beats day_work 2:1.
    neutral_day = choose({"day": (1.0, 0.75)}, {DAY: {"day"}, DAY_WORK: {"day", "work"}}).probabilities
    assert neutral_day[DAY] == pytest.approx(2.0 / 3.0)
    assert neutral_day[DAY_WORK] == pytest.approx(1.0 / 3.0)

    # Active work: compound day_work beats plain day.
    working_day = choose({"day": (1.0, 0.75), "work": (1.0, 0.8)}, {DAY: {"day"}, DAY_WORK: {"day", "work"}}).probabilities
    assert working_day[DAY_WORK] > working_day[DAY] > 0.0

    # Ambient high-fit low-claim weather still lets clear_work beat plain work even when weather is lower tier.
    ambient_clear = choose(
        {"clear": (1.0, 0.25), "work": (1.0, 0.8)},
        {WORK: {"work"}, CLEAR_WORK: {"clear", "work"}},
        [["activity"], ["weather"]],
    ).probabilities
    assert ambient_clear[CLEAR_WORK] > ambient_clear[WORK] > 0.0

    # Bounded storm fit ensures rain_work is never overtaken by plain rain.
    storm = choose(
        {"rain": (1.0, 0.98), "work": (1.0, 0.8)},
        {RAIN: {"rain"}, RAIN_WORK: {"rain", "work"}},
        [["weather"], ["activity"]],
    ).probabilities
    assert storm[RAIN_WORK] > storm[RAIN] > 0.0

    # Weak transition item (day=0.05) cannot borrow work=1.0 to steal time budget from sunset=1.0.
    transition = choose(
        {"day": (0.05, 0.04), "sunset": (1.0, 0.85), "work": (1.0, 0.0)},
        {DAY_WORK: {"day", "work"}, SUNSET: {"sunset"}},
        [["time"]],
    ).probabilities
    assert transition[SUNSET] > transition[DAY_WORK] > 0.0


def test_unbound_item_zero_evidence_and_fallback_behavior() -> None:
    # Dawn has high claim, but no dawn scene is bound -> time effective claim is 0.
    unbound = choose(
        {"dawn": (1.0, 0.85), "summer": (1.0, 0.35)},
        {DAY: {"day"}, SUMMER: {"summer"}},
        [["time"], ["season"]],
    )
    assert unbound.variable_budgets == pytest.approx({ContextVariable.SEASON: 1.0})
    assert unbound.probabilities == {DAY: 0.0, SUMMER: 1.0}

    # Zero-evidence variable (fog/missing) claims no budget when another variable has evidence.
    with_fog = choose(
        {"day": (0.8, 0.6), "summer": (0.8, 0.3)},
        {RAIN: {"rain"}, DAY: {"day"}, SUMMER: {"summer"}},
    )
    assert ContextVariable.WEATHER not in with_fog.variable_budgets
    assert with_fog.probabilities[RAIN] == 0.0

    # Total zero evidence enters fallback and weights safe scenes by compat.
    fb = choose(
        {"rain": (-0.5, 0.0), "snow": (-1.0, 0.0)},
        {RAIN: {"rain"}, SNOW: {"snow"}, DAY: {"day"}},
    )
    assert fb.reason == "fallback"
    assert fb.probabilities[SNOW] == 0.0
    assert fb.probabilities[DAY] == pytest.approx(0.5)
    assert fb.probabilities[RAIN] == pytest.approx(0.5)
    assert fb.excluded_scenes == {SNOW: frozenset({SemanticItem.SNOW})}


def test_unassigned_variables_form_trailing_equal_tier_and_prevent_lock_in() -> None:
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


def test_order_invariance_across_outputs_associations_and_tiers() -> None:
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


def test_selector_export_and_import_state_use_variable_value_keys() -> None:
    policies = [
        ActivityPolicy(ActivityPolicyConfig()),
        TimePolicy(TimePolicyConfig()),
        SeasonPolicy(SeasonPolicyConfig()),
        WeatherPolicy(WeatherPolicyConfig()),
    ]
    selector = Selector({RAIN: Association(SemanticItem.RAIN)}, policies, MatchingConfig())
    exported = selector.export_state()
    assert set(exported) == {"activity", "time", "season", "weather"}
    selector.import_state(exported)
