from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Any

from configurations.runtime_models import WeatherPolicyConfig
from core.models.context import Context
from core.models.selection import ContextVariable, ItemSignal, PolicyOutput, SemanticItem, WeatherDetails
from core.models.weather import WeatherType
from core.policies.base import Policy

_WEAK_OPPOSITION = 0.25
_FRESH_SECONDS = 4 * 3600.0
_DECAY_END_SECONDS = 24 * 3600.0
_DRY_RESET_SECONDS = 6 * 3600.0
_STALE_GAP_SECONDS = 24 * 3600.0
_UPGRADE_DELTA = 0.15


@dataclass(frozen=True)
class _PrecipitationSpec:
    item: SemanticItem
    base_claim: float


_SKY_SIGNALS: dict[WeatherType, dict[SemanticItem, ItemSignal]] = {
    WeatherType.CLEAR: {
        SemanticItem.CLEAR: ItemSignal(fit=1.0, claim=0.25),
        SemanticItem.CLOUDY: ItemSignal(fit=-_WEAK_OPPOSITION, claim=0.0),
        SemanticItem.RAIN: ItemSignal(fit=-1.0, claim=0.0),
        SemanticItem.SNOW: ItemSignal(fit=-1.0, claim=0.0),
    },
    WeatherType.MAINLY_CLEAR: {
        SemanticItem.CLEAR: ItemSignal(fit=0.75, claim=0.20),
        SemanticItem.CLOUDY: ItemSignal(fit=-_WEAK_OPPOSITION * 0.75, claim=0.0),
        SemanticItem.RAIN: ItemSignal(fit=-0.75, claim=0.0),
        SemanticItem.SNOW: ItemSignal(fit=-0.75, claim=0.0),
    },
    WeatherType.PARTLY_CLOUDY: {
        SemanticItem.CLEAR: ItemSignal(fit=0.25, claim=0.10),
        SemanticItem.CLOUDY: ItemSignal(fit=0.25, claim=0.10),
        SemanticItem.RAIN: ItemSignal(fit=-(0.25 + _WEAK_OPPOSITION * 0.25), claim=0.0),
        SemanticItem.SNOW: ItemSignal(fit=-(0.25 + _WEAK_OPPOSITION * 0.25), claim=0.0),
    },
    WeatherType.OVERCAST: {
        SemanticItem.CLOUDY: ItemSignal(fit=1.0, claim=0.25),
        SemanticItem.CLEAR: ItemSignal(fit=-_WEAK_OPPOSITION, claim=0.0),
        SemanticItem.RAIN: ItemSignal(fit=-_WEAK_OPPOSITION, claim=0.0),
        SemanticItem.SNOW: ItemSignal(fit=-_WEAK_OPPOSITION, claim=0.0),
    },
    WeatherType.FOG: {},
}

_PRECIPITATION_SPECS: dict[WeatherType, _PrecipitationSpec] = {
    WeatherType.LIGHT_DRIZZLE: _PrecipitationSpec(SemanticItem.RAIN, 0.35),
    WeatherType.DRIZZLE: _PrecipitationSpec(SemanticItem.RAIN, 0.50),
    WeatherType.DENSE_DRIZZLE: _PrecipitationSpec(SemanticItem.RAIN, 0.65),
    WeatherType.LIGHT_FREEZING_DRIZZLE: _PrecipitationSpec(SemanticItem.RAIN, 0.35),
    WeatherType.DENSE_FREEZING_DRIZZLE: _PrecipitationSpec(SemanticItem.RAIN, 0.65),
    WeatherType.LIGHT_RAIN: _PrecipitationSpec(SemanticItem.RAIN, 0.65),
    WeatherType.RAIN: _PrecipitationSpec(SemanticItem.RAIN, 0.80),
    WeatherType.HEAVY_RAIN: _PrecipitationSpec(SemanticItem.RAIN, 0.90),
    WeatherType.LIGHT_FREEZING_RAIN: _PrecipitationSpec(SemanticItem.RAIN, 0.65),
    WeatherType.HEAVY_FREEZING_RAIN: _PrecipitationSpec(SemanticItem.RAIN, 0.90),
    WeatherType.LIGHT_SNOW: _PrecipitationSpec(SemanticItem.SNOW, 0.45),
    WeatherType.SNOW: _PrecipitationSpec(SemanticItem.SNOW, 0.80),
    WeatherType.HEAVY_SNOW: _PrecipitationSpec(SemanticItem.SNOW, 0.90),
    WeatherType.SNOW_GRAINS: _PrecipitationSpec(SemanticItem.SNOW, 0.35),
    WeatherType.LIGHT_RAIN_SHOWER: _PrecipitationSpec(SemanticItem.RAIN, 0.65),
    WeatherType.RAIN_SHOWER: _PrecipitationSpec(SemanticItem.RAIN, 0.85),
    WeatherType.VIOLENT_RAIN_SHOWER: _PrecipitationSpec(SemanticItem.RAIN, 0.95),
    WeatherType.LIGHT_SNOW_SHOWER: _PrecipitationSpec(SemanticItem.SNOW, 0.55),
    WeatherType.HEAVY_SNOW_SHOWER: _PrecipitationSpec(SemanticItem.SNOW, 0.90),
    WeatherType.THUNDERSTORM: _PrecipitationSpec(SemanticItem.RAIN, 0.95),
    WeatherType.THUNDERSTORM_WITH_HAIL: _PrecipitationSpec(SemanticItem.RAIN, 0.95),
    WeatherType.STRONG_THUNDERSTORM: _PrecipitationSpec(SemanticItem.RAIN, 0.98),
    WeatherType.STRONG_THUNDERSTORM_WITH_HAIL: _PrecipitationSpec(SemanticItem.RAIN, 0.98),
}


