from __future__ import annotations

import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeoutError
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
import requests

from app.event_logger import JsonlEventLogger
from configurations.profile import Profile
from configurations.profile_store import ProfileStore
from configurations.runtime_models import DisturbanceConfig, EvaluatorsConfig, EvergreenConfig, SceneConfig, SchedulerConfig, WeatherEvaluatorConfig
from core.models.context import Context, WeatherData
from core.models.scheduling import Action, FactualPlaylistStatus
from core.models.selection import Activity, Dimension, TimeOfDay, Weather
from core.models.situation import Situation
from core.models.trace import TickTrace
from core.models.weather import WeatherType
from core.runtime.config_store import ConfigStore, ProfileNotFoundError
from core.runtime.engine import Engine
from core.runtime.scheduler import Scheduler
from core.state.action_events import ActionEventWriter
from core.state.persisted import PersistedStateStore
from core.state.schedule_history import ScheduleHistoryStore
from tests.helpers import make_tick_trace, make_we_dir


class FakeEngine:
    def __init__(
        self,
        config: SchedulerConfig,
        *,
        on_schedule: Any | None = None,
        fail_prepare: bool = False,
        persisted_weather: dict[str, Any] | None = None,
    ) -> None:
        self.config = config
        self._on_schedule = on_schedule
        self._fail_prepare = fail_prepare
        self._persisted_weather: dict[str, Any] = dict(persisted_weather) if persisted_weather is not None else {}
        self.alive_calls: list[bool] = []
        self.schedule_calls: list[tuple[bool, bool]] = []
        self.imported_states: list[dict[str, Any]] = []

    def prepare_replacement(self, config: SchedulerConfig) -> SchedulerConfig:
        if self._fail_prepare:
            raise RuntimeError("migration failed")
        return config

    def install_replacement(self, replacement: SchedulerConfig) -> None:
        self.config = replacement

    def export_persisted_state(self) -> dict[str, Any]:
        return {"weather": dict(self._persisted_weather)} if self._persisted_weather else {}

    def import_persisted_state(self, state: dict[str, Any]) -> None:
        self.imported_states.append(dict(state))
        weather = state.get("weather")
        if isinstance(weather, dict):
            self._persisted_weather = dict(weather)

    def ensure_we_alive(self, paused: bool = False) -> None:
        self.alive_calls.append(paused)

    def schedule(self, paused: bool, manual_requested: bool) -> Any:
        self.schedule_calls.append((paused, manual_requested))
        if self._on_schedule is not None:
            return self._on_schedule(self, paused, manual_requested)
        playlist = self.config.scenes["work"].playlist if "work" in self.config.scenes else None
        trace = make_tick_trace(
            action=Action.APPLY if playlist else Action.NOOP,
            action_result=None,
        )
        trace.schedule.action.target_playlist = playlist
        trace.schedule.action.executed = playlist is not None
        return trace.schedule


def _make_config_store(tmp_path: Path, playlist: str = "WORK") -> tuple[ConfigStore, Profile]:
    executable = make_we_dir(tmp_path, [(playlist, ("one",)), ("NEW", ("two",))])
    profile = Profile.model_validate(
        {
            "wallpaper_engine_path": str(executable),
            "weather": {"location": {"latitude": 31, "longitude": 121}},
            "scenes": {"work": {"name": "工作", "situation": {"activity": ["work"]}, "playlist": playlist}},
        }
    )
    ProfileStore(str(tmp_path)).commit(profile)
    store = ConfigStore(str(tmp_path))
    store.load_initial_profile()
    return store, profile


def _read_events(tmp_path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for path in sorted(tmp_path.glob("events-*.jsonl")) for line in path.read_text(encoding="utf-8").splitlines()]


def test_scheduler_initialize_requires_loaded_snapshot(tmp_path: Path) -> None:
    scheduler = Scheduler(
        ConfigStore(str(tmp_path)),
        JsonlEventLogger(str(tmp_path)),
        state_store=PersistedStateStore(tmp_path / "state.json"),
    )
    with pytest.raises(ProfileNotFoundError):
        scheduler.initialize()


