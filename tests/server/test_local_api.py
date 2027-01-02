from __future__ import annotations

import io
import json
import socket
import urllib.request
from pathlib import Path
from typing import Any

import pytest

from configurations.profile import Profile
from configurations.profile_store import ProfileStore
from core.models.weather import WeatherType
from core.runtime.config_store import ConfigStore
from integrations.openmeteo import InvalidLocation, QuotaExceeded, WeatherObservation, WeatherUnavailable
from server.app import build_api_app
from server.host import APIServer
from tests.helpers import make_we_dir


def _ok_weather(_lat: float, _lon: float) -> WeatherObservation:
    return WeatherObservation(code=0, type=WeatherType.CLEAR)


def _wallpaper_engine_path(tmp_path: Path) -> str:
    return str(make_we_dir(tmp_path, [("WORK", ("work-1",)), ("NEW", ("new-1", "new-2"))]))


def _profile_payload(wallpaper_engine_path: str, *, playlist: str = "WORK") -> dict[str, Any]:
    return {
        "version": 5,
        "setup_complete": True,
        "language": None,
        "wallpaper_engine_path": wallpaper_engine_path,
        "weather": {"location": {"latitude": 31.2304, "longitude": 121.4737}},
        "scenes": {"day_work": {"name": "日间工作", "situation": {"time": ["day"], "activity": ["work"]}, "playlist": playlist}},
        "matching": {"preference_tiers": []},
        "disturbance": {"startup_grace_seconds": 15, "idle_before_switch_seconds": 20, "cycle_interval_minutes": 15},
        "activity": None,
    }


def _profile_payload_for(manager: ConfigStore, *, playlist: str = "WORK") -> dict[str, Any]:
    profile = manager.get_profile()
    assert profile is not None
    return _profile_payload(profile.wallpaper_engine_path, playlist=playlist)


@pytest.fixture
def config_store(tmp_path: Path) -> ConfigStore:
    manager = ConfigStore(str(tmp_path))
    ProfileStore(str(tmp_path)).commit(Profile.model_validate(_profile_payload(_wallpaper_engine_path(tmp_path))))
    manager.load_initial_profile()
    return manager


@pytest.fixture
def app(config_store: ConfigStore):
    return build_api_app(config_store, weather_validator=_ok_weather)


