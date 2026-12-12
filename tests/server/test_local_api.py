from __future__ import annotations

import getpass
import io
import json
import socket
import threading
import time
import urllib.request
from pathlib import Path

import bottle
import pytest
import requests

from app.event_logger import JsonlEventLogger
from configurations.profile import Profile
from configurations.profile_store import ProfileStore
from configurations.runtime_models import WeatherPolicyConfig
from core.models.context import Context, SunTimesData, WeatherData, WindowData
from core.models.scene import Scenes
from core.models.scheduling import (
    Action,
    ActionResult,
    Decision,
    DecisionMode,
    DisturbanceEvaluation,
    ModeEvaluation,
    ScheduleResult,
    TimingEvaluation,
)
from core.models.selection import PolicyEvaluation, Selection
from core.models.trace import TickTrace
from core.models.weather import WeatherType
from core.policies.weather import WeatherPolicy
from core.runtime.engine import Engine
from core.runtime.profile_manager import ProfileManager
from core.state.action_events import ActionEventWriter
from core.state.tick_history import TickHistoryStore
from server.app import build_api_app
from server.host import APIServer


@pytest.fixture
def tick_history():
    return TickHistoryStore(capacity=300)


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
def profile_manager(tmp_path):
    manager = ProfileManager(str(tmp_path))
    ProfileStore(str(tmp_path)).commit(Profile.model_validate(_profile_payload(_wallpaper_engine_path(tmp_path))))
    manager.load_initial_profile()
    engine = Engine.from_config(manager.compile_initial_config())
    manager.accept_updates()
    stopped = threading.Event()

    def process_profile_updates() -> None:
        while not stopped.is_set():
            manager.process_pending(engine)
            stopped.wait(0.001)

    worker = threading.Thread(target=process_profile_updates, daemon=True)
    worker.start()
    yield manager
    stopped.set()
    worker.join(timeout=1)
    manager.reject_updates()


@pytest.fixture
def app(tick_history, profile_manager):
    return build_api_app(tick_history, profile_manager)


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
        "version": 4,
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
        "scenes": {"day_work": {"name": "日间工作", "associations": {"time": ["day"], "activity": ["work"]}, "playlist": playlist}},
        "matching": {"preference_tiers": []},
        "disturbance": {"startup_grace_seconds": 15, "idle_before_switch_seconds": 20, "cycle_interval_minutes": 15},
        "activity": None,
    }


def _profile_payload_for(manager: ProfileManager, *, playlist: str = "WORK") -> dict:
    profile = manager.get_profile()
    assert profile is not None
    return _profile_payload(profile.wallpaper_engine_path, playlist=playlist)


def _make_trace(
    *,
    tick_id: int = 1,
    paused: bool = False,
    mode: DecisionMode = DecisionMode.NORMAL,
    active_scene_before: str | None = None,
    matched_scene: str | None = None,
    target_playlist: str | None = None,
    selected_scene: str | None = None,
    executed: bool = False,
    action_kind: Action = Action.NOOP,
    disturbance: DisturbanceEvaluation | None = None,
    weather: WeatherData | None = None,
    sun_times: SunTimesData | None = None,
    policy_evaluations: list[PolicyEvaluation] | None = None,
) -> TickTrace:
    current_time = time.localtime(1714800000)
    best_scenes = Scenes([matched_scene]) if matched_scene else Scenes()
    return TickTrace(
        tick_id=tick_id,
        ts=1714800000.0 + tick_id,
        paused=paused,
        pause_until=1714803600.0 if paused else 0.0,
        schedule=ScheduleResult(
            context=Context(
                window=WindowData(process="chrome.exe", title="Code Review"),
                idle=12.5,
                cpu=27.25,
                fullscreen=False,
                weather=weather,
                sun_times=sun_times,
                time=current_time,
            ),
            selection=Selection(
                probabilities={matched_scene: 1} if matched_scene else {},
                salience={"work": 0.8, "rain": 0.4},
                reason="best_effort",
                policy_evaluations=policy_evaluations or [],
            ),
            mode_evaluation=ModeEvaluation(mode=mode),
            decision=Decision(
                action=action_kind,
                target=best_scenes,
                timing=TimingEvaluation(
                    active_scenes=Scenes([active_scene_before]) if active_scene_before else Scenes(),
                    distance=0.0,
                    reference_distance=0.25,
                    interval=900.0,
                    elapsed=0.0,
                    startup_remaining=0.0,
                ),
                disturbance=disturbance if disturbance is not None else DisturbanceEvaluation(),
            ),
            action=ActionResult(
                target_playlist=target_playlist,
                selected_scene=selected_scene,
                executed=executed,
            ),
        ),
    )


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def test_api_tick_history_window_empty(app):
    status, body = wsgi_get(app, "/api/tick-history")
    assert "200" in status
    assert body == {"liveTickId": None, "ticks": []}


