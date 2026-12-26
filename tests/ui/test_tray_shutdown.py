from __future__ import annotations

import getpass
import json
from pathlib import Path

import pystray
import pytest
import requests

from app.event_logger import JsonlEventLogger
from configurations.profile import Profile
from configurations.profile_store import ProfileStore
from core.runtime.config_store import ConfigStore
from core.runtime.scheduler import Scheduler
from ui.tray import TrayIcon

WM_QUERYENDSESSION = 0x0011
WM_ENDSESSION = 0x0016


def _tray(tmp_path: Path, *, session_id: str = "tray00000001") -> tuple[TrayIcon, Scheduler]:
    scheduler = Scheduler(ConfigStore(str(tmp_path)), JsonlEventLogger(str(tmp_path), session_id=session_id))
    return TrayIcon(scheduler), scheduler


def test_query_end_session_allows_shutdown_without_stopping_scheduler(tmp_path: Path) -> None:
    tray, scheduler = _tray(tmp_path)
    scheduler.running = True

    result = tray.icon._message_handlers[WM_QUERYENDSESSION](0, 0)

    assert result == 1
    assert scheduler.running is True
    assert list(tmp_path.glob("events-*.jsonl")) == []


def test_end_session_cancelled_does_not_stop_scheduler_or_icon(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    tray, scheduler = _tray(tmp_path)
    scheduler.running = True
    stopped_icon: list[bool] = []
    monkeypatch.setattr(pystray.Icon, "stop", lambda self: stopped_icon.append(True))

    tray.icon._message_handlers[WM_ENDSESSION](0, 0)

    assert scheduler.running is True
    assert stopped_icon == []
    assert list(tmp_path.glob("events-*.jsonl")) == []


def test_end_session_confirmed_stops_scheduler_with_os_shutdown_reason(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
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
            "scenes": {"work": {"name": "工作", "associations": {"activity": ["work"]}, "playlist": "WORK"}},
        }
    )
    ProfileStore(str(tmp_path)).commit(initial)
    config_store = ConfigStore(str(tmp_path))
    config_store.load_initial_profile()

    def open_state(_path: str, mode: str = "r", *, encoding: str | None = None):
        return open(tmp_path / "state.json", mode, encoding=encoding)

    monkeypatch.setattr("core.state.persisted.open", open_state, raising=False)
    monkeypatch.setattr(
        "core.sensors.weather.fetch_weather",
        lambda *args, **kwargs: (_ for _ in ()).throw(requests.ConnectionError("offline")),
    )

    scheduler = Scheduler(config_store, JsonlEventLogger(str(tmp_path), session_id="shutdown0001"))
    scheduler.initialize()
    tray = TrayIcon(scheduler)
    scheduler.running = True
    stopped_icon: list[bool] = []
    monkeypatch.setattr(pystray.Icon, "stop", lambda self: stopped_icon.append(True))

    tray.icon._message_handlers[WM_ENDSESSION](1, 0)

    assert scheduler.running is False
    assert stopped_icon == [True]
    record = json.loads(next(tmp_path.glob("events-*.jsonl")).read_text(encoding="utf-8"))
    assert (record["session_id"], record["type"], record["data"]) == ("shutdown0001", "stop", {"reason": "os_shutdown"})
