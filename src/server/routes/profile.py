from __future__ import annotations

import json
import logging

import bottle
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from configurations.profile import Profile
from configurations.profile_store import ProfileStoreError
from core.runtime.config_store import (
    ConfigStore,
    ProfileAlreadyExists,
    ProfileApplyFailed,
    ProfileNotFoundError,
)
from integrations.openmeteo import WeatherRejected, WeatherUnavailable, validate_weather_connection

logger = logging.getLogger("Tunalo.API")


class WeatherValidationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    latitude: float = Field(ge=-90, le=90, allow_inf_nan=False)
    longitude: float = Field(ge=-180, le=180, allow_inf_nan=False)


def _read_json_object() -> dict[str, object]:
    payload = json.loads(bottle.request.body.read())
    if not isinstance(payload, dict):
        raise TypeError("request body must be a JSON object")
    return payload


def _request_validation_issues(exc: ValidationError | ValueError | TypeError) -> list[dict[str, object]]:
    if isinstance(exc, ValidationError):
        return [{"path": list(issue["loc"]), "code": issue["type"], "message": issue["msg"]} for issue in exc.errors()]
    return [{"path": [], "code": "json_type", "message": str(exc)}]


def _weather_location_coords(profile: Profile) -> tuple[float, float] | None:
    location = profile.weather.location
    if location is None:
        return None
    return (location.latitude, location.longitude)


def _weather_rejection_response(exc: WeatherRejected) -> dict[str, object]:
    bottle.response.status = 422
    return {
        "error": "weather_validation_failed",
        "issues": [
            {
                "path": list(exc.path),
                "code": exc.code,
                "message": exc.code,
            }
        ],
    }


def _weather_unavailable_response(exc: WeatherUnavailable) -> dict[str, object]:
    bottle.response.status = 503
    payload: dict[str, object] = {"error": "weather_validation_unavailable", "reason": exc.reason}
    if exc.http_status is not None:
        payload["http_status"] = exc.http_status
    return payload


