from __future__ import annotations

import json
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
from core.models.selection import ContextVariable, Selection, SemanticItem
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
    "salience": {"rain": 2.4382, "clear": -1, "work": 0.9},
    "probabilities": {"rain": 0.75, "sunny": 0.0, "day_work": 0.25},
    "selection": {
        "reason": "preference",
        "selected_tier": 1,
        "sources": ["weather", "activity"],
        "variable_budgets": {"weather": 0.75, "activity": 0.25},
        "excluded_scenes": {"sunny": ["clear"]},
    },
    "timing": {"distance": 0.6789, "reference_distance": 0.125, "interval": 3.4568, "elapsed": 12.3457},
    "disturbance": {"blocked_by": ["fullscreen", "cpu"], "idle_seconds": 12.3457, "cpu_percent": 91.2346, "fullscreen": True},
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
                salience={SemanticItem.RAIN: 2.43816, SemanticItem.CLEAR: -1.0, SemanticItem.WORK: 0.9},
                reason="preference",
                selected_tier=1,
                sources=[ContextVariable.WEATHER, ContextVariable.ACTIVITY],
                variable_budgets={ContextVariable.WEATHER: 0.75, ContextVariable.ACTIVITY: 0.25},
                excluded_scenes={"sunny": frozenset({SemanticItem.CLEAR})},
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
