from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from collections.abc import Callable
from typing import Any, Protocol

from configurations.runtime_models import WeatherEvaluatorConfig
from core.models.context import WeatherData
from core.sensors.base import Sensor
from integrations.openmeteo import WeatherObservation, WeatherRejected, WeatherUnavailable, fetch_weather

logger = logging.getLogger("Tunalo.Sensor")


class WeatherFetcher(Protocol):
    def __call__(self, latitude: float, longitude: float, *, timeout: float = ...) -> WeatherObservation: ...


type BackgroundTaskRunner = Callable[[Callable[[], None]], None]


def _start_daemon_thread(task: Callable[[], None]) -> None:
    threading.Thread(target=task, daemon=True).start()


class WeatherSensor(Sensor):
    key = "weather"

    def __init__(
        self,
        config: WeatherEvaluatorConfig,
        *,
        clock: Callable[[], float] = time.time,
        fetcher: WeatherFetcher = fetch_weather,
        run_background: BackgroundTaskRunner = _start_daemon_thread,
    ) -> None:
        self.lat: float = float(config.lat)
        self.lon: float = float(config.lon)
        self.interval: float = config.fetch_interval
        self.timeout: float = config.request_timeout
        self._clock = clock
        self._fetcher = fetcher
        self._run_background = run_background

        self._last_fetch: float = 0.0
        source = json.dumps([self.lat, self.lon], separators=(",", ":")).encode("utf-8")
        self._cached = WeatherData(source_fingerprint=hashlib.sha256(source).hexdigest())
        self._fetching: bool = False  # guard: only one background thread at a time

    def collect(self) -> WeatherData:
        now = self._clock()

        if self._last_fetch > 0 and (now - self._last_fetch) < self.interval:
            return self._cached

        if not self._fetching:
            self._last_fetch = now
            self._fetching = True
            self._run_background(self._fetch_async)

        return self._cached

    def export_state(self) -> dict[str, Any]:
        return {
            "source": (self.lat, self.lon),
            # In-flight requests belong to this instance; a replacement must retry.
            "last_fetch": 0.0 if self._fetching else self._last_fetch,
            "cached": self._cached,
        }

    def import_state(self, state: dict[str, Any]) -> None:
        if state["source"] != (self.lat, self.lon):
            return
        self._last_fetch = state["last_fetch"]
        self._cached = state["cached"]

    def _fetch_async(self) -> None:
        """Background fetch — updates ``_cached`` on success, never blocks tick loop."""
        try:
            logger.debug("Weather fetch started")
            observation = self._fetcher(
                self.lat,
                self.lon,
                timeout=self.timeout,
            )
            self._cached = WeatherData(
                type=observation.type,
                last_success_at=self._clock(),
                source_fingerprint=self._cached.source_fingerprint,
            )
            logger.info("Weather updated: code=%s type=%s", observation.code, observation.type)
        except WeatherRejected as exc:
            logger.warning("Weather fetch failed: reason=%s", exc.code)
        except WeatherUnavailable as exc:
            logger.warning("Weather fetch failed: reason=%s http_status=%s", exc.reason, exc.http_status)
        except Exception as exc:
            logger.warning("Weather fetch failed: reason=unexpected_error exception_type=%s", type(exc).__name__)
        finally:
            self._fetching = False
