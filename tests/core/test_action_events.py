from __future__ import annotations

import json
import logging
from dataclasses import replace
from pathlib import Path

import pytest

from app.event_logger import JsonlEventLogger
from core.models.context import Context, WeatherData
from core.models.scene import Scenes
from core.models.scheduling import (
    Action,
    ActionResult,
    Blocker,
    Decision,
    DecisionMode,
    DisturbanceEvaluation,
    FactualPlaylistState,
    FactualPlaylistStatus,
    ModeEvaluation,
    ScheduleResult,
    TimingEvaluation,
)
from core.models.selection import Activity, Dimension, DimensionEvaluation, Selection, Signal, Weather
from core.models.trace import TickTrace
from core.models.weather import WeatherType
from core.state.action_events import ActionEventWriter

LOCAL_WE_CONFIG = "C:/Users/Someone/AppData/Roaming/Wallpaper Engine/config.json"
WEATHER_SOURCE = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"

APPLIED_DETAILS = {
    "tick_id": 1,
    "mode": "manual",
    "active_scenes": ["focus"],
    "candidate_scenes": ["rain", "day_work"],
    "selected_scene": "rain",
    "target_playlist": "Rain",
    "signals": {
        "weather": {"rain": {"fit": 1.0, "claim": 1.0}, "clear": {"fit": -1.0, "claim": 0.0}},
        "activity": {"work": {"fit": 0.9, "claim": 0.9}},
    },
    "probabilities": {"rain": 0.75, "sunny": 0.0, "day_work": 0.25},
    "selection": {
        "reason": "cascade",
        "dimension_budgets": {"weather": 0.75, "activity": 0.25},
        "evergreen_budget": 0.0,
        "excluded_scenes": {"sunny": ["clear"]},
        "suppressed_scenes": {"day_work": 0.75},
    },
    "timing": {"distance": 0.6789, "reference_distance": 0.125, "interval": 3.4568, "elapsed": 12.3457},
    "disturbance": {
        "blocked_by": ["fullscreen", "cpu"],
        "idle_seconds": 12.3457,
        "cpu_percent": 91.2346,
        "fullscreen": True,
        "deferral": {"ticks": 0, "by_blocker": {}, "timeline": [], "truncated": False},
    },
    "weather": {"available": True, "type": "rain", "last_success_at": 1714790000.0},
    "factual_playlist": {
        "status": "playlist",
        "playlists": ["Focus"],
        "layout": 0,
        "display_count": 1,
        "issue": None,
    },
}


def manual_apply(tick_id: int, *, executed: bool, error: str | None = None) -> TickTrace:
    return TickTrace(
        tick_id=tick_id,
        ts=1714800001.0,
        paused=False,
        pause_until=0.0,
        schedule=ScheduleResult(
            context=Context(weather=WeatherData(type=WeatherType.RAIN, last_success_at=1714790000.0, source_fingerprint=WEATHER_SOURCE)),
            selection=Selection(
                probabilities={"rain": 0.75, "sunny": 0.0, "day_work": 0.25},
                evaluations={
                    Dimension.WEATHER: DimensionEvaluation(
                        dimension=Dimension.WEATHER,
                        signals={
                            Weather.RAIN: Signal(fit=1.0, claim=1.0),
                            Weather.CLEAR: Signal(fit=-1.0, claim=0.0),
                        },
                    ),
                    Dimension.ACTIVITY: DimensionEvaluation(
                        dimension=Dimension.ACTIVITY,
                        signals={Activity.WORK: Signal(fit=0.9, claim=0.9)},
                    ),
                },
                reason="cascade",
                dimension_budgets={Dimension.WEATHER: 0.75, Dimension.ACTIVITY: 0.25},
                excluded_scenes={"sunny": frozenset({Weather.CLEAR})},
                scene_compat={"rain": 1.0, "sunny": 0.0, "day_work": 0.75},
            ),
            mode_evaluation=ModeEvaluation(
                mode=DecisionMode.MANUAL,
                factual_playlist=FactualPlaylistState(
                    status=FactualPlaylistStatus.PLAYLIST,
                    playlists=("Focus",),
                    layout=0,
                    display_count=1,
                    source=LOCAL_WE_CONFIG,
                ),
            ),
            decision=Decision(
                action=Action.APPLY,
                target=Scenes(["rain", "day_work"]),
                timing=TimingEvaluation(
                    active_scenes=Scenes(["focus"]),
                    distance=0.67891,
                    reference_distance=0.125,
                    interval=3.45678,
                    elapsed=12.34567,
                    startup_remaining=0.0,
                ),
                disturbance=DisturbanceEvaluation(
                    blocked_by=[Blocker.FULLSCREEN, Blocker.CPU],
                    idle_seconds=12.34567,
                    idle_threshold=60.0,
                    cpu_percent=91.23456,
                    cpu_threshold=85.0,
                    fullscreen=True,
                ),
                probabilities={"rain": 0.75, "sunny": 0.0, "day_work": 0.25},
            ),
            action=ActionResult(target_playlist="Rain", selected_scene="rain", executed=executed, error=error),
        ),
    )


