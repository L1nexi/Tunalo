from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from configurations.runtime_models import ActivityEvaluatorConfig
from core.evaluators.base import Evaluator
from core.models.context import Context, normalize_match_text, normalize_process_name
from core.models.selection import Activity, ActivityDetails, Dimension, DimensionEvaluation, Signal

_MATCH_SOURCE_PRIORITY = {
    "process": 0,
    "title": 1,
}


class ActivityKind(StrEnum):
    WORK = "work"
    LEISURE = "leisure"
    OTHER = "other"


_TAU_ACTIVE = 65.0
_ALPHA_ACTIVE = 1.0 - math.exp(-1.0 / _TAU_ACTIVE)
_DECAY_SECONDS = 600.0
_DECAY_STEP = 1.0 / _DECAY_SECONDS
_CLAIM_CAP = 0.80
_NEGATIVE_FULL_EXCLUSION = 0.50


def _decay_toward_zero(value: float, step: float) -> float:
    if value > 0.0:
        return max(0.0, value - step)
    if value < 0.0:
        return min(0.0, value + step)
    return 0.0


@dataclass(frozen=True)
class CompiledActivityMatcher:
    source: str
    pattern: str
    normalized_pattern: str
    tag: str
    activity: ActivityKind
    declaration_order: int

    @property
    def priority(self) -> tuple[int, int, int]:
        return (
            _MATCH_SOURCE_PRIORITY[self.source],
            len(self.pattern),
            -self.declaration_order,
        )


class ActivityEvaluator(Evaluator):
    dimension: Dimension = Dimension.ACTIVITY
    UNATTENDED_IDLE_SECONDS: float = 900.0

    def __init__(self, config: ActivityEvaluatorConfig) -> None:
        self.matchers: list[CompiledActivityMatcher] = []
        for declaration_order, matcher in enumerate(config.matchers):
            normalized = normalize_process_name(matcher.pattern) if matcher.source == "process" else normalize_match_text(matcher.pattern)
            self.matchers.append(
                CompiledActivityMatcher(
                    source=matcher.source,
                    pattern=matcher.pattern,
                    normalized_pattern=normalized,
                    tag=matcher.tag,
                    activity=ActivityKind(matcher.tag),
                    declaration_order=declaration_order,
                )
            )

        self._intent: float = 0.0
        self._belief: float = 0.0

    def evaluate(self, context: Context) -> DimensionEvaluation:
        activity, details = self._classify_window(context)
        if activity is ActivityKind.WORK:
            self._step_active(1.0)
        elif activity is ActivityKind.LEISURE:
            self._step_active(-1.0)
        else:
            self._intent = _decay_toward_zero(self._intent, _DECAY_STEP)
            self._belief = _decay_toward_zero(self._belief, _DECAY_STEP)
        details.intent = self._intent
        details.belief = self._belief
        return DimensionEvaluation(dimension=self.dimension, signals=self._build_signals(), details=details)

    def _step_active(self, target: float) -> None:
        self._intent += _ALPHA_ACTIVE * (target - self._intent)
        self._belief += _ALPHA_ACTIVE * (self._intent - self._belief)

    def _build_signals(self) -> dict[Activity, Signal]:
        if self._belief > 0.0:
            magnitude = self._belief
            return {
                Activity.WORK: Signal(fit=magnitude, claim=_CLAIM_CAP * magnitude),
                Activity.LEISURE: Signal(fit=-min(1.0, magnitude / _NEGATIVE_FULL_EXCLUSION), claim=0.0),
            }
        if self._belief < 0.0:
            magnitude = -self._belief
            return {
                Activity.LEISURE: Signal(fit=magnitude, claim=_CLAIM_CAP * magnitude),
                Activity.WORK: Signal(fit=-min(1.0, magnitude / _NEGATIVE_FULL_EXCLUSION), claim=0.0),
            }
        return {}

    def _classify_window(
        self,
        context: Context,
    ) -> tuple[ActivityKind, ActivityDetails]:
        details = ActivityDetails(
            window_title=context.window.title,
            process=context.window.process,
        )

        if not context.fullscreen and context.idle >= self.UNATTENDED_IDLE_SECONDS:
            details.match_source = "idle"
            return ActivityKind.OTHER, details

        matched = self._select_matcher(context)
        if matched is not None:
            details.match_source = matched.source
            details.matched_rule = matched.pattern
            details.matched_tag = matched.tag
            return matched.activity, details

        return ActivityKind.OTHER, details

    def _select_matcher(self, context: Context) -> CompiledActivityMatcher | None:
        matched: CompiledActivityMatcher | None = None

        for matcher in self.matchers:
            if not self._matcher_matches(matcher, context):
                continue
            if matched is None or matcher.priority > matched.priority:
                matched = matcher

        return matched

    @staticmethod
    def _matcher_matches(
        matcher: CompiledActivityMatcher,
        context: Context,
    ) -> bool:
        if matcher.source == "process":
            return normalize_process_name(context.window.process) == matcher.normalized_pattern
        return matcher.normalized_pattern in normalize_match_text(context.window.title)

    def export_state(self) -> dict[str, Any]:
        return {"intent": self._intent, "belief": self._belief}

    def import_state(self, state: dict[str, Any]) -> None:
        self._intent = float(state.get("intent", 0.0))
        self._belief = float(state.get("belief", 0.0))
