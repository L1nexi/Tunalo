from __future__ import annotations

import getpass
import io
import json
import socket
import urllib.request
from pathlib import Path

import pytest
import requests

from configurations.profile import Profile
from configurations.profile_store import ProfileStore
from core.runtime.config_store import ConfigStore
from server.app import build_api_app
from server.host import APIServer


@pytest.fixture(autouse=True)
def weather_api(monkeypatch):
    class Response:
        status_code = 200

        @property
        def ok(self):
            return self.status_code == 200

        @staticmethod
        def json():
            return {
                "current": {"weather_code": 0},
            }

    monkeypatch.setattr("integrations.openmeteo.requests.get", lambda *_args, **_kwargs: Response())


def _wallpaper_engine_path(tmp_path: Path) -> str:
    executable = tmp_path / "wallpaper64.exe"
    executable.write_text("fake", encoding="utf-8")
    data = {
        getpass.getuser(): {
            "general": {
                "playlists": [
                    {"name": "WORK", "items": ["work-1"]},
                    {"name": "NEW", "items": ["new-1", "new-2"]},
                ]
            }
        }
    }
    (tmp_path / "config.json").write_text(json.dumps(data), encoding="utf-8")
    return str(executable)


@pytest.fixture
def config_store(tmp_path):
    manager = ConfigStore(str(tmp_path))
    ProfileStore(str(tmp_path)).commit(Profile.model_validate(_profile_payload(_wallpaper_engine_path(tmp_path))))
    manager.load_initial_profile()
    return manager


@pytest.fixture
def app(config_store):
    return build_api_app(config_store)


def _make_wsgi_environ(method, path, query="", body=None, content_type="application/json"):
    body_bytes = body if body is not None else b""
    env = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "QUERY_STRING": query,
        "SERVER_NAME": "localhost",
        "SERVER_PORT": "8080",
        "wsgi.url_scheme": "http",
        "wsgi.input": io.BytesIO(body_bytes),
        "wsgi.errors": io.StringIO(),
    }
    if body_bytes:
        env["CONTENT_TYPE"] = content_type
        env["CONTENT_LENGTH"] = str(len(body_bytes))
    return env


def wsgi_request(app, method, path, query="", body=None, content_type="application/json"):
    env = _make_wsgi_environ(method, path, query, body, content_type)
    result = {}

    def start_response(status, headers, exc_info=None):
        result["status"] = status
        result["headers"] = dict(headers)

    out = app(env, start_response)
    body_str = b"".join(out).decode("utf-8") if out else ""
    try:
        body_json = json.loads(body_str) if body_str else {}
    except json.JSONDecodeError:
        body_json = body_str
    return result.get("status", ""), body_json


def wsgi_get(app, path):
    return wsgi_request(app, "GET", path)


def wsgi_post(app, path, data=None):
    body_bytes = json.dumps(data).encode("utf-8") if data is not None else None
    return wsgi_request(app, "POST", path, body=body_bytes)


def wsgi_put(app, path, data=None):
    body_bytes = json.dumps(data).encode("utf-8") if data is not None else None
    return wsgi_request(app, "PUT", path, body=body_bytes)


def _profile_payload(wallpaper_engine_path: str, *, playlist: str = "WORK") -> dict:
    return {
        "version": 5,
        "setup_complete": True,
        "language": None,
        "wallpaper_engine_path": wallpaper_engine_path,
        "weather": {
            "location": {
                "name": "上海",
                "latitude": 31.2304,
                "longitude": 121.4737,
            },
        },
        "scenes": {"day_work": {"name": "日间工作", "situation": {"time": ["day"], "activity": ["work"]}, "playlist": playlist}},
        "matching": {"preference_tiers": []},
        "disturbance": {"startup_grace_seconds": 15, "idle_before_switch_seconds": 20, "cycle_interval_minutes": 15},
        "activity": None,
    }


def _profile_payload_for(manager: ConfigStore, *, playlist: str = "WORK") -> dict:
    profile = manager.get_profile()
    assert profile is not None
    return _profile_payload(profile.wallpaper_engine_path, playlist=playlist)


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def test_api_profile_returns_current_committed_profile(config_store):
    app = build_api_app(config_store)

    status, body = wsgi_get(app, "/api/profile")

    assert "200" in status
    assert body["profile"]["scenes"]["day_work"] == {"name": "日间工作", "playlist": "WORK", "situation": {"time": ["day"], "activity": ["work"]}}


