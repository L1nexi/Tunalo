from __future__ import annotations

import getpass
import json
from typing import Any

from core.models.scheduling import FactualPlaylistState, FactualPlaylistStatus
from core.runtime.we_path import find_we_config_json


class WEConfigReadError(Exception):
    def __init__(self, code: str, config_json: str | None = None):
        super().__init__(code)
        self.code = code
        self.config_json = config_json


class WEConfigProber:
    def __init__(self, we_exe_path: str, *, username: str | None = None):
        self.we_exe_path = we_exe_path
        self._username = username

    def check_readable(self) -> None:
        """Verify Wallpaper Engine config.json exists and parses as a JSON object.

        Raises:
            WEConfigReadError: When config.json is missing, unreadable, or not a
                JSON object.
        """
        self._load_config()

    def probe_playlist(self) -> FactualPlaylistState:
        try:
            config_json, data = self._load_config()
        except WEConfigReadError as exc:
            return FactualPlaylistState(
                status=FactualPlaylistStatus.UNKNOWN,
                source=exc.config_json,
                issue=exc.code,
            )

        general = _user_general(data, self._username)
        if general is None:
            return FactualPlaylistState(
                status=FactualPlaylistStatus.NO_PLAYLIST,
                source=config_json,
            )

        wallpaper_config = general.get("wallpaperconfig")
        raw_layout = wallpaper_config.get("layout") if isinstance(wallpaper_config, dict) else None
        layout = raw_layout if isinstance(raw_layout, int) and not isinstance(raw_layout, bool) else None
        selected_wallpapers = wallpaper_config.get("selectedwallpapers") if isinstance(wallpaper_config, dict) else None
        display_count = len(selected_wallpapers) if isinstance(selected_wallpapers, dict) else None
        sorted_names = tuple(sorted(_extract_current_playlist_names(selected_wallpapers)))
        if not sorted_names:
            return FactualPlaylistState(
                status=FactualPlaylistStatus.NO_PLAYLIST,
                playlists=(),
                layout=layout,
                display_count=display_count,
                source=config_json,
            )
        if len(sorted_names) > 1:
            return FactualPlaylistState(
                status=FactualPlaylistStatus.AMBIGUOUS,
                playlists=sorted_names,
                layout=layout,
                display_count=display_count,
                source=config_json,
                issue="multiple_wallpaper_playlists",
            )
        return FactualPlaylistState(
            status=FactualPlaylistStatus.PLAYLIST,
            playlists=sorted_names,
            layout=layout,
            display_count=display_count,
            source=config_json,
        )

    def scan_playlist_names(self) -> list[str]:
        """Return playlist names declared in WE config.

        Raises:
            WEConfigReadError: When config.json is missing, unreadable, or not a
                JSON object.
        """
        _config_json, data = self._load_config()
        general = _user_general(data, self._username)
        if general is None:
            return []

        playlists = general.get("playlists", [])
        if not isinstance(playlists, list):
            return []

        names: list[str] = []
        for playlist in playlists:
            if not isinstance(playlist, dict):
                continue
            name = playlist.get("name")
            if not isinstance(name, str):
                continue
            normalized = name.strip()
            if normalized:
                names.append(normalized)
        return names

    def probe_item_counts(self) -> dict[str, int]:
        """Return wallpaper count per playlist from WE config.

        Raises:
            WEConfigReadError: When config.json is missing, unreadable, or not a
                JSON object.
        """
        _config_json, data = self._load_config()

        general = _user_general(data, self._username)
        if general is None:
            return {}

        playlists = general.get("playlists", [])
        if not isinstance(playlists, list):
            return {}

        result: dict[str, int] = {}
        for playlist in playlists:
            if not isinstance(playlist, dict):
                continue
            name = playlist.get("name")
            if not isinstance(name, str):
                continue
            normalized = name.strip()
            if not normalized:
                continue
            items = playlist.get("items")
            if isinstance(items, list):
                result[normalized] = len(items)
        return result

    def _load_config(self) -> tuple[str, dict[str, Any]]:
        """Load WE config.json as a dictionary.

        Raises:
            WEConfigReadError: When config.json is missing, unreadable, or not a
                JSON object.
        """
        config_json = find_we_config_json(self.we_exe_path)
        if config_json is None:
            raise WEConfigReadError("wallpaper_engine_config_not_found")

        try:
            with open(config_json, encoding="utf-8") as f:
                data = json.load(f)
        except Exception as exc:
            raise WEConfigReadError(
                "wallpaper_engine_config_read_failed",
                config_json,
            ) from exc

        if not isinstance(data, dict):
            raise WEConfigReadError(
                "unexpected_wallpaper_engine_config_format",
                config_json,
            )
        return config_json, data


def _user_general(data: dict[str, Any], username: str | None = None) -> dict[str, Any] | None:
    user_key = username if username is not None else getpass.getuser()
    user_entry = data.get(user_key)
    if not isinstance(user_entry, dict):
        return None
    general = user_entry.get("general")
    if not isinstance(general, dict):
        return None
    return general


def _extract_current_playlist_names(value: Any) -> set[str]:
    if not isinstance(value, dict):
        return set()

    names: set[str] = set()
    for selected_wallpaper in value.values():
        if not isinstance(selected_wallpaper, dict):
            continue

        playlist = selected_wallpaper.get("playlist")
        name = playlist.get("name") if isinstance(playlist, dict) else None
        if not isinstance(name, str):
            continue

        name = name.strip()
        if name:
            names.add(name)

    return names