def test_api_tick_history_window_returns_recent(tick_history, profile_manager):
    app = build_api_app(tick_history, profile_manager)
    for tick_id in range(1, 5):
        tick_history.update(_make_trace(tick_id=tick_id))

    status, body = wsgi_request(app, "GET", "/api/tick-history", query="limit=2")
    assert "200" in status
    assert body["liveTickId"] == 4
    assert [tick["summary"]["tickId"] for tick in body["ticks"]] == [3, 4]


def test_api_tick_history_window_projects_scene_identity_and_target_playlist(
    tick_history,
    profile_manager,
):
    app = build_api_app(tick_history, profile_manager)
    tick_history.update(
        _make_trace(
            tick_id=1,
            active_scene_before="day_work",
            matched_scene="sunset",
            target_playlist="test_pl",
            executed=True,
            action_kind=Action.APPLY,
        )
    )

    status, body = wsgi_get(app, "/api/tick-history")

    assert "200" in status
    tick = body["ticks"][0]
    assert tick["summary"]["activeScenes"] == [{"id": "sunset"}]
    assert tick["summary"]["candidateScenes"] == [{"id": "sunset"}]
    assert tick["think"]["decision"]["activeScenes"] == [{"id": "day_work"}]
    assert tick["think"]["decision"]["targetScenes"] == [{"id": "sunset"}]
    assert tick["think"]["decision"]["targetPlaylist"] == {"name": "test_pl"}
    assert tick["act"]["sceneProbabilities"] == [{"scene": {"id": "sunset"}, "probability": 1}]


def test_api_tick_history_window_invalid_count(app):
    status, body = wsgi_request(app, "GET", "/api/tick-history", query="limit=abc")
    assert "422" in status
    assert body["error"] == "invalid_count"

    status, body = wsgi_request(app, "GET", "/api/tick-history", query="limit=0")
    assert "422" in status
    assert body["error"] == "invalid_count"


@pytest.mark.parametrize("sun_times", [None, SunTimesData(sunrise=1714800000, sunset=1714843200)])
def test_api_history_exposes_sun_times_independently_of_weather(app, tick_history: TickHistoryStore, sun_times: SunTimesData | None) -> None:
    tick_history.update(_make_trace(sun_times=sun_times))
    status, body = wsgi_get(app, "/api/tick-history")
    assert status.startswith("200")
    sense = body["ticks"][0]["sense"]
    assert sense["weather"] == {"available": False, "type": None}
    assert sense["sunTimes"] == (
        {"available": False, "sunrise": None, "sunset": None}
        if sun_times is None
        else {"available": True, "sunrise": 1714800000, "sunset": 1714843200}
    )


@pytest.mark.parametrize(
    "weather_type, available, mapped",
    [(None, False, False), (WeatherType.CLEAR, True, True), (WeatherType.UNKNOWN, True, False)],
)
def test_api_history_preserves_weather_type_and_missing_state(app, tick_history, weather_type, available, mapped):
    weather = WeatherData(type=weather_type)
    evaluation = WeatherPolicy(WeatherPolicyConfig()).evaluate(Context(weather=weather))
    tick_history.update(_make_trace(weather=weather, policy_evaluations=[evaluation]))

    status, body = wsgi_get(app, "/api/tick-history")

    assert status.startswith("200")
    tick = body["ticks"][0]
    weather_type_value = weather_type.value if weather_type is not None else None
    assert tick["sense"]["weather"] == {"available": available, "type": weather_type_value}
    assert tick["think"]["policies"][0]["details"] == {"weatherType": weather_type_value, "available": available, "mapped": mapped}