@pytest.mark.parametrize(
    "activity, expected",
    [
        (None, None),
        ({}, {"work_processes": [], "leisure_processes": [], "work_title_keywords": [], "leisure_title_keywords": []}),
        (
            {"work_processes": ["code"], "leisure_title_keywords": ["YouTube"]},
            {"work_processes": ["code"], "leisure_processes": [], "work_title_keywords": [], "leisure_title_keywords": ["YouTube"]},
        ),
    ],
)
def test_profile_api_preserves_preferences_and_activity_after_save_and_reload(
    app, tmp_path: Path, activity: dict[str, list[str]] | None, expected: dict[str, list[str]] | None
) -> None:
    _, current = wsgi_get(app, "/api/profile")
    draft = current["profile"]
    draft["matching"] = {"preference_tiers": [["weather"], ["activity", "time"]]}
    draft["activity"] = activity
    draft["disturbance"]["startup_grace_seconds"] = 30

    status, saved = wsgi_put(app, "/api/profile", draft)

    assert status.startswith("200")
    assert saved["status"] == "applied"
    reloaded = ConfigStore(str(tmp_path))
    reloaded.load_initial_profile()
    read_status, body = wsgi_get(build_api_app(reloaded), "/api/profile")
    assert read_status.startswith("200")
    assert body["profile"]["version"] == 5
    assert body["profile"]["matching"] == {"preference_tiers": [["weather"], ["activity", "time"]]}
    assert body["profile"]["activity"] == expected
    assert body["profile"]["disturbance"]["startup_grace_seconds"] == 30


def test_profile_api_rejects_repeated_preference_without_changing_saved_profile(app) -> None:
    _, current = wsgi_get(app, "/api/profile")
    draft = {**current["profile"], "matching": {"preference_tiers": [["weather"], ["weather"]]}}

    status, rejected = wsgi_put(app, "/api/profile", draft)

    assert status.startswith("422")
    assert rejected["error"] == "invalid_profile"
    _, after = wsgi_get(app, "/api/profile")
    assert after == current


def test_profile_api_persists_evergreen_after_save_and_reload(app, tmp_path: Path) -> None:
    _, current = wsgi_get(app, "/api/profile")
    draft = {**current["profile"], "evergreen": {"ev_frieren": {"playlist": "WORK", "share": 0.2}}}

    status, saved = wsgi_put(app, "/api/profile", draft)
    assert status.startswith("200")
    assert saved["profile"]["evergreen"] == {"ev_frieren": {"playlist": "WORK", "share": 0.2}}

    reloaded = ConfigStore(str(tmp_path))
    reloaded.load_initial_profile()
    read_status, body = wsgi_get(build_api_app(reloaded), "/api/profile")
    assert read_status.startswith("200")
    assert body["profile"]["evergreen"] == {"ev_frieren": {"playlist": "WORK", "share": 0.2}}


@pytest.mark.parametrize(
    "evergreen, expected_path",
    [
        pytest.param({"ev_a": {"playlist": "WORK", "share": 0.6}, "ev_b": {"playlist": "NEW", "share": 0.5}}, [], id="total_share_above_one"),
        pytest.param({"ev_a": {"playlist": "WORK", "share": 1.2}}, ["evergreen", "ev_a", "share"], id="single_share_above_one"),
        pytest.param({"ev_a": {"playlist": "WORK", "share": 0.2}, "ev_b": {"playlist": "WORK", "share": 0.3}}, [], id="duplicate_playlist"),
        pytest.param({"day_work": {"playlist": "NEW", "share": 0.2}}, [], id="overlaps_scene_id"),
    ],
)
def test_profile_api_rejects_invalid_evergreen_without_changing_saved_profile(
    app, evergreen: dict[str, dict[str, object]], expected_path: list[str]
) -> None:
    _, current = wsgi_get(app, "/api/profile")
    draft = {**current["profile"], "evergreen": evergreen}

    bad_status, rejected = wsgi_put(app, "/api/profile", draft)

    assert bad_status.startswith("422")
    assert rejected["error"] == "invalid_profile"
    assert any(issue["path"] == expected_path for issue in rejected["issues"])
    _, after = wsgi_get(app, "/api/profile")
    assert after == current


