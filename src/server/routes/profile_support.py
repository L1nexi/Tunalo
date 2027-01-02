from __future__ import annotations

import json
import logging
from collections.abc import Callable

import bottle
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from core.runtime.we_config import WEConfigProber, WEConfigReadError
from core.runtime.we_path import detect_wallpaper_engine_path, validate_wallpaper_engine_path
from server.routes.common import is_json_content_type, read_json_object, request_validation_issues

logger = logging.getLogger("Tunalo.API")


class PlaylistScanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    wallpaper_engine_path: str = Field(min_length=1)


def register_profile_support_routes(
    app: bottle.Bottle,
    *,
    detect_we_path: Callable[[], str | None] = detect_wallpaper_engine_path,
    validate_we_path: Callable[[str], str | None] = validate_wallpaper_engine_path,
    prober_factory: Callable[[str], WEConfigProber] = WEConfigProber,
) -> None:
    @app.post("/api/wallpaper-engine/detections")
    def api_detect_wallpaper_engine():
        bottle.response.content_type = "application/json; charset=utf-8"
        executable = detect_we_path()
        if executable is None:
            bottle.response.status = 404
            return {"error": "wallpaper_engine_executable_not_found"}
        bottle.response.status = 200
        return {"wallpaper_engine_path": executable}

    @app.post("/api/wallpaper-engine/playlist-scans")
    def api_scan_wallpaper_engine_playlists():
        bottle.response.content_type = "application/json; charset=utf-8"
        if not is_json_content_type(bottle.request.content_type):
            bottle.response.status = 415
            return {"error": "unsupported_media_type"}

        try:
            scan_request = PlaylistScanRequest.model_validate(read_json_object())
        except (ValidationError, ValueError, TypeError) as exc:
            bottle.response.status = 400 if isinstance(exc, (json.JSONDecodeError, UnicodeDecodeError)) else 422
            return {
                "error": "invalid_wallpaper_engine_request",
                "issues": request_validation_issues(exc),
            }

        executable = validate_we_path(scan_request.wallpaper_engine_path)
        if executable is None:
            bottle.response.status = 404
            return {"error": "wallpaper_engine_executable_not_found"}

        try:
            prober = prober_factory(executable)
            playlist_names = list(dict.fromkeys(prober.scan_playlist_names()))
            item_counts = prober.probe_item_counts()
        except WEConfigReadError as exc:
            bottle.response.status = 422
            return {"error": exc.code}

        bottle.response.status = 201
        return {
            "wallpaper_engine_path": executable,
            "playlists": [{"name": name, "item_count": item_counts.get(name, 0)} for name in playlist_names],
        }
