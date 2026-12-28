from __future__ import annotations

import getpass
import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeoutError
from datetime import datetime, timedelta
from pathlib import Path
from queue import Queue
from typing import TextIO

import pytest
import requests

from app.event_logger import JsonlEventLogger
from configurations.profile import Profile
from configurations.profile_store import ProfileStore
from configurations.runtime_models import EvaluatorsConfig, EvergreenConfig, SceneConfig, SchedulerConfig, WeatherEvaluatorConfig
from core.models.context import Context, WeatherData
from core.models.scheduling import Action, FactualPlaylistStatus
from core.models.selection import Activity, Dimension, TimeOfDay, Weather
from core.models.situation import Situation
from core.models.trace import TickTrace
from core.models.weather import WeatherType
from core.runtime.config_store import ConfigStore
from core.runtime.engine import Engine
from core.runtime.scheduler import Scheduler
from core.state.action_events import ActionEventWriter
from core.state.schedule_history import ScheduleHistoryStore


@pytest.mark.parametrize("returncode", [0, 1])
def test_scheduler_commits_before_profile_updates_and_waits_for_current_tick_on_stop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, returncode: int
) -> None:
    caplog.set_level(logging.INFO, logger="Tunalo.Actions")
    executable = tmp_path / "wallpaper64.exe"
    executable.touch()
    (tmp_path / "config.json").write_text(
        json.dumps({getpass.getuser(): {"general": {"playlists": [{"name": "WORK", "items": ["one"]}, {"name": "NEW", "items": ["two"]}]}}}),
        encoding="utf-8",
    )
    profile = Profile.model_validate(
        {
            "wallpaper_engine_path": str(executable),
            "weather": {"location": {"latitude": 31, "longitude": 121}},
            "scenes": {"work": {"name": "工作", "situation": {"activity": ["work"]}, "playlist": "WORK"}},
        }
    )
    ProfileStore(str(tmp_path)).commit(profile)
    manager = ConfigStore(str(tmp_path))
    manager.load_initial_profile()

    commands: Queue[tuple[list[str], threading.Event]] = Queue()
    releases: list[threading.Event] = []
    weather_threads: list[threading.Thread] = []
    release_weather = threading.Event()

    class Process:
        def __init__(self, args: list[str], **kwargs: object) -> None:
            self.returncode = returncode
            self.args = args

        def wait(self, timeout: float) -> int:
            release = threading.Event()
            releases.append(release)
            commands.put((self.args, release))
            assert release.wait(5)
            return self.returncode

    class WeatherResponse:
        status_code = 200

        def json(self) -> dict[str, object]:
            return {"current": {"weather_code": 0}}

    def request_weather(*args: object, **kwargs: object) -> WeatherResponse:
        weather_threads.append(threading.current_thread())
        assert release_weather.wait(5)
        return WeatherResponse()

    def open_state(path: str, mode: str = "r", *, encoding: str | None = None) -> TextIO:
        return open(tmp_path / "state.json", mode, encoding=encoding)

    monkeypatch.setattr("core.runtime.executor.subprocess.Popen", Process)
    monkeypatch.setattr("integrations.openmeteo.requests.get", request_weather)
    monkeypatch.setattr("win32gui.GetForegroundWindow", lambda: 0)
    monkeypatch.setattr("ctypes.windll.shell32.SHQueryUserNotificationState", lambda pointer: 0)
    monkeypatch.setattr("psutil.cpu_percent", lambda: 0.0)
    monkeypatch.setattr("core.state.persisted.open", open_state, raising=False)

    event_logger = JsonlEventLogger(str(tmp_path))
    history = ScheduleHistoryStore()
    observed: list[tuple[TickTrace, str, int]] = []

    def observe(trace: TickTrace) -> None:
        current = manager.get_profile()
        assert current is not None
        observed.append((trace, current.scenes["work"].playlist, threading.get_ident()))

    scheduler = Scheduler(manager, event_logger, app_version="1.2.3")
    scheduler.add_tick_listener(ActionEventWriter(event_logger, scene_name_resolver=manager.get_scene_name).on_tick)
    scheduler.add_tick_listener(history.update)
    scheduler.add_tick_listener(observe)
    scheduler.initialize()

    with ThreadPoolExecutor(max_workers=2) as executor:
        try:
            scheduler.start()
            first_command, release_first = commands.get(timeout=5)
            assert first_command[-1] == "WORK"
            assert scheduler.last_tick_trace is None
            assert history.read_window() == ()
            assert not any(record.name == "Tunalo.Actions" for record in caplog.records)
            release_weather.set()
            for worker in weather_threads:
                worker.join(timeout=1)
                assert not worker.is_alive()

            replacement = profile.model_copy(deep=True)
            replacement.scenes["work"].playlist = "NEW"
            assert manager.replace_profile(replacement) == replacement
            current_after_replace = manager.get_profile()
            assert current_after_replace is not None
            assert current_after_replace.scenes["work"].playlist == "NEW"
            release_first.set()

            deadline = time.monotonic() + 5
            while scheduler.last_tick_trace is None and time.monotonic() < deadline:
                time.sleep(0.005)
            first_trace = scheduler.last_tick_trace
            assert first_trace is not None
            first_schedule = first_trace.schedule
            assert first_schedule.context.weather is not None
            assert first_schedule.context.weather.last_success_at is None
            assert first_schedule.context.sun_times is not None
            assert any(signal.fit != 0 for signal in first_schedule.selection.evaluations[Dimension.TIME].signals.values())
            assert first_schedule.mode_evaluation.factual_playlist.status == FactualPlaylistStatus.NO_PLAYLIST

            second_command, release_second = commands.get(timeout=5)
            assert second_command[-1] == "NEW"
            assert [trace.tick_id for trace in history.read_window()] == [1]
            assert first_schedule.action.target_playlist == "WORK"

            stop_started = threading.Event()

            def stop() -> None:
                stop_started.set()
                scheduler.stop()

            stopping = executor.submit(stop)
            assert stop_started.wait(5)
            with pytest.raises(FutureTimeoutError):
                stopping.result(timeout=2.1)
            release_second.set()
            stopping.result(timeout=5)
        finally:
            scheduler.stop_event.set()
            release_weather.set()
            for release in releases:
                release.set()
            scheduler.stop()
            for worker in weather_threads:
                worker.join(timeout=5)
                assert not worker.is_alive()

    traces = history.read_window()
    assert [trace.tick_id for trace in traces] == [1, 2]
    assert [trace.schedule.action.target_playlist for trace in traces] == ["WORK", "NEW"]
    assert all(trace.schedule.action.executed == (returncode == 0) for trace in traces)
    assert all(trace.schedule.action.error == {0: None, 1: "exit_code:1"}[returncode] for trace in traces)
    assert [trace.tick_id for trace, _, _ in observed] == [1, 2]
    assert observed[1][1] == "NEW"
    second_weather = observed[1][0].schedule.context.weather
    assert second_weather is not None
    assert second_weather.last_success_at is not None
    assert second_weather.type == WeatherType.CLEAR
    assert second_weather.source_fingerprint == first_schedule.context.weather.source_fingerprint
    assert first_schedule.context.weather.last_success_at is None
    assert "test-key" not in repr(traces)
    assert scheduler.thread is not None
    assert {thread_id for _, _, thread_id in observed} == {scheduler.thread.ident}
    assert scheduler.thread.ident != threading.get_ident()
    assert not scheduler.thread.is_alive()
    assert not scheduler.running

    records = [json.loads(line) for path in sorted(tmp_path.glob("events-*.jsonl")) for line in path.read_text(encoding="utf-8").splitlines()]
    action_type = "scenes_applied" if returncode == 0 else "actuation_failed"
    assert [record["type"] for record in records] == ["start", action_type, "profile_updated", action_type, "stop"]
    assert {record["session_id"] for record in records} == {event_logger.session_id}
    started, first, updated, second, stopped = records
    assert stopped["data"] == {"reason": "user_quit"}
    assert updated["data"]["tick_id"] == 1
    assert [
        (record["data"]["tick_id"], record["data"]["mode"], record["data"]["selected_scene"], record["data"]["target_playlist"])
        for record in (first, second)
    ] == [(1, "recovery", "work", "WORK"), (2, "recovery", "work", "NEW")]
    assert (
        started["data"]["version"],
        started["data"]["config"]["scenes"]["work"]["playlist"],
        updated["data"]["config"]["scenes"]["work"]["playlist"],
    ) == ("1.2.3", "WORK", "NEW")

    outcomes = [record for record in caplog.records if record.name == "Tunalo.Actions"]
    expected_level = logging.INFO if returncode == 0 else logging.WARNING
    assert [record.levelno for record in outcomes] == [expected_level, expected_level]
    failure = ("error='exit_code:1'",) if returncode else ()
    for record, expected in zip(
        outcomes,
        [
            ("tick_id=1", "target_playlist='WORK'"),
            ("tick_id=2", "target_playlist='NEW'"),
        ],
        strict=True,
    ):
        assert all(
            fragment in record.getMessage()
            for fragment in (
                *expected,
                "mode=recovery",
                f"executed={returncode == 0}",
                "selected_scene='工作'",
                "probabilities={'工作': 1.0}",
                *failure,
            )
        )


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


