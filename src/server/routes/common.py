from __future__ import annotations

import json

import bottle
from pydantic import ValidationError


def is_json_content_type(content_type: str | None) -> bool:
    """Return True when the HTTP Content-Type header has media type ``application/json``."""
    if not content_type:
        return False
    media_type = content_type.split(";", 1)[0].strip().lower()
    return media_type == "application/json"


def read_json_object() -> dict[str, object]:
    """Decode the current Bottle request body as a JSON object.

    Raises:
        json.JSONDecodeError: If the body is not valid JSON.
        UnicodeDecodeError: If the body is not valid UTF-8.
        TypeError: If the decoded JSON value is not an object.
    """
    payload = json.loads(bottle.request.body.read())
    if not isinstance(payload, dict):
        raise TypeError("request body must be a JSON object")
    return payload


def request_validation_issues(exc: ValidationError | ValueError | TypeError) -> list[dict[str, object]]:
    if isinstance(exc, ValidationError):
        return [{"path": list(issue["loc"]), "code": issue["type"], "message": issue["msg"]} for issue in exc.errors()]
    return [{"path": [], "code": "json_type", "message": str(exc)}]
