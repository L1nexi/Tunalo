from __future__ import annotations

from dataclasses import dataclass, field

from core.models.scheduling import Action, Blocker, DecisionMode
from core.models.trace import TickTrace

MAX_DEFERRAL_TIMELINE_SPANS = 32


@dataclass(frozen=True)
class DeferralSpan:
    blocked_by: tuple[Blocker, ...]
    ticks: int


@dataclass(frozen=True)
class DeferralSummary:
    ticks: int = 0
    by_blocker: dict[Blocker, int] = field(default_factory=dict)
    timeline: tuple[DeferralSpan, ...] = ()
    truncated: bool = False


class DeferralTracker:
    """Observe committed ticks to summarize disturbance deferrals until successful execution."""

    def __init__(self, max_spans: int = MAX_DEFERRAL_TIMELINE_SPANS) -> None:
        self._max_spans = max_spans
        self._ticks = 0
        self._by_blocker: dict[Blocker, int] = {}
        self._timeline: list[DeferralSpan] = []
        self._truncated = False

    def observe(self, trace: TickTrace) -> DeferralSummary:
        schedule = trace.schedule
        decision = schedule.decision
        mode = schedule.mode_evaluation.mode

        if (
            mode == DecisionMode.NORMAL
            and decision.action == Action.NOOP
            and decision.target
            and decision.timing.ready
            and not decision.disturbance.allowed
        ):
            self._record(tuple(decision.disturbance.blocked_by))
            return self._snapshot()

        if decision.action == Action.APPLY:
            summary = self._snapshot()
            if schedule.action.executed:
                self.reset()
            return summary

        return self._snapshot()

    def reset(self) -> None:
        self._ticks = 0
        self._by_blocker.clear()
        self._timeline.clear()
        self._truncated = False

    def _record(self, blockers: tuple[Blocker, ...]) -> None:
        self._ticks += 1
        for blocker in blockers:
            self._by_blocker[blocker] = self._by_blocker.get(blocker, 0) + 1

        if self._truncated:
            return
        if self._timeline and self._timeline[-1].blocked_by == blockers:
            last = self._timeline[-1]
            self._timeline[-1] = DeferralSpan(blocked_by=blockers, ticks=last.ticks + 1)
        elif len(self._timeline) < self._max_spans:
            self._timeline.append(DeferralSpan(blocked_by=blockers, ticks=1))
        else:
            self._truncated = True

    def _snapshot(self) -> DeferralSummary:
        return DeferralSummary(
            ticks=self._ticks,
            by_blocker=dict(self._by_blocker),
            timeline=tuple(self._timeline),
            truncated=self._truncated,
        )
