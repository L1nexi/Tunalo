from __future__ import annotations

import threading
from collections.abc import Iterator
from concurrent.futures import Future
from queue import Queue

import pytest
import requests

from configurations.runtime_models import WeatherEvaluatorConfig
from core.evaluators.weather import WeatherEvaluator
from core.models.context import Context
from core.models.weather import WeatherType
from core.sensors.weather import WeatherSensor
from integrations.openmeteo import classify_weather_code


class _Response:
    status_code = 200

    @staticmethod
    def json() -> dict[str, object]:
        return {
            "current": {"weather_code": 0},
        }


type WeatherRequest = tuple[Future[_Response], threading.Thread]


@pytest.fixture
def weather_requests(monkeypatch: pytest.MonkeyPatch) -> Iterator[Queue[WeatherRequest]]:
    pending: Queue[WeatherRequest] = Queue()
    active: list[WeatherRequest] = []

    def request(*args: object, **kwargs: object) -> _Response:
        reply: Future[_Response] = Future()
        worker = threading.current_thread()
        active.append((reply, worker))
        pending.put((reply, worker))
        return reply.result(timeout=5)

    monkeypatch.setattr("integrations.openmeteo.requests.get", request)
    yield pending
    for reply, worker in active:
        if not reply.done():
            reply.set_exception(requests.Timeout("unfinished test request"))
        worker.join(timeout=5)
        assert not worker.is_alive()


def respond_weather(pending: Queue[WeatherRequest], response: _Response | Exception) -> None:
    reply, worker = pending.get(timeout=1)
    if isinstance(response, Exception):
        reply.set_exception(response)
    else:
        reply.set_result(response)
    worker.join(timeout=1)
    assert not worker.is_alive()


def _config() -> WeatherEvaluatorConfig:
    return WeatherEvaluatorConfig(lat=31.0, lon=121.0)


@pytest.mark.parametrize(
    "code, weather_type",
    [
        (0, WeatherType.CLEAR),
        (1, WeatherType.MAINLY_CLEAR),
        (2, WeatherType.PARTLY_CLOUDY),
        (3, WeatherType.OVERCAST),
        (45, WeatherType.FOG),
        (51, WeatherType.LIGHT_DRIZZLE),
        (55, WeatherType.DENSE_DRIZZLE),
        (57, WeatherType.DENSE_FREEZING_DRIZZLE),
        (63, WeatherType.RAIN),
        (67, WeatherType.HEAVY_FREEZING_RAIN),
        (71, WeatherType.LIGHT_SNOW),
        (75, WeatherType.HEAVY_SNOW),
        (77, WeatherType.SNOW_GRAINS),
        (82, WeatherType.VIOLENT_RAIN_SHOWER),
        (86, WeatherType.HEAVY_SNOW_SHOWER),
        (95, WeatherType.THUNDERSTORM),
        (96, WeatherType.THUNDERSTORM_WITH_HAIL),
        (97, WeatherType.STRONG_THUNDERSTORM),
        (99, WeatherType.STRONG_THUNDERSTORM_WITH_HAIL),
        (999, WeatherType.UNKNOWN),
    ],
)
def test_wmo_codes_are_classified_into_provider_independent_weather_types(code: int, weather_type: WeatherType) -> None:
    assert classify_weather_code(code) is weather_type


def test_first_weather_failure_still_exposes_source_without_a_success_time(weather_requests: Queue[WeatherRequest]) -> None:
    sensor = WeatherSensor(_config())
    source = sensor.collect().source_fingerprint
    assert source

    respond_weather(weather_requests, requests.Timeout("fixture timeout"))

    current = sensor.collect()
    assert (current.source_fingerprint, current.last_success_at) == (source, None)


def test_weather_success_is_timestamped_when_the_request_completes(monkeypatch: pytest.MonkeyPatch, weather_requests: Queue[WeatherRequest]) -> None:
    clock = [1000.0]
    monkeypatch.setattr("core.sensors.weather.time.time", lambda: clock[0])
    sensor = WeatherSensor(_config())
    source = sensor.collect().source_fingerprint

    clock[0] = 1010.0
    respond_weather(weather_requests, _Response())

    current = sensor.collect()
    assert (current.type, current.last_success_at, current.source_fingerprint) == (WeatherType.CLEAR, 1010.0, source)


