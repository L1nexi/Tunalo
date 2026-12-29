from __future__ import annotations

import getpass
import json
from pathlib import Path
from typing import NoReturn

import pytest

from app.session import AppSession, StartupOutcome
from configurations.profile import Profile
from core.runtime.config_store import ConfigStore


def _make_we_dir(tmp_path: Path) -> Path:
    executable = tmp_path / "wallpaper64.exe"
    executable.write_text("fake", encoding="utf-8")
    config = {
        getpass.getuser(): {
            "general": {
                "playlists": [
                    {"name": "WORK", "items": ["item-1", "item-2"]},
                ]
            }
        }
    }
    (tmp_path / "config.json").write_text(json.dumps(config), encoding="utf-8")
    return executable


def _profile(tmp_path: Path) -> Profile:
    executable = _make_we_dir(tmp_path)
    return Profile.model_validate(
        {
            "wallpaper_engine_path": str(executable),
            "weather": {
                "location": {
                    "latitude": 31.2304,
                    "longitude": 121.4737,
                },
            },
            "scenes": {"day_work": {"name": "日间工作", "situation": {"time": ["day"], "activity": ["work"]}, "playlist": "WORK"}},
        }
    )


def _session(tmp_path: Path) -> AppSession:
    return AppSession(str(tmp_path / "profile"), str(tmp_path / "data"))


def test_startup_auto_creates_minimal_profile_when_we_is_detected(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = _session(tmp_path)
    manager = ConfigStore(session.config_dir)
    executable = _make_we_dir(tmp_path)
    launched = False

    class SetupProcess:
        @staticmethod
        def wait() -> int:
            nonlocal launched
            launched = True
            return 0

    monkeypatch.setattr("app.session.detect_wallpaper_engine_path", lambda: str(executable))
    monkeypatch.setattr(session, "_spawn_window_subprocess", lambda *_args, **_kwargs: SetupProcess())

    result = session._ensure_initial_profile(manager, 38417, default_language="zh")

    assert result == StartupOutcome(ready=True, open_onboarding=True)
    assert launched is False
    profile = manager.get_profile()
    assert profile is not None
    assert profile.wallpaper_engine_path == str(executable)
    assert profile.language == "zh"
    assert profile.weather.location is None
    assert profile.scenes == {}
    assert profile.evergreen == {}


def test_startup_falls_back_to_setup_when_we_not_detected(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = _session(tmp_path)
    manager = ConfigStore(session.config_dir)
    draft = _profile(tmp_path)

    class SetupProcess:
        @staticmethod
        def wait() -> int:
            manager.create_initial_profile(draft)
            return 0

    monkeypatch.setattr("app.session.detect_wallpaper_engine_path", lambda: None)
    monkeypatch.setattr(session, "_spawn_window_subprocess", lambda *_args, **_kwargs: SetupProcess())

    result = session._ensure_initial_profile(manager, 38417)

    assert result == StartupOutcome(ready=True, open_onboarding=True)
    assert manager.get_profile() == draft
    config = manager.get_config()
    assert config is not None
    assert config.scenes["day_work"].playlist == "WORK"


def test_startup_falls_back_to_setup_when_detected_we_config_is_unreadable(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = _session(tmp_path)
    manager = ConfigStore(session.config_dir)
    executable = tmp_path / "wallpaper64.exe"
    executable.write_text("fake", encoding="utf-8")
    launched = False

    class SetupProcess:
        @staticmethod
        def wait() -> int:
            nonlocal launched
            launched = True
            return 0

    monkeypatch.setattr("app.session.detect_wallpaper_engine_path", lambda: str(executable))
    monkeypatch.setattr(session, "_spawn_window_subprocess", lambda *_args, **_kwargs: SetupProcess())

    result = session._ensure_initial_profile(manager, 38417)

    assert launched is True
    assert result == StartupOutcome(ready=False, open_onboarding=False)
    assert manager.get_profile() is None


def test_startup_loads_existing_profile_without_onboarding(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = _session(tmp_path)
    manager = ConfigStore(session.config_dir)
    draft = _profile(tmp_path)
    manager.create_initial_profile(draft)

    def unexpected_launch(*_args: object, **_kwargs: object) -> NoReturn:
        raise AssertionError("setup should not launch when profile exists")

    monkeypatch.setattr(session, "_spawn_window_subprocess", unexpected_launch)

    result = session._ensure_initial_profile(manager, 38417)

    assert result == StartupOutcome(ready=True, open_onboarding=False)
    assert manager.get_profile() == draft
