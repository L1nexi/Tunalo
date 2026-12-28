from __future__ import annotations

import json
import time
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from app.version import VERSION
from core.models.context import SunTimesData, WeatherData
from core.models.scheduling import (
    Action,
    Blocker,
    DecisionMode,
    DisturbanceEvaluation,
    FactualPlaylistState,
    FactualPlaylistStatus,
    TimingEvaluation,
)
from core.models.selection import ActivityDetails, Dimension, DimensionEvaluation, TimeDetails, WeatherDetails
from core.models.trace import TickTrace
from core.models.weather import WeatherType
from core.runtime.config_store import ConfigReader
from core.state.schedule_history import ScheduleHistoryStore

_EXPORT_DIRECTORY = "schedule-history"


def _round_float(value: float | None, digits: int = 4) -> float | None:
    if value is None:
        return None
    return round(float(value), digits)


def _playlist_or_none(playlist: str | None) -> str | None:
    """Scheduler internals use empty string for "no playlist"; the export uses null."""
    if not playlist:
        return None
    return playlist


def _positive_ranking(values: dict[str, float]) -> dict[str, float]:
    return {item: _round_float(value) for item, value in sorted(values.items(), key=lambda item: (-item[1], item[0])) if value > 0}


def _format_signals(evaluations: Mapping[Dimension, DimensionEvaluation]) -> dict[str, dict[str, SignalDto]]:
    formatted: dict[str, dict[str, SignalDto]] = {}
    for dimension, evaluation in evaluations.items():
        signals = {
            cue.value: SignalDto(fit=round(float(signal.fit), 4), claim=round(float(signal.claim), 4))
            for cue, signal in evaluation.signals.items()
            if signal.fit != 0.0 or signal.claim != 0.0
        }
        if signals:
            formatted[dimension.value] = signals
    return formatted


class ExportDto(BaseModel):
    model_config = ConfigDict(extra="forbid")


class WindowSnapshotDto(ExportDto):
    process: str
    title: str


class WeatherSnapshotDto(ExportDto):
    available: bool
    mapped: bool
    type: WeatherType | None
    last_success_at: float | None


class SunTimesSnapshotDto(ExportDto):
    available: bool
    sunrise: int | None
    sunset: int | None


class ClockSnapshotDto(ExportDto):
    local_ts: int
    hour: int
    day_of_year: int


class ActivityDetailsDto(ExportDto):
    match_source: str
    matched_rule: str | None
    matched_tag: str | None
    intent: float
    belief: float


class TimeSnapshotDto(ExportDto):
    hour: float
    virtual_hour: float | None
    day_start_hour: float | None
    night_start_hour: float | None


class DisturbanceEvaluationDto(ExportDto):
    allowed: bool
    blocked_by: list[Blocker]


class TimingEvaluationDto(ExportDto):
    ready: bool
    distance: float | None
    interval: float | None
    elapsed: float
    startup_remaining: float
    remaining: float | None


class FactualPlaylistDto(ExportDto):
    status: FactualPlaylistStatus
    playlists: list[str]
    layout: int | None
    display_count: int | None
    issue: str | None


class ActionDecisionDto(ExportDto):
    mode: DecisionMode
    factual_playlist: FactualPlaylistDto
    action: Action
    executed: bool
    error: str | None
    active_scenes_before: list[str]
    active_scenes_after: list[str]
    candidate_scenes: list[str]
    target_playlist: str | None
    selected_scene: str | None


class SignalDto(ExportDto):
    fit: float
    claim: float


class SelectionExplanationDto(ExportDto):
    reason: str
    dimension_budgets: dict[str, float]
    evergreen_budget: float = 0.0
    excluded_scenes: dict[str, list[str]]
    suppressed_scenes: dict[str, float]


class SenseSnapshotDto(ExportDto):
    window: WindowSnapshotDto
    idle_seconds: float
    cpu_percent: float
    fullscreen: bool
    weather: WeatherSnapshotDto
    sun_times: SunTimesSnapshotDto
    clock: ClockSnapshotDto


