from __future__ import annotations

from collections.abc import Callable

import bottle

from core.runtime.config_store import ConfigStore
from core.runtime.we_config import WEConfigProber
from core.runtime.we_path import detect_wallpaper_engine_path, validate_wallpaper_engine_path
from integrations.openmeteo import WeatherObservation, validate_weather_connection
from server.routes.profile import register_profile_routes
from server.routes.profile_support import register_profile_support_routes
from server.spa import register_spa_routes


def build_api_app(
    config_store: ConfigStore,
    *,
    weather_validator: Callable[[float, float], WeatherObservation] = validate_weather_connection,
    detect_we_path: Callable[[], str | None] = detect_wallpaper_engine_path,
    validate_we_path: Callable[[str], str | None] = validate_wallpaper_engine_path,
    prober_factory: Callable[[str], WEConfigProber] = WEConfigProber,
    static_root: str | None = None,
) -> bottle.Bottle:
    app = bottle.Bottle()

    @app.route("/api/health")
    def api_health():
        bottle.response.content_type = "application/json; charset=utf-8"
        return {"ok": True}

    register_profile_routes(app, config_store, weather_validator=weather_validator)
    register_profile_support_routes(
        app,
        detect_we_path=detect_we_path,
        validate_we_path=validate_we_path,
        prober_factory=prober_factory,
    )

    @app.route("/api/<path:path>", method=("GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"))
    def api_not_found(path: str):
        bottle.response.status = 404
        bottle.response.content_type = "application/json; charset=utf-8"
        return {"error": "not_found"}

    register_spa_routes(app, static_root=static_root)
    return app
