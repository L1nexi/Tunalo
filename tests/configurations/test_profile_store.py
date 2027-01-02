from __future__ import annotations

import json
from pathlib import Path
from unittest import mock

import pytest

from configurations.profile import Profile
from configurations.profile_store import (
    PROFILE_FILE_NAME,
    ProfileStore,
    ProfileStoreError,
    UnsupportedProfileVersion,
)


def _profile(*, playlist: str = "WORK") -> Profile:
    return Profile.model_validate(
        {
            "wallpaper_engine_path": r"C:\Wallpaper Engine\wallpaper64.exe",
            "weather": {
                "location": {
                    "latitude": 31.2304,
                    "longitude": 121.4737,
                },
            },
            "scenes": {"day_work": {"name": "日间工作", "situation": {"time": ["day"], "activity": ["work"]}, "playlist": playlist}},
        }
    )


def test_profile_store_missing_file_returns_none(tmp_path):
    store = ProfileStore(str(tmp_path))

    assert store.load() is None


def test_profile_store_commit_round_trips_scene_definition(tmp_path):
    store = ProfileStore(str(tmp_path))

    committed = store.commit(_profile())

    assert store.load() == committed
    payload = json.loads((tmp_path / PROFILE_FILE_NAME).read_text(encoding="utf-8"))
    assert payload["version"] == 5
    assert payload["weather"] == {"location": {"latitude": 31.2304, "longitude": 121.4737}}
    assert payload["scenes"]["day_work"] == {"name": "日间工作", "playlist": "WORK", "situation": {"time": ["day"], "activity": ["work"]}}


def test_profile_store_commit_replaces_previous_profile(tmp_path):
    store = ProfileStore(str(tmp_path))

    store.commit(_profile())
    committed = store.commit(_profile(playlist="NEW"))

    assert store.load() == committed
    assert committed.scenes["day_work"].playlist == "NEW"


def test_profile_store_invalid_json_is_an_explicit_read_error(tmp_path):
    (tmp_path / PROFILE_FILE_NAME).write_text("{invalid", encoding="utf-8")
    store = ProfileStore(str(tmp_path))

    with pytest.raises(ProfileStoreError, match="profile_invalid"):
        store.load()


def test_profile_store_failed_replace_preserves_previous_profile(tmp_path):
    store = ProfileStore(str(tmp_path))
    current = store.commit(_profile())

    with mock.patch("configurations.profile_store.os.replace", side_effect=OSError("busy")):
        with pytest.raises(ProfileStoreError, match="profile_write_failed"):
            store.commit(_profile(playlist="NEW"))

    assert store.load() == current
    assert list(tmp_path.glob(".profile-*.tmp")) == []


def test_profile_store_commit_round_trips_minimal_empty_profile(tmp_path: Path) -> None:
    store = ProfileStore(str(tmp_path))
    minimal = Profile(wallpaper_engine_path=r"C:\Wallpaper Engine\wallpaper64.exe")

    committed = store.commit(minimal)

    assert store.load() == committed
    payload = json.loads((tmp_path / PROFILE_FILE_NAME).read_text(encoding="utf-8"))
    assert payload["version"] == 5
    assert payload["weather"] == {"location": None}
    assert payload["scenes"] == {}
    assert payload["evergreen"] == {}


def test_profile_store_rejects_legacy_v4_profile(tmp_path):
    legacy = {
        "version": 4,
        "setup_complete": True,
        "wallpaper_engine_path": r"C:\Wallpaper Engine\wallpaper64.exe",
        "weather": {"location": {"name": "上海", "latitude": 31.2304, "longitude": 121.4737}},
        "scenes": {"day_work": {"name": "日间工作", "associations": {"time": ["day"], "activity": ["work"]}, "playlist": "WORK"}},
    }
    (tmp_path / PROFILE_FILE_NAME).write_text(json.dumps(legacy), encoding="utf-8")
    store = ProfileStore(str(tmp_path))

    with pytest.raises(UnsupportedProfileVersion) as exc:
        store.load()

    assert (exc.value.version, exc.value.supported_version) == (4, 5)
