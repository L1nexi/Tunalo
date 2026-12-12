from __future__ import annotations

import bottle

from core.runtime.profile_manager import ProfileManager
from server.routes.profile import register_profile_routes
from server.routes.profile_support import register_profile_support_routes
from server.spa import register_spa_routes


def build_api_app(profile_manager: ProfileManager) -> bottle.Bottle:
    app = bottle.Bottle()

    @app.route("/api/health")
    def api_health():
        bottle.response.content_type = "application/json; charset=utf-8"
        return {"ok": True}

    register_profile_routes(app, profile_manager)
    register_profile_support_routes(app)

    @app.route("/api/<path:path>", method=("GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"))
    def api_not_found(path: str):
        bottle.response.status = 404
        bottle.response.content_type = "application/json; charset=utf-8"
        return {"error": "not_found"}

    register_spa_routes(app)
    return app
