from __future__ import annotations

import getpass
import json
from pathlib import Path

import pytest

from configurations.profile import Profile
from configurations.profile_store import ProfileStore
from core.runtime.config_store import (
    ConfigStore,
    ProfileAlreadyExists,
    ProfileApplyFailed,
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


def _profile(wallpaper_engine_path: str, *, playlist: str = "WORK", scene_name: str = "日间工作") -> Profile:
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
            "scenes": {"day_work": {"name": scene_name, "situation": {"time": ["day"], "activity": ["work"]}, "playlist": playlist}},
        }
    )


def test_load_initial_profile_publishes_snapshot_and_is_idempotent(tmp_path: Path) -> None:
    executable = _wallpaper_engine_path(tmp_path, ("WORK", 7))
    profile = _profile(executable)
    ProfileStore(str(tmp_path)).commit(profile)
    published: list[Profile] = []
    manager = ConfigStore(str(tmp_path), on_profile_published=published.append)

    assert manager.revision == 0
    assert manager.get_config() is None
    assert manager.get_config_snapshot() is None
    assert manager.get_scene_name("day_work") is None

    manager.load_initial_profile()
    manager.load_initial_profile()

    assert manager.revision == 1
    assert manager.get_profile() == profile
    snapshot = manager.get_config_snapshot()
    assert snapshot is not None
    assert snapshot.revision == 1
    assert snapshot.config == manager.get_config()
    assert snapshot.config.scenes["day_work"].item_count == 7
    assert manager.get_scene_name("day_work") == "日间工作"
    assert manager.get_scene_name("missing") is None
    assert published == [profile]


def test_load_initial_profile_without_persisted_profile_raises(tmp_path: Path) -> None:
    manager = ConfigStore(str(tmp_path))

    with pytest.raises(ProfileNotFoundError):
        manager.load_initial_profile()


def test_create_initial_profile_validates_persists_and_publishes(tmp_path: Path) -> None:
    executable = _wallpaper_engine_path(tmp_path, ("WORK", 7))
    draft = _profile(executable)
    published: list[Profile] = []
    manager = ConfigStore(str(tmp_path), on_profile_published=published.append)

    committed = manager.create_initial_profile(draft)

    assert committed == draft
    assert manager.revision == 1
    assert manager.get_profile() == draft
    config = manager.get_config()
    assert config is not None
    assert config.scenes["day_work"].item_count == 7
    assert manager.get_scene_name("day_work") == "日间工作"
    assert published == [draft]

    reloaded = ConfigStore(str(tmp_path))
    reloaded.load_initial_profile()
    reloaded_config = reloaded.get_config()
    assert reloaded.get_profile() == draft
    assert reloaded_config is not None
    assert reloaded_config.scenes["day_work"].item_count == 7


def test_create_initial_profile_rejects_existing_persisted_profile(tmp_path: Path) -> None:
    executable = _wallpaper_engine_path(tmp_path, ("WORK", 1), ("NEW", 2))
    current = _profile(executable)
    replacement = _profile(executable, playlist="NEW")
    ProfileStore(str(tmp_path)).commit(current)
    manager = ConfigStore(str(tmp_path))

    with pytest.raises(ProfileAlreadyExists):
        manager.create_initial_profile(replacement)


def test_replace_profile_requires_loaded_profile(tmp_path: Path) -> None:
    executable = _wallpaper_engine_path(tmp_path, ("WORK", 1))
    manager = ConfigStore(str(tmp_path))

    with pytest.raises(ProfileNotFoundError):
        manager.replace_profile(_profile(executable))


def test_replace_profile_validates_executable_and_config_without_mutating_snapshot(tmp_path: Path) -> None:
    executable = _wallpaper_engine_path(tmp_path, ("WORK", 7), ("NEW", 3))
    initial = _profile(executable, playlist="WORK")
    ProfileStore(str(tmp_path)).commit(initial)
    published: list[Profile] = []
    manager = ConfigStore(str(tmp_path), on_profile_published=published.append)
    manager.load_initial_profile()

    missing_exe = initial.model_copy(deep=True)
    missing_exe.wallpaper_engine_path = str(tmp_path / "missing-wallpaper64.exe")
    with pytest.raises(ProfileApplyFailed) as exe_exc:
        manager.replace_profile(missing_exe)
    assert exe_exc.value.stage == "compile"
    assert str(exe_exc.value) == "wallpaper_engine_executable_not_found"

    other_dir = tmp_path / "no-config"
    other_dir.mkdir()
    exe_without_config = other_dir / "wallpaper64.exe"
    exe_without_config.write_text("fake", encoding="utf-8")
    missing_cfg = initial.model_copy(deep=True)
    missing_cfg.wallpaper_engine_path = str(exe_without_config)
    with pytest.raises(ProfileApplyFailed) as cfg_exc:
        manager.replace_profile(missing_cfg)
    assert cfg_exc.value.stage == "compile"
    assert str(cfg_exc.value) == "wallpaper_engine_config_not_found"

    assert manager.revision == 1
    assert manager.get_scene_name("day_work") == "日间工作"
    after_failed = manager.get_config()
    assert after_failed is not None
    assert after_failed.scenes["day_work"].playlist == "WORK"
    assert after_failed.scenes["day_work"].item_count == 7
    assert published == [initial]


def test_replace_profile_publishes_new_revision_and_survives_listener_error(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    executable = _wallpaper_engine_path(tmp_path, ("WORK", 7), ("NEW", 3))
    initial = _profile(executable, playlist="WORK", scene_name="日间工作")
    ProfileStore(str(tmp_path)).commit(initial)
    calls: list[Profile] = []

    def flaky_listener(profile: Profile) -> None:
        calls.append(profile)
        if len(calls) == 2:
            raise RuntimeError("listener boom")

    manager = ConfigStore(str(tmp_path), on_profile_published=flaky_listener)
    manager.load_initial_profile()

    updated = _profile(executable, playlist="NEW", scene_name="新工作")
    committed = manager.replace_profile(updated)

    assert committed == updated
    assert manager.revision == 2
    assert manager.get_scene_name("day_work") == "新工作"
    snapshot = manager.get_config_snapshot()
    assert snapshot is not None
    assert snapshot.revision == 2
    assert snapshot.config.scenes["day_work"].playlist == "NEW"
    assert snapshot.config.scenes["day_work"].item_count == 3
    assert [item.scenes["day_work"].playlist for item in calls] == ["WORK", "NEW"]
    assert any("Profile change listener failed" in record.getMessage() for record in caplog.records)


def test_config_store_resolves_evergreen_name_as_playlist(tmp_path: Path) -> None:
    executable = _wallpaper_engine_path(tmp_path, ("WORK", 7), ("FRIEREN", 4))
    profile = Profile.model_validate(
        {
            "wallpaper_engine_path": executable,
            "weather": {"location": {"name": "上海", "latitude": 31.2304, "longitude": 121.4737}},
            "scenes": {"day_work": {"name": "日间工作", "situation": {"time": ["day"]}, "playlist": "WORK"}},
            "evergreen": {"ev_frieren": {"playlist": "FRIEREN", "share": 0.2}},
        }
    )
    ProfileStore(str(tmp_path)).commit(profile)
    manager = ConfigStore(str(tmp_path))
    manager.load_initial_profile()

    assert manager.get_scene_name("day_work") == "日间工作"
    assert manager.get_scene_name("ev_frieren") == "FRIEREN"
