from __future__ import annotations

import time
from collections.abc import Mapping, Sequence
from typing import Any

from pydantic import BaseModel, ConfigDict

from core.models.context import SunTimesData, WeatherData
from core.models.scene import SceneCatalogEntry
from core.models.scheduling import (
    Action,
    Blocker,
    DecisionMode,
    DisturbanceEvaluation,
    FactualPlaylistState,
    FactualPlaylistStatus,
    TimingEvaluation,
)
from core.models.selection import ActivityEvaluation, PolicyEvaluation, SeasonEvaluation, TimeEvaluation, WeatherEvaluation
from core.models.trace import TickTrace
from core.models.weather import WeatherType


def _round_float(value: float | None, digits: int = 4) -> float | None:
    if value is None:
        return None
    return round(float(value), digits)


def _playlist_or_none(playlist: str | None) -> str | None:
    """Scheduler internals use empty string for "no playlist"; the export uses null."""
    if not playlist:
        return None
    return playlist


def _rounded_ranking(values: dict[str, float]) -> dict[str, float]:
    return {item: _round_float(value) for item, value in sorted(values.items(), key=lambda item: (-item[1], item[0]))}


class ExportDto(BaseModel):
    model_config = ConfigDict(extra="forbid")


class WindowSnapshotDto(ExportDto):
    process: str
    title: str


class IdleSnapshotDto(ExportDto):
    seconds: float


class CpuSnapshotDto(ExportDto):
    average_percent: float


class WeatherSnapshotDto(ExportDto):
    available: bool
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
    window_title: str
    process: str
    observation_counts: dict[str, int]


class TimeDetailsDto(ExportDto):
    hour: float
    virtual_hour: float | None
    day_start_hour: float | None
    night_start_hour: float | None
    peaks: dict[str, float]


class SeasonDetailsDto(ExportDto):
    day_of_year: int
    peaks: dict[str, int]


class WeatherDetailsDto(ExportDto):
    weather_type: WeatherType | None
    available: bool
    mapped: bool


class BaseEvaluationDto(ExportDto):
    policy_id: str
    salience: dict[str, float]


class ActivityEvaluationDto(BaseEvaluationDto):
    details: ActivityDetailsDto


class TimeEvaluationDto(BaseEvaluationDto):
    details: TimeDetailsDto


class SeasonEvaluationDto(BaseEvaluationDto):
    details: SeasonDetailsDto


class WeatherEvaluationDto(BaseEvaluationDto):
    details: WeatherDetailsDto


EvaluationDto = ActivityEvaluationDto | TimeEvaluationDto | SeasonEvaluationDto | WeatherEvaluationDto


class DisturbanceEvaluationDto(ExportDto):
    allowed: bool
    blocked_by: list[Blocker]
    idle_seconds: float
    idle_threshold: float
    cpu_percent: float
    cpu_threshold: float | None
    fullscreen: bool


class TimingEvaluationDto(ExportDto):
    ready: bool
    distance: float | None
    reference_distance: float
    interval: float | None
    elapsed: float
    startup_remaining: float
    remaining: float | None


class ControllerDto(ExportDto):
    timing: TimingEvaluationDto
    disturbance: DisturbanceEvaluationDto


class FactualPlaylistDto(ExportDto):
    status: FactualPlaylistStatus
    playlist: str | None
    issue: str | None


class ActionDecisionDto(ExportDto):
    mode: DecisionMode
    factual_playlist: FactualPlaylistDto
    action: Action
    executed: bool
    error: str | None
    active_scenes: list[str]
    target_scenes: list[str]
    candidate_scenes: list[str]
    target_playlist: str | None
    selected_scene: str | None


class SelectionExplanationDto(ExportDto):
    reason: str
    selected_tier: int | None
    sources: list[str]
    variable_budgets: dict[str, float]
    excluded_scenes: dict[str, list[str]]


class SenseSnapshotDto(ExportDto):
    window: WindowSnapshotDto
    idle: IdleSnapshotDto
    cpu: CpuSnapshotDto
    fullscreen: bool
    weather: WeatherSnapshotDto
    sun_times: SunTimesSnapshotDto
    clock: ClockSnapshotDto


class ThinkSnapshotDto(ExportDto):
    salience: dict[str, float]
    selection: SelectionExplanationDto
    policies: list[EvaluationDto]
    controller: ControllerDto
    decision: ActionDecisionDto


class ActSnapshotDto(ExportDto):
    scene_probabilities: dict[str, float]


class TickSummaryDto(ExportDto):
    tick_id: int
    ts: float
    selection_reason: str
    active_scenes: list[str]
    candidate_scenes: list[str]
    action: Action
    paused: bool
    pause_until: float
    executed: bool
    has_event: bool


class TickSnapshotDto(ExportDto):
    summary: TickSummaryDto
    sense: SenseSnapshotDto
    think: ThinkSnapshotDto
    act: ActSnapshotDto


class TickHistoryDocumentDto(ExportDto):
    version: str
    ticks: list[TickSnapshotDto]
    scenes: dict[str, SceneCatalogEntry]


def _factual_playlist(state: FactualPlaylistState) -> FactualPlaylistDto:
    return FactualPlaylistDto(status=state.status, playlist=_playlist_or_none(state.playlist), issue=state.issue)