def test_stop_with_timeout_records_reason_once_even_when_worker_is_blocked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    executable = tmp_path / "wallpaper64.exe"
    executable.touch()
    (tmp_path / "config.json").write_text(
        json.dumps({getpass.getuser(): {"general": {"playlists": [{"name": "WORK", "items": ["one"]}]}}}),
        encoding="utf-8",
    )
    initial = Profile.model_validate(
        {
            "wallpaper_engine_path": str(executable),
            "weather": {"location": {"latitude": 31, "longitude": 121}},
            "scenes": {"work": {"name": "工作", "situation": {"activity": ["work"]}, "playlist": "WORK"}},
        }
    )
    ProfileStore(str(tmp_path)).commit(initial)
    config_store = ConfigStore(str(tmp_path))
    config_store.load_initial_profile()

    def open_state(_path: str, mode: str = "r", *, encoding: str | None = None) -> TextIO:
        return open(tmp_path / "state.json", mode, encoding=encoding)

    monkeypatch.setattr("core.state.persisted.open", open_state, raising=False)
    monkeypatch.setattr(
        "core.sensors.weather.fetch_weather",
        lambda *args, **kwargs: (_ for _ in ()).throw(requests.ConnectionError("offline")),
    )

    event_logger = JsonlEventLogger(str(tmp_path), session_id="shutdown01")
    scheduler = Scheduler(config_store, event_logger, app_version="1.2.3")
    scheduler.initialize()

    release = threading.Event()
    worker = threading.Thread(target=release.wait, args=(5.0,), daemon=True)
    worker.start()
    scheduler.running = True
    scheduler.thread = worker

    try:
        started_at = time.monotonic()
        scheduler.stop(reason="os_shutdown", timeout=0.05)
        elapsed = time.monotonic() - started_at
        scheduler.stop(reason="app_exit")
    finally:
        release.set()
        worker.join(timeout=1)

    assert elapsed < 1.0
    records = [json.loads(line) for line in next(tmp_path.glob("events-*.jsonl")).read_text(encoding="utf-8").splitlines()]
    assert [(record["session_id"], record["type"], record["data"]) for record in records] == [
        ("shutdown01", "stop", {"reason": "os_shutdown"}),
    ]