def test_scheduler_stop_is_safe_when_uninitialized_or_not_running(tmp_path: Path) -> None:
    scheduler = Scheduler(
        ConfigStore(str(tmp_path)),
        JsonlEventLogger(str(tmp_path)),
        state_store=PersistedStateStore(tmp_path / "state.json"),
    )
    scheduler.stop(reason="app_exit")
    assert not (tmp_path / "state.json").exists()
    assert list(tmp_path.glob("events-*.jsonl")) == []


def test_scheduler_commits_first_tick_and_hot_reloads_on_second_tick(tmp_path: Path) -> None:
    store, profile = _make_config_store(tmp_path)
    event_logger = JsonlEventLogger(str(tmp_path), session_id="reload000001")
    history = ScheduleHistoryStore()
    tick1_entered = threading.Event()
    release_tick1 = threading.Event()
    tick1_done = threading.Event()
    tick2_done = threading.Event()
    observed_threads: list[int] = []

    def on_schedule(engine: FakeEngine, paused: bool, manual_requested: bool) -> Any:
        playlist = engine.config.scenes["work"].playlist
        if not tick1_entered.is_set():
            tick1_entered.set()
            assert release_tick1.wait(5)
        trace = make_tick_trace(action=Action.APPLY)
        trace.schedule.action.target_playlist = playlist
        trace.schedule.action.executed = True
        return trace.schedule

    def listener(trace: TickTrace) -> None:
        observed_threads.append(threading.get_ident())
        if trace.tick_id == 1:
            tick1_done.set()
        elif trace.tick_id == 2:
            tick2_done.set()

    scheduler = Scheduler(
        store,
        event_logger,
        app_version="1.2.3",
        state_store=PersistedStateStore(tmp_path / "state.json"),
        engine_factory=lambda cfg: FakeEngine(cfg, on_schedule=on_schedule),
        tick_interval=0.01,
    )
    scheduler.add_tick_listener(history.update)
    scheduler.add_tick_listener(listener)
    scheduler.initialize()

    try:
        scheduler.start()
        assert tick1_entered.wait(5)
        assert scheduler.last_tick_trace is None
        assert history.read_window() == ()

        updated = profile.model_copy(deep=True)
        updated.scenes["work"].playlist = "NEW"
        store.replace_profile(updated)
        release_tick1.set()

        assert tick1_done.wait(5)
        assert tick2_done.wait(5)
    finally:
        release_tick1.set()
        scheduler.stop()

    traces = history.read_window()
    assert [t.tick_id for t in traces] == [1, 2]
    assert [t.schedule.action.target_playlist for t in traces] == ["WORK", "NEW"]
    assert scheduler.thread is not None
    assert set(observed_threads) == {scheduler.thread.ident}
    assert scheduler.thread.ident != threading.get_ident()
    assert not scheduler.thread.is_alive()

    records = _read_events(tmp_path)
    assert [r["type"] for r in records] == ["start", "profile_updated", "stop"]
    assert records[0]["data"]["version"] == "1.2.3"
    assert records[1]["data"]["tick_id"] == 1
    assert records[1]["data"]["config"]["scenes"]["work"]["playlist"] == "NEW"
    assert records[2]["data"] == {"reason": "user_quit"}


def test_scheduler_stop_waits_for_active_tick_to_finish(tmp_path: Path) -> None:
    store, _ = _make_config_store(tmp_path)
    entered = threading.Event()
    release = threading.Event()

    def on_schedule(engine: FakeEngine, paused: bool, manual_requested: bool) -> Any:
        entered.set()
        assert release.wait(5)
        return make_tick_trace().schedule

    scheduler = Scheduler(
        store,
        JsonlEventLogger(str(tmp_path)),
        state_store=PersistedStateStore(tmp_path / "state.json"),
        engine_factory=lambda cfg: FakeEngine(cfg, on_schedule=on_schedule),
        tick_interval=0.01,
    )
    scheduler.initialize()

    with ThreadPoolExecutor(max_workers=1) as pool:
        try:
            scheduler.start()
            assert entered.wait(5)
            stopping = pool.submit(scheduler.stop)
            with pytest.raises(FutureTimeoutError):
                stopping.result(timeout=0.1)
            assert scheduler.last_tick_trace is None
            release.set()
            stopping.result(timeout=5)
        finally:
            release.set()
            scheduler.stop()

    assert scheduler.last_tick_trace is not None
    assert scheduler.last_tick_trace.tick_id == 1


