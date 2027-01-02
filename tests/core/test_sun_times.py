from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from core.sensors.sun_times import SunTimesSensor


def test_first_sun_times_are_available_offline_without_a_weather_key(monkeypatch: pytest.MonkeyPatch) -> None:
    def reject_network(*args: object, **kwargs: object) -> None:
        raise AssertionError("Sun times must be available without network access")

    monkeypatch.setattr("requests.sessions.Session.request", reject_network)
    now = datetime.fromisoformat("2026-10-29T12:00:00+08:00")
    sensor = SunTimesSensor(31.23, 121.47, now_provider=lambda: now)
    result = sensor.collect()
    assert result is not None
    rise = datetime.fromtimestamp(result.sunrise, now.tzinfo)
    setting = datetime.fromtimestamp(result.sunset, now.tzinfo)
    assert rise.date() == setting.date() == now.date()
    assert 4 <= rise.hour < 8
    assert 16 <= setting.hour < 20
    assert result.sunrise < now.timestamp() < result.sunset


def test_sun_times_refresh_at_local_midnight_and_follow_clock_rollback() -> None:
    current = [datetime.fromisoformat("2026-10-29T00:01:00+08:00")]
    sensor = SunTimesSensor(31.23, 121.47, now_provider=lambda: current[0])
    first_day = current[0]
    first = sensor.collect()

    current[0] = datetime.fromisoformat("2026-10-29T23:59:00+08:00")
    assert sensor.collect() == first

    next_day = datetime.fromisoformat("2026-10-30T00:01:00+08:00")
    current[0] = next_day
    following = sensor.collect()
    assert first is not None and following is not None
    assert datetime.fromtimestamp(following.sunrise, next_day.tzinfo).date() == next_day.date()
    assert following != first

    current[0] = first_day
    assert sensor.collect() == first


def test_same_local_date_with_a_new_timezone_selects_new_calendar_events() -> None:
    east = datetime.fromisoformat("2026-01-01T12:00:00+14:00")
    west = datetime.fromisoformat("2026-01-01T12:00:00-12:00")
    current = [east]
    sensor = SunTimesSensor(0, 179, now_provider=lambda: current[0])

    eastern = sensor.collect()
    current[0] = west
    western = sensor.collect()
    assert eastern is not None and western is not None
    assert datetime.fromtimestamp(eastern.sunrise, east.tzinfo).date() == east.date()
    assert datetime.fromtimestamp(western.sunrise, west.tzinfo).date() == west.date()
    assert western.sunrise - eastern.sunrise > timedelta(hours=23).total_seconds()


@pytest.mark.parametrize("date", ["2026-06-21", "2026-12-21"])
def test_polar_dates_have_no_complete_sun_times_and_recover_on_a_normal_date(date: str) -> None:
    current = [datetime.fromisoformat("2026-03-21T12:00:00+01:00")]
    sensor = SunTimesSensor(78.2232, 15.6267, now_provider=lambda: current[0])
    assert sensor.collect() is not None
    current[0] = datetime.fromisoformat(f"{date}T12:00:00+01:00")
    assert sensor.collect() is None
    current[0] = datetime.fromisoformat("2026-09-21T12:00:00+01:00")
    assert sensor.collect() is not None


def test_a_replacement_location_cannot_reuse_previous_sun_times() -> None:
    now = datetime.fromisoformat("2026-10-29T12:00:00+08:00")
    old = SunTimesSensor(31.23, 121.47, now_provider=lambda: now)
    previous = old.collect()
    replacement = SunTimesSensor(31.23, 91.47, now_provider=lambda: now)
    replacement.import_state(old.export_state())
    current = replacement.collect()
    assert previous is not None and current is not None
    assert timedelta(hours=1).total_seconds() < current.sunrise - previous.sunrise < timedelta(hours=3).total_seconds()