def event_log(tmp_path: Path, traces: list[TickTrace]) -> str:
    writer = ActionEventWriter(JsonlEventLogger(str(tmp_path)))
    for trace in traces:
        writer.on_tick(trace)
    return next(tmp_path.glob("events-*.jsonl")).read_text(encoding="utf-8")


def test_action_event_records_the_tick_that_triggered_it(tmp_path: Path) -> None:
    (record,) = [json.loads(line) for line in event_log(tmp_path, [manual_apply(tick_id=1, executed=True)]).splitlines()]

    assert (record["type"], record["data"]) == ("scenes_applied", APPLIED_DETAILS)


def test_failed_action_event_records_the_same_tick_details_and_why_it_failed(tmp_path: Path) -> None:
    applied, failed = [
        json.loads(line)
        for line in event_log(
            tmp_path,
            [manual_apply(tick_id=1, executed=True), manual_apply(tick_id=2, executed=False, error="playlist_not_found")],
        ).splitlines()
    ]

    assert (failed["type"], failed["data"]) == ("actuation_failed", {**applied["data"], "tick_id": 2, "error": "playlist_not_found"})


@pytest.mark.parametrize("action", [Action.NOOP, Action.PAUSE])
def test_ticks_without_an_application_write_no_action_event(tmp_path: Path, action: Action) -> None:
    attempted = manual_apply(tick_id=1, executed=False)
    unapplied = replace(
        attempted,
        schedule=replace(attempted.schedule, decision=replace(attempted.schedule.decision, action=action), action=ActionResult()),
    )
    ActionEventWriter(JsonlEventLogger(str(tmp_path))).on_tick(unapplied)

    assert next(tmp_path.glob("events-*.jsonl"), None) is None


def test_action_events_keep_the_local_we_config_path_and_the_weather_source_out_of_the_log(tmp_path: Path) -> None:
    log = event_log(tmp_path, [manual_apply(tick_id=1, executed=False, error="playlist_not_found")])

    assert [private for private in (LOCAL_WE_CONFIG, WEATHER_SOURCE) if private in log] == []


def test_action_event_includes_conflicting_playlists_for_ambiguous_probe(tmp_path: Path) -> None:
    base = manual_apply(tick_id=1, executed=True)
    ambiguous = replace(
        base,
        schedule=replace(
            base.schedule,
            mode_evaluation=ModeEvaluation(
                mode=DecisionMode.MANUAL,
                factual_playlist=FactualPlaylistState(
                    status=FactualPlaylistStatus.AMBIGUOUS,
                    playlists=("Focus", "Rain"),
                    layout=0,
                    display_count=2,
                    source=LOCAL_WE_CONFIG,
                    issue="multiple_wallpaper_playlists",
                ),
            ),
        ),
    )
    (record,) = [json.loads(line) for line in event_log(tmp_path, [ambiguous]).splitlines()]

    assert record["data"]["factual_playlist"] == {
        "status": "ambiguous",
        "playlists": ["Focus", "Rain"],
        "layout": 0,
        "display_count": 2,
        "issue": "multiple_wallpaper_playlists",
    }


