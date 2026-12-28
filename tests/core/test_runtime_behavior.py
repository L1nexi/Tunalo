from __future__ import annotations

import pytest

from configurations.runtime_models import DisturbanceConfig, TimingConfig
from core.models.context import Context
from core.models.scene import Scenes
from core.models.scheduling import Action, Blocker, DecisionMode, FactualPlaylistState, FactualPlaylistStatus
from core.models.selection import Activity, Selection, TimeOfDay, Weather
from core.models.situation import Situation
from core.runtime.controller import Controller
from core.runtime.deduce_mode import deduce_mode


class MutableClock:
    def __init__(self, now: float) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


def _controller(
    clock: MutableClock,
    *,
    startup_delay: float = 0,
    idle_threshold: float = 0,
) -> Controller:
    return Controller(
        TimingConfig(startup_delay=startup_delay, cycle_interval=900),
        DisturbanceConfig(idle_threshold=idle_threshold, cpu_threshold=80),
        {
            "day_work": Situation(time=[TimeOfDay.DAY], activity=[Activity.WORK]),
            "rain": Situation(weather=[Weather.RAIN]),
        },
        clock=clock,
    )


@pytest.mark.parametrize(
    "mode, expected",
    [
        (DecisionMode.NORMAL, Action.NOOP),
        (DecisionMode.MANUAL, Action.APPLY),
        (DecisionMode.RECOVERY, Action.APPLY),
        (DecisionMode.PAUSE, Action.PAUSE),
    ],
)
def test_controller_returns_evaluations_in_every_mode_without_advancing_success(mode: DecisionMode, expected: Action) -> None:
    clock = MutableClock(100.0)
    controller = _controller(clock, startup_delay=30, idle_threshold=20)
    controller.notify_executed(controller.decide_action(DecisionMode.MANUAL, Context(), Selection(probabilities={"day_work": 1.0}, reason="cascade")))
    selection = Selection(probabilities={"rain": 1.0}, reason="cascade")
    clock.now = 101.0

    decision = controller.decide_action(mode, Context(idle=0, cpu=100, fullscreen=True), selection)

    assert decision.action == expected
    assert decision.timing.active_scenes == Scenes(["day_work"])
    assert not decision.timing.ready
    assert set(decision.disturbance.blocked_by) == {Blocker.IDLE, Blocker.CPU, Blocker.FULLSCREEN}

    clock.now = 131.0
    following = controller.decide_action(DecisionMode.NORMAL, Context(idle=30), selection)

    assert following.action == Action.APPLY
    assert following.timing.active_scenes == Scenes(["day_work"])
    assert following.timing.elapsed == 31.0


@pytest.mark.parametrize(
    "factual",
    [
        FactualPlaylistState(status=FactualPlaylistStatus.PLAYLIST, playlists=("Other",)),
        FactualPlaylistState(status=FactualPlaylistStatus.UNKNOWN),
        FactualPlaylistState(status=FactualPlaylistStatus.AMBIGUOUS),
    ],
)
def test_controller_times_probability_change_from_the_successful_distribution(factual: FactualPlaylistState) -> None:
    clock = MutableClock(100.0)
    controller = _controller(clock)
    previous = {"day_work": 0.5, "rain": 0.5}
    controller.notify_executed(controller.decide_action(DecisionMode.MANUAL, Context(), Selection(probabilities=previous, reason="cascade")))
    selection = Selection(probabilities={"day_work": 0.125, "rain": 0.875}, reason="cascade")
    mode = deduce_mode(factual=factual, paused=False, manual_requested=False).mode

    actions = []
    for now in (130.0, 131.0):
        clock.now = now
        actions.append(controller.decide_action(mode, Context(), selection).action)

    assert actions == [Action.NOOP, Action.APPLY]


