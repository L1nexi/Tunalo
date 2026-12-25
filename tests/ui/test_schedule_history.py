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
from core.state.schedule_history import ScheduleHistoryStore
from ui.schedule_history import ScheduleHistoryExporter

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
                probabilities={"day_work": 0.25, "rain": 0.75},
                salience={SemanticItem.WORK: 0.9, SemanticItem.RAIN: 2.43816},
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
    factual_playlist: FactualPlaylistState | None = None,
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
            mode_evaluation=(
                ModeEvaluation(mode=mode, factual_playlist=factual_playlist) if factual_playlist is not None else ModeEvaluation(mode=mode)
            ),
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
    store = ScheduleHistoryStore()
    for trace in traces:
        store.update(trace)
    path = ScheduleHistoryExporter(store, str(tmp_path), profile_manager(tmp_path)).export(version="1.2.3")
    return json.loads(Path(path).read_text(encoding="utf-8"))


@pytest.fixture
def exported(tmp_path: Path) -> dict[str, Any]:
    return exported_ticks(tmp_path, [rejected_manual_apply(), timed_pause()])


def test_export_writes_an_empty_window_without_a_profile(tmp_path: Path) -> None:
    path = ScheduleHistoryExporter(ScheduleHistoryStore(), str(tmp_path), ProfileManager(str(tmp_path))).export(version="1.2.3")

    assert json.loads(Path(path).read_text(encoding="utf-8")) == {"version": "1.2.3", "ticks": [], "scenes": {}}


def test_export_ends_the_file_with_a_newline(tmp_path: Path) -> None:
    path = ScheduleHistoryExporter(ScheduleHistoryStore(), str(tmp_path), ProfileManager(str(tmp_path))).export()

    assert Path(path).read_text(encoding="utf-8").endswith("\n")


def test_export_writes_a_timestamped_file_under_the_data_directory(tmp_path: Path) -> None:
    store = ScheduleHistoryStore()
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
    exporter = ScheduleHistoryExporter(store, str(tmp_path), ProfileManager(str(tmp_path)))

    path = exporter.export(now=datetime(2026, 9, 5, 1, 2, 3, 456789, tzinfo=UTC))

    assert path == str(tmp_path / "schedule-history" / "schedule-history-20260905T010203.456789Z.json")
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    assert payload["ticks"][0]["summary"]["tick_id"] == 7
    assert payload["ticks"][0]["think"]["decision"]["mode"] == "normal"
    assert payload["ticks"][0]["sense"]["sun_times"] == {"available": True, "sunrise": 1714800000, "sunset": 1714843200}
    assert payload["ticks"][0]["sense"]["weather"] == {"available": False, "type": None, "last_success_at": None}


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
        "factual_playlist": {
            "status": "playlist",
            "playlists": ["Focus"],
            "layout": 0,
            "display_count": 1,
            "issue": None,
        },
        "action": "apply",
        "executed": False,
        "error": "playlist_not_found",
        "active_scenes": ["focus"],
        "target_scenes": ["focus"],
        "candidate_scenes": ["rain", "day_work"],
        "target_playlist": "Rain",
        "selected_scene": "rain",
    }


def test_export_ranks_salience_and_scene_probabilities_from_largest_to_smallest(exported: dict[str, Any]) -> None:
    tick = exported["ticks"][0]

    assert (list(tick["think"]["salience"].items()), list(tick["act"]["scene_probabilities"].items())) == (
        [("rain", 2.4382), ("work", 0.9)],
        [("rain", 0.75), ("day_work", 0.25)],
    )


def test_export_shows_how_the_selection_chance_was_shared_between_variables(exported: dict[str, Any]) -> None:
    assert exported["ticks"][0]["think"]["selection"] == {
        "reason": "preference",
        "selected_tier": 1,
        "sources": ["weather", "activity"],
        "variable_budgets": {"weather": 0.75, "activity": 0.25},
        "excluded_scenes": {},
    }


def test_export_shows_how_the_activity_window_was_filled(exported: dict[str, Any]) -> None:
    assert exported["ticks"][0]["think"]["policies"][0]["details"]["observation_counts"] == {"work": 400, "other": 200}


def test_export_shows_when_weather_last_updated(exported: dict[str, Any]) -> None:
    assert exported["ticks"][0]["sense"]["weather"] == {"available": True, "type": "rain", "last_success_at": 1714790000.0}


def test_export_shows_when_a_timed_pause_ends(exported: dict[str, Any]) -> None:
    assert exported["ticks"][1]["summary"]["pause_until"] == 1714803600.0


