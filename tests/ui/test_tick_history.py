from __future__ import annotations

import json
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from configurations.profile import Profile
from configurations.profile_store import ProfileStore
from configurations.runtime_models import WeatherPolicyConfig
from core.models.context import Context, SunTimesData, WeatherData, WindowData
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
from core.models.selection import ActivityDetails, ActivityEvaluation, ContextVariable, PolicyEvaluation, Selection, SemanticItem
from core.models.trace import TickTrace
from core.models.weather import WeatherType
from core.policies.weather import WeatherPolicy
from core.runtime.profile_manager import ProfileManager
from core.state.tick_history import TickHistoryStore
from ui.tick_history_export import TickHistoryExporter, redact_tick_history_payload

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


def _make_trace(
    *,
    tick_id: int = 1,
    paused: bool = False,
    mode: DecisionMode = DecisionMode.NORMAL,
    active_scene_before: str | None = None,
    matched_scene: str | None = None,
    target_playlist: str | None = None,
    selected_scene: str | None = None,
    executed: bool = False,
    action_kind: Action = Action.NOOP,
    disturbance: DisturbanceEvaluation | None = None,
    weather: WeatherData | None = None,
    sun_times: SunTimesData | None = None,
    policy_evaluations: list[PolicyEvaluation] | None = None,
) -> TickTrace:
    current_time = time.localtime(1714800000)
    best_scenes = Scenes([matched_scene]) if matched_scene else Scenes()
    return TickTrace(
        tick_id=tick_id,
        ts=1714800000.0 + tick_id,
        paused=paused,
        pause_until=1714803600.0 if paused else 0.0,
        schedule=ScheduleResult(
            context=Context(
                window=WindowData(process="chrome.exe", title="Code Review"),
                idle=12.5,
                cpu=27.25,
                fullscreen=False,
                weather=weather,
                sun_times=sun_times,
                time=current_time,
            ),
            selection=Selection(
                probabilities={matched_scene: 1} if matched_scene else {},
                salience={"work": 0.8, "rain": 0.4},
                reason="best_effort",
                policy_evaluations=policy_evaluations or [],
            ),
            mode_evaluation=ModeEvaluation(mode=mode),
            decision=Decision(
                action=action_kind,
                target=best_scenes,
                timing=TimingEvaluation(
                    active_scenes=Scenes([active_scene_before]) if active_scene_before else Scenes(),
                    distance=0.0,
                    reference_distance=0.25,
                    interval=900.0,
                    elapsed=0.0,
                    startup_remaining=0.0,
                ),
                disturbance=disturbance if disturbance is not None else DisturbanceEvaluation(),
            ),
            action=ActionResult(
                target_playlist=target_playlist,
                selected_scene=selected_scene,
                executed=executed,
            ),
        ),
    )


def profile_manager(tmp_path: Path) -> ProfileManager:
    ProfileStore(str(tmp_path)).commit(PROFILE)
    manager = ProfileManager(str(tmp_path))
    manager.load_initial_profile()
    return manager


def exported_ticks(tmp_path: Path, traces: list[TickTrace]) -> dict[str, Any]:
    store = TickHistoryStore()
    for trace in traces:
        store.update(trace)
    path = TickHistoryExporter(store, str(tmp_path), profile_manager(tmp_path)).export(version="1.2.3")
    return json.loads(Path(path).read_text(encoding="utf-8"))


@pytest.fixture
def exported(tmp_path: Path) -> dict[str, Any]:
    return exported_ticks(tmp_path, [rejected_manual_apply(), timed_pause()])


def test_export_writes_an_empty_window_without_a_profile(tmp_path: Path) -> None:
    path = TickHistoryExporter(TickHistoryStore(), str(tmp_path), ProfileManager(str(tmp_path))).export(version="1.2.3")

    assert json.loads(Path(path).read_text(encoding="utf-8")) == {"version": "1.2.3", "liveTickId": None, "ticks": [], "scenes": {}}


def test_export_ends_the_file_with_a_newline(tmp_path: Path) -> None:
    path = TickHistoryExporter(TickHistoryStore(), str(tmp_path), ProfileManager(str(tmp_path))).export()

    assert Path(path).read_text(encoding="utf-8").endswith("\n")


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


def test_export_writes_a_timestamped_file_under_the_data_directory(tmp_path: Path) -> None:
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

    exporter = TickHistoryExporter(store, str(tmp_path), ProfileManager(str(tmp_path)))

    path = exporter.export(now=datetime(2026, 9, 5, 1, 2, 3, 456789, tzinfo=UTC))

    assert path == str(tmp_path / "tick-history" / "tick-history-20260905T010203.456789Z.json")
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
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
    path = TickHistoryExporter(store, str(tmp_path), ProfileManager(str(tmp_path))).export()

    content = Path(path).read_text(encoding="utf-8")
    assert [private for private in (LOCAL_WE_CONFIG, WEATHER_SOURCE) if private in content] == []