@pytest.mark.parametrize("executed, expected_active", [(True, "winter-rain-snow"), (False, "previous-custom")])
def test_custom_scene_identity_survives_history_and_event_export(
    app: bottle.Bottle, tick_history: TickHistoryStore, tmp_path: Path, executed: bool, expected_active: str
) -> None:
    trace = _make_trace(
        mode=DecisionMode.MANUAL,
        active_scene_before="previous-custom",
        matched_scene="winter-rain-snow",
        target_playlist="WORK",
        selected_scene="winter-rain-snow",
        executed=executed,
        action_kind=Action.APPLY,
    )
    tick_history.update(trace)
    ActionEventWriter(JsonlEventLogger(str(tmp_path))).on_tick(trace)

    status, body = wsgi_get(app, "/api/tick-history")
    assert status.startswith("200")
    tick = body["ticks"][0]
    assert tick["summary"]["activeScenes"] == [{"id": expected_active}]
    assert tick["think"]["decision"] == {
        "mode": "manual",
        "action": "apply",
        "executed": executed,
        "activeScenes": [{"id": "previous-custom"}],
        "targetScenes": [{"id": expected_active}],
        "candidateScenes": [{"id": "winter-rain-snow"}],
        "targetPlaylist": {"name": "WORK"},
        "selectedScene": {"id": "winter-rain-snow"},
    }
    record = json.loads(next(tmp_path.glob("events-*.jsonl")).read_text(encoding="utf-8"))
    if executed:
        assert record["type"] == "scenes_applied"
        assert record["data"] == {
            "tick_id": 1,
            "mode": "manual",
            "target_playlist": "WORK",
            "selected_scene": "winter-rain-snow",
            "scenes_from": ["previous-custom"],
            "scenes_to": ["winter-rain-snow"],
            "salience": {"work": 0.8, "rain": 0.4},
            "probabilities": {"winter-rain-snow": 1},
        }
    else:
        assert record["type"] == "actuation_failed"
        assert record["data"] == {
            "tick_id": 1,
            "mode": "manual",
            "target_playlist": "WORK",
            "selected_scene": "winter-rain-snow",
            "action": "apply",
            "matched_scenes": ["winter-rain-snow"],
            "active_scenes": ["previous-custom"],
        }


@pytest.mark.parametrize("mode, action", [(DecisionMode.NORMAL, Action.NOOP), (DecisionMode.PAUSE, Action.PAUSE)])
def test_unapplied_ticks_are_retained_in_history_without_action_events(
    app: bottle.Bottle, tick_history: TickHistoryStore, tmp_path: Path, mode: DecisionMode, action: Action
) -> None:
    trace = _make_trace(
        mode=mode,
        paused=mode == DecisionMode.PAUSE,
        active_scene_before="previous",
        matched_scene="candidate",
        action_kind=action,
    )
    tick_history.update(trace)
    ActionEventWriter(JsonlEventLogger(str(tmp_path))).on_tick(trace)

    status, body = wsgi_get(app, "/api/tick-history")

    assert status.startswith("200")
    tick = body["ticks"][0]
    assert tick["summary"] == {
        "tickId": 1,
        "ts": 1714800001.0,
        "selectionReason": "best_effort",
        "activeScenes": [{"id": "previous"}],
        "candidateScenes": [{"id": "candidate"}],
        "action": action.value,
        "paused": mode == DecisionMode.PAUSE,
        "executed": False,
        "hasEvent": False,
    }
    assert tick["think"]["decision"]["mode"] == mode.value
    assert list(tmp_path.glob("events-*.jsonl")) == []