def test_stop_with_timeout_records_reason_once_even_when_worker_is_blocked(tmp_path: Path) -> None:
    store, _ = _make_config_store(tmp_path)
    entered = threading.Event()
    release = threading.Event()

    def on_schedule(engine: FakeEngine, paused: bool, manual_requested: bool) -> Any:
        entered.set()
        release.wait(5.0)
        return make_tick_trace().schedule

    scheduler = Scheduler(
        store,
        JsonlEventLogger(str(tmp_path), session_id="shutdown01"),
        state_store=PersistedStateStore(tmp_path / "state.json"),
        engine_factory=lambda cfg: FakeEngine(cfg, on_schedule=on_schedule),
        tick_interval=0.01,
    )
    scheduler.initialize()

    try:
        scheduler.start()
        assert entered.wait(5)
        started_at = time.monotonic()
        scheduler.stop(reason="os_shutdown", timeout=0.05)
        elapsed = time.monotonic() - started_at
        scheduler.stop(reason="app_exit")
    finally:
        release.set()
        if scheduler.thread is not None:
            scheduler.thread.join(timeout=2)

    assert elapsed < 1.0
    records = _read_events(tmp_path)
    assert [(r["session_id"], r["type"], r["data"]) for r in records] == [
        ("shutdown01", "start", records[0]["data"]),
        ("shutdown01", "stop", {"reason": "os_shutdown"}),
    ]