def test_api_setup_scans_wallpaper_engine_playlists(tmp_path: Path):
    executable = _wallpaper_engine_path(tmp_path)
    app = build_api_app(ConfigStore(str(tmp_path / "profile")))

    status, body = wsgi_post(
        app,
        "/api/wallpaper-engine/playlist-scans",
        {"wallpaper_engine_path": executable},
    )

    assert "201" in status
    assert body == {
        "wallpaper_engine_path": executable,
        "playlists": [
            {"name": "WORK", "item_count": 1},
            {"name": "NEW", "item_count": 2},
        ],
    }


def test_api_setup_reports_missing_wallpaper_engine_executable(tmp_path: Path):
    app = build_api_app(ConfigStore(str(tmp_path / "profile")))

    status, body = wsgi_post(
        app,
        "/api/wallpaper-engine/playlist-scans",
        {"wallpaper_engine_path": str(tmp_path / "missing.exe")},
    )

    assert "404" in status
    assert body == {"error": "wallpaper_engine_executable_not_found"}


def test_api_setup_reports_unreadable_wallpaper_engine_config(tmp_path: Path):
    executable = tmp_path / "wallpaper64.exe"
    executable.write_text("fake", encoding="utf-8")
    app = build_api_app(ConfigStore(str(tmp_path / "profile")))

    status, body = wsgi_post(
        app,
        "/api/wallpaper-engine/playlist-scans",
        {"wallpaper_engine_path": str(executable)},
    )

    assert "422" in status
    assert body == {"error": "wallpaper_engine_config_not_found"}


def test_api_setup_estimates_coordinates_and_returns_city_without_exposing_ip(app, monkeypatch):
    class Response:
        status_code = 200

        @staticmethod
        def json():
            return {
                "ip": "203.0.113.10",
                "city": " Shanghai ",
                "latitude": 31.2304,
                "longitude": 121.4737,
            }

    monkeypatch.setattr("integrations.ip_location.requests.get", lambda *_args, **_kwargs: Response())

    status, body = wsgi_request(app, "POST", "/api/location-estimates")

    assert "201" in status
    assert body == {
        "location": {
            "city": "Shanghai",
            "latitude": 31.2304,
            "longitude": 121.4737,
        }
    }


def test_api_setup_reports_unavailable_location_detection(app, monkeypatch):
    class Response:
        status_code = 429

    monkeypatch.setattr("integrations.ip_location.requests.get", lambda *_args, **_kwargs: Response())

    status, body = wsgi_request(app, "POST", "/api/location-estimates")

    assert "503" in status
    assert body == {"error": "location_detection_unavailable", "reason": "http_status", "http_status": 429}


def test_api_setup_logs_safe_location_failure_reason(app, monkeypatch, caplog):
    def proxy_error(*_args, **_kwargs):
        raise requests.exceptions.ProxyError("proxy URL included private-token=fake-secret")

    monkeypatch.setattr("integrations.ip_location.requests.get", proxy_error)

    status, body = wsgi_request(app, "POST", "/api/location-estimates")

    assert "503" in status
    assert body == {"error": "location_detection_unavailable", "reason": "proxy_error"}
    warnings = [record.message for record in caplog.records if record.name == "Tunalo.API"]
    assert any("Location estimate unavailable: reason=proxy_error" in message for message in warnings)
    assert all("fake-secret" not in message for message in warnings)


@pytest.mark.parametrize("weather_code, weather_type", [(0, "clear"), (61, "light_rain"), (999, "unknown")])
def test_api_weather_connection_test_returns_weather_without_creating_profile(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    weather_code: int,
    weather_type: str,
) -> None:
    class Response:
        status_code = 200

        @staticmethod
        def json() -> dict[str, object]:
            return {"current": {"weather_code": weather_code}}

    def request_weather(*_args: object, **_kwargs: object) -> Response:
        return Response()

    monkeypatch.setattr("integrations.openmeteo.requests.get", request_weather)
    app = build_api_app(ConfigStore(str(tmp_path / "profile")))

    status, body = wsgi_post(app, "/api/weather-validations", {"latitude": 0, "longitude": 0})
    profile_status, profile_body = wsgi_get(app, "/api/profile")

    assert "200" in status
    assert body == {"status": "valid", "weather": {"type": weather_type}}
    assert "404" in profile_status
    assert profile_body == {"error": "profile_not_found"}


@pytest.mark.parametrize("payload", [{}, {"latitude": 91, "longitude": 0}, {"latitude": 0, "longitude": -181}, {"api_key": "legacy-key"}])
def test_api_weather_connection_test_requires_valid_coordinates(tmp_path, payload):
    app = build_api_app(ConfigStore(str(tmp_path / "profile")))

    status, body = wsgi_post(app, "/api/weather-validations", payload)

    assert status.startswith("422")
    assert body["error"] == "invalid_weather_request"