def test_scheduler_rebuilds_fresh_engine_when_replacement_migration_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    executable = tmp_path / "wallpaper64.exe"
    executable.touch()
    (tmp_path / "config.json").write_text(
        json.dumps({getpass.getuser(): {"general": {"playlists": [{"name": "WORK", "items": ["one"]}, {"name": "NEW", "items": ["two"]}]}}}),
        encoding="utf-8",
    )
    initial = Profile.model_validate(
        {
            "wallpaper_engine_path": str(executable),
            "weather": {"location": {"latitude": 31, "longitude": 121}},
            "scenes": {"work": {"name": "工作", "situation": {"activity": ["work"]}, "playlist": "WORK"}},
        }
    )
    ProfileStore(str(tmp_path)).commit(initial)
    manager = ConfigStore(str(tmp_path))
    manager.load_initial_profile()

    executed_commands: list[list[str]] = []

    class Process:
        def __init__(self, args: list[str], **kwargs: object) -> None:
            self.returncode = 0
            executed_commands.append(args)

        def wait(self, timeout: float) -> int:
            return 0

    def open_state(path: str, mode: str = "r", *, encoding: str | None = None) -> TextIO:
        return open(tmp_path / "state.json", mode, encoding=encoding)

    monkeypatch.setattr("core.runtime.executor.subprocess.Popen", Process)
    monkeypatch.setattr("core.runtime.executor.WEExecutor.keep_alive", lambda self: None)
    monkeypatch.setattr("win32gui.GetForegroundWindow", lambda: 0)
    monkeypatch.setattr("ctypes.windll.shell32.SHQueryUserNotificationState", lambda pointer: 0)
    monkeypatch.setattr("psutil.cpu_percent", lambda: 0.0)
    monkeypatch.setattr("core.state.persisted.open", open_state, raising=False)
    monkeypatch.setattr(
        "core.sensors.weather.fetch_weather",
        lambda *args, **kwargs: (_ for _ in ()).throw(requests.ConnectionError("offline")),
    )

    event_logger = JsonlEventLogger(str(tmp_path), session_id="rebuild00001")
    scheduler = Scheduler(manager, event_logger, app_version="1.2.3")
    scheduler.initialize()
    original_engine = scheduler.engine

    def broken_prepare(config: SchedulerConfig) -> object:
        raise RuntimeError("migration failed")

    monkeypatch.setattr(original_engine, "prepare_replacement", broken_prepare)

    updated = initial.model_copy(deep=True)
    updated.scenes["work"].playlist = "NEW"
    manager.replace_profile(updated)

    caplog.set_level(logging.ERROR, logger="Tunalo.Core")
    try:
        scheduler.start()
        deadline = time.monotonic() + 5
        while scheduler.last_tick_trace is None and time.monotonic() < deadline:
            time.sleep(0.01)
    finally:
        scheduler.stop()

    assert scheduler.engine is not original_engine
    assert scheduler._applied_revision == 2
    assert scheduler.last_tick_trace is not None
    assert scheduler.last_tick_trace.schedule.action.target_playlist == "NEW"
    assert any(cmd[-1] == "NEW" for cmd in executed_commands)
    assert any("Failed to migrate engine state" in record.getMessage() for record in caplog.records)
    records = [json.loads(line) for line in next(tmp_path.glob("events-*.jsonl")).read_text(encoding="utf-8").splitlines()]
    assert [record["type"] for record in records] == ["start", "profile_updated", "stop"]
    assert records[1]["data"]["config"]["scenes"]["work"]["playlist"] == "NEW"


