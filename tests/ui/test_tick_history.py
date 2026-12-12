from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from configurations.profile import Profile
from core.models.context import Context, SunTimesData, WeatherData
from core.models.scene import Scenes
from core.models.scheduling import (
    Action,
    ActionResult,
    Decision,
    DecisionMode,
    DisturbanceEvaluation,
    FactualPlaylistState,
    FactualPlaylistStatus,
    ModeEvaluation,
    ScheduleResult,
    TimingEvaluation,
)
from core.models.selection import ActivityDetails, ActivityEvaluation, ContextVariable, Selection, SemanticItem
from core.models.trace import TickTrace
from core.models.weather import WeatherType
from core.state.tick_history import TickHistoryStore, TickHistoryWindow
from ui.tick_history import map_scene_catalog
from ui.tick_history_export import (
    TickHistoryJsonFormatter,
    export_tick_history,
    redact_tick_history_payload,
)

LOCAL_WE_CONFIG = "C:/Users/Someone/AppData/Roaming/Wallpaper Engine/config.json"
WEATHER_SOURCE = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"

PROFILE = Profile.model_validate(
    {
        "wallpaper_engine_path": "C:/fixture/wallpaper64.exe",
        "weather": {"location": {"latitude": 31.23, "longitude": 121.47}},
        "scenes": {
            "day_work": {"name": "日间工作", "associations": {"time": ["day"], "activity": ["work"]}, "playlist": "WORK"},
            "rain": {"name": "雨天", "associations": {"weather": ["snow", "rain"]}, "playlist": "RAIN"},
        },
    }
)


def idle_timing() -> TimingEvaluation:
    return TimingEvaluation(
        active_scenes=Scenes(["focus"]),
        distance=None,
        reference_distance=0.0,
        interval=None,
        elapsed=0.0,
        startup_remaining=0.0,
    )


def rejected_manual_apply() -> TickTrace:
    return TickTrace(
        tick_id=1,
        ts=1714800001.0,
        paused=False,
        pause_until=0.0,
        schedule=ScheduleResult(
            context=Context(weather=WeatherData(type=WeatherType.RAIN, last_success_at=1714790000.0, source_fingerprint=WEATHER_SOURCE)),
            selection=Selection(
                probabilities={"rain": 0.75, "day_work": 0.25},
                salience={SemanticItem.RAIN: 2.43816, SemanticItem.WORK: 0.9},
                reason="preference",
                selected_tier=1,
                sources=[ContextVariable.WEATHER, ContextVariable.ACTIVITY],
                variable_budgets={ContextVariable.WEATHER: 0.74996, ContextVariable.ACTIVITY: 0.25004},
                policy_evaluations=[
                    ActivityEvaluation(
                        policy_id="activity",
                        salience={SemanticItem.WORK: 0.9, SemanticItem.LEISURE: 0.0},
                        details=ActivityDetails(
                            match_source="process",
                            matched_rule="code",
                            matched_tag="work",
                            process="code.exe",
                            observation_counts={"work": 400, "other": 200},
                        ),
                    )
                ],
            ),
            mode_evaluation=ModeEvaluation(
                mode=DecisionMode.MANUAL,
                factual_playlist=FactualPlaylistState(status=FactualPlaylistStatus.PLAYLIST, playlist="Focus", source=LOCAL_WE_CONFIG),
            ),
            decision=Decision(
                action=Action.APPLY,
                target=Scenes(["rain", "day_work"]),
                timing=idle_timing(),
                disturbance=DisturbanceEvaluation(),
                probabilities={"rain": 0.75, "day_work": 0.25},
            ),
            action=ActionResult(target_playlist="Rain", selected_scene="rain", executed=False, error="playlist_not_found"),
        ),
    )


def timed_pause() -> TickTrace:
    return TickTrace(
        tick_id=2,
        ts=1714800002.0,
        paused=True,
        pause_until=1714803600.0,
        schedule=ScheduleResult(
            context=Context(),
            selection=Selection(probabilities={}, salience={}, reason="no_safe_scenes"),
            mode_evaluation=ModeEvaluation(mode=DecisionMode.PAUSE),
            decision=Decision(action=Action.PAUSE, target=Scenes(), timing=idle_timing(), disturbance=DisturbanceEvaluation()),
            action=ActionResult(),
        ),
    )


@pytest.fixture
def exported(tmp_path: Path) -> dict[str, Any]:
    store = TickHistoryStore()
    store.update(rejected_manual_apply())
    store.update(timed_pause())
    path = export_tick_history(
        store,
        str(tmp_path),
        now=datetime(2026, 9, 5, 1, 2, 3, tzinfo=UTC),
        version="1.2.3",
        scenes=map_scene_catalog(PROFILE),
    )
    return json.loads(Path(path).read_text(encoding="utf-8"))


def test_tick_history_json_formatter_uses_tick_window_contract() -> None:
    content = TickHistoryJsonFormatter.format(TickHistoryWindow(live_tick_id=None, traces=()), version="1.2.3")

    assert json.loads(content) == {"version": "1.2.3", "liveTickId": None, "ticks": [], "scenes": {}}
    assert content.endswith("\n")