def _finite_float_or_none(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    result = float(value)
    return result if math.isfinite(result) else None


class WeatherPolicy(Policy):
    variable: ContextVariable = ContextVariable.WEATHER

    def __init__(self, config: WeatherPolicyConfig) -> None:
        self._fresh_since: float | None = None
        self._peak_claim: float = 0.0
        self._last_precip_ts: float | None = None
        self._dry_since: float | None = None

    def evaluate(self, context: Context) -> PolicyOutput:
        weather = context.weather
        weather_type = weather.type if weather is not None else None
        now = time.mktime(context.time)

        if weather_type in _PRECIPITATION_SPECS:
            spec = _PRECIPITATION_SPECS[weather_type]
            claim = self._evaluate_precipitation_claim(spec.base_claim, now)
            items = {
                spec.item: ItemSignal(fit=1.0, claim=claim),
                SemanticItem.CLEAR: ItemSignal(fit=-1.0, claim=0.0),
                SemanticItem.CLOUDY: ItemSignal(fit=-_WEAK_OPPOSITION, claim=0.0),
            }
            mapped = True
        elif weather_type in _SKY_SIGNALS:
            if weather_type is not WeatherType.FOG:
                self._observe_dry(now)
            items = dict(_SKY_SIGNALS[weather_type])
            mapped = True
        else:
            items = {}
            mapped = False

        return PolicyOutput(
            variable=self.variable,
            items=items,
            details=WeatherDetails(
                weather_type=weather_type,
                available=weather_type is not None,
                mapped=mapped,
            ),
        )

    def _reset_streak(self) -> None:
        self._fresh_since = None
        self._peak_claim = 0.0
        self._last_precip_ts = None
        self._dry_since = None

    def _observe_dry(self, now: float) -> None:
        if self._fresh_since is None:
            return
        if self._dry_since is None:
            self._dry_since = now
        elif now - self._dry_since >= _DRY_RESET_SECONDS:
            self._reset_streak()

    def _evaluate_precipitation_claim(self, base_claim: float, now: float) -> float:
        stale = self._last_precip_ts is not None and now - self._last_precip_ts > _STALE_GAP_SECONDS
        dry_expired = self._dry_since is not None and now - self._dry_since >= _DRY_RESET_SECONDS
        if self._fresh_since is None or stale or dry_expired or base_claim - self._peak_claim >= _UPGRADE_DELTA:
            self._fresh_since = now
            self._peak_claim = base_claim

        self._dry_since = None
        self._last_precip_ts = now

        elapsed = max(0.0, now - self._fresh_since)
        if elapsed <= _FRESH_SECONDS:
            multiplier = 1.0
        else:
            progress = min(1.0, (elapsed - _FRESH_SECONDS) / (_DECAY_END_SECONDS - _FRESH_SECONDS))
            floor = 0.4 + 0.6 * base_claim
            multiplier = 1.0 - (1.0 - floor) * progress
        return base_claim * multiplier

    def export_state(self) -> dict[str, Any]:
        if self._fresh_since is None:
            return {}
        return {
            "fresh_since": self._fresh_since,
            "peak_claim": self._peak_claim,
            "last_precip_ts": self._last_precip_ts,
            "dry_since": self._dry_since,
        }

    def import_state(self, state: dict[str, Any]) -> None:
        fresh_since = _finite_float_or_none(state.get("fresh_since"))
        if fresh_since is None:
            self._reset_streak()
            return
        peak_claim = _finite_float_or_none(state.get("peak_claim"))
        self._fresh_since = fresh_since
        self._peak_claim = peak_claim if peak_claim is not None else 0.0
        self._last_precip_ts = _finite_float_or_none(state.get("last_precip_ts"))
        self._dry_since = _finite_float_or_none(state.get("dry_since"))