def test_tick_history_projects_scene_identity_and_target_playlist(tmp_path: Path) -> None:
    tick = exported_ticks(
        tmp_path,
        [
            _make_trace(
                tick_id=1, active_scene_before="day_work", matched_scene="sunset", target_playlist="test_pl", executed=True, action_kind=Action.APPLY
            )
        ],
    )["ticks"][0]

    assert tick["summary"]["activeScenes"] == [{"id": "sunset"}]
    assert tick["summary"]["candidateScenes"] == [{"id": "sunset"}]
    assert tick["think"]["decision"]["activeScenes"] == [{"id": "day_work"}]
    assert tick["think"]["decision"]["targetScenes"] == [{"id": "sunset"}]
    assert tick["think"]["decision"]["targetPlaylist"] == {"name": "test_pl"}
    assert tick["act"]["sceneProbabilities"] == [{"scene": {"id": "sunset"}, "probability": 1}]


@pytest.mark.parametrize("sun_times", [None, SunTimesData(sunrise=1714800000, sunset=1714843200)])
def test_history_exposes_sun_times_independently_of_weather(tmp_path: Path, sun_times: SunTimesData | None) -> None:
    tick = exported_ticks(tmp_path, [_make_trace(sun_times=sun_times)])["ticks"][0]

    assert tick["sense"]["weather"] == {"available": False, "type": None, "lastSuccessAt": None}
    assert tick["sense"]["sunTimes"] == (
        {"available": False, "sunrise": None, "sunset": None}
        if sun_times is None
        else {"available": True, "sunrise": 1714800000, "sunset": 1714843200}
    )


@pytest.mark.parametrize(
    "weather_type, available, mapped",
    [(None, False, False), (WeatherType.CLEAR, True, True), (WeatherType.UNKNOWN, True, False)],
)
def test_history_preserves_weather_type_and_missing_state(tmp_path: Path, weather_type: WeatherType | None, available: bool, mapped: bool) -> None:
    weather = WeatherData(type=weather_type)
    evaluation = WeatherPolicy(WeatherPolicyConfig()).evaluate(Context(weather=weather))
    tick = exported_ticks(tmp_path, [_make_trace(weather=weather, policy_evaluations=[evaluation])])["ticks"][0]
    weather_type_value = weather_type.value if weather_type is not None else None

    assert tick["sense"]["weather"] == {"available": available, "type": weather_type_value, "lastSuccessAt": None}
    assert tick["think"]["policies"][0]["details"] == {"weatherType": weather_type_value, "available": available, "mapped": mapped}


@pytest.mark.parametrize("executed, expected_active", [(True, "winter-rain-snow"), (False, "previous-custom")])
def test_custom_scene_identity_survives_the_export(tmp_path: Path, executed: bool, expected_active: str) -> None:
    tick = exported_ticks(
        tmp_path,
        [
            _make_trace(
                mode=DecisionMode.MANUAL,
                active_scene_before="previous-custom",
                matched_scene="winter-rain-snow",
                target_playlist="WORK",
                selected_scene="winter-rain-snow",
                executed=executed,
                action_kind=Action.APPLY,
            )
        ],
    )["ticks"][0]

    assert tick["summary"]["activeScenes"] == [{"id": expected_active}]
    assert tick["think"]["decision"] == {
        "mode": "manual",
        "factualPlaylist": {"status": "unknown", "playlist": None, "issue": None},
        "action": "apply",
        "executed": executed,
        "error": None,
        "activeScenes": [{"id": "previous-custom"}],
        "targetScenes": [{"id": expected_active}],
        "candidateScenes": [{"id": "winter-rain-snow"}],
        "targetPlaylist": {"name": "WORK"},
        "selectedScene": {"id": "winter-rain-snow"},
    }


@pytest.mark.parametrize("mode, action", [(DecisionMode.NORMAL, Action.NOOP), (DecisionMode.PAUSE, Action.PAUSE)])
def test_unapplied_ticks_are_retained_in_history(tmp_path: Path, mode: DecisionMode, action: Action) -> None:
    tick = exported_ticks(
        tmp_path,
        [_make_trace(mode=mode, paused=mode == DecisionMode.PAUSE, active_scene_before="previous", matched_scene="candidate", action_kind=action)],
    )["ticks"][0]

    assert tick["summary"] == {
        "tickId": 1,
        "ts": 1714800001.0,
        "selectionReason": "best_effort",
        "activeScenes": [{"id": "previous"}],
        "candidateScenes": [{"id": "candidate"}],
        "action": action.value,
        "paused": mode == DecisionMode.PAUSE,
        "pauseUntil": 1714803600.0 if mode == DecisionMode.PAUSE else 0.0,
        "executed": False,
        "hasEvent": False,
    }
    assert tick["think"]["decision"]["mode"] == mode.value
