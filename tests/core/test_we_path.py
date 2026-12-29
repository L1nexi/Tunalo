from __future__ import annotations

from pathlib import Path

import pytest

from core.runtime.we_path import (
    detect_wallpaper_engine_path,
    find_we_config_json,
    validate_wallpaper_engine_path,
)


def test_configured_wallpaper_engine_executable_is_validated(tmp_path: Path) -> None:
    executable = tmp_path / "wallpaper64.exe"
    executable.write_text("fake", encoding="utf-8")

    assert validate_wallpaper_engine_path(str(executable)) == str(executable)


def test_missing_or_empty_configured_wallpaper_engine_executable_is_rejected() -> None:
    assert validate_wallpaper_engine_path(r"Z:\missing\wallpaper64.exe") is None
    assert validate_wallpaper_engine_path("") is None


def test_detect_wallpaper_engine_path_finds_executable_in_steam_library(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    we_dir = tmp_path / "steamapps" / "common" / "wallpaper_engine"
    we_dir.mkdir(parents=True)
    executable = we_dir / "wallpaper64.exe"
    executable.write_text("fake", encoding="utf-8")

    monkeypatch.setattr("core.runtime.we_path._steam_install_path", lambda: str(tmp_path))
    monkeypatch.setattr("core.runtime.we_path._parse_library_folders", lambda _steam: [str(tmp_path)])

    assert detect_wallpaper_engine_path() == str(executable)


def test_wallpaper_engine_config_is_found_beside_resolved_executable(tmp_path: Path) -> None:
    executable = tmp_path / "wallpaper64.exe"
    executable.write_text("fake", encoding="utf-8")
    config = tmp_path / "config.json"
    config.write_text("{}", encoding="utf-8")

    assert find_we_config_json(str(executable)) == str(config)


def test_missing_wallpaper_engine_config_is_reported(tmp_path: Path) -> None:
    executable = tmp_path / "wallpaper64.exe"
    executable.write_text("fake", encoding="utf-8")

    assert find_we_config_json(str(executable)) is None