def test_controller_rechecks_current_distribution_after_a_blocked_tick() -> None:
    clock = MutableClock(100.0)
    controller = _controller(clock, idle_threshold=20)
    previous = {"day_work": 0.5, "rain": 0.5}
    controller.notify_executed(controller.decide_action(DecisionMode.MANUAL, Context(), Selection(probabilities=previous, reason="cascade")))
    changed = Selection(probabilities={"day_work": 0.125, "rain": 0.875}, reason="cascade")
    unchanged = Selection(probabilities=previous, reason="cascade")

    clock.now = 150.0
    blocked = controller.decide_action(DecisionMode.NORMAL, Context(idle=0), changed)
    clock.now = 151.0
    recovered = controller.decide_action(DecisionMode.NORMAL, Context(idle=30), unchanged)
    clock.now = 152.0
    ready = controller.decide_action(DecisionMode.NORMAL, Context(idle=30), changed)
    clock.now = 153.0
    retry = controller.decide_action(DecisionMode.NORMAL, Context(idle=30), changed)

    assert [blocked.action, recovered.action, ready.action, retry.action] == [Action.NOOP, Action.NOOP, Action.APPLY, Action.APPLY]


def test_controller_schedules_evergreen_only_distribution_without_scene_situations() -> None:
    clock = MutableClock(100.0)
    controller = Controller(
        TimingConfig(startup_delay=5, cycle_interval=900),
        DisturbanceConfig(idle_threshold=0, cpu_threshold=80),
        {},
        clock=clock,
    )
    initial = Selection(probabilities={"ev_a": 1.0}, reason="evergreen_only", evergreen_budget=1.0)

    clock.now = 130.0
    before_first = controller.decide_action(DecisionMode.NORMAL, Context(), initial)
    clock.now = 131.0
    first_apply = controller.decide_action(DecisionMode.NORMAL, Context(), initial)
    controller.notify_executed(first_apply)

    clock.now = 1030.0
    before_cycle = controller.decide_action(DecisionMode.NORMAL, Context(), initial)
    clock.now = 1031.0
    at_cycle = controller.decide_action(DecisionMode.NORMAL, Context(), initial)

    shifted = Selection(probabilities={"ev_b": 1.0}, reason="evergreen_only", evergreen_budget=1.0)
    clock.now = 161.0
    shifted_before_interval = controller.decide_action(DecisionMode.NORMAL, Context(), shifted)
    clock.now = 162.0
    shifted_early = controller.decide_action(DecisionMode.NORMAL, Context(), shifted)

    assert before_first.action == Action.NOOP
    assert first_apply.action == Action.APPLY
    assert before_cycle.action == Action.NOOP
    assert at_cycle.action == Action.APPLY
    assert shifted_before_interval.action == Action.NOOP
    assert shifted_early.action == Action.APPLY


def test_controller_does_not_treat_a_tiny_new_candidate_as_an_immediate_switch() -> None:
    clock = MutableClock(100.0)
    controller = _controller(clock)
    previous = {"day_work": 1.0}
    controller.notify_executed(controller.decide_action(DecisionMode.MANUAL, Context(), Selection(probabilities=previous, reason="cascade")))
    selection = Selection(probabilities={"day_work": 0.999, "rain": 0.001}, reason="cascade")

    actions = []
    for now in (999.0, 1000.0):
        clock.now = now
        decision = controller.decide_action(DecisionMode.NORMAL, Context(), selection)
        actions.append(decision.action)
    controller.notify_executed(decision)
    clock.now = 1001.0
    actions.append(controller.decide_action(DecisionMode.NORMAL, Context(), selection).action)

    assert actions == [Action.NOOP, Action.APPLY, Action.NOOP]


def test_controller_first_switch_needs_only_startup_grace() -> None:
    clock = MutableClock(100.0)
    controller = _controller(clock, startup_delay=5)
    clock.now = 104.0
    before = controller.decide_action(DecisionMode.NORMAL, Context(), Selection(probabilities={"day_work": 1.0}, reason="cascade"))
    clock.now = 105.0
    after = controller.decide_action(DecisionMode.NORMAL, Context(), Selection(probabilities={"rain": 1.0}, reason="cascade"))

    assert [before.action, after.action] == [Action.NOOP, Action.APPLY]


def test_controller_never_bypasses_disturbance_checks_when_a_switch_is_due() -> None:
    clock = MutableClock(100.0)
    controller = _controller(clock, idle_threshold=20)
    controller.notify_executed(controller.decide_action(DecisionMode.MANUAL, Context(), Selection(probabilities={"day_work": 1.0}, reason="cascade")))
    clock.now = 3700.0

    decision = controller.decide_action(
        DecisionMode.NORMAL,
        Context(idle=5, cpu=90, fullscreen=True),
        Selection(probabilities={"rain": 1.0}, reason="cascade"),
    )

    assert decision.action == Action.NOOP
    assert set(decision.disturbance.blocked_by) == {Blocker.CPU, Blocker.FULLSCREEN, Blocker.IDLE}


