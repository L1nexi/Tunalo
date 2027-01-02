from __future__ import annotations

import logging
import time
from collections.abc import Callable
from datetime import date, datetime, timedelta

from astral import Observer
from astral.sun import sunrise, sunset

from core.models.context import SunTimesData
from core.sensors.base import Sensor

logger = logging.getLogger("Tunalo.Sensor")


def _local_now() -> datetime:
    return datetime.fromtimestamp(time.time()).astimezone()


class SunTimesSensor(Sensor):
    key = "sun_times"

    def __init__(
        self,
        latitude: float,
        longitude: float,
        *,
        now_provider: Callable[[], datetime] = _local_now,
    ) -> None:
        self._observer = Observer(latitude=latitude, longitude=longitude)
        self._now_provider = now_provider
        self._cache_key: tuple[date, timedelta | None] | None = None
        self._cached: SunTimesData | None = None

    def collect(self) -> SunTimesData | None:
        """Calculate local sun times, or return None when either event is absent."""
        now = self._now_provider()
        cache_key = (now.date(), now.utcoffset())
        if cache_key == self._cache_key:
            return self._cached

        try:
            calculated = SunTimesData(
                sunrise=int(sunrise(self._observer, date=now.date(), tzinfo=now.tzinfo).timestamp()),
                sunset=int(sunset(self._observer, date=now.date(), tzinfo=now.tzinfo).timestamp()),
            )
        except ValueError:
            calculated = None
            logger.debug("Sun times unavailable for local date %s", now.date())

        self._cached = calculated
        self._cache_key = cache_key
        return self._cached