def _make_wsgi_environ(method: str, path: str, query: str = "", body: bytes | None = None, content_type: str = "application/json") -> dict[str, Any]:
    body_bytes = body if body is not None else b""
    env: dict[str, Any] = {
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


def wsgi_request(app, method: str, path: str, query: str = "", body: bytes | None = None, content_type: str = "application/json") -> tuple[str, Any]:
    env = _make_wsgi_environ(method, path, query, body, content_type)
    result: dict[str, Any] = {}

    def start_response(status: str, headers: list[tuple[str, str]], exc_info=None) -> None:
        result["status"] = status
        result["headers"] = dict(headers)

    out = app(env, start_response)
    body_str = b"".join(out).decode("utf-8") if out else ""
    try:
        body_json: Any = json.loads(body_str) if body_str else {}
    except json.JSONDecodeError:
        body_json = body_str
    return result.get("status", ""), body_json


def wsgi_get(app, path: str) -> tuple[str, Any]:
    return wsgi_request(app, "GET", path)


def wsgi_post(app, path: str, data: object = None, *, query: str = "", content_type: str = "application/json") -> tuple[str, Any]:
    body_bytes = json.dumps(data).encode("utf-8") if data is not None else None
    return wsgi_request(app, "POST", path, query=query, body=body_bytes, content_type=content_type)


def wsgi_put(app, path: str, data: object = None, *, query: str = "", content_type: str = "application/json") -> tuple[str, Any]:
    body_bytes = json.dumps(data).encode("utf-8") if data is not None else None
    return wsgi_request(app, "PUT", path, query=query, body=body_bytes, content_type=content_type)


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def test_api_unknown_endpoint_returns_404_json(app) -> None:
    status, body = wsgi_get(app, "/api/does-not-exist")
    assert status.startswith("404")
    assert body == {"error": "not_found"}


def test_api_accepts_json_content_type_with_charset_and_rejects_other_media_types(app) -> None:
    status, body = wsgi_post(
        app,
        "/api/weather-validations",
        {"latitude": 31.0, "longitude": 121.0},
        content_type="application/json; charset=utf-8",
    )
    assert status.startswith("200")
    assert body == {"status": "valid", "weather": {"type": "clear"}}

    status, body = wsgi_post(
        app,
        "/api/weather-validations",
        {"latitude": 31.0, "longitude": 121.0},
        content_type="text/plain",
    )
    assert status.startswith("415")
    assert body == {"error": "unsupported_media_type"}


def test_api_rejects_malformed_json_and_non_object_body(app) -> None:
    status, body = wsgi_request(app, "POST", "/api/weather-validations", body=b"{bad-json")
    assert status.startswith("400")
    assert body["error"] == "invalid_weather_request"

    status, body = wsgi_post(app, "/api/weather-validations", [1, 2, 3])
    assert status.startswith("422")
    assert body["error"] == "invalid_weather_request"


def test_api_profile_returns_current_committed_profile(app) -> None:
    status, body = wsgi_get(app, "/api/profile")

    assert status.startswith("200")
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


def test_profile_api_rejects_invalid_evergreen_without_changing_saved_profile(app) -> None:
    _, current = wsgi_get(app, "/api/profile")
    draft = {**current["profile"], "evergreen": {"ev_a": {"playlist": "WORK", "share": 1.2}}}

    bad_status, rejected = wsgi_put(app, "/api/profile", draft)

    assert bad_status.startswith("422")
    assert rejected["error"] == "invalid_profile"
    assert any(issue["path"] == ["evergreen", "ev_a", "share"] for issue in rejected["issues"])
    _, after = wsgi_get(app, "/api/profile")
    assert after == current


def test_api_setup_scans_wallpaper_engine_playlists(tmp_path: Path) -> None:
    executable = _wallpaper_engine_path(tmp_path)
    app = build_api_app(ConfigStore(str(tmp_path / "profile")))

    status, body = wsgi_post(app, "/api/wallpaper-engine/playlist-scans", {"wallpaper_engine_path": executable})

    assert status.startswith("201")
    assert body == {
        "wallpaper_engine_path": executable,
        "playlists": [{"name": "WORK", "item_count": 1}, {"name": "NEW", "item_count": 2}],
    }


def test_api_setup_reports_missing_wallpaper_engine_executable(tmp_path: Path) -> None:
    app = build_api_app(ConfigStore(str(tmp_path / "profile")))

    status, body = wsgi_post(app, "/api/wallpaper-engine/playlist-scans", {"wallpaper_engine_path": str(tmp_path / "missing.exe")})

    assert status.startswith("404")
    assert body == {"error": "wallpaper_engine_executable_not_found"}


def test_api_setup_reports_unreadable_wallpaper_engine_config(tmp_path: Path) -> None:
    executable = tmp_path / "wallpaper64.exe"
    executable.write_text("fake", encoding="utf-8")
    app = build_api_app(ConfigStore(str(tmp_path / "profile")))

    status, body = wsgi_post(app, "/api/wallpaper-engine/playlist-scans", {"wallpaper_engine_path": str(executable)})

    assert status.startswith("422")
    assert body == {"error": "wallpaper_engine_config_not_found"}


def test_api_detects_wallpaper_engine_path(tmp_path: Path) -> None:
    executable = _wallpaper_engine_path(tmp_path)
    app = build_api_app(ConfigStore(str(tmp_path / "profile")), detect_we_path=lambda: executable)

    status, body = wsgi_request(app, "POST", "/api/wallpaper-engine/detections")

    assert status.startswith("200")
    assert body == {"wallpaper_engine_path": executable}


def test_api_detect_reports_missing_wallpaper_engine(tmp_path: Path) -> None:
    app = build_api_app(ConfigStore(str(tmp_path / "profile")), detect_we_path=lambda: None)

    status, body = wsgi_request(app, "POST", "/api/wallpaper-engine/detections")

    assert status.startswith("404")
    assert body == {"error": "wallpaper_engine_executable_not_found"}


def test_api_playlist_scan_rejects_empty_path(tmp_path: Path) -> None:
    app = build_api_app(ConfigStore(str(tmp_path / "profile")))

    status, body = wsgi_post(app, "/api/wallpaper-engine/playlist-scans", {"wallpaper_engine_path": ""})

    assert status.startswith("422")
    assert body["error"] == "invalid_wallpaper_engine_request"


def test_api_weather_connection_test_returns_weather_without_creating_profile(tmp_path: Path) -> None:
    app = build_api_app(
        ConfigStore(str(tmp_path / "profile")),
        weather_validator=lambda _lat, _lon: WeatherObservation(code=61, type=WeatherType.LIGHT_RAIN),
    )

    status, body = wsgi_post(app, "/api/weather-validations", {"latitude": 0, "longitude": 0})
    profile_status, profile_body = wsgi_get(app, "/api/profile")

    assert status.startswith("200")
    assert body == {"status": "valid", "weather": {"type": "light_rain"}}
    assert profile_status.startswith("404")
    assert profile_body == {"error": "profile_not_found"}


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"latitude": 91, "longitude": 0},
        {"latitude": 0, "longitude": -181},
        {"latitude": "31.23", "longitude": 121.47},
        {"latitude": True, "longitude": 121.47},
        {"api_key": "legacy-key"},
    ],
)
def test_api_weather_connection_test_requires_valid_numeric_coordinates(tmp_path: Path, payload: dict[str, Any]) -> None:
    app = build_api_app(ConfigStore(str(tmp_path / "profile")), weather_validator=_ok_weather)

    status, body = wsgi_post(app, "/api/weather-validations", payload)

    assert status.startswith("422")
    assert body["error"] == "invalid_weather_request"