def test_scheduler_rebuilds_fresh_engine_when_replacement_migration_fails(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    store, profile = _make_config_store(tmp_path)
    created: list[FakeEngine] = []
    first_tick = threading.Event()

    def factory(cfg: SchedulerConfig) -> FakeEngine:
        engine = FakeEngine(cfg, fail_prepare=len(created) == 0)
        created.append(engine)
        return engine

    scheduler = Scheduler(
        store,
        JsonlEventLogger(str(tmp_path), session_id="rebuild00001"),
        state_store=PersistedStateStore(tmp_path / "state.json"),
        engine_factory=factory,
        tick_interval=0.01,
    )
    scheduler.add_tick_listener(lambda _trace: first_tick.set())
    scheduler.initialize()
    original_engine = scheduler.engine

    updated = profile.model_copy(deep=True)
    updated.scenes["work"].playlist = "NEW"
    store.replace_profile(updated)

    caplog.set_level(logging.ERROR, logger="Tunalo.Core")
    try:
        scheduler.start()
        assert first_tick.wait(5)
    finally:
        scheduler.stop()

    assert scheduler.engine is not original_engine
    assert scheduler.last_tick_trace is not None
    assert scheduler.last_tick_trace.schedule.action.target_playlist == "NEW"
    assert any("Failed to migrate engine state" in record.getMessage() for record in caplog.records)
    records = _read_events(tmp_path)
    assert [r["type"] for r in records] == ["start", "profile_updated", "stop"]
    assert records[1]["data"]["config"]["scenes"]["work"]["playlist"] == "NEW"


def test_scheduler_auto_resume_persists_emits_event_and_isolates_hook_failure(tmp_path: Path) -> None:
    store, _ = _make_config_store(tmp_path)
    now = [1000.0]
    hook_calls: list[int] = []
    resumed_tick = threading.Event()
    state_store = PersistedStateStore(tmp_path / "state.json")

    def failing_hook() -> None:
        hook_calls.append(1)
        raise RuntimeError("hook failed")

    scheduler = Scheduler(
        store,
        JsonlEventLogger(str(tmp_path), session_id="autoresume01"),
        state_store=state_store,
        engine_factory=FakeEngine,
        tick_interval=0.01,
        clock=lambda: now[0],
    )
    scheduler.on_auto_resume = failing_hook
    scheduler.add_tick_listener(lambda _trace: resumed_tick.set())
    scheduler.initialize()
    scheduler.pause(60)
    assert state_store.load().paused is True

    now[0] = 1061.0
    try:
        scheduler.start()
        assert resumed_tick.wait(5)
    finally:
        scheduler.stop()

    assert hook_calls == [1]
    assert scheduler.paused is False
    assert state_store.load().paused is False
    assert [r["type"] for r in _read_events(tmp_path)] == ["pause", "start", "resume", "stop"]


def test_scheduler_isolates_failing_tick_listener(tmp_path: Path) -> None:
    store, _ = _make_config_store(tmp_path)
    done = threading.Event()
    seen: list[int] = []

    def bad_listener(_trace: TickTrace) -> None:
        raise RuntimeError("listener boom")

    def good_listener(trace: TickTrace) -> None:
        seen.append(trace.tick_id)
        done.set()

    scheduler = Scheduler(
        store,
        JsonlEventLogger(str(tmp_path)),
        state_store=PersistedStateStore(tmp_path / "state.json"),
        engine_factory=FakeEngine,
        tick_interval=0.01,
    )
    scheduler.add_tick_listener(bad_listener)
    scheduler.add_tick_listener(good_listener)
    scheduler.initialize()

    try:
        scheduler.start()
        assert done.wait(5)
    finally:
        scheduler.stop()

    assert seen


def test_scheduler_persists_and_restores_weather_habituation_and_pause_together(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    executable = make_we_dir(tmp_path, [("RAIN", ("one",)), ("WORK", ("two",))])
    initial = Profile.model_validate(
        {
            "wallpaper_engine_path": str(executable),
            "weather": {"location": {"latitude": 31, "longitude": 121}},
            "scenes": {
                "rain": {"name": "雨天", "situation": {"weather": ["rain"]}, "playlist": "RAIN"},
                "work": {"name": "工作", "situation": {"activity": ["work"]}, "playlist": "WORK"},
            },
        }
    )
    ProfileStore(str(tmp_path)).commit(initial)
    manager = ConfigStore(str(tmp_path))
    manager.load_initial_profile()
    state_store = PersistedStateStore(tmp_path / "state.json")

    monkeypatch.setattr(
        "core.sensors.weather.fetch_weather",
        lambda *args, **kwargs: (_ for _ in ()).throw(requests.ConnectionError("offline")),
    )

    base = datetime(2026, 12, 18, 9, 0)

    def drizzle_at(hours: float) -> Context:
        return Context(time=(base + timedelta(hours=hours)).timetuple(), weather=WeatherData(type=WeatherType.LIGHT_DRIZZLE))

    event_logger = JsonlEventLogger(str(tmp_path), session_id="weather00001")
    first = Scheduler(manager, event_logger, app_version="1.2.3", state_store=state_store)
    first.initialize()
    assert first.engine is not None
    fresh_claim = first.engine.selector.select(drizzle_at(0)).evaluations[Dimension.WEATHER].signal_for(Weather.RAIN).claim
    aged_claim = first.engine.selector.select(drizzle_at(12)).evaluations[Dimension.WEATHER].signal_for(Weather.RAIN).claim

    first.pause(60)
    first.resume()

    persisted = state_store.load()
    assert persisted.paused is False
    assert "weather" in persisted.engine

    restored = Scheduler(manager, event_logger, app_version="1.2.3", state_store=state_store)
    restored.initialize()
    assert restored.engine is not None
    restored_claim = restored.engine.selector.select(drizzle_at(19)).evaluations[Dimension.WEATHER].signal_for(Weather.RAIN).claim

    assert not restored.paused
    assert 0.0 < restored_claim < aged_claim < fresh_claim


def test_scheduler_real_engine_smoke_pipeline(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="Tunalo.Actions")
    store, _ = _make_config_store(tmp_path)
    commands: list[list[str]] = []

    class Process:
        def __init__(self, args: list[str], **kwargs: object) -> None:
            self.returncode = 0
            commands.append(list(args))

        def wait(self, timeout: float) -> int:
            return 0

    monkeypatch.setattr("core.runtime.executor.subprocess.Popen", Process)
    monkeypatch.setattr("win32gui.GetForegroundWindow", lambda: 0)
    monkeypatch.setattr("ctypes.windll.shell32.SHQueryUserNotificationState", lambda pointer: 0)
    monkeypatch.setattr("psutil.cpu_percent", lambda: 0.0)
    monkeypatch.setattr(
        "core.sensors.weather.fetch_weather",
        lambda *args, **kwargs: (_ for _ in ()).throw(requests.ConnectionError("offline")),
    )

    event_logger = JsonlEventLogger(str(tmp_path), session_id="smoke0000001")
    history = ScheduleHistoryStore()
    tick_done = threading.Event()
    scheduler = Scheduler(
        store,
        event_logger,
        app_version="1.2.3",
        state_store=PersistedStateStore(tmp_path / "state.json"),
        tick_interval=0.01,
    )
    scheduler.add_tick_listener(ActionEventWriter(event_logger, scene_name_resolver=store.get_scene_name).on_tick)
    scheduler.add_tick_listener(history.update)
    scheduler.add_tick_listener(lambda _trace: tick_done.set())
    scheduler.initialize()

    try:
        scheduler.start()
        assert tick_done.wait(5)
    finally:
        scheduler.stop()

    assert commands and commands[0][-1] == "WORK"
    traces = history.read_window()
    assert traces
    first = traces[0].schedule
    assert first.mode_evaluation.factual_playlist.status == FactualPlaylistStatus.NO_PLAYLIST
    assert first.context.sun_times is not None
    assert first.action.executed is True
    assert first.action.target_playlist == "WORK"
    event_types = [r["type"] for r in _read_events(tmp_path)]
    assert event_types[0] == "start"
    assert "scenes_applied" in event_types
    assert event_types[-1] == "stop"
    assert any(record.name == "Tunalo.Actions" and "target_playlist='WORK'" in record.getMessage() for record in caplog.records)


def test_paused_engine_senses_local_sun_times_and_replaces_location_when_weather_is_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    executable = tmp_path / "wallpaper64.exe"
    executable.touch()
    config = SchedulerConfig(
        wallpaper_engine_path=str(executable),
        scenes={"day": SceneConfig(name="Day", playlist="DAY", situation=Situation(time=[TimeOfDay.DAY]))},
        evaluators=EvaluatorsConfig(weather=WeatherEvaluatorConfig(lat=31.23, lon=121.47)),
    )

    weather_threads: list[threading.Thread] = []

    def offline_weather(*args: object, **kwargs: object) -> None:
        weather_threads.append(threading.current_thread())
        raise requests.ConnectionError("offline")

    def reject_external_call(*args: object, **kwargs: object) -> None:
        raise AssertionError("Paused scheduling must not execute Wallpaper Engine")

    monkeypatch.setattr("requests.sessions.Session.request", offline_weather)
    monkeypatch.setattr("subprocess.Popen", reject_external_call)
    monkeypatch.setattr("win32gui.GetForegroundWindow", lambda: 0)
    monkeypatch.setattr("ctypes.windll.shell32.SHQueryUserNotificationState", lambda pointer: 0)
    monkeypatch.setattr("psutil.cpu_percent", lambda: 0.0)

    engine = Engine.from_config(config)
    first = engine.schedule(paused=True, manual_requested=False)
    assert first.context.weather is not None and first.context.weather.type is None
    original = first.context.sun_times
    assert original is not None
    original_times = (original.sunrise, original.sunset)
    assert any(signal.fit != 0 for signal in first.selection.evaluations[Dimension.TIME].signals.values())

    updated = config.model_copy(deep=True)
    updated.evaluators.weather.lon = 91.47
    engine.install_replacement(engine.prepare_replacement(updated))
    following = engine.schedule(paused=True, manual_requested=False)
    assert following.context.weather is not None and following.context.weather.type is None
    assert following.context.sun_times is not None
    assert 3600 < following.context.sun_times.sunrise - original.sunrise < 10800
    assert first.context.sun_times is not None
    assert (first.context.sun_times.sunrise, first.context.sun_times.sunset) == original_times
    assert not first.action.executed and not following.action.executed
    for worker in weather_threads:
        worker.join(timeout=1)
        assert not worker.is_alive()


def _stub_engine_boundaries(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *playlists: str) -> tuple[str, list[list[str]]]:
    executable = make_we_dir(tmp_path, [(name, ("item-1",)) for name in playlists])
    commands: list[list[str]] = []

    class Process:
        def __init__(self, args: list[str], **kwargs: object) -> None:
            self.returncode = 0
            commands.append(list(args))

        def wait(self, timeout: float) -> int:
            return 0

    monkeypatch.setattr("core.runtime.executor.subprocess.Popen", Process)
    monkeypatch.setattr("win32gui.GetForegroundWindow", lambda: 0)
    monkeypatch.setattr("ctypes.windll.shell32.SHQueryUserNotificationState", lambda pointer: 0)
    monkeypatch.setattr("psutil.cpu_percent", lambda: 0.0)
    monkeypatch.setattr(
        "core.sensors.weather.fetch_weather",
        lambda *args, **kwargs: (_ for _ in ()).throw(requests.ConnectionError("offline")),
    )
    return str(executable), commands


def test_engine_executes_evergreen_only_profile_via_we_cli(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    executable, commands = _stub_engine_boundaries(tmp_path, monkeypatch, "FRIEREN")
    config = SchedulerConfig(
        wallpaper_engine_path=executable,
        evergreen={"ev_frieren": EvergreenConfig(playlist="FRIEREN", share=0.2)},
    )

    result = Engine.from_config(config).schedule(paused=False, manual_requested=True)

    assert result.selection.reason == "evergreen_only"
    assert result.selection.probabilities == pytest.approx({"ev_frieren": 1.0})
    assert result.decision.action == Action.APPLY
    assert result.action.executed is True
    assert result.action.selected_scene == "ev_frieren"
    assert commands[-1][-1] == "FRIEREN"


def test_engine_preserves_distinct_identities_when_scene_and_evergreen_share_a_playlist(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    executable, commands = _stub_engine_boundaries(tmp_path, monkeypatch, "SHARED")
    config = SchedulerConfig(
        wallpaper_engine_path=executable,
        scenes={"work": SceneConfig(name="工作", playlist="SHARED", situation=Situation(activity=[Activity.WORK]))},
        evergreen={"ev_shared": EvergreenConfig(playlist="SHARED", share=0.25)},
    )

    result = Engine.from_config(config).schedule(paused=False, manual_requested=True)

    assert result.selection.probabilities == pytest.approx({"work": 0.75, "ev_shared": 0.25})
    assert result.decision.action == Action.APPLY
    assert result.action.executed is True
    assert result.action.selected_scene in {"work", "ev_shared"}
    assert commands[-1][-1] == "SHARED"


@pytest.mark.parametrize(
    "lat, lon, pause_on_fullscreen, expected_keys",
    [
        (None, None, False, {"window", "idle", "cpu", "time"}),
        (31.23, None, True, {"window", "idle", "cpu", "time", "fullscreen"}),
        (None, 121.47, True, {"window", "idle", "cpu", "time", "fullscreen"}),
        (31.23, 121.47, False, {"window", "idle", "cpu", "time", "weather", "sun_times"}),
        (31.23, 121.47, True, {"window", "idle", "cpu", "time", "fullscreen", "weather", "sun_times"}),
    ],
)
def test_engine_registers_optional_sensors_explicitly(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    lat: float | None,
    lon: float | None,
    pause_on_fullscreen: bool,
    expected_keys: set[str],
) -> None:
    executable = tmp_path / "wallpaper64.exe"
    executable.touch()
    monkeypatch.setattr("psutil.cpu_percent", lambda: 0.0)
    config = SchedulerConfig(
        wallpaper_engine_path=str(executable),
        evaluators=EvaluatorsConfig(weather=WeatherEvaluatorConfig(lat=lat, lon=lon)),
        disturbance=DisturbanceConfig(pause_on_fullscreen=pause_on_fullscreen),
    )

    replacement = Engine._build_components(config)

    assert set(replacement.context_manager.export_state().keys()) == expected_keys
