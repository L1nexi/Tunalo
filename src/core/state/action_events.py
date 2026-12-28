from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Callable, Mapping

from core.models.event import EventLogger, EventType
from core.models.scheduling import Action
from core.models.selection import Dimension, DimensionEvaluation
from core.models.trace import TickTrace
from core.state.deferral import DeferralTracker

logger = logging.getLogger("Tunalo.Actions")


def _rounded(value: float | None) -> float | None:
    return None if value is None else round(value, 4)


def _format_signals(evaluations: Mapping[Dimension, DimensionEvaluation]) -> dict[str, dict[str, dict[str, float]]]:
    formatted: dict[str, dict[str, dict[str, float]]] = {}
    for dimension, evaluation in evaluations.items():
        signals = {
            cue.value: {"fit": round(signal.fit, 4), "claim": round(signal.claim, 4)}
            for cue, signal in evaluation.signals.items()
            if signal.fit != 0.0 or signal.claim != 0.0
        }
        if signals:
            formatted[dimension.value] = signals
    return formatted


def _display_scene(scene_id: str, resolver: Callable[[str], str | None] | None) -> str:
    if resolver is None:
        return scene_id
    name = resolver(scene_id)
    return name if name else scene_id


def _format_positive_probabilities(
    probabilities: dict[str, float],
    resolver: Callable[[str], str | None] | None,
) -> dict[str, float]:
    positive = sorted(((scene_id, prob) for scene_id, prob in probabilities.items() if prob > 0), key=lambda item: (-item[1], item[0]))
    names = {scene_id: _display_scene(scene_id, resolver) for scene_id, _ in positive}
    counts = Counter(names.values())
    formatted: dict[str, float] = {}
    for scene_id, prob in positive:
        label = names[scene_id]
        if counts[label] > 1:
            label = f"{label}({scene_id})"
        formatted[label] = round(prob, 4)
    return formatted


class ActionEventWriter:
    def __init__(
        self,
        event_logger: EventLogger,
        *,
        scene_name_resolver: Callable[[str], str | None] | None = None,
    ) -> None:
        self._events = event_logger
        self._deferral = DeferralTracker()
        self._resolve_scene_name = scene_name_resolver

    def on_tick(self, trace: TickTrace) -> None:
        deferral = self._deferral.observe(trace)
        schedule = trace.schedule
        decision = schedule.decision
        if decision.action != Action.APPLY:
            return

        result = schedule.action
        selection = schedule.selection
        mode = schedule.mode_evaluation.mode.value
        display_selected = _display_scene(result.selected_scene, self._resolve_scene_name) if result.selected_scene is not None else None
        display_probabilities = _format_positive_probabilities(selection.probabilities, self._resolve_scene_name)
        message = "Scene execution: tick_id=%d, mode=%s, executed=%s, selected_scene=%r, target_playlist=%r, probabilities=%s"
        details: tuple[object, ...] = (trace.tick_id, mode, result.executed, display_selected, result.target_playlist, display_probabilities)
        if not result.executed:
            message += ", error=%r"
            details += (result.error,)
        logger.log(logging.INFO if result.executed else logging.WARNING, message, *details)

        weather = schedule.context.weather
        factual_playlist = schedule.mode_evaluation.factual_playlist
        data: dict[str, object] = {
            "tick_id": trace.tick_id,
            "mode": mode,
            "active_scenes": decision.timing.active_scenes.ids(),
            "candidate_scenes": decision.target.ids(),
            "selected_scene": result.selected_scene,
            "target_playlist": result.target_playlist,
            "signals": _format_signals(selection.evaluations),
            "probabilities": {scene_id: _rounded(value) for scene_id, value in selection.probabilities.items()},
            "selection": {
                "reason": selection.reason,
                "dimension_budgets": {dimension.value: _rounded(budget) for dimension, budget in selection.dimension_budgets.items()},
                "evergreen_budget": _rounded(selection.evergreen_budget),
                "excluded_scenes": {scene_id: sorted(cue.value for cue in cues) for scene_id, cues in selection.excluded_scenes.items()},
                "suppressed_scenes": {scene_id: _rounded(compat) for scene_id, compat in selection.scene_compat.items() if 0.0 < compat < 1.0},
            },
            "timing": {
                "distance": _rounded(decision.timing.distance),
                "reference_distance": _rounded(decision.timing.reference_distance),
                "interval": _rounded(decision.timing.interval),
                "elapsed": _rounded(decision.timing.elapsed),
            },
            "disturbance": {
                "blocked_by": [blocker.value for blocker in decision.disturbance.blocked_by],
                "idle_seconds": _rounded(decision.disturbance.idle_seconds),
                "cpu_percent": _rounded(decision.disturbance.cpu_percent),
                "fullscreen": decision.disturbance.fullscreen,
                "deferral": {
                    "ticks": deferral.ticks,
                    "by_blocker": {blocker.value: count for blocker, count in deferral.by_blocker.items()},
                    "timeline": [{"blocked_by": [blocker.value for blocker in span.blocked_by], "ticks": span.ticks} for span in deferral.timeline],
                    "truncated": deferral.truncated,
                },
            },
            "weather": {
                "available": weather is not None and weather.type is not None,
                "type": weather.type.value if weather is not None and weather.type is not None else None,
                "last_success_at": weather.last_success_at if weather is not None else None,
            },
            "factual_playlist": {
                "status": factual_playlist.status.value,
                "playlists": list(factual_playlist.playlists),
                "layout": factual_playlist.layout,
                "display_count": factual_playlist.display_count,
                "issue": factual_playlist.issue,
            },
        }
        if result.executed:
            event_type = EventType.SCENES_APPLIED
        else:
            event_type = EventType.ACTUATION_FAILED
            data["error"] = result.error
        self._events.write(event_type, data, ts=trace.ts)