class ThinkSnapshotDto(ExportDto):
    signals: dict[str, dict[str, SignalDto]]
    activity: ActivityDetailsDto | None
    time: TimeSnapshotDto | None
    selection: SelectionExplanationDto
    timing: TimingEvaluationDto
    disturbance: DisturbanceEvaluationDto
    decision: ActionDecisionDto


class ActSnapshotDto(ExportDto):
    scene_probabilities: dict[str, float]


class TickSnapshotDto(ExportDto):
    tick_id: int
    ts: float
    paused: bool
    pause_until: float
    sense: SenseSnapshotDto
    think: ThinkSnapshotDto
    act: ActSnapshotDto


class ScheduleHistoryDocumentDto(ExportDto):
    version: str
    session_id: str | None
    exported_at: str
    config: dict[str, object] | None
    ticks: list[TickSnapshotDto]


def _factual_playlist(state: FactualPlaylistState) -> FactualPlaylistDto:
    return FactualPlaylistDto(
        status=state.status,
        playlists=list(state.playlists),
        layout=state.layout,
        display_count=state.display_count,
        issue=state.issue,
    )


def _weather_snapshot(weather: WeatherData | None, *, mapped: bool) -> WeatherSnapshotDto:
    if weather is None:
        return WeatherSnapshotDto(
            available=False,
            mapped=False,
            type=None,
            last_success_at=None,
        )
    return WeatherSnapshotDto(
        available=weather.type is not None,
        mapped=mapped,
        type=weather.type,
        last_success_at=weather.last_success_at,
    )


def _sun_times_snapshot(sun_times: SunTimesData | None) -> SunTimesSnapshotDto:
    return SunTimesSnapshotDto(
        available=sun_times is not None,
        sunrise=sun_times.sunrise if sun_times is not None else None,
        sunset=sun_times.sunset if sun_times is not None else None,
    )


def _clock_snapshot(local_time: time.struct_time) -> ClockSnapshotDto:
    return ClockSnapshotDto(
        local_ts=int(time.mktime(local_time)),
        hour=local_time.tm_hour,
        day_of_year=local_time.tm_yday,
    )


def _disturbance_evaluation(
    evaluation: DisturbanceEvaluation,
) -> DisturbanceEvaluationDto:
    return DisturbanceEvaluationDto(
        allowed=evaluation.allowed,
        blocked_by=list(evaluation.blocked_by),
    )


def _timing_evaluation(evaluation: TimingEvaluation) -> TimingEvaluationDto:
    return TimingEvaluationDto(
        ready=evaluation.ready,
        distance=_round_float(evaluation.distance),
        interval=_round_float(evaluation.interval),
        elapsed=_round_float(evaluation.elapsed),
        startup_remaining=_round_float(evaluation.startup_remaining),
        remaining=_round_float(evaluation.remaining),
    )