def _weather_snapshot(weather: WeatherData | None) -> WeatherSnapshotDto:
    if weather is None:
        return WeatherSnapshotDto(
            available=False,
            type=None,
            last_success_at=None,
        )
    return WeatherSnapshotDto(
        available=weather.type is not None,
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


def _policy_base_dto(policy: PolicyEvaluation) -> BaseEvaluationDto:
    return BaseEvaluationDto(policy_id=policy.policy_id, salience=_rounded_ranking(policy.salience))


def _policy_snapshot(policy: PolicyEvaluation) -> EvaluationDto:
    base_dto = _policy_base_dto(policy)
    base_kwargs = base_dto.model_dump()
    if isinstance(policy, ActivityEvaluation):
        return ActivityEvaluationDto(
            **base_kwargs,
            details=ActivityDetailsDto(
                match_source=policy.details.match_source,
                matched_rule=policy.details.matched_rule,
                matched_tag=policy.details.matched_tag,
                window_title=policy.details.window_title,
                process=policy.details.process,
                observation_counts=policy.details.observation_counts,
            ),
        )
    if isinstance(policy, TimeEvaluation):
        return TimeEvaluationDto(
            **base_kwargs,
            details=TimeDetailsDto(
                hour=_round_float(policy.details.hour),
                virtual_hour=_round_float(policy.details.virtual_hour),
                day_start_hour=_round_float(policy.details.day_start_hour),
                night_start_hour=_round_float(policy.details.night_start_hour),
                peaks={key: _round_float(value) for key, value in sorted(policy.details.peaks.items())},
            ),
        )
    if isinstance(policy, SeasonEvaluation):
        return SeasonEvaluationDto(
            **base_kwargs,
            details=SeasonDetailsDto(
                day_of_year=policy.details.day_of_year,
                peaks=dict(sorted(policy.details.peaks.items())),
            ),
        )
    if isinstance(policy, WeatherEvaluation):
        return WeatherEvaluationDto(
            **base_kwargs,
            details=WeatherDetailsDto(
                weather_type=policy.details.weather_type,
                available=policy.details.available,
                mapped=policy.details.mapped,
            ),
        )
    raise TypeError(f"Unsupported policy evaluation type: {type(policy)!r}")


def _disturbance_evaluation(
    evaluation: DisturbanceEvaluation,
) -> DisturbanceEvaluationDto:
    return DisturbanceEvaluationDto(
        allowed=evaluation.allowed,
        blocked_by=list(evaluation.blocked_by),
        idle_seconds=_round_float(evaluation.idle_seconds),
        idle_threshold=_round_float(evaluation.idle_threshold),
        cpu_percent=_round_float(evaluation.cpu_percent),
        cpu_threshold=_round_float(evaluation.cpu_threshold),
        fullscreen=evaluation.fullscreen,
    )


def _timing_evaluation(evaluation: TimingEvaluation) -> TimingEvaluationDto:
    return TimingEvaluationDto(
        ready=evaluation.ready,
        distance=_round_float(evaluation.distance),
        reference_distance=_round_float(evaluation.reference_distance),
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
    target_scene_ids = schedule.target.ids()
    has_event = decision.action == Action.APPLY

    return TickSnapshotDto(
        summary=TickSummaryDto(
            tick_id=trace.tick_id,
            ts=trace.ts,
            selection_reason=selection.reason,
            active_scenes=target_scene_ids,
            candidate_scenes=selection.scenes.ids(),
            action=decision.action,
            paused=trace.paused,
            pause_until=trace.pause_until,
            executed=action.executed,
            has_event=has_event,
        ),
        sense=SenseSnapshotDto(
            window=WindowSnapshotDto(
                process=context.window.process or "",
                title=context.window.title or "",
            ),
            idle=IdleSnapshotDto(seconds=_round_float(context.idle)),
            cpu=CpuSnapshotDto(average_percent=_round_float(context.cpu)),
            fullscreen=context.fullscreen,
            weather=_weather_snapshot(context.weather),
            sun_times=_sun_times_snapshot(context.sun_times),
            clock=_clock_snapshot(context.time),
        ),
        think=ThinkSnapshotDto(
            salience=_rounded_ranking(selection.salience),
            selection=SelectionExplanationDto(
                reason=selection.reason,
                selected_tier=selection.selected_tier,
                sources=selection.sources,
                variable_budgets={variable: _round_float(budget) for variable, budget in selection.variable_budgets.items()},
                excluded_scenes={scene_id: sorted(items) for scene_id, items in selection.excluded_scenes.items()},
            ),
            policies=[_policy_snapshot(policy) for policy in selection.policy_evaluations],
            controller=ControllerDto(
                timing=_timing_evaluation(decision.timing),
                disturbance=_disturbance_evaluation(decision.disturbance),
            ),
            decision=ActionDecisionDto(
                mode=schedule.mode_evaluation.mode,
                factual_playlist=_factual_playlist(schedule.mode_evaluation.factual_playlist),
                action=decision.action,
                executed=action.executed,
                error=action.error,
                active_scenes=decision.timing.active_scenes.ids(),
                target_scenes=target_scene_ids,
                candidate_scenes=decision.target.ids(),
                target_playlist=_playlist_or_none(action.target_playlist),
                selected_scene=action.selected_scene,
            ),
        ),
        act=ActSnapshotDto(scene_probabilities=_rounded_ranking(selection.probabilities)),
    )


def build_tick_history_document(
    traces: Sequence[TickTrace],
    *,
    version: str,
    scenes: Mapping[str, SceneCatalogEntry],
) -> dict[str, Any]:
    document = TickHistoryDocumentDto(
        version=version,
        ticks=[map_tick_snapshot(trace) for trace in traces],
        scenes=scenes,
    )
    return document.model_dump(mode="json")