def test_api_weather_connection_test_maps_quota_and_unavailable_errors(tmp_path: Path) -> None:
    def raise_quota(_lat: float, _lon: float) -> WeatherObservation:
        raise QuotaExceeded("quota")

    app = build_api_app(ConfigStore(str(tmp_path / "profile")), weather_validator=raise_quota)
    status, body = wsgi_post(app, "/api/weather-validations", {"latitude": 31.0, "longitude": 121.0})
    assert status.startswith("422")
    assert body["issues"][0]["code"] == "weather_api_quota_exceeded"
    assert body["issues"][0]["path"] == ["weather"]

    def raise_timeout(_lat: float, _lon: float) -> WeatherObservation:
        raise WeatherUnavailable("private-key", reason="timeout")

    app = build_api_app(ConfigStore(str(tmp_path / "profile")), weather_validator=raise_timeout)
    status, body = wsgi_post(app, "/api/weather-validations", {"latitude": 31.0, "longitude": 121.0})
    assert status.startswith("503")
    assert body == {"error": "weather_validation_unavailable", "reason": "timeout"}
    assert "private-key" not in json.dumps(body)


def test_api_create_profile_with_valid_weather_location_returns_201(tmp_path: Path) -> None:
    executable = _wallpaper_engine_path(tmp_path)
    app = build_api_app(ConfigStore(str(tmp_path / "profile")), weather_validator=_ok_weather)

    status, body = wsgi_post(app, "/api/profile", _profile_payload(executable))

    assert status.startswith("201")
    assert body["status"] == "created"
    assert body["profile"]["weather"] == {"location": {"latitude": 31.2304, "longitude": 121.4737}}


def test_api_create_profile_allows_unverified_weather_bypass(tmp_path: Path) -> None:
    def fail_if_called(_lat: float, _lon: float) -> WeatherObservation:
        raise AssertionError("weather validator must be skipped when allow_unverified_weather=1")

    executable = _wallpaper_engine_path(tmp_path)
    app = build_api_app(ConfigStore(str(tmp_path / "profile")), weather_validator=fail_if_called)

    status, body = wsgi_post(app, "/api/profile", _profile_payload(executable), query="allow_unverified_weather=1")

    assert status.startswith("201")
    assert body["status"] == "created"


def test_api_create_profile_rejects_string_coordinates_and_invalid_fields(tmp_path: Path) -> None:
    executable = _wallpaper_engine_path(tmp_path)
    app = build_api_app(ConfigStore(str(tmp_path / "profile")), weather_validator=_ok_weather)

    bad_payload = _profile_payload(executable)
    bad_payload["weather"]["location"]["latitude"] = "31.23"
    status, body = wsgi_post(app, "/api/profile", bad_payload)
    assert status.startswith("422")
    assert body["error"] == "invalid_profile"

    status, body = wsgi_post(app, "/api/profile", {"weather": {}})
    assert status.startswith("422")
    assert body["error"] == "invalid_profile"
    assert body["issues"]