def map_tick_snapshot(trace: TickTrace) -> TickSnapshotDto:
    schedule = trace.schedule
    context = schedule.context
    selection = schedule.selection
    decision = schedule.decision
    action = schedule.action
    activity_eval = selection.evaluations.get(Dimension.ACTIVITY)
    time_eval = selection.evaluations.get(Dimension.TIME)
    weather_eval = selection.evaluations.get(Dimension.WEATHER)
    activity_details = activity_eval.details if activity_eval is not None and isinstance(activity_eval.details, ActivityDetails) else None
    time_details = time_eval.details if time_eval is not None and isinstance(time_eval.details, TimeDetails) else None
    weather_details = weather_eval.details if weather_eval is not None and isinstance(weather_eval.details, WeatherDetails) else None
    mapped = weather_details.mapped if weather_details is not None else False

    return TickSnapshotDto(
        tick_id=trace.tick_id,
        ts=trace.ts,
        paused=trace.paused,
        pause_until=trace.pause_until,
        sense=SenseSnapshotDto(
            window=WindowSnapshotDto(
                process=context.window.process or "",
                title=context.window.title or "",
            ),
            idle_seconds=_round_float(context.idle),
            cpu_percent=_round_float(context.cpu),
            fullscreen=context.fullscreen,
            weather=_weather_snapshot(context.weather, mapped=mapped),
            sun_times=_sun_times_snapshot(context.sun_times),
            clock=_clock_snapshot(context.time),
        ),
        think=ThinkSnapshotDto(
            signals=_format_signals(selection.evaluations),
            activity=(
                ActivityDetailsDto(
                    match_source=activity_details.match_source,
                    matched_rule=activity_details.matched_rule,
                    matched_tag=activity_details.matched_tag,
                    intent=_round_float(activity_details.intent),
                    belief=_round_float(activity_details.belief),
                )
                if activity_details is not None
                else None
            ),
            time=(
                TimeSnapshotDto(
                    hour=_round_float(time_details.hour),
                    virtual_hour=_round_float(time_details.virtual_hour),
                    day_start_hour=_round_float(time_details.day_start_hour),
                    night_start_hour=_round_float(time_details.night_start_hour),
                )
                if time_details is not None
                else None
            ),
            selection=SelectionExplanationDto(
                reason=selection.reason,
                dimension_budgets={dimension: _round_float(budget) for dimension, budget in selection.dimension_budgets.items()},
                evergreen_budget=round(float(selection.evergreen_budget), 4),
                excluded_scenes={scene_id: sorted(cues) for scene_id, cues in selection.excluded_scenes.items()},
                suppressed_scenes={scene_id: _round_float(compat) for scene_id, compat in selection.scene_compat.items() if 0.0 < compat < 1.0},
            ),
            timing=_timing_evaluation(decision.timing),
            disturbance=_disturbance_evaluation(decision.disturbance),
            decision=ActionDecisionDto(
                mode=schedule.mode_evaluation.mode,
                factual_playlist=_factual_playlist(schedule.mode_evaluation.factual_playlist),
                action=decision.action,
                executed=action.executed,
                error=action.error,
                active_scenes_before=decision.timing.active_scenes.ids(),
                active_scenes_after=schedule.target.ids(),
                candidate_scenes=decision.target.ids(),
                target_playlist=_playlist_or_none(action.target_playlist),
                selected_scene=action.selected_scene,
            ),
        ),
        act=ActSnapshotDto(scene_probabilities=_positive_ranking(selection.probabilities)),
    )


class ScheduleHistoryExporter:
    """Own writing the retained ticks and the current runtime diagnostic config to a file."""

    def __init__(
        self,
        store: ScheduleHistoryStore,
        data_dir: str,
        config_reader: ConfigReader,
        *,
        session_id: str | None = None,
    ) -> None:
        self._store = store
        self._data_dir = data_dir
        self._config_reader = config_reader
        self._session_id = session_id

    def export(self, *, now: datetime | None = None, version: str = VERSION) -> str:
        """Write all currently retained ticks to a compact timestamped JSON file.

        Raises:
            OSError: If the export directory or file cannot be written.
        """
        config = self._config_reader.get_config()
        exported_at = (now or datetime.now(UTC)).astimezone(UTC)
        document = ScheduleHistoryDocumentDto(
            version=version,
            session_id=self._session_id,
            exported_at=exported_at.isoformat(timespec="seconds"),
            config=config.diagnostic_summary() if config is not None else None,
            ticks=[map_tick_snapshot(trace) for trace in self._store.read_window()],
        )
        directory = Path(self._data_dir) / _EXPORT_DIRECTORY
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{_EXPORT_DIRECTORY}-{exported_at.strftime('%Y%m%dT%H%M%S.%fZ')}.json"
        path.write_text(
            json.dumps(document.model_dump(mode="json"), ensure_ascii=False, separators=(",", ":")) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        return str(path)