@pytest.mark.parametrize(
    "payload",
    [None, {}, {"current": None}, {"current": []}, {"current": {}}, *({"current": {"weather_code": code}} for code in [None, True, "0", 0.5])],
)
def test_api_weather_connection_test_rejects_unusable_observations(tmp_path, monkeypatch, payload):
    class Response:
        status_code = 200

        @staticmethod
        def json():
            return payload

    monkeypatch.setattr("integrations.openmeteo.requests.get", lambda *_args, **_kwargs: Response())
    app = build_api_app(ConfigStore(str(tmp_path / "profile")))

    status, body = wsgi_post(app, "/api/weather-validations", {"latitude": 0, "longitude": 0})

    assert status.startswith("503")
    assert body == {"error": "weather_validation_unavailable", "reason": "invalid_response"}


def test_api_weather_connection_test_reports_quota_at_weather_root(tmp_path: Path, monkeypatch):
    class Response:
        status_code = 429

    monkeypatch.setattr("integrations.openmeteo.requests.get", lambda *_args, **_kwargs: Response())
    app = build_api_app(ConfigStore(str(tmp_path / "profile")))

    status, body = wsgi_post(app, "/api/weather-validations", {"latitude": 31.0, "longitude": 121.0})

    assert "422" in status
    assert body["issues"][0]["code"] == "weather_api_quota_exceeded"
    assert body["issues"][0]["path"] == ["weather"]


def test_api_weather_connection_test_reports_safe_timeout_reason(tmp_path: Path, monkeypatch):
    def timeout(*_args, **_kwargs):
        raise requests.Timeout("request URL contained appid=private-key")

    monkeypatch.setattr("integrations.openmeteo.requests.get", timeout)
    app = build_api_app(ConfigStore(str(tmp_path / "profile")))

    status, body = wsgi_post(app, "/api/weather-validations", {"latitude": 31.0, "longitude": 121.0})

    assert "503" in status
    assert body == {"error": "weather_validation_unavailable", "reason": "timeout"}
    assert "private-key" not in json.dumps(body)


def test_api_create_profile_leaves_profile_absent_when_weather_quota_is_exceeded(
    tmp_path: Path,
    monkeypatch,
    caplog,
):
    class Response:
        status_code = 429

    monkeypatch.setattr("integrations.openmeteo.requests.get", lambda *_args, **_kwargs: Response())
    executable = _wallpaper_engine_path(tmp_path)
    config_dir = tmp_path / "profile"
    manager = ConfigStore(str(config_dir))
    app = build_api_app(manager)

    status, body = wsgi_post(app, "/api/profile", _profile_payload(executable))

    assert "422" in status
    assert body == {
        "error": "weather_validation_failed",
        "issues": [
            {
                "path": ["weather"],
                "code": "weather_api_quota_exceeded",
                "message": "weather_api_quota_exceeded",
            }
        ],
    }

    profile_status, profile_body = wsgi_get(app, "/api/profile")
    assert "404" in profile_status
    assert profile_body == {"error": "profile_not_found"}
    assert any(
        "Weather validation rejected: operation=create reason=weather_api_quota_exceeded" in record.message
        for record in caplog.records
        if record.name == "Tunalo.API"
    )


def test_api_create_profile_rejects_invalid_fields(tmp_path: Path):
    app = build_api_app(ConfigStore(str(tmp_path / "profile")))

    status, body = wsgi_post(app, "/api/profile", {"weather": {}})

    assert "422" in status
    assert body["error"] == "invalid_profile"
    assert body["issues"]


def test_api_create_profile_leaves_profile_absent_when_weather_validation_is_unavailable(
    tmp_path: Path,
    monkeypatch,
):
    class Response:
        status_code = 500

    monkeypatch.setattr("integrations.openmeteo.requests.get", lambda *_args, **_kwargs: Response())
    executable = _wallpaper_engine_path(tmp_path)
    config_dir = tmp_path / "profile"
    manager = ConfigStore(str(config_dir))
    app = build_api_app(manager)

    status, body = wsgi_post(app, "/api/profile", _profile_payload(executable))

    assert "503" in status
    assert body == {"error": "weather_validation_unavailable", "reason": "http_status", "http_status": 500}

    profile_status, profile_body = wsgi_get(app, "/api/profile")
    assert "404" in profile_status
    assert profile_body == {"error": "profile_not_found"}