def register_profile_routes(app: bottle.Bottle, config_store: ConfigStore) -> None:
    @app.post("/api/weather-validations")
    def api_validate_weather() -> dict[str, object]:
        bottle.response.content_type = "application/json; charset=utf-8"
        if bottle.request.content_type != "application/json":
            bottle.response.status = 415
            return {"error": "unsupported_media_type"}
        try:
            request = WeatherValidationRequest.model_validate(_read_json_object())
        except (ValidationError, ValueError, TypeError) as exc:
            bottle.response.status = 400 if isinstance(exc, (json.JSONDecodeError, UnicodeDecodeError)) else 422
            return {"error": "invalid_weather_request", "issues": _request_validation_issues(exc)}

        try:
            logger.debug("Weather connection test started")
            observation = validate_weather_connection(request.latitude, request.longitude)
        except WeatherRejected as exc:
            logger.warning("Weather connection test rejected: reason=%s", exc.code)
            return _weather_rejection_response(exc)
        except WeatherUnavailable as exc:
            logger.warning("Weather connection test unavailable: reason=%s http_status=%s", exc.reason, exc.http_status)
            return _weather_unavailable_response(exc)

        logger.debug("Weather connection test succeeded")
        return {"status": "valid", "weather": {"type": observation.type.value}}

    @app.route("/api/profile")
    def api_profile():
        bottle.response.content_type = "application/json; charset=utf-8"
        profile = config_store.get_profile()
        if profile is None:
            bottle.response.status = 404
            return {"error": "profile_not_found"}
        return {"profile": profile.model_dump(mode="json")}

    @app.post("/api/profile")
    def api_create_profile():
        bottle.response.content_type = "application/json; charset=utf-8"
        if bottle.request.content_type != "application/json":
            bottle.response.status = 415
            return {"error": "unsupported_media_type"}

        try:
            draft = Profile.model_validate(_read_json_object())
        except (ValidationError, ValueError, TypeError) as exc:
            bottle.response.status = 400 if isinstance(exc, (json.JSONDecodeError, UnicodeDecodeError)) else 422
            return {
                "error": "invalid_profile",
                "issues": _request_validation_issues(exc),
            }

        try:
            if config_store.has_committed_profile():
                raise ProfileAlreadyExists("profile is already committed")
            location = draft.weather.location
            if location is not None and bottle.request.query.get("allow_unverified_weather") != "1":
                logger.debug("Weather validation started: operation=create")
                validate_weather_connection(location.latitude, location.longitude)
                logger.debug("Weather validation succeeded: operation=create")
            elif location is not None:
                logger.info("Weather validation bypassed: operation=create")
            committed = config_store.create_initial_profile(draft)
        except ProfileAlreadyExists:
            bottle.response.status = 409
            return {"error": "profile_already_exists"}
        except WeatherRejected as exc:
            logger.warning("Weather validation rejected: operation=create reason=%s", exc.code)
            return _weather_rejection_response(exc)
        except WeatherUnavailable as exc:
            logger.warning(
                "Weather validation unavailable: operation=create reason=%s http_status=%s",
                exc.reason,
                exc.http_status,
            )
            return _weather_unavailable_response(exc)
        except ProfileApplyFailed as exc:
            logger.exception("Initial Profile creation failed during %s", exc.stage)
            bottle.response.status = 500
            return {
                "error": "profile_create_failed",
                "stage": exc.stage,
                "detail": str(exc),
            }
        except ProfileStoreError as exc:
            logger.exception("Initial Profile creation failed")
            bottle.response.status = 500
            return {"error": "profile_create_failed", "detail": str(exc)}

        bottle.response.status = 201
        return {
            "status": "created",
            "profile": committed.model_dump(mode="json"),
        }

    @app.put("/api/profile")
    def api_apply_profile():
        bottle.response.content_type = "application/json; charset=utf-8"
        if bottle.request.content_type != "application/json":
            bottle.response.status = 415
            return {"error": "unsupported_media_type"}

        try:
            draft = Profile.model_validate(_read_json_object())
        except (ValidationError, ValueError, TypeError) as exc:
            bottle.response.status = 400 if isinstance(exc, (json.JSONDecodeError, UnicodeDecodeError)) else 422
            return {
                "error": "invalid_profile",
                "issues": _request_validation_issues(exc),
            }

        committed_profile = config_store.get_profile()
        if committed_profile is None:
            bottle.response.status = 404
            return {"error": "profile_not_found"}

        weather_changed = _weather_location_coords(committed_profile) != _weather_location_coords(draft)
        location = draft.weather.location
        logger.debug("Profile replace requested: weather_changed=%s", weather_changed)
        if weather_changed and location is not None and bottle.request.query.get("allow_unverified_weather") != "1":
            try:
                logger.debug("Weather validation started: operation=replace")
                validate_weather_connection(location.latitude, location.longitude)
                logger.debug("Weather validation succeeded: operation=replace")
            except WeatherRejected as exc:
                logger.warning("Weather validation rejected: operation=replace reason=%s", exc.code)
                return _weather_rejection_response(exc)
            except WeatherUnavailable as exc:
                logger.warning(
                    "Weather validation unavailable: operation=replace reason=%s http_status=%s",
                    exc.reason,
                    exc.http_status,
                )
                return _weather_unavailable_response(exc)
        elif weather_changed and location is not None:
            logger.info("Weather validation bypassed: operation=replace")

        try:
            committed = config_store.replace_profile(draft)
        except ProfileNotFoundError:
            bottle.response.status = 404
            return {"error": "profile_not_found"}
        except ProfileApplyFailed as exc:
            logger.exception("Profile apply failed during %s", exc.stage)
            bottle.response.status = 500
            return {
                "error": "profile_apply_failed",
                "stage": exc.stage,
                "detail": str(exc),
            }
        return {
            "status": "applied",
            "profile": committed.model_dump(mode="json"),
        }