def test_tick_history_export_redacts_only_credentials_and_location() -> None:
    payload = {
        "apiKey": "secret",
        "location": {"name": "上海", "latitude": 31.2, "longitude": 121.5},
        "window": {"process": "code.exe", "title": "Private project"},
        "playlist": {"name": "Night"},
    }

    assert redact_tick_history_payload(payload) == {
        "apiKey": "[REDACTED]",
        "location": "[REDACTED]",
        "window": {"process": "code.exe", "title": "Private project"},
        "playlist": {"name": "Night"},
    }


def test_export_tick_history_writes_timestamped_json(tmp_path: Path) -> None:
    store = TickHistoryStore()
    store.update(
        TickTrace(
            tick_id=7,
            ts=1.0,
            paused=False,
            pause_until=0.0,
            schedule=ScheduleResult(
                context=Context(sun_times=SunTimesData(sunrise=1714800000, sunset=1714843200)),
                selection=Selection(probabilities={}, salience={}, reason="no_safe_scenes"),
                mode_evaluation=ModeEvaluation(mode=DecisionMode.NORMAL),
                decision=Decision(
                    action=Action.NOOP,
                    target=Scenes(),
                    timing=TimingEvaluation(
                        active_scenes=Scenes(),
                        distance=None,
                        reference_distance=0.25,
                        interval=None,
                        elapsed=0.0,
                        startup_remaining=0.0,
                    ),
                    disturbance=DisturbanceEvaluation(),
                ),
                action=ActionResult(),
            ),
        )
    )

    path = export_tick_history(
        store,
        str(tmp_path),
        now=datetime(2026, 9, 5, 1, 2, 3, 456789, tzinfo=UTC),
    )

    assert path == str(tmp_path / "tick-history-20260905T010203.456789Z.json")
    payload = json.loads((tmp_path / "tick-history-20260905T010203.456789Z.json").read_text(encoding="utf-8"))
    assert payload["liveTickId"] == 7
    assert payload["ticks"][0]["summary"]["tickId"] == 7
    assert payload["ticks"][0]["think"]["decision"]["mode"] == "normal"
    assert payload["ticks"][0]["sense"]["sunTimes"] == {"available": True, "sunrise": 1714800000, "sunset": 1714843200}
    assert payload["ticks"][0]["sense"]["weather"] == {"available": False, "type": None, "lastSuccessAt": None}


def test_export_names_its_version_and_scene_catalog(exported: dict[str, Any]) -> None:
    assert (exported["version"], exported["scenes"]) == (
        "1.2.3",
        {
            "day_work": {"name": "日间工作", "playlist": "WORK", "associations": {"time": ["day"], "activity": ["work"]}},
            "rain": {"name": "雨天", "playlist": "RAIN", "associations": {"weather": ["rain", "snow"]}},
        },
    )


def test_export_records_the_decision_and_why_it_failed(exported: dict[str, Any]) -> None:
    assert exported["ticks"][0]["think"]["decision"] == {
        "mode": "manual",
        "factualPlaylist": {"status": "playlist", "playlist": "Focus", "issue": None},
        "action": "apply",
        "executed": False,
        "error": "playlist_not_found",
        "activeScenes": [{"id": "focus"}],
        "targetScenes": [{"id": "focus"}],
        "candidateScenes": [{"id": "rain"}, {"id": "day_work"}],
        "targetPlaylist": {"name": "Rain"},
        "selectedScene": {"id": "rain"},
    }


def test_export_shows_how_the_selection_chance_was_shared_between_variables(exported: dict[str, Any]) -> None:
    assert exported["ticks"][0]["think"]["selection"] == {
        "reason": "preference",
        "selectedTier": 1,
        "sources": ["weather", "activity"],
        "variableBudgets": {"weather": 0.75, "activity": 0.25},
        "excludedScenes": {},
    }


def test_export_shows_how_the_activity_window_was_filled(exported: dict[str, Any]) -> None:
    assert exported["ticks"][0]["think"]["policies"][0]["details"]["observationCounts"] == {"work": 400, "other": 200}


def test_export_shows_when_weather_last_updated(exported: dict[str, Any]) -> None:
    assert exported["ticks"][0]["sense"]["weather"] == {"available": True, "type": "rain", "lastSuccessAt": 1714790000.0}


def test_export_shows_when_a_timed_pause_ends(exported: dict[str, Any]) -> None:
    assert exported["ticks"][1]["summary"]["pauseUntil"] == 1714803600.0


def test_export_keeps_the_local_we_config_path_and_the_weather_source_out_of_the_file(tmp_path: Path) -> None:
    store = TickHistoryStore()
    store.update(rejected_manual_apply())
    path = export_tick_history(store, str(tmp_path))

    content = Path(path).read_text(encoding="utf-8")
    assert [private for private in (LOCAL_WE_CONFIG, WEATHER_SOURCE) if private in content] == []