def test_api_create_profile_logs_safe_weather_timeout_reason(tmp_path: Path, monkeypatch, caplog):
    def timeout(*_args, **_kwargs):
        raise requests.Timeout("request URL contained appid=fake-secret")

    monkeypatch.setattr("integrations.openmeteo.requests.get", timeout)
    executable = _wallpaper_engine_path(tmp_path)
    app = build_api_app(ConfigStore(str(tmp_path / "profile")))

    status, _body = wsgi_post(app, "/api/profile", _profile_payload(executable))

    assert "503" in status
    warnings = [record.message for record in caplog.records if record.name == "Tunalo.API"]
    assert any("Weather validation unavailable: operation=create reason=timeout" in message for message in warnings)
    assert all("fake-secret" not in message for message in warnings)


def test_api_create_profile_rejects_incomplete_weather_response(tmp_path: Path, monkeypatch):
    class Response:
        status_code = 200

        @staticmethod
        def json():
            return {"current": {}}

    monkeypatch.setattr("integrations.openmeteo.requests.get", lambda *_args, **_kwargs: Response())
    executable = _wallpaper_engine_path(tmp_path)
    app = build_api_app(ConfigStore(str(tmp_path / "profile")))

    status, body = wsgi_post(app, "/api/profile", _profile_payload(executable))

    assert "503" in status
    assert body == {"error": "weather_validation_unavailable", "reason": "invalid_response"}
    profile_status, profile_body = wsgi_get(app, "/api/profile")
    assert "404" in profile_status
    assert profile_body == {"error": "profile_not_found"}


def test_api_create_profile_rejects_existing_profile(config_store):
    current = config_store.get_profile()
    assert current is not None
    app = build_api_app(config_store)

    status, body = wsgi_post(
        app,
        "/api/profile",
        _profile_payload(current.wallpaper_engine_path, playlist="NEW"),
    )

    assert "409" in status
    assert body == {"error": "profile_already_exists"}


def test_api_create_profile_reports_conflict_during_weather_outage(config_store, monkeypatch):
    class Response:
        status_code = 500

    monkeypatch.setattr("integrations.openmeteo.requests.get", lambda *_args, **_kwargs: Response())
    current = config_store.get_profile()
    assert current is not None
    app = build_api_app(config_store)

    status, body = wsgi_post(app, "/api/profile", _profile_payload(current.wallpaper_engine_path))

    assert "409" in status
    assert body == {"error": "profile_already_exists"}


def test_api_create_profile_reports_conflict_before_startup_load(tmp_path: Path, monkeypatch):
    class Response:
        status_code = 500

    monkeypatch.setattr("integrations.openmeteo.requests.get", lambda *_args, **_kwargs: Response())
    executable = _wallpaper_engine_path(tmp_path)
    config_dir = tmp_path / "profile"
    draft = Profile.model_validate(_profile_payload(executable))
    ProfileStore(str(config_dir)).commit(draft)
    app = build_api_app(ConfigStore(str(config_dir)))

    status, body = wsgi_post(app, "/api/profile", draft.model_dump(mode="json"))

    assert "409" in status
    assert body == {"error": "profile_already_exists"}


def test_api_create_profile_reports_failed_stage(tmp_path: Path):
    manager = ConfigStore(str(tmp_path / "profile"))
    app = build_api_app(manager)
    invalid_runtime = _profile_payload(r"Z:\missing\wallpaper64.exe")

    status, body = wsgi_post(app, "/api/profile", invalid_runtime)

    assert "500" in status
    assert body == {
        "error": "profile_create_failed",
        "stage": "compile",
        "detail": "wallpaper_engine_executable_not_found",
    }


def test_api_replace_profile_requires_existing_resource(tmp_path: Path):
    executable = _wallpaper_engine_path(tmp_path)
    app = build_api_app(ConfigStore(str(tmp_path / "profile")))

    status, body = wsgi_put(app, "/api/profile", _profile_payload(executable))

    assert "404" in status
    assert body == {"error": "profile_not_found"}


