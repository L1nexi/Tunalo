from __future__ import annotations

import getpass
import json
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from configurations.profile import Profile
from configurations.profile_store import ProfileStore
from configurations.runtime_models import WeatherEvaluatorConfig
from core.evaluators.weather import WeatherEvaluator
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
from core.models.selection import (
    Activity,
    ActivityDetails,
    Dimension,
    DimensionEvaluation,
    Selection,
    Signal,
    TimeDetails,
    TimeOfDay,
)
from core.models.trace import TickTrace
from core.models.weather import WeatherType
from core.runtime.config_store import ConfigStore
from core.state.schedule_history import ScheduleHistoryStore
from ui.schedule_history import ScheduleHistoryExporter

LOCAL_WE_CONFIG = "C:/Users/Someone/AppData/Roaming/Wallpaper Engine/config.json"
WEATHER_SOURCE = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
EXPORT_TIME = datetime(2026, 9, 5, 1, 2, 3, 456789, tzinfo=UTC)


def _profile_with_executable(executable: Path) -> Profile:
    return Profile.model_validate(
        {
            "wallpaper_engine_path": str(executable),
            "weather": {"location": {"latitude": 31.23, "longitude": 121.47}},
            "scenes": {
                "day_work": {"name": "日间工作", "situation": {"time": ["day"], "activity": ["work"]}, "playlist": "WORK"},
                "rain": {"name": "雨天", "situation": {"weather": ["snow", "rain"]}, "playlist": "RAIN"},
            },
            "activity": {"work_processes": ["SecretProject"], "leisure_title_keywords": ["YouTube"]},
        }
    )


def _idle_timing() -> TimingEvaluation:
    return TimingEvaluation(
        active_scenes=Scenes(["focus"]),
        distance=None,
        reference_distance=0.25,
        interval=None,
        elapsed=0.0,
        startup_remaining=0.0,
    )


def _rejected_manual_apply() -> TickTrace:
    return TickTrace(
        tick_id=1,
        ts=1714800001.0,
        paused=False,
        pause_until=0.0,
        schedule=ScheduleResult(
            context=Context(
                window=WindowData(process="code.exe", title="Secret Window"),
                idle=12.5,
                cpu=27.25,
                fullscreen=False,
                weather=WeatherData(type=WeatherType.RAIN, last_success_at=1714790000.0, source_fingerprint=WEATHER_SOURCE),
            ),
            selection=Selection(
                probabilities={"day_work": 0.25, "rain": 0.75, "unused": 0.0},
                evaluations={
                    Dimension.ACTIVITY: DimensionEvaluation(
                        dimension=Dimension.ACTIVITY,
                        signals={Activity.WORK: Signal(fit=0.9, claim=0.9)},
                        details=ActivityDetails(
                            match_source="process",
                            matched_rule="code",
                            matched_tag="work",
                            process="code.exe",
                            window_title="Secret Window",
                            intent=0.92,
                            belief=0.88,
                        ),
                    ),
                    Dimension.TIME: DimensionEvaluation(
                        dimension=Dimension.TIME,
                        signals={TimeOfDay.DAY: Signal(fit=0.8, claim=0.8)},
                        details=TimeDetails(hour=12.5, virtual_hour=6.5, day_start_hour=6.0, night_start_hour=18.0, peaks={"day": 12.0}),
                    ),
                    Dimension.WEATHER: WeatherEvaluator(WeatherEvaluatorConfig()).evaluate(Context(weather=WeatherData(type=WeatherType.RAIN))),
                },
                reason="cascade",
                dimension_budgets={Dimension.WEATHER: 0.74996, Dimension.ACTIVITY: 0.25004},
                scene_compat={"day_work": 0.75, "rain": 1.0, "unused": 1.0},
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
                timing=_idle_timing(),
                disturbance=DisturbanceEvaluation(),
                probabilities={"rain": 0.75, "day_work": 0.25, "unused": 0.0},
            ),
            action=ActionResult(target_playlist="Rain", selected_scene="rain", executed=False, error="playlist_not_found"),
        ),
    )


