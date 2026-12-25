from __future__ import annotations

import logging

from core.models.event import EventLogger, EventType
from core.models.scheduling import Action
from core.models.trace import TickTrace

logger = logging.getLogger("Tunalo.Actions")


def _rounded(value: float | None) -> float | None:
    return None if value is None else round(value, 4)


class ActionEventWriter:
    def __init__(self, event_logger: EventLogger) -> None:
        self._events = event_logger

    def on_tick(self, trace: TickTrace) -> None:
        schedule = trace.schedule
        decision = schedule.decision
        if decision.action != Action.APPLY:
            return

        result = schedule.action
        selection = schedule.selection
        mode = schedule.mode_evaluation.mode.value
        message = "Scene execution: tick_id=%d, mode=%s, executed=%s, selected_scene=%r, target_playlist=%r, probabilities=%s"
        details: tuple[object, ...] = (trace.tick_id, mode, result.executed, result.selected_scene, result.target_playlist, selection.probabilities)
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
            "salience": {item: _rounded(value) for item, value in selection.salience.items()},
            "probabilities": {scene_id: _rounded(value) for scene_id, value in selection.probabilities.items()},
            "selection": {
                "reason": selection.reason,
                "selected_tier": selection.selected_tier,
                "sources": [source.value for source in selection.sources],
                "variable_budgets": {variable.value: _rounded(budget) for variable, budget in selection.variable_budgets.items()},
                "excluded_scenes": {scene_id: sorted(item.value for item in items) for scene_id, items in selection.excluded_scenes.items()},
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