def test_api_profile_returns_current_committed_profile(tick_history, profile_manager):
    app = build_api_app(tick_history, profile_manager)

    status, body = wsgi_get(app, "/api/profile")

    assert "200" in status
    assert body["profile"]["scenes"]["day_work"] == {"name": "日间工作", "playlist": "WORK", "associations": {"time": ["day"], "activity": ["work"]}}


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
    app, tmp_path: Path, tick_history: TickHistoryStore, activity: dict[str, list[str]] | None, expected: dict[str, list[str]] | None
) -> None:
    _, current = wsgi_get(app, "/api/profile")
    draft = current["profile"]
    draft["matching"] = {"preference_tiers": [["weather"], ["activity", "time"]]}
    draft["activity"] = activity
    draft["disturbance"]["startup_grace_seconds"] = 30

    status, saved = wsgi_put(app, "/api/profile", draft)

    assert status.startswith("200")
    assert saved["status"] == "applied"
    reloaded = ProfileManager(str(tmp_path))
    reloaded.load_initial_profile()
    read_status, body = wsgi_get(build_api_app(tick_history, reloaded), "/api/profile")
    assert read_status.startswith("200")
    assert body["profile"]["version"] == 4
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


def test_api_setup_scans_wallpaper_engine_playlists(tmp_path: Path, tick_history):
    executable = _wallpaper_engine_path(tmp_path)
    app = build_api_app(tick_history, ProfileManager(str(tmp_path / "profile")))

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


def test_api_setup_reports_missing_wallpaper_engine_executable(tmp_path: Path, tick_history):
    app = build_api_app(tick_history, ProfileManager(str(tmp_path / "profile")))

    status, body = wsgi_post(
        app,
        "/api/wallpaper-engine/playlist-scans",
        {"wallpaper_engine_path": str(tmp_path / "missing.exe")},
    )

    assert "404" in status
    assert body == {"error": "wallpaper_engine_executable_not_found"}


def test_api_setup_reports_unreadable_wallpaper_engine_config(tmp_path: Path, tick_history):
    executable = tmp_path / "wallpaper64.exe"
    executable.write_text("fake", encoding="utf-8")
    app = build_api_app(tick_history, ProfileManager(str(tmp_path / "profile")))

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
    tick_history: TickHistoryStore,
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
    app = build_api_app(tick_history, ProfileManager(str(tmp_path / "profile")))

    status, body = wsgi_post(app, "/api/weather-validations", {"latitude": 0, "longitude": 0})
    profile_status, profile_body = wsgi_get(app, "/api/profile")

    assert "200" in status
    assert body == {"status": "valid", "weather": {"type": weather_type}}
    assert "404" in profile_status
    assert profile_body == {"error": "profile_not_found"}


@pytest.mark.parametrize("payload", [{}, {"latitude": 91, "longitude": 0}, {"latitude": 0, "longitude": -181}, {"api_key": "legacy-key"}])
def test_api_weather_connection_test_requires_valid_coordinates(tmp_path, tick_history, payload):
    app = build_api_app(tick_history, ProfileManager(str(tmp_path / "profile")))

    status, body = wsgi_post(app, "/api/weather-validations", payload)

    assert status.startswith("422")
    assert body["error"] == "invalid_weather_request"


@pytest.mark.parametrize(
    "payload",
    [None, {}, {"current": None}, {"current": []}, {"current": {}}, *({"current": {"weather_code": code}} for code in [None, True, "0", 0.5])],
)
def test_api_weather_connection_test_rejects_unusable_observations(tmp_path, tick_history, monkeypatch, payload):
    class Response:
        status_code = 200

        @staticmethod
        def json():
            return payload

    monkeypatch.setattr("integrations.openmeteo.requests.get", lambda *_args, **_kwargs: Response())
    app = build_api_app(tick_history, ProfileManager(str(tmp_path / "profile")))

    status, body = wsgi_post(app, "/api/weather-validations", {"latitude": 0, "longitude": 0})

    assert status.startswith("503")
    assert body == {"error": "weather_validation_unavailable", "reason": "invalid_response"}