def test_export_keeps_local_paths_the_location_and_the_weather_source_out_of_the_file(tmp_path: Path) -> None:
    store = ScheduleHistoryStore()
    store.update(rejected_manual_apply())
    path = ScheduleHistoryExporter(store, str(tmp_path), profile_manager(tmp_path)).export()

    content = Path(path).read_text(encoding="utf-8")
    assert [private for private in (LOCAL_WE_CONFIG, "C:/fixture/wallpaper64.exe", "31.23", "121.47", WEATHER_SOURCE) if private in content] == []


def test_history_projects_scene_identity_and_target_playlist(tmp_path: Path) -> None:
    tick = exported_ticks(
        tmp_path,
        [
            _make_trace(
                tick_id=1, active_scene_before="day_work", matched_scene="sunset", target_playlist="test_pl", executed=True, action_kind=Action.APPLY
            )
        ],
    )["ticks"][0]

    assert tick["summary"]["active_scenes"] == ["sunset"]
    assert tick["summary"]["candidate_scenes"] == ["sunset"]
    assert tick["think"]["decision"]["active_scenes"] == ["day_work"]
    assert tick["think"]["decision"]["target_scenes"] == ["sunset"]
    assert tick["think"]["decision"]["target_playlist"] == "test_pl"
    assert tick["act"]["scene_probabilities"] == {"sunset": 1}


@pytest.mark.parametrize("sun_times", [None, SunTimesData(sunrise=1714800000, sunset=1714843200)])
def test_history_exposes_sun_times_independently_of_weather(tmp_path: Path, sun_times: SunTimesData | None) -> None:
    tick = exported_ticks(tmp_path, [_make_trace(sun_times=sun_times)])["ticks"][0]

    assert tick["sense"]["weather"] == {"available": False, "type": None, "last_success_at": None}
    assert tick["sense"]["sun_times"] == (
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

    assert tick["sense"]["weather"] == {"available": available, "type": weather_type_value, "last_success_at": None}
    assert tick["think"]["policies"][0]["details"] == {"weather_type": weather_type_value, "available": available, "mapped": mapped}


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

    assert tick["summary"]["active_scenes"] == [expected_active]
    assert tick["think"]["decision"] == {
        "mode": "manual",
        "factual_playlist": {
            "status": "unknown",
            "playlists": [],
            "layout": None,
            "display_count": None,
            "issue": None,
        },
        "action": "apply",
        "executed": executed,
        "error": None,
        "active_scenes": ["previous-custom"],
        "target_scenes": [expected_active],
        "candidate_scenes": ["winter-rain-snow"],
        "target_playlist": "WORK",
        "selected_scene": "winter-rain-snow",
    }


@pytest.mark.parametrize("mode, action", [(DecisionMode.NORMAL, Action.NOOP), (DecisionMode.PAUSE, Action.PAUSE)])
def test_unapplied_ticks_are_retained_in_history(tmp_path: Path, mode: DecisionMode, action: Action) -> None:
    tick = exported_ticks(
        tmp_path,
        [_make_trace(mode=mode, paused=mode == DecisionMode.PAUSE, active_scene_before="previous", matched_scene="candidate", action_kind=action)],
    )["ticks"][0]

    assert tick["summary"] == {
        "tick_id": 1,
        "ts": 1714800001.0,
        "selection_reason": "best_effort",
        "active_scenes": ["previous"],
        "candidate_scenes": ["candidate"],
        "action": action.value,
        "paused": mode == DecisionMode.PAUSE,
        "pause_until": 1714803600.0 if mode == DecisionMode.PAUSE else 0.0,
        "executed": False,
        "has_event": False,
    }
    assert tick["think"]["decision"]["mode"] == mode.value


def test_history_exports_conflicting_playlists_for_ambiguous_probe(tmp_path: Path) -> None:
    ambiguous = _make_trace(
        tick_id=1,
        factual_playlist=FactualPlaylistState(
            status=FactualPlaylistStatus.AMBIGUOUS,
            playlists=("Focus", "Rain"),
            layout=0,
            display_count=2,
            source=LOCAL_WE_CONFIG,
            issue="multiple_wallpaper_playlists",
        ),
    )

    tick = exported_ticks(tmp_path, [ambiguous])["ticks"][0]

    assert tick["think"]["decision"]["factual_playlist"] == {
        "status": "ambiguous",
        "playlists": ["Focus", "Rain"],
        "layout": 0,
        "display_count": 2,
        "issue": "multiple_wallpaper_playlists",
    }
