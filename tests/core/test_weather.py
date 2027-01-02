from __future__ import annotations

from collections.abc import Callable

import pytest
import requests

from configurations.runtime_models import WeatherEvaluatorConfig
from core.models.weather import WeatherType
from core.sensors.weather import WeatherSensor
from integrations.openmeteo import InvalidLocation, WeatherObservation, WeatherUnavailable


def _config(**overrides: float | None) -> WeatherEvaluatorConfig:
    return WeatherEvaluatorConfig(lat=31.0, lon=121.0, **overrides)


def _sync_runner(task: Callable[[], None]) -> None:
    task()


class ManualRunner:
    def __init__(self) -> None:
        self.tasks: list[Callable[[], None]] = []

    def __call__(self, task: Callable[[], None]) -> None:
        self.tasks.append(task)

    def run_next(self) -> None:
        self.tasks.pop(0)()


def test_first_weather_failure_still_exposes_source_without_a_success_time() -> None:
    def fail(lat: float, lon: float, *, timeout: float = 10.0) -> WeatherObservation:
        raise WeatherUnavailable("offline", reason="timeout")

    sensor = WeatherSensor(_config(), fetcher=fail, run_background=_sync_runner)
    current = sensor.collect()
    assert current.source_fingerprint
    assert current.last_success_at is None


def test_weather_success_is_timestamped_when_the_request_completes() -> None:
    now = [1000.0]
    runner = ManualRunner()

    def succeed(lat: float, lon: float, *, timeout: float = 10.0) -> WeatherObservation:
        return WeatherObservation(code=0, type=WeatherType.CLEAR)

    sensor = WeatherSensor(_config(), clock=lambda: now[0], fetcher=succeed, run_background=runner)
    source = sensor.collect().source_fingerprint
    assert sensor.collect().last_success_at is None
    assert len(runner.tasks) == 1

    now[0] = 1010.0
    runner.run_next()

    current = sensor.collect()
    assert (current.type, current.last_success_at, current.source_fingerprint) == (WeatherType.CLEAR, 1010.0, source)


def test_same_source_configuration_update_preserves_cached_weather_without_refetch() -> None:
    calls: list[tuple[float, float]] = []

    def succeed(lat: float, lon: float, *, timeout: float = 10.0) -> WeatherObservation:
        calls.append((lat, lon))
        return WeatherObservation(code=0, type=WeatherType.CLEAR)

    config = _config()
    sensor = WeatherSensor(config, clock=lambda: 1000.0, fetcher=succeed, run_background=_sync_runner)
    original = sensor.collect()

    replacement = WeatherSensor(
        config.model_copy(update={"fetch_interval": 900.0}),
        clock=lambda: 1000.0,
        fetcher=succeed,
        run_background=_sync_runner,
    )
    replacement.import_state(sensor.export_state())
    assert replacement.collect() == original
    assert len(calls) == 1


@pytest.mark.parametrize("changes", [{"lat": 32.0}, {"lon": 122.0}])
def test_new_weather_source_does_not_inherit_previous_success(changes: dict[str, float]) -> None:
    config = _config()
    sensor = WeatherSensor(
        config,
        clock=lambda: 1000.0,
        fetcher=lambda *_a, **_k: WeatherObservation(code=0, type=WeatherType.CLEAR),
        run_background=_sync_runner,
    )
    original = sensor.collect()

    replacement = WeatherSensor(
        config.model_copy(update=changes),
        clock=lambda: 1000.0,
        fetcher=lambda *_a, **_k: (_ for _ in ()).throw(WeatherUnavailable("offline", reason="timeout")),
        run_background=_sync_runner,
    )
    replacement.import_state(sensor.export_state())
    current = replacement.collect()
    assert current.source_fingerprint != original.source_fingerprint
    assert current.last_success_at is None


@pytest.mark.parametrize("latitude", [31.0, 32.0])
def test_late_weather_request_cannot_update_a_replacement(latitude: float) -> None:
    old_runner = ManualRunner()
    new_runner = ManualRunner()

    sensor = WeatherSensor(
        _config(),
        clock=lambda: 1000.0,
        fetcher=lambda *_a, **_k: WeatherObservation(code=0, type=WeatherType.CLEAR),
        run_background=old_runner,
    )
    sensor.collect()
    replacement = WeatherSensor(
        _config().model_copy(update={"lat": latitude}),
        clock=lambda: 1000.0,
        fetcher=lambda *_a, **_k: (_ for _ in ()).throw(WeatherUnavailable("offline", reason="timeout")),
        run_background=new_runner,
    )
    replacement.import_state(sensor.export_state())
    replacement.collect()

    old_runner.run_next()
    new_runner.run_next()

    assert sensor.collect().last_success_at == 1000.0
    assert replacement.collect().last_success_at is None


def test_weather_sensor_construction_makes_no_request() -> None:
    calls: list[int] = []
    WeatherSensor(
        _config(),
        fetcher=lambda *_a, **_k: calls.append(1) or WeatherObservation(code=0, type=WeatherType.CLEAR),
        run_background=_sync_runner,
    )
    assert calls == []


def test_weather_sensor_warning_identifies_timeout_without_exposing_request(caplog: pytest.LogCaptureFixture) -> None:
    sensor = WeatherSensor(
        _config(),
        fetcher=lambda *_a, **_k: (_ for _ in ()).throw(WeatherUnavailable("appid=fake-secret", reason="timeout")),
        run_background=_sync_runner,
    )
    sensor.collect()

    warnings = [record.message for record in caplog.records if record.name == "Tunalo.Sensor"]
    assert any("reason=timeout" in message for message in warnings)
    assert all("fake-secret" not in message for message in warnings)


def test_weather_sensor_handles_rejected_and_unexpected_errors(caplog: pytest.LogCaptureFixture) -> None:
    rejected = WeatherSensor(
        _config(),
        fetcher=lambda *_a, **_k: (_ for _ in ()).throw(InvalidLocation("bad location")),
        run_background=_sync_runner,
    )
    assert rejected.collect().last_success_at is None

    unexpected = WeatherSensor(
        _config(),
        fetcher=lambda *_a, **_k: (_ for _ in ()).throw(requests.Timeout("boom")),
        run_background=_sync_runner,
    )
    assert unexpected.collect().last_success_at is None

    warnings = [record.message for record in caplog.records if record.name == "Tunalo.Sensor"]
    assert any("reason=weather_location_invalid" in message for message in warnings)
    assert any("reason=unexpected_error exception_type=Timeout" in message for message in warnings)


def test_failed_weather_refresh_keeps_cached_weather_data() -> None:
    now = [1000.0]
    outcomes: list[WeatherObservation | Exception] = [
        WeatherObservation(code=82, type=WeatherType.VIOLENT_RAIN_SHOWER),
        WeatherUnavailable("offline", reason="timeout"),
    ]

    def fetch(lat: float, lon: float, *, timeout: float = 10.0) -> WeatherObservation:
        outcome = outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    sensor = WeatherSensor(_config(), clock=lambda: now[0], fetcher=fetch, run_background=_sync_runner)
    cached = sensor.collect()
    assert cached.type is WeatherType.VIOLENT_RAIN_SHOWER
    assert cached.last_success_at == 1000.0

    now[0] = 10000.0
    assert sensor.collect() == cached