def test_api_weather_connection_test_reports_quota_at_weather_root(tmp_path: Path, tick_history, monkeypatch):
    class Response:
        status_code = 429

    monkeypatch.setattr("integrations.openmeteo.requests.get", lambda *_args, **_kwargs: Response())
    app = build_api_app(tick_history, ProfileManager(str(tmp_path / "profile")))

    status, body = wsgi_post(app, "/api/weather-validations", {"latitude": 31.0, "longitude": 121.0})

    assert "422" in status
    assert body["issues"][0]["code"] == "weather_api_quota_exceeded"
    assert body["issues"][0]["path"] == ["weather"]


def test_api_weather_connection_test_reports_safe_timeout_reason(tmp_path: Path, tick_history, monkeypatch):
    def timeout(*_args, **_kwargs):
        raise requests.Timeout("request URL contained appid=private-key")

    monkeypatch.setattr("integrations.openmeteo.requests.get", timeout)
    app = build_api_app(tick_history, ProfileManager(str(tmp_path / "profile")))

    status, body = wsgi_post(app, "/api/weather-validations", {"latitude": 31.0, "longitude": 121.0})

    assert "503" in status
    assert body == {"error": "weather_validation_unavailable", "reason": "timeout"}
    assert "private-key" not in json.dumps(body)


def test_api_create_profile_leaves_profile_absent_when_weather_quota_is_exceeded(
    tmp_path: Path,
    tick_history,
    monkeypatch,
    caplog,
):
    class Response:
        status_code = 429

    monkeypatch.setattr("integrations.openmeteo.requests.get", lambda *_args, **_kwargs: Response())
    executable = _wallpaper_engine_path(tmp_path)
    config_dir = tmp_path / "profile"
    manager = ProfileManager(str(config_dir))
    app = build_api_app(tick_history, manager)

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


def test_api_create_profile_rejects_invalid_fields(tmp_path: Path, tick_history):
    app = build_api_app(tick_history, ProfileManager(str(tmp_path / "profile")))

    status, body = wsgi_post(app, "/api/profile", {"weather": {}})

    assert "422" in status
    assert body["error"] == "invalid_profile"
    assert body["issues"]


def test_api_create_profile_leaves_profile_absent_when_weather_validation_is_unavailable(
    tmp_path: Path,
    tick_history,
    monkeypatch,
):
    class Response:
        status_code = 500

    monkeypatch.setattr("integrations.openmeteo.requests.get", lambda *_args, **_kwargs: Response())
    executable = _wallpaper_engine_path(tmp_path)
    config_dir = tmp_path / "profile"
    manager = ProfileManager(str(config_dir))
    app = build_api_app(tick_history, manager)

    status, body = wsgi_post(app, "/api/profile", _profile_payload(executable))

    assert "503" in status
    assert body == {"error": "weather_validation_unavailable", "reason": "http_status", "http_status": 500}

    profile_status, profile_body = wsgi_get(app, "/api/profile")
    assert "404" in profile_status
    assert profile_body == {"error": "profile_not_found"}


def test_api_create_profile_logs_safe_weather_timeout_reason(tmp_path: Path, tick_history, monkeypatch, caplog):
    def timeout(*_args, **_kwargs):
        raise requests.Timeout("request URL contained appid=fake-secret")

    monkeypatch.setattr("integrations.openmeteo.requests.get", timeout)
    executable = _wallpaper_engine_path(tmp_path)
    app = build_api_app(tick_history, ProfileManager(str(tmp_path / "profile")))

    status, _body = wsgi_post(app, "/api/profile", _profile_payload(executable))

    assert "503" in status
    warnings = [record.message for record in caplog.records if record.name == "Tunalo.API"]
    assert any("Weather validation unavailable: operation=create reason=timeout" in message for message in warnings)
    assert all("fake-secret" not in message for message in warnings)


def test_api_create_profile_rejects_incomplete_weather_response(tmp_path: Path, tick_history, monkeypatch):
    class Response:
        status_code = 200

        @staticmethod
        def json():
            return {"current": {}}

    monkeypatch.setattr("integrations.openmeteo.requests.get", lambda *_args, **_kwargs: Response())
    executable = _wallpaper_engine_path(tmp_path)
    app = build_api_app(tick_history, ProfileManager(str(tmp_path / "profile")))

    status, body = wsgi_post(app, "/api/profile", _profile_payload(executable))

    assert "503" in status
    assert body == {"error": "weather_validation_unavailable", "reason": "invalid_response"}
    profile_status, profile_body = wsgi_get(app, "/api/profile")
    assert "404" in profile_status
    assert profile_body == {"error": "profile_not_found"}


