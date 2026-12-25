from __future__ import annotations

from core.models.context import Context
from core.models.scene import Scenes
from core.models.scheduling import (
    Action,
    ActionResult,
    Blocker,
    Decision,
    DecisionMode,
    DisturbanceEvaluation,
    ModeEvaluation,
    ScheduleResult,
    TimingEvaluation,
)
from core.models.selection import Selection
from core.models.trace import TickTrace
from core.state.deferral import DeferralSpan, DeferralSummary, DeferralTracker


def _trace(
    tick_id: int,
    *,
    mode: DecisionMode = DecisionMode.NORMAL,
    action: Action = Action.NOOP,
    has_target: bool = True,
    interval: float | None = 0.0,
    elapsed: float = 10.0,
    blocked_by: list[Blocker] | None = None,
    executed: bool = False,
) -> TickTrace:
    blockers = list(blocked_by or [])
    target = Scenes(["focus"]) if has_target else Scenes()
    return TickTrace(
        tick_id=tick_id,
        ts=1714800000.0 + tick_id,
        paused=mode == DecisionMode.PAUSE,
        pause_until=0.0,
        schedule=ScheduleResult(
            context=Context(),
            selection=Selection(probabilities={"focus": 1.0} if has_target else {}, salience={}, reason="preference"),
            mode_evaluation=ModeEvaluation(mode=mode),
            decision=Decision(
                action=action,
                target=target,
                timing=TimingEvaluation(
                    active_scenes=Scenes(),
                    distance=0.5,
                    reference_distance=0.25,
                    interval=interval,
                    elapsed=elapsed,
                    startup_remaining=0.0,
                ),
                disturbance=DisturbanceEvaluation(blocked_by=blockers),
            ),
            action=ActionResult(executed=executed),
        ),
    )


def test_tracker_accumulates_only_ready_normal_noop_deferrals() -> None:
    tracker = DeferralTracker()

    tracker.observe(_trace(1, interval=100.0, elapsed=10.0, blocked_by=[Blocker.IDLE]))
    tracker.observe(_trace(2, mode=DecisionMode.PAUSE, action=Action.PAUSE, blocked_by=[Blocker.FULLSCREEN]))
    tracker.observe(_trace(3, mode=DecisionMode.MANUAL, action=Action.NOOP, blocked_by=[Blocker.CPU]))
    tracker.observe(_trace(4, mode=DecisionMode.RECOVERY, action=Action.NOOP, blocked_by=[Blocker.CPU]))
    tracker.observe(_trace(5, has_target=False, blocked_by=[Blocker.IDLE]))
    tracker.observe(_trace(6, blocked_by=[Blocker.FULLSCREEN, Blocker.IDLE]))
    summary = tracker.observe(_trace(7, blocked_by=[Blocker.FULLSCREEN, Blocker.IDLE]))

    assert summary == DeferralSummary(
        ticks=2,
        by_blocker={Blocker.FULLSCREEN: 2, Blocker.IDLE: 2},
        timeline=(DeferralSpan(blocked_by=(Blocker.FULLSCREEN, Blocker.IDLE), ticks=2),),
        truncated=False,
    )


def test_tracker_merges_runs_and_truncates_timeline_without_losing_totals() -> None:
    tracker = DeferralTracker(max_spans=2)

    tracker.observe(_trace(1, blocked_by=[Blocker.FULLSCREEN, Blocker.IDLE]))
    tracker.observe(_trace(2, blocked_by=[Blocker.FULLSCREEN]))
    tracker.observe(_trace(3, blocked_by=[Blocker.FULLSCREEN]))
    summary = tracker.observe(_trace(4, blocked_by=[Blocker.IDLE]))

    assert summary == DeferralSummary(
        ticks=4,
        by_blocker={Blocker.FULLSCREEN: 3, Blocker.IDLE: 2},
        timeline=(
            DeferralSpan(blocked_by=(Blocker.FULLSCREEN, Blocker.IDLE), ticks=1),
            DeferralSpan(blocked_by=(Blocker.FULLSCREEN,), ticks=2),
        ),
        truncated=True,
    )


def test_tracker_freezes_timeline_after_truncation() -> None:
    tracker = DeferralTracker(max_spans=2)

    tracker.observe(_trace(1, blocked_by=[Blocker.FULLSCREEN]))
    tracker.observe(_trace(2, blocked_by=[Blocker.IDLE]))
    tracker.observe(_trace(3, blocked_by=[Blocker.CPU]))
    summary = tracker.observe(_trace(4, blocked_by=[Blocker.IDLE]))

    assert summary == DeferralSummary(
        ticks=4,
        by_blocker={Blocker.FULLSCREEN: 1, Blocker.IDLE: 2, Blocker.CPU: 1},
        timeline=(
            DeferralSpan(blocked_by=(Blocker.FULLSCREEN,), ticks=1),
            DeferralSpan(blocked_by=(Blocker.IDLE,), ticks=1),
        ),
        truncated=True,
    )


def test_tracker_keeps_summary_on_failed_apply_and_resets_after_success() -> None:
    tracker = DeferralTracker()

    tracker.observe(_trace(1, blocked_by=[Blocker.IDLE]))
    failed = tracker.observe(_trace(2, action=Action.APPLY, executed=False))
    tracker.observe(_trace(3, blocked_by=[Blocker.CPU]))
    succeeded = tracker.observe(_trace(4, action=Action.APPLY, executed=True))
    after_reset = tracker.observe(_trace(5, action=Action.APPLY, executed=True))

    assert failed.ticks == 1
    assert succeeded == DeferralSummary(
        ticks=2,
        by_blocker={Blocker.IDLE: 1, Blocker.CPU: 1},
        timeline=(
            DeferralSpan(blocked_by=(Blocker.IDLE,), ticks=1),
            DeferralSpan(blocked_by=(Blocker.CPU,), ticks=1),
        ),
        truncated=False,
    )
    assert after_reset == DeferralSummary()
