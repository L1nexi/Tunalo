from __future__ import annotations

from pathlib import Path
from typing import NoReturn

from app.session import StartupOutcome, ensure_initial_profile
from configurations.profile import Profile
from core.runtime.config_store import ConfigStore
from tests.helpers import make_we_dir


def _profile(tmp_path: Path) -> Profile:
    executable = make_we_dir(tmp_path, [("WORK", ("item-1", "item-2"))])
    return Profile.model_validate(
        {
            "wallpaper_engine_path": str(executable),
            "weather": {"location": {"latitude": 31.2304, "longitude": 121.4737}},
            "scenes": {"day_work": {"name": "日间工作", "situation": {"time": ["day"], "activity": ["work"]}, "playlist": "WORK"}},
        }
    )


def test_startup_auto_creates_minimal_profile_when_we_is_detected(tmp_path: Path) -> None:
    manager = ConfigStore(str(tmp_path / "profile"))
    executable = make_we_dir(tmp_path, [("WORK", ("item-1", "item-2"))])
    launched = False

    def run_setup() -> None:
        nonlocal launched
        launched = True

    result = ensure_initial_profile(
        manager,
        run_setup=run_setup,
        detect_we_path=lambda: str(executable),
        default_language="zh",
    )

    assert result == StartupOutcome(ready=True, open_onboarding=True)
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

    result = ensure_initial_profile(
        manager,
        run_setup=lambda: manager.create_initial_profile(draft),
        detect_we_path=lambda: None,
    )

    assert result == StartupOutcome(ready=True, open_onboarding=True)
    assert manager.get_profile() == draft
    config = manager.get_config()
    assert config is not None
    assert config.scenes["day_work"].playlist == "WORK"


def test_startup_falls_back_to_setup_when_detected_we_config_is_unreadable(tmp_path: Path) -> None:
    manager = ConfigStore(str(tmp_path / "profile"))
    executable = tmp_path / "wallpaper64.exe"
    executable.write_text("fake", encoding="utf-8")
    launched = False

    def run_setup() -> None:
        nonlocal launched
        launched = True

    result = ensure_initial_profile(
        manager,
        run_setup=run_setup,
        detect_we_path=lambda: str(executable),
    )

    assert launched is True
    assert result == StartupOutcome(ready=False, open_onboarding=False)
    assert manager.get_profile() is None


def test_startup_loads_existing_profile_without_onboarding(tmp_path: Path) -> None:
    manager = ConfigStore(str(tmp_path / "profile"))
    draft = _profile(tmp_path)
    manager.create_initial_profile(draft)

    def unexpected_launch() -> NoReturn:
        raise AssertionError("setup should not launch when profile exists")

    result = ensure_initial_profile(
        manager,
        run_setup=unexpected_launch,
        detect_we_path=lambda: None,
    )

    assert result == StartupOutcome(ready=True, open_onboarding=False)
    assert manager.get_profile() == draft