def test_same_source_configuration_update_preserves_cached_weather(monkeypatch: pytest.MonkeyPatch, weather_requests: Queue[WeatherRequest]) -> None:
    monkeypatch.setattr("core.sensors.weather.time.time", lambda: 1000.0)
    config = _config()
    sensor = WeatherSensor(config)
    sensor.collect()
    respond_weather(weather_requests, _Response())
    original = sensor.collect()

    replacement = WeatherSensor(config.model_copy(update={"fetch_interval": 900.0}))
    replacement.import_state(sensor.export_state())
    assert replacement.collect() == original


@pytest.mark.parametrize("changes", [{"lat": 32.0}, {"lon": 122.0}])
def test_new_weather_source_does_not_inherit_previous_success(
    monkeypatch: pytest.MonkeyPatch, weather_requests: Queue[WeatherRequest], changes: dict[str, float]
) -> None:
    monkeypatch.setattr("core.sensors.weather.time.time", lambda: 1000.0)
    config = _config()
    sensor = WeatherSensor(config)
    sensor.collect()
    respond_weather(weather_requests, _Response())
    original = sensor.collect()

    replacement = WeatherSensor(config.model_copy(update=changes))
    replacement.import_state(sensor.export_state())
    replacement.collect()
    respond_weather(weather_requests, requests.Timeout("fixture timeout"))

    current = replacement.collect()
    assert current.source_fingerprint != original.source_fingerprint
    assert current.last_success_at is None


@pytest.mark.parametrize("latitude", [31.0, 32.0])
def test_late_weather_request_cannot_update_a_replacement(
    monkeypatch: pytest.MonkeyPatch, weather_requests: Queue[WeatherRequest], latitude: float
) -> None:
    monkeypatch.setattr("core.sensors.weather.time.time", lambda: 1000.0)
    sensor = WeatherSensor(_config())
    sensor.collect()
    old_reply, old_worker = weather_requests.get(timeout=1)
    replacement = WeatherSensor(_config().model_copy(update={"lat": latitude}))
    replacement.import_state(sensor.export_state())
    replacement.collect()
    new_reply, new_worker = weather_requests.get(timeout=1)

    old_reply.set_result(_Response())
    old_worker.join(timeout=1)

    assert sensor.collect().last_success_at == 1000.0
    assert replacement.collect().last_success_at is None
    new_reply.set_exception(requests.Timeout("fixture timeout"))
    new_worker.join(timeout=1)


def test_weather_sensor_construction_makes_no_request(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[int] = []
    monkeypatch.setattr("integrations.openmeteo.requests.get", lambda *_args, **_kwargs: calls.append(1))

    WeatherSensor(_config())

    assert calls == []


def test_weather_sensor_warning_identifies_timeout_without_exposing_request(
    weather_requests: Queue[WeatherRequest], caplog: pytest.LogCaptureFixture
) -> None:
    sensor = WeatherSensor(_config())

    sensor.collect()
    respond_weather(weather_requests, requests.Timeout("request URL contained appid=fake-secret"))

    warnings = [record.message for record in caplog.records if record.name == "Tunalo.Sensor"]
    assert any("reason=timeout" in message for message in warnings)
    assert all("fake-secret" not in message for message in warnings)


def test_failed_weather_refresh_keeps_cached_semantic_evidence(monkeypatch: pytest.MonkeyPatch, weather_requests: Queue[WeatherRequest]) -> None:
    clock = [1000.0]
    monkeypatch.setattr("core.sensors.weather.time.time", lambda: clock[0])

    class RainResponse(_Response):
        @staticmethod
        def json() -> dict[str, object]:
            return {"current": {"weather_code": 82}}

    sensor = WeatherSensor(_config())
    sensor.collect()
    clock[0] = 1010.0
    respond_weather(weather_requests, RainResponse())
    cached = sensor.collect()
    from core.models.selection import SemanticItem

    cached_signal = WeatherEvaluator(_config()).evaluate(Context(weather=cached)).signal_for(SemanticItem.RAIN)
    assert cached_signal.fit == 1.0
    assert cached_signal.claim > 0.0

    clock[0] = 10000.0
    assert sensor.collect() == cached
    respond_weather(weather_requests, requests.Timeout("fixture timeout"))
    current = sensor.collect()
    assert (current.last_success_at, WeatherEvaluator(_config()).evaluate(Context(weather=current)).signal_for(SemanticItem.RAIN)) == (
        1010.0,
        cached_signal,
    )