def _timed_pause() -> TickTrace:
    return TickTrace(
        tick_id=2,
        ts=1714800002.0,
        paused=True,
        pause_until=1714803600.0,
        schedule=ScheduleResult(
            context=Context(),
            selection=Selection(probabilities={}, reason="no_safe_scenes"),
            mode_evaluation=ModeEvaluation(mode=DecisionMode.PAUSE),
            decision=Decision(action=Action.PAUSE, target=Scenes(), timing=_idle_timing(), disturbance=DisturbanceEvaluation()),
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
    evaluations: dict[Dimension, DimensionEvaluation] | None = None,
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
                probabilities={matched_scene: 1.0, "zero_scene": 0.0} if matched_scene else {},
                evaluations=evaluations or {},
                reason="fallback",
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


def _config_store(tmp_path: Path) -> ConfigStore:
    executable = tmp_path / "wallpaper64.exe"
    executable.write_text("fake", encoding="utf-8")
    (tmp_path / "config.json").write_text(
        json.dumps({getpass.getuser(): {"general": {"playlists": [{"name": "WORK", "items": ["a"]}, {"name": "RAIN", "items": ["b"]}]}}}),
        encoding="utf-8",
    )
    ProfileStore(str(tmp_path)).commit(_profile_with_executable(executable))
    manager = ConfigStore(str(tmp_path))
    manager.load_initial_profile()
    return manager


def _exported(tmp_path: Path, traces: list[TickTrace], *, session_id: str | None = "sess12345678") -> tuple[str, dict[str, Any]]:
    store = ScheduleHistoryStore()
    for trace in traces:
        store.update(trace)
    path = ScheduleHistoryExporter(store, str(tmp_path), _config_store(tmp_path), session_id=session_id).export(
        now=EXPORT_TIME,
        version="1.2.3",
    )
    raw = Path(path).read_text(encoding="utf-8")
    return raw, json.loads(raw)


@pytest.fixture
def exported(tmp_path: Path) -> tuple[str, dict[str, Any]]:
    return _exported(tmp_path, [_rejected_manual_apply(), _timed_pause()])


def test_store_retains_7200_ticks_by_default() -> None:
    store = ScheduleHistoryStore()
    for tick_id in range(1, 7206):
        store.update(_make_trace(tick_id=tick_id))

    window = store.read_window()
    assert len(window) == 7200
    assert (window[0].tick_id, window[-1].tick_id) == (6, 7205)


def test_export_writes_an_empty_compact_window_without_a_compiled_config(tmp_path: Path) -> None:
    path = ScheduleHistoryExporter(ScheduleHistoryStore(), str(tmp_path), ConfigStore(str(tmp_path)), session_id="empty0000001").export(
        now=EXPORT_TIME,
        version="1.2.3",
    )

    raw = Path(path).read_text(encoding="utf-8")
    assert path == str(tmp_path / "schedule-history" / "schedule-history-20260905T010203.456789Z.json")
    assert raw.endswith("\n")
    assert "\n  " not in raw
    assert json.loads(raw) == {
        "version": "1.2.3",
        "session_id": "empty0000001",
        "exported_at": "2026-09-05T01:02:03+00:00",
        "config": None,
        "ticks": [],
    }


def test_export_carries_session_metadata_and_runtime_config_summary(exported: tuple[str, dict[str, Any]]) -> None:
    raw, payload = exported

    assert "\n  " not in raw
    assert payload["version"] == "1.2.3"
    assert payload["session_id"] == "sess12345678"
    assert payload["exported_at"] == "2026-09-05T01:02:03+00:00"
    assert "scenes" not in payload
    assert payload["config"]["scenes"] == {
        "day_work": {"name": "日间工作", "playlist": "WORK", "situation": {"time": ["day"], "activity": ["work"]}},
        "rain": {"name": "雨天", "playlist": "RAIN", "situation": {"weather": ["rain", "snow"]}},
    }
    assert payload["config"]["evergreen"] == {}
    assert payload["config"]["season"] == {"peaks": {"spring": 80, "summer": 172, "autumn": 265, "winter": 355}}
    assert payload["config"]["activity"]["work_matcher_count"] == 1
    assert payload["config"]["activity"]["leisure_matcher_count"] == 1


def test_export_flattens_ticks_removes_redundancy_and_disambiguates_active_scenes(exported: tuple[str, dict[str, Any]]) -> None:
    _, payload = exported
    first, second = payload["ticks"]

    assert "summary" not in first
    assert (first["tick_id"], first["ts"], first["paused"], first["pause_until"]) == (1, 1714800001.0, False, 0.0)
    assert (second["tick_id"], second["paused"], second["pause_until"]) == (2, True, 1714803600.0)

    assert first["sense"]["idle_seconds"] == 12.5
    assert first["sense"]["cpu_percent"] == 27.25
    assert first["sense"]["weather"] == {"available": True, "mapped": True, "type": "rain", "last_success_at": 1714790000.0}

    think = first["think"]
    assert "policies" not in think
    assert "controller" not in think
    assert "reference_distance" not in think["timing"]
    assert think["disturbance"] == {"allowed": True, "blocked_by": []}
    assert think["activity"] == {
        "match_source": "process",
        "matched_rule": "code",
        "matched_tag": "work",
        "intent": 0.92,
        "belief": 0.88,
    }
    assert think["time"] == {"hour": 12.5, "virtual_hour": 6.5, "day_start_hour": 6.0, "night_start_hour": 18.0}
    assert think["signals"]["activity"] == {"work": {"fit": 0.9, "claim": 0.9}}
    assert think["signals"]["time"] == {"day": {"fit": 0.8, "claim": 0.8}}
    assert think["signals"]["weather"]["rain"] == {"fit": 1.0, "claim": 0.8}
    assert think["selection"] == {
        "reason": "cascade",
        "dimension_budgets": {"weather": 0.75, "activity": 0.25},
        "evergreen_budget": 0.0,
        "excluded_scenes": {},
        "suppressed_scenes": {"day_work": 0.75},
    }
    assert list(first["act"]["scene_probabilities"].items()) == [("rain", 0.75), ("day_work", 0.25)]
    assert think["decision"] == {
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
        "active_scenes_before": ["focus"],
        "active_scenes_after": ["focus"],
        "candidate_scenes": ["rain", "day_work"],
        "target_playlist": "Rain",
        "selected_scene": "rain",
    }


def test_export_keeps_local_paths_location_weather_source_and_activity_rules_out_of_the_file(exported: tuple[str, dict[str, Any]]) -> None:
    raw, _ = exported

    assert [
        private for private in (LOCAL_WE_CONFIG, "wallpaper64.exe", "31.23", "121.47", WEATHER_SOURCE, "SecretProject", "YouTube") if private in raw
    ] == []


def test_history_tracks_active_scenes_before_and_after_successful_apply(tmp_path: Path) -> None:
    _, payload = _exported(
        tmp_path,
        [
            _make_trace(
                tick_id=1, active_scene_before="day_work", matched_scene="sunset", target_playlist="test_pl", executed=True, action_kind=Action.APPLY
            )
        ],
    )
    tick = payload["ticks"][0]

    assert tick["think"]["decision"]["active_scenes_before"] == ["day_work"]
    assert tick["think"]["decision"]["active_scenes_after"] == ["sunset"]
    assert tick["think"]["decision"]["candidate_scenes"] == ["sunset"]
    assert tick["think"]["decision"]["target_playlist"] == "test_pl"
    assert tick["act"]["scene_probabilities"] == {"sunset": 1.0}


@pytest.mark.parametrize(
    "weather_type, available, mapped",
    [(None, False, False), (WeatherType.CLEAR, True, True), (WeatherType.UNKNOWN, True, False)],
)
def test_history_merges_weather_mapped_flag_into_sense(tmp_path: Path, weather_type: WeatherType | None, available: bool, mapped: bool) -> None:
    weather = WeatherData(type=weather_type)
    evaluation = WeatherEvaluator(WeatherEvaluatorConfig()).evaluate(Context(weather=weather))
    _, payload = _exported(tmp_path, [_make_trace(weather=weather, evaluations={Dimension.WEATHER: evaluation})])

    assert payload["ticks"][0]["sense"]["weather"] == {
        "available": available,
        "mapped": mapped,
        "type": weather_type.value if weather_type is not None else None,
        "last_success_at": None,
    }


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

    _, payload = _exported(tmp_path, [ambiguous])

    assert payload["ticks"][0]["think"]["decision"]["factual_playlist"] == {
        "status": "ambiguous",
        "playlists": ["Focus", "Rain"],
        "layout": 0,
        "display_count": 2,
        "issue": "multiple_wallpaper_playlists",
    }


def test_history_exports_evergreen_config_and_non_zero_evergreen_budget(tmp_path: Path) -> None:
    executable = tmp_path / "wallpaper64.exe"
    executable.write_text("fake", encoding="utf-8")
    (tmp_path / "config.json").write_text(
        json.dumps({getpass.getuser(): {"general": {"playlists": [{"name": "WORK", "items": ["a"]}, {"name": "FRIEREN", "items": ["b"]}]}}}),
        encoding="utf-8",
    )
    profile_with_evergreen = Profile.model_validate(
        {
            "wallpaper_engine_path": str(executable),
            "weather": {"location": {"latitude": 31.23, "longitude": 121.47}},
            "scenes": {"day_work": {"name": "日间工作", "situation": {"time": ["day"]}, "playlist": "WORK"}},
            "evergreen": {"ev_frieren": {"playlist": "FRIEREN", "share": 0.25}},
        }
    )
    ProfileStore(str(tmp_path)).commit(profile_with_evergreen)
    manager = ConfigStore(str(tmp_path))
    manager.load_initial_profile()

    base = _make_trace(
        tick_id=1, matched_scene="day_work", target_playlist="FRIEREN", selected_scene="ev_frieren", executed=True, action_kind=Action.APPLY
    )
    trace = TickTrace(
        tick_id=base.tick_id,
        ts=base.ts,
        paused=base.paused,
        pause_until=base.pause_until,
        schedule=ScheduleResult(
            context=base.schedule.context,
            selection=Selection(
                probabilities={"day_work": 0.75, "ev_frieren": 0.25},
                reason="cascade",
                dimension_budgets={Dimension.TIME: 0.75},
                evergreen_budget=0.25,
            ),
            mode_evaluation=base.schedule.mode_evaluation,
            decision=base.schedule.decision,
            action=base.schedule.action,
        ),
    )
    store = ScheduleHistoryStore()
    store.update(trace)
    path = ScheduleHistoryExporter(store, str(tmp_path), manager, session_id="evergreen001").export(now=EXPORT_TIME, version="1.2.3")
    payload = json.loads(Path(path).read_text(encoding="utf-8"))

    assert payload["config"]["evergreen"] == {"ev_frieren": {"playlist": "FRIEREN", "share": 0.25}}
    assert payload["ticks"][0]["think"]["selection"]["evergreen_budget"] == 0.25