def test_controller_recovery_switches_without_normal_execution_gates() -> None:
    controller = _controller(MutableClock(100.0), startup_delay=30, idle_threshold=60)
    controller.notify_executed(controller.decide_action(DecisionMode.MANUAL, Context(), Selection(probabilities={"day_work": 1.0}, reason="cascade")))
    mode = deduce_mode(factual=FactualPlaylistState(status=FactualPlaylistStatus.NO_PLAYLIST), paused=False, manual_requested=False).mode
    decision = controller.decide_action(
        mode,
        Context(idle=0, cpu=100, fullscreen=True),
        Selection(probabilities={"rain": 1.0}, reason="cascade"),
    )

    assert decision.action == Action.APPLY


@pytest.mark.parametrize("manual_requested, expected", [(True, Action.APPLY), (False, Action.PAUSE)])
def test_controller_prioritizes_manual_application_then_pause_over_recovery(manual_requested: bool, expected: Action) -> None:
    controller = _controller(MutableClock(100.0), startup_delay=30, idle_threshold=60)
    mode = deduce_mode(
        factual=FactualPlaylistState(status=FactualPlaylistStatus.NO_PLAYLIST),
        paused=True,
        manual_requested=manual_requested,
    ).mode

    decision = controller.decide_action(
        mode,
        Context(idle=0, cpu=100, fullscreen=True),
        Selection(probabilities={"rain": 1.0}, reason="cascade"),
    )

    assert decision.action == expected


def test_controller_recovery_without_a_selection_does_nothing() -> None:
    controller = _controller(MutableClock(100.0))
    controller.notify_executed(controller.decide_action(DecisionMode.MANUAL, Context(), Selection(probabilities={"day_work": 1.0}, reason="cascade")))
    decision = controller.decide_action(
        DecisionMode.RECOVERY,
        Context(),
        Selection(probabilities={}, reason="no_safe_scenes"),
    )

    assert decision.action.value == "noop"


def test_controller_configuration_replacement_preserves_successful_distribution_and_times() -> None:
    clock = MutableClock(100.0)
    controller = _controller(clock, startup_delay=30)
    controller.notify_executed(
        controller.decide_action(DecisionMode.MANUAL, Context(), Selection(probabilities={"day_work": 0.5, "rain": 0.5}, reason="cascade"))
    )
    clock.now = 105.0
    replacement = _controller(clock, startup_delay=100)
    replacement.import_state(controller.export_state())
    selection = Selection(probabilities={"day_work": 0.125, "rain": 0.875}, reason="cascade")

    actions = []
    for now in (130.0, 131.0):
        clock.now = now
        actions.append(replacement.decide_action(DecisionMode.NORMAL, Context(), selection).action)

    assert actions == [Action.NOOP, Action.APPLY]


@pytest.mark.parametrize(
    "scene_situations",
    [
        {
            "day_work": Situation(time=[TimeOfDay.DAY], activity=[Activity.WORK]),
            "rain": Situation(weather=[Weather.RAIN]),
        },
        {
            "day_work": Situation(time=[TimeOfDay.DAY, TimeOfDay.SUNSET], activity=[Activity.WORK, Activity.LEISURE]),
            "rain": Situation(weather=[Weather.RAIN, Weather.SNOW]),
        },
    ],
)
def test_controller_keeps_the_same_switch_time_when_only_same_variable_alternatives_are_added(
    scene_situations: dict[str, Situation],
) -> None:
    clock = MutableClock(100.0)
    controller = Controller(
        TimingConfig(startup_delay=0, cycle_interval=900),
        DisturbanceConfig(idle_threshold=0, cpu_threshold=80),
        scene_situations,
        clock=clock,
    )
    controller.notify_executed(
        controller.decide_action(DecisionMode.MANUAL, Context(), Selection(probabilities={"day_work": 0.5, "rain": 0.5}, reason="cascade"))
    )
    changed = Selection(probabilities={"day_work": 0.125, "rain": 0.875}, reason="cascade")

    actions = []
    for now in (130.0, 131.0):
        clock.now = now
        actions.append(controller.decide_action(DecisionMode.NORMAL, Context(), changed).action)

    assert actions == [Action.NOOP, Action.APPLY]
