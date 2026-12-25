from __future__ import annotations

import getpass
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from configurations.profile import Profile
from configurations.profile_store import ProfileStore
from core.runtime.engine import Engine
from core.runtime.profile_manager import (
    ProfileAlreadyExists,
    ProfileApplyFailed,
    ProfileApplyUnavailable,
    ProfileManager,
    ProfileNotFoundError,
)


def _wallpaper_engine_path(tmp_path: Path, *playlists: tuple[str, int]) -> str:
    executable = tmp_path / "wallpaper64.exe"
    executable.write_text("fake", encoding="utf-8")
    config = {
        getpass.getuser(): {
            "general": {"playlists": [{"name": name, "items": [f"item-{index}" for index in range(count)]} for name, count in playlists]}
        }
    }
    (tmp_path / "config.json").write_text(json.dumps(config), encoding="utf-8")
    return str(executable)


def _profile(wallpaper_engine_path: str, *, playlist: str = "WORK") -> Profile:
    return Profile.model_validate(
        {
            "wallpaper_engine_path": wallpaper_engine_path,
            "weather": {
                "location": {
                    "name": "上海",
                    "latitude": 31.2304,
                    "longitude": 121.4737,
                },
            },
            "scenes": {"day_work": {"name": "日间工作", "associations": {"time": ["day"], "activity": ["work"]}, "playlist": playlist}},
        }
    )


def test_profile_manager_initializes_from_persisted_profile(tmp_path: Path):
    executable = _wallpaper_engine_path(tmp_path, ("WORK", 7))
    profile = _profile(executable)
    ProfileStore(str(tmp_path)).commit(profile)
    manager = ProfileManager(str(tmp_path))
    manager.load_initial_profile()

    config = manager.compile_initial_config()

    assert config.scenes["day_work"].item_count == 7
    assert manager.get_profile() == profile


def test_load_initial_profile_without_persisted_profile_raises(tmp_path: Path):
    manager = ProfileManager(str(tmp_path))

    with pytest.raises(ProfileNotFoundError):
        manager.load_initial_profile()


def test_create_initial_profile_validates_persists_and_publishes(tmp_path: Path):
    executable = _wallpaper_engine_path(tmp_path, ("WORK", 7))
    draft = _profile(executable)
    manager = ProfileManager(str(tmp_path))

    committed = manager.create_initial_profile(draft)

    assert committed == draft
    assert manager.get_profile() == draft
    assert manager.compile_initial_config().scenes["day_work"].item_count == 7

    reloaded = ProfileManager(str(tmp_path))
    reloaded.load_initial_profile()
    assert reloaded.get_profile() == draft
    assert reloaded.compile_initial_config().scenes["day_work"].item_count == 7


def test_create_initial_profile_rejects_existing_persisted_profile(tmp_path: Path):
    executable = _wallpaper_engine_path(tmp_path, ("WORK", 1), ("NEW", 2))
    current = _profile(executable)
    replacement = _profile(executable, playlist="NEW")
    ProfileStore(str(tmp_path)).commit(current)
    manager = ProfileManager(str(tmp_path))

    with pytest.raises(ProfileAlreadyExists):
        manager.create_initial_profile(replacement)


def test_profile_application_is_unavailable_before_startup(tmp_path: Path):
    executable = _wallpaper_engine_path(tmp_path, ("WORK", 1))
    manager = ProfileManager(str(tmp_path))

    with pytest.raises(ProfileApplyUnavailable):
        manager.apply_profile(_profile(executable), timeout=1)


def test_get_config_tracks_initial_compile_and_atomic_hot_updates(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    executable = _wallpaper_engine_path(tmp_path, ("WORK", 7), ("NEW", 3))
    initial = _profile(executable, playlist="WORK")
    ProfileStore(str(tmp_path)).commit(initial)
    manager = ProfileManager(str(tmp_path))
    manager.load_initial_profile()

    assert manager.get_config() is None

    compiled = manager.compile_initial_config()
    cached = manager.get_config()
    assert cached is not None
    assert cached == compiled
    assert cached.scenes["day_work"].item_count == 7

    monkeypatch.setattr("win32gui.GetForegroundWindow", lambda: 0)
    monkeypatch.setattr("ctypes.windll.shell32.SHQueryUserNotificationState", lambda pointer: 0)
    monkeypatch.setattr("psutil.cpu_percent", lambda: 0.0)
    engine = Engine.from_config(compiled)
    manager.accept_updates()

    bad = initial.model_copy(deep=True)
    bad.wallpaper_engine_path = str(tmp_path / "missing-wallpaper64.exe")
    with pytest.raises(ProfileApplyFailed):
        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(manager.apply_profile, bad, timeout=2)
            manager.process_pending(engine)
            future.result(timeout=2)

    after_failed = manager.get_config()
    assert after_failed is not None
    assert after_failed.scenes["day_work"].playlist == "WORK"
    assert after_failed.scenes["day_work"].item_count == 7

    updated = initial.model_copy(deep=True)
    updated.scenes["day_work"].playlist = "NEW"
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(manager.apply_profile, updated, timeout=2)
        assert manager.process_pending(engine) is True
        future.result(timeout=2)

    after_update = manager.get_config()
    assert after_update is not None
    assert after_update.scenes["day_work"].playlist == "NEW"
    assert after_update.scenes["day_work"].item_count == 3
