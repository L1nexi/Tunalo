from __future__ import annotations

import getpass
import json
from pathlib import Path
from typing import NoReturn

from app.startup import StartupResult, ensure_initial_profile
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
                    "name": "上海",
                    "latitude": 31.2304,
                    "longitude": 121.4737,
                },
            },
            "scenes": {"day_work": {"name": "日间工作", "situation": {"time": ["day"], "activity": ["work"]}, "playlist": "WORK"}},
        }
    )


def test_startup_auto_creates_minimal_profile_when_we_is_detected(tmp_path: Path) -> None:
    manager = ConfigStore(str(tmp_path / "profile"))
    executable = _make_we_dir(tmp_path)
    launched = False

    class SetupProcess:
        @staticmethod
        def wait() -> int:
            nonlocal launched
            launched = True
            return 0

    result = ensure_initial_profile(
        manager,
        SetupProcess,
        resolve_we_path=lambda _configured: str(executable),
        default_language="zh",
    )

    assert result == StartupResult(ready=True, open_onboarding=True)
    assert launched is False
    profile = manager.get_profile()
    assert profile is not None
    assert profile.wallpaper_engine_path == str(executable)
    assert profile.language == "zh"
    assert profile.weather.location is None
    assert profile.scenes == {}
    assert profile.evergreen == {}


def test_startup_falls_back_to_setup_when_we_not_detected(tmp_path: Path) -> None:
    manager = ConfigStore(str(tmp_path / "profile"))
    draft = _profile(tmp_path)

    class SetupProcess:
        @staticmethod
        def wait() -> int:
            manager.create_initial_profile(draft)
            return 0

    result = ensure_initial_profile(
        manager,
        SetupProcess,
        resolve_we_path=lambda _configured: None,
    )

    assert result == StartupResult(ready=True, open_onboarding=True)
    assert manager.get_profile() == draft
    config = manager.get_config()
    assert config is not None
    assert config.scenes["day_work"].playlist == "WORK"


def test_startup_falls_back_to_setup_when_detected_we_config_is_unreadable(tmp_path: Path) -> None:
    manager = ConfigStore(str(tmp_path / "profile"))
    executable = tmp_path / "wallpaper64.exe"
    executable.write_text("fake", encoding="utf-8")
    launched = False

    class SetupProcess:
        @staticmethod
        def wait() -> int:
            nonlocal launched
            launched = True
            return 0

    result = ensure_initial_profile(
        manager,
        SetupProcess,
        resolve_we_path=lambda _configured: str(executable),
    )

    assert launched is True
    assert result == StartupResult(ready=False, open_onboarding=False)
    assert manager.get_profile() is None


def test_startup_loads_existing_profile_without_onboarding(tmp_path: Path) -> None:
    manager = ConfigStore(str(tmp_path / "profile"))
    draft = _profile(tmp_path)
    manager.create_initial_profile(draft)

    def unexpected_launch() -> NoReturn:
        raise AssertionError("setup should not launch when profile exists")

    result = ensure_initial_profile(manager, unexpected_launch)

    assert result == StartupResult(ready=True, open_onboarding=False)
    assert manager.get_profile() == draft