def test_action_event_records_deferral_timeline_and_resets_after_execution(tmp_path: Path) -> None:
    writer = ActionEventWriter(JsonlEventLogger(str(tmp_path)))

    def deferred_noop(tick_id: int, blockers: list[Blocker]) -> TickTrace:
        base = manual_apply(tick_id=tick_id, executed=False)
        return replace(
            base,
            schedule=replace(
                base.schedule,
                mode_evaluation=ModeEvaluation(mode=DecisionMode.NORMAL),
                decision=replace(
                    base.schedule.decision,
                    action=Action.NOOP,
                    disturbance=DisturbanceEvaluation(blocked_by=blockers),
                ),
                action=ActionResult(),
            ),
        )

    writer.on_tick(deferred_noop(1, [Blocker.FULLSCREEN]))
    writer.on_tick(deferred_noop(2, [Blocker.FULLSCREEN]))
    writer.on_tick(deferred_noop(3, [Blocker.IDLE]))
    writer.on_tick(manual_apply(tick_id=4, executed=True))
    writer.on_tick(manual_apply(tick_id=5, executed=True))

    first, second = [json.loads(line) for line in next(tmp_path.glob("events-*.jsonl")).read_text(encoding="utf-8").splitlines()]
    assert first["data"]["disturbance"]["deferral"] == {
        "ticks": 3,
        "by_blocker": {"fullscreen": 2, "idle": 1},
        "timeline": [
            {"blocked_by": ["fullscreen"], "ticks": 2},
            {"blocked_by": ["idle"], "ticks": 1},
        ],
        "truncated": False,
    }
    assert second["data"]["disturbance"]["deferral"] == {"ticks": 0, "by_blocker": {}, "timeline": [], "truncated": False}


def test_action_log_formats_readable_positive_probabilities_only(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="Tunalo.Actions")
    names = {"rain": "雨天", "day_work": "日间工作", "sunny": "晴天"}
    writer = ActionEventWriter(JsonlEventLogger(str(tmp_path)), scene_name_resolver=names.get)

    writer.on_tick(manual_apply(tick_id=1, executed=True))

    message = next(record.getMessage() for record in caplog.records if record.name == "Tunalo.Actions")
    assert "selected_scene='雨天'" in message
    assert "probabilities={'雨天': 0.75, '日间工作': 0.25}" in message
    assert "晴天" not in message
    assert "sunny" not in message


def test_action_event_and_log_record_evergreen_budget_and_resolved_playlist_name(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="Tunalo.Actions")
    base = manual_apply(tick_id=1, executed=True)
    evergreen_trace = replace(
        base,
        schedule=replace(
            base.schedule,
            selection=Selection(
                probabilities={"ev_frieren": 1.0},
                reason="evergreen_only",
                evergreen_budget=1.0,
            ),
            decision=replace(
                base.schedule.decision,
                target=Scenes(["ev_frieren"]),
                probabilities={"ev_frieren": 1.0},
            ),
            action=ActionResult(target_playlist="FRIEREN", selected_scene="ev_frieren", executed=True),
        ),
    )
    writer = ActionEventWriter(JsonlEventLogger(str(tmp_path)), scene_name_resolver={"ev_frieren": "FRIEREN"}.get)
    writer.on_tick(evergreen_trace)

    (record,) = [json.loads(line) for line in next(tmp_path.glob("events-*.jsonl")).read_text(encoding="utf-8").splitlines()]
    assert record["data"]["selection"]["reason"] == "evergreen_only"
    assert record["data"]["selection"]["evergreen_budget"] == 1.0
    message = next(entry.getMessage() for entry in caplog.records if entry.name == "Tunalo.Actions")
    assert "selected_scene='FRIEREN'" in message
    assert "probabilities={'FRIEREN': 1.0}" in message