def test_api_create_profile_rejects_existing_profile(tick_history, profile_manager):
    current = profile_manager.get_profile()
    assert current is not None
    app = build_api_app(tick_history, profile_manager)

    status, body = wsgi_post(
        app,
        "/api/profile",
        _profile_payload(current.wallpaper_engine_path, playlist="NEW"),
    )

    assert "409" in status
    assert body == {"error": "profile_already_exists"}


def test_api_create_profile_reports_conflict_during_weather_outage(tick_history, profile_manager, monkeypatch):
    class Response:
        status_code = 500

    monkeypatch.setattr("integrations.openmeteo.requests.get", lambda *_args, **_kwargs: Response())
    current = profile_manager.get_profile()
    assert current is not None
    app = build_api_app(tick_history, profile_manager)

    status, body = wsgi_post(app, "/api/profile", _profile_payload(current.wallpaper_engine_path))

    assert "409" in status
    assert body == {"error": "profile_already_exists"}


def test_api_create_profile_reports_conflict_before_startup_load(tmp_path: Path, tick_history, monkeypatch):
    class Response:
        status_code = 500

    monkeypatch.setattr("integrations.openmeteo.requests.get", lambda *_args, **_kwargs: Response())
    executable = _wallpaper_engine_path(tmp_path)
    config_dir = tmp_path / "profile"
    draft = Profile.model_validate(_profile_payload(executable))
    ProfileStore(str(config_dir)).commit(draft)
    app = build_api_app(tick_history, ProfileManager(str(config_dir)))

    status, body = wsgi_post(app, "/api/profile", draft.model_dump(mode="json"))

    assert "409" in status
    assert body == {"error": "profile_already_exists"}


def test_api_create_profile_reports_failed_stage(tmp_path: Path, tick_history):
    manager = ProfileManager(str(tmp_path / "profile"))
    app = build_api_app(tick_history, manager)
    invalid_runtime = _profile_payload(r"Z:\missing\wallpaper64.exe")

    status, body = wsgi_post(app, "/api/profile", invalid_runtime)

    assert "500" in status
    assert body == {
        "error": "profile_create_failed",
        "stage": "compile",
        "detail": "wallpaper_engine_config_not_found",
    }


def test_api_replace_profile_requires_existing_resource(tmp_path: Path, tick_history):
    executable = _wallpaper_engine_path(tmp_path)
    app = build_api_app(tick_history, ProfileManager(str(tmp_path / "profile")))

    status, body = wsgi_put(app, "/api/profile", _profile_payload(executable))

    assert "404" in status
    assert body == {"error": "profile_not_found"}


def test_api_apply_profile_succeeds_during_weather_outage_when_weather_is_unchanged(
    tick_history,
    profile_manager,
    monkeypatch,
):
    class Response:
        status_code = 500

    monkeypatch.setattr("integrations.openmeteo.requests.get", lambda *_args, **_kwargs: Response())
    app = build_api_app(tick_history, profile_manager)
    draft = _profile_payload_for(profile_manager, playlist="NEW")

    status, body = wsgi_put(app, "/api/profile", draft)

    assert "200" in status
    assert body["status"] == "applied"


def test_api_apply_profile_maps_rejected_location_to_weather_location_field(
    tick_history,
    profile_manager,
    monkeypatch,
):
    class Response:
        status_code = 400

    monkeypatch.setattr("integrations.openmeteo.requests.get", lambda *_args, **_kwargs: Response())
    app = build_api_app(tick_history, profile_manager)
    draft = _profile_payload_for(profile_manager)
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


def test_api_apply_profile_reports_failed_stage(tick_history, profile_manager):
    app = build_api_app(tick_history, profile_manager)
    invalid_runtime = _profile_payload(r"Z:\missing\wallpaper64.exe", playlist="NEW")

    status, body = wsgi_put(app, "/api/profile", invalid_runtime)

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
