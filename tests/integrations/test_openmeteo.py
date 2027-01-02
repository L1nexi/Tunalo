from __future__ import annotations

import pytest
import requests

from core.models.weather import WeatherType
from integrations.openmeteo import (
    InvalidLocation,
    QuotaExceeded,
    WeatherObservation,
    WeatherUnavailable,
    classify_weather_code,
    fetch_weather,
    validate_weather_connection,
)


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
        (61, WeatherType.LIGHT_RAIN),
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
def test_classify_weather_code_maps_wmo_codes(code: int, weather_type: WeatherType) -> None:
    assert classify_weather_code(code) is weather_type


def test_fetch_weather_returns_observation_on_valid_200(monkeypatch: pytest.MonkeyPatch) -> None:
    class Response:
        status_code = 200

        @staticmethod
        def json() -> dict[str, object]:
            return {"current": {"weather_code": 61}}

    monkeypatch.setattr("integrations.openmeteo.requests.get", lambda *_a, **_k: Response())

    assert fetch_weather(31.23, 121.47) == WeatherObservation(code=61, type=WeatherType.LIGHT_RAIN)
    assert validate_weather_connection(31.23, 121.47) == WeatherObservation(code=61, type=WeatherType.LIGHT_RAIN)


def test_fetch_weather_maps_invalid_json_to_weather_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    class Response:
        status_code = 200

        @staticmethod
        def json() -> object:
            raise ValueError("Expecting value")

    monkeypatch.setattr("integrations.openmeteo.requests.get", lambda *_a, **_k: Response())

    with pytest.raises(WeatherUnavailable) as exc:
        fetch_weather(31.23, 121.47)

    assert exc.value.reason == "invalid_json"
    assert exc.value.http_status is None


@pytest.mark.parametrize(
    "payload",
    [
        None,
        [],
        {},
        {"current": None},
        {"current": []},
        {"current": {}},
        {"current": {"weather_code": None}},
        {"current": {"weather_code": True}},
        {"current": {"weather_code": "0"}},
        {"current": {"weather_code": 0.5}},
    ],
)
def test_fetch_weather_rejects_unusable_payload_shapes(monkeypatch: pytest.MonkeyPatch, payload: object) -> None:
    class Response:
        status_code = 200

        @staticmethod
        def json() -> object:
            return payload

    monkeypatch.setattr("integrations.openmeteo.requests.get", lambda *_a, **_k: Response())

    with pytest.raises(WeatherUnavailable) as exc:
        fetch_weather(0.0, 0.0)

    assert exc.value.reason == "invalid_response"


def test_fetch_weather_maps_http_error_statuses(monkeypatch: pytest.MonkeyPatch) -> None:
    class StatusResponse:
        def __init__(self, status_code: int) -> None:
            self.status_code = status_code

    monkeypatch.setattr("integrations.openmeteo.requests.get", lambda *_a, **_k: StatusResponse(400))
    with pytest.raises(InvalidLocation) as invalid:
        fetch_weather(0.0, 0.0)
    assert invalid.value.code == "weather_location_invalid"
    assert invalid.value.path == ("weather", "location")

    monkeypatch.setattr("integrations.openmeteo.requests.get", lambda *_a, **_k: StatusResponse(429))
    with pytest.raises(QuotaExceeded) as quota:
        fetch_weather(0.0, 0.0)
    assert quota.value.code == "weather_api_quota_exceeded"
    assert quota.value.path == ("weather",)

    monkeypatch.setattr("integrations.openmeteo.requests.get", lambda *_a, **_k: StatusResponse(503))
    with pytest.raises(WeatherUnavailable) as unavailable:
        fetch_weather(0.0, 0.0)
    assert unavailable.value.reason == "http_status"
    assert unavailable.value.http_status == 503


def test_fetch_weather_hides_request_details_on_network_exception(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*_args: object, **_kwargs: object) -> None:
        raise requests.Timeout("https://example.com?latitude=31.23&secret=private-key")

    monkeypatch.setattr("integrations.openmeteo.requests.get", fail)

    with pytest.raises(WeatherUnavailable) as exc:
        fetch_weather(31.23, 121.47)

    assert exc.value.reason == "timeout"
    assert "private-key" not in str(exc.value)