def test_scheduler_persists_and_restores_weather_habituation_state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    executable = tmp_path / "wallpaper64.exe"
    executable.touch()
    (tmp_path / "config.json").write_text(
        json.dumps({getpass.getuser(): {"general": {"playlists": [{"name": "RAIN", "items": ["one"]}, {"name": "WORK", "items": ["two"]}]}}}),
        encoding="utf-8",
    )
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
    state_file = tmp_path / "state.json"

    def open_state(_path: str, mode: str = "r", *, encoding: str | None = None) -> TextIO:
        return open(state_file, mode, encoding=encoding)

    monkeypatch.setattr("core.state.persisted.open", open_state, raising=False)
    monkeypatch.setattr(
        "core.sensors.weather.fetch_weather",
        lambda *args, **kwargs: (_ for _ in ()).throw(requests.ConnectionError("offline")),
    )

    base = datetime(2026, 12, 18, 9, 0)

    def drizzle_at(hours: float) -> Context:
        return Context(time=(base + timedelta(hours=hours)).timetuple(), weather=WeatherData(type=WeatherType.LIGHT_DRIZZLE))

    event_logger = JsonlEventLogger(str(tmp_path), session_id="weather00001")
    first = Scheduler(manager, event_logger, app_version="1.2.3")
    first.initialize()
    fresh_claim = first.engine.selector.select(drizzle_at(0)).evaluations[Dimension.WEATHER].signal_for(Weather.RAIN).claim
    aged_claim = first.engine.selector.select(drizzle_at(12)).evaluations[Dimension.WEATHER].signal_for(Weather.RAIN).claim
    first.engine.save_persisted_state()

    first.pause(60)
    first.resume()

    restored = Scheduler(manager, event_logger, app_version="1.2.3")
    restored.initialize()
    restored_claim = restored.engine.selector.select(drizzle_at(19)).evaluations[Dimension.WEATHER].signal_for(Weather.RAIN).claim

    assert not restored.paused
    assert 0.0 < restored_claim < aged_claim < fresh_claim


def _stub_engine_boundaries(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *playlists: str) -> tuple[str, list[list[str]]]:
    executable = tmp_path / "wallpaper64.exe"
    executable.touch()
    (tmp_path / "config.json").write_text(
        json.dumps({getpass.getuser(): {"general": {"playlists": [{"name": name, "items": ["item-1"]} for name in playlists]}}}),
        encoding="utf-8",
    )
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