def test_api_create_profile_leaves_profile_absent_on_weather_rejection_and_outage(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    executable = _wallpaper_engine_path(tmp_path)

    def raise_quota(_lat: float, _lon: float) -> WeatherObservation:
        raise QuotaExceeded("quota")

    app = build_api_app(ConfigStore(str(tmp_path / "profile")), weather_validator=raise_quota)
    status, body = wsgi_post(app, "/api/profile", _profile_payload(executable))
    assert status.startswith("422")
    assert body == {
        "error": "weather_validation_failed",
        "issues": [{"path": ["weather"], "code": "weather_api_quota_exceeded", "message": "weather_api_quota_exceeded"}],
    }
    assert wsgi_get(app, "/api/profile")[0].startswith("404")
    assert any(
        "Weather validation rejected: operation=create reason=weather_api_quota_exceeded" in record.message
        for record in caplog.records
        if record.name == "Tunalo.API"
    )

    def raise_http(_lat: float, _lon: float) -> WeatherObservation:
        raise WeatherUnavailable("down", reason="http_status", http_status=500)

    app = build_api_app(ConfigStore(str(tmp_path / "profile2")), weather_validator=raise_http)
    status, body = wsgi_post(app, "/api/profile", _profile_payload(executable))
    assert status.startswith("503")
    assert body == {"error": "weather_validation_unavailable", "reason": "http_status", "http_status": 500}
    assert wsgi_get(app, "/api/profile")[0].startswith("404")


def test_api_create_profile_reports_conflict_even_during_weather_outage(config_store: ConfigStore) -> None:
    def raise_http(_lat: float, _lon: float) -> WeatherObservation:
        raise WeatherUnavailable("down", reason="http_status", http_status=500)

    current = config_store.get_profile()
    assert current is not None
    app = build_api_app(config_store, weather_validator=raise_http)

    status, body = wsgi_post(app, "/api/profile", _profile_payload(current.wallpaper_engine_path))
    assert status.startswith("409")
    assert body == {"error": "profile_already_exists"}


def test_api_create_profile_reports_conflict_before_startup_load(tmp_path: Path) -> None:
    def raise_http(_lat: float, _lon: float) -> WeatherObservation:
        raise WeatherUnavailable("down", reason="http_status", http_status=500)

    executable = _wallpaper_engine_path(tmp_path)
    config_dir = tmp_path / "profile"
    draft = Profile.model_validate(_profile_payload(executable))
    ProfileStore(str(config_dir)).commit(draft)
    app = build_api_app(ConfigStore(str(config_dir)), weather_validator=raise_http)

    status, body = wsgi_post(app, "/api/profile", draft.model_dump(mode="json"))
    assert status.startswith("409")
    assert body == {"error": "profile_already_exists"}


def test_api_create_profile_reports_failed_stage(tmp_path: Path) -> None:
    app = build_api_app(ConfigStore(str(tmp_path / "profile")), weather_validator=_ok_weather)
    status, body = wsgi_post(app, "/api/profile", _profile_payload(str(tmp_path / "missing.exe")))
    assert status.startswith("500")
    assert body == {"error": "profile_create_failed", "stage": "compile", "detail": "wallpaper_engine_executable_not_found"}


def test_api_replace_profile_requires_existing_resource(tmp_path: Path) -> None:
    executable = _wallpaper_engine_path(tmp_path)
    app = build_api_app(ConfigStore(str(tmp_path / "profile")), weather_validator=_ok_weather)
    status, body = wsgi_put(app, "/api/profile", _profile_payload(executable))
    assert status.startswith("404")
    assert body == {"error": "profile_not_found"}


def test_api_apply_profile_changes_location_and_supports_bypass_and_outage(config_store: ConfigStore) -> None:
    draft = _profile_payload_for(config_store)
    draft["weather"]["location"]["latitude"] = 30.0

    app = build_api_app(config_store, weather_validator=_ok_weather)
    status, body = wsgi_put(app, "/api/profile", draft)
    assert status.startswith("200")
    assert body["profile"]["weather"]["location"]["latitude"] == 30.0

    def raise_unavailable(_lat: float, _lon: float) -> WeatherObservation:
        raise WeatherUnavailable("offline", reason="timeout")

    draft["weather"]["location"]["latitude"] = 32.0
    app = build_api_app(config_store, weather_validator=raise_unavailable)
    status, body = wsgi_put(app, "/api/profile", draft)
    assert status.startswith("503")
    assert body == {"error": "weather_validation_unavailable", "reason": "timeout"}

    status, body = wsgi_put(app, "/api/profile", draft, query="allow_unverified_weather=1")
    assert status.startswith("200")
    assert body["profile"]["weather"]["location"]["latitude"] == 32.0


def test_api_apply_profile_clears_location_without_calling_weather_api(config_store: ConfigStore) -> None:
    def fail_if_called(_lat: float, _lon: float) -> WeatherObservation:
        raise AssertionError("weather validator should not be called when location is cleared")

    app = build_api_app(config_store, weather_validator=fail_if_called)
    draft = _profile_payload_for(config_store)
    draft["weather"] = {"location": None}

    status, body = wsgi_put(app, "/api/profile", draft)
    assert status.startswith("200")
    assert body["status"] == "applied"
    assert body["profile"]["weather"] == {"location": None}


def test_api_create_minimal_profile_without_location_or_scenes_skips_weather_api(tmp_path: Path) -> None:
    def fail_if_called(_lat: float, _lon: float) -> WeatherObservation:
        raise AssertionError("weather validator should not be called when location is None")

    executable = _wallpaper_engine_path(tmp_path)
    app = build_api_app(ConfigStore(str(tmp_path / "profile")), weather_validator=fail_if_called)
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
    assert status.startswith("201")
    assert body["status"] == "created"
    assert body["profile"]["weather"] == {"location": None}
    assert body["profile"]["scenes"] == {}


def test_api_apply_profile_rejects_removed_location_name_field(config_store: ConfigStore) -> None:
    app = build_api_app(config_store, weather_validator=_ok_weather)
    draft = _profile_payload_for(config_store)
    draft["weather"]["location"]["name"] = "上海"

    status, body = wsgi_put(app, "/api/profile", draft)
    assert status.startswith("422")
    assert body["error"] == "invalid_profile"


def test_api_apply_profile_succeeds_during_weather_outage_when_weather_is_unchanged(config_store: ConfigStore) -> None:
    def raise_unavailable(_lat: float, _lon: float) -> WeatherObservation:
        raise WeatherUnavailable("offline", reason="http_status", http_status=500)

    app = build_api_app(config_store, weather_validator=raise_unavailable)
    status, body = wsgi_put(app, "/api/profile", _profile_payload_for(config_store, playlist="NEW"))
    assert status.startswith("200")
    assert body["status"] == "applied"


def test_api_apply_profile_maps_rejected_location_to_weather_location_field(config_store: ConfigStore) -> None:
    def raise_invalid(_lat: float, _lon: float) -> WeatherObservation:
        raise InvalidLocation("bad")

    app = build_api_app(config_store, weather_validator=raise_invalid)
    draft = _profile_payload_for(config_store)
    draft["weather"]["location"]["latitude"] = 30.0

    status, body = wsgi_put(app, "/api/profile", draft)
    assert status.startswith("422")
    assert body["issues"] == [{"path": ["weather", "location"], "code": "weather_location_invalid", "message": "weather_location_invalid"}]


def test_api_apply_profile_reports_failed_stage(config_store: ConfigStore, tmp_path: Path) -> None:
    app = build_api_app(config_store, weather_validator=_ok_weather)
    status, body = wsgi_put(app, "/api/profile", _profile_payload(str(tmp_path / "missing.exe"), playlist="NEW"))
    assert status.startswith("500")
    assert body == {"error": "profile_apply_failed", "stage": "compile", "detail": "wallpaper_engine_executable_not_found"}

    missing_config_dir = tmp_path / "missing-config"
    missing_config_dir.mkdir()
    exe_without_config = missing_config_dir / "wallpaper64.exe"
    exe_without_config.write_text("fake", encoding="utf-8")
    status, body = wsgi_put(app, "/api/profile", _profile_payload(str(exe_without_config), playlist="NEW"))
    assert status.startswith("500")
    assert body == {"error": "profile_apply_failed", "stage": "compile", "detail": "wallpaper_engine_config_not_found"}


def test_api_server_binds_requested_port_and_dynamic_port_with_idempotent_stop(app) -> None:
    requested_port = _find_free_port()
    server = APIServer(app, requested_port=requested_port)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    try:
        server.start()
        assert server.port == requested_port
        with opener.open(f"http://127.0.0.1:{requested_port}/api/health", timeout=5) as response:
            assert response.status == 200
            assert json.loads(response.read().decode("utf-8")) == {"ok": True}
    finally:
        server.stop()
        server.stop()

    dynamic = APIServer(app, requested_port=0)
    try:
        dynamic.start()
        assert dynamic.port > 0
        with opener.open(f"http://127.0.0.1:{dynamic.port}/api/health", timeout=5) as response:
            assert response.status == 200
    finally:
        dynamic.stop()