def test_api_apply_profile_clears_location_without_calling_weather_api(config_store: ConfigStore, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail_if_called(*_args, **_kwargs):
        raise AssertionError("weather API should not be called when location is cleared")

    monkeypatch.setattr("integrations.openmeteo.requests.get", fail_if_called)
    app = build_api_app(config_store)
    draft = _profile_payload_for(config_store)
    draft["weather"] = {"location": None}

    status, body = wsgi_put(app, "/api/profile", draft)

    assert "200" in status
    assert body["status"] == "applied"
    assert body["profile"]["weather"] == {"location": None}


def test_api_create_minimal_profile_without_location_or_scenes_skips_weather_api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail_if_called(*_args, **_kwargs):
        raise AssertionError("weather API should not be called when location is None")

    monkeypatch.setattr("integrations.openmeteo.requests.get", fail_if_called)
    executable = _wallpaper_engine_path(tmp_path)
    app = build_api_app(ConfigStore(str(tmp_path / "profile")))
    minimal = {
        "version": 5,
        "setup_complete": True,
        "wallpaper_engine_path": executable,
        "language": "zh",
        "weather": {"location": None},
        "scenes": {},
        "evergreen": {},
    }

    status, body = wsgi_post(app, "/api/profile", minimal)

    assert "201" in status
    assert body["status"] == "created"
    assert body["profile"]["weather"] == {"location": None}
    assert body["profile"]["scenes"] == {}


def test_api_apply_profile_skips_weather_api_when_only_location_name_changes(
    config_store: ConfigStore,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail_if_called(*_args, **_kwargs):
        raise AssertionError("weather API should not be called when only location.name changes")

    monkeypatch.setattr("integrations.openmeteo.requests.get", fail_if_called)
    app = build_api_app(config_store)
    draft = _profile_payload_for(config_store)
    draft["language"] = "en"
    location = draft["weather"]["location"]
    assert location is not None
    location.pop("name", None)

    status, body = wsgi_put(app, "/api/profile", draft)

    assert "200" in status
    assert body["status"] == "applied"
    assert body["profile"]["language"] == "en"
    assert body["profile"]["weather"]["location"] == {
        "name": "",
        "latitude": location["latitude"],
        "longitude": location["longitude"],
    }


def test_api_apply_profile_succeeds_during_weather_outage_when_weather_is_unchanged(
    config_store,
    monkeypatch,
):
    class Response:
        status_code = 500

    monkeypatch.setattr("integrations.openmeteo.requests.get", lambda *_args, **_kwargs: Response())
    app = build_api_app(config_store)
    draft = _profile_payload_for(config_store, playlist="NEW")

    status, body = wsgi_put(app, "/api/profile", draft)

    assert "200" in status
    assert body["status"] == "applied"


def test_api_apply_profile_maps_rejected_location_to_weather_location_field(
    config_store,
    monkeypatch,
):
    class Response:
        status_code = 400

    monkeypatch.setattr("integrations.openmeteo.requests.get", lambda *_args, **_kwargs: Response())
    app = build_api_app(config_store)
    draft = _profile_payload_for(config_store)
    draft["weather"]["location"]["latitude"] = 30.0

    status, body = wsgi_put(app, "/api/profile", draft)

    assert "422" in status
    assert body["issues"] == [
        {
            "path": ["weather", "location"],
            "code": "weather_location_invalid",
            "message": "weather_location_invalid",
        }
    ]


def test_api_apply_profile_reports_failed_stage(config_store, tmp_path: Path):
    app = build_api_app(config_store)
    invalid_runtime = _profile_payload(r"Z:\missing\wallpaper64.exe", playlist="NEW")

    status, body = wsgi_put(app, "/api/profile", invalid_runtime)

    assert "500" in status
    assert body == {
        "error": "profile_apply_failed",
        "stage": "compile",
        "detail": "wallpaper_engine_executable_not_found",
    }

    missing_config_dir = tmp_path / "missing-config"
    missing_config_dir.mkdir()
    exe_without_config = missing_config_dir / "wallpaper64.exe"
    exe_without_config.write_text("fake", encoding="utf-8")
    missing_config_payload = _profile_payload(str(exe_without_config), playlist="NEW")

    status, body = wsgi_put(app, "/api/profile", missing_config_payload)

    assert "500" in status
    assert body == {
        "error": "profile_apply_failed",
        "stage": "compile",
        "detail": "wallpaper_engine_config_not_found",
    }


def test_api_server_binds_requested_port(app):
    requested_port = _find_free_port()
    server = APIServer(
        app,
        requested_port=requested_port,
    )

    try:
        server.start()

        assert server.port == requested_port

        with urllib.request.urlopen(f"http://127.0.0.1:{requested_port}/api/health", timeout=5) as response:
            assert response.status == 200
            assert json.loads(response.read().decode("utf-8")) == {"ok": True}
    finally:
        server.stop()
