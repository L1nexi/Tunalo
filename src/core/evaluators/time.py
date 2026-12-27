from __future__ import annotations

import logging
import time

from configurations.runtime_models import TimeEvaluatorConfig
from core.evaluators.base import Evaluator
from core.math_utils import mirrored_phase, periodic_salience
from core.models.context import Context
from core.models.selection import Dimension, DimensionEvaluation, SemanticItem, Signal, TimeDetails

logger = logging.getLogger("Tunalo.Evaluator")


class TimeEvaluator(Evaluator):
    dimension: Dimension = Dimension.TIME

    def __init__(self, config: TimeEvaluatorConfig) -> None:
        self._peaks: dict[str, float] = {}
        self._activation_alpha = config.activation_alpha

    @staticmethod
    def _compute_peaks(ds: float, ns: float) -> dict[str, float]:
        day_span = (ns - ds) % 24
        night_span = 24 - day_span
        return {
            "dawn": ds,
            "day": (ds + day_span / 2) % 24,
            "sunset": ns % 24,
            "night": (ns + night_span / 2) % 24,
        }

    _TAG_ORDER = (SemanticItem.DAWN, SemanticItem.DAY, SemanticItem.SUNSET, SemanticItem.NIGHT)
    _VIRTUAL_PEAKS = [0.0, 6.0, 12.0, 18.0]
    _PHASE_GAMMA = 3.0
    _NEGATIVE_FULL_EXCLUSION = 0.5
    _CLAIM_CAPS: dict[SemanticItem, float] = {
        SemanticItem.DAWN: 0.85,
        SemanticItem.DAY: 0.75,
        SemanticItem.SUNSET: 0.85,
        SemanticItem.NIGHT: 0.75,
    }

    @staticmethod
    def _warp_time(hour: float, peaks: dict[str, float]) -> float:
        real = [peaks[tag] for tag in TimeEvaluator._TAG_ORDER]
        n = len(real)
        for i in range(n):
            r_a = real[i]
            r_b = real[(i + 1) % n]
            seg = (r_b - r_a) % 24
            pos = (hour - r_a) % 24
            if pos < seg:
                v_a = TimeEvaluator._VIRTUAL_PEAKS[i]
                progress = pos / seg
                # 进入白天、夜晚时使用镜像幂映射，离开时使用正向幂映射。
                phase = mirrored_phase(progress, phase_gamma=TimeEvaluator._PHASE_GAMMA, reverse=i % 2 == 0)
                return (v_a + phase * 6.0) % 24
        return 0.0

    def _recompute_peaks(self, ds: float, ns: float) -> None:
        self._day_start = ds
        self._night_start = ns
        self._peaks = self._compute_peaks(ds, ns)

    def _update_from_context(self, context: Context) -> None:
        sun_times = context.sun_times
        if sun_times is None:
            self._peaks.clear()
            return
        sunrise = time.localtime(sun_times.sunrise)
        sunset = time.localtime(sun_times.sunset)
        ds = sunrise.tm_hour + sunrise.tm_min / 60.0
        ns = sunset.tm_hour + sunset.tm_min / 60.0
        if self._peaks and abs(ds - self._day_start) <= 1 / 60 and abs(ns - self._night_start) <= 1 / 60:
            return
        self._recompute_peaks(ds, ns)
        logger.debug("TimeEvaluator peaks updated: day_start=%.2f night_start=%.2f", ds, ns)

    def evaluate(self, context: Context) -> DimensionEvaluation:
        self._update_from_context(context)
        current_time = context.time
        hour = current_time.tm_hour + current_time.tm_min / 60.0

        if not self._peaks:
            return DimensionEvaluation(dimension=self.dimension, signals={}, details=TimeDetails(hour=hour))

        t_virtual = self._warp_time(hour, self._peaks)
        details = TimeDetails(
            hour=hour,
            virtual_hour=t_virtual,
            day_start_hour=self._day_start,
            night_start_hour=self._night_start,
            peaks=self._peaks.copy(),
        )

        signals: dict[SemanticItem, Signal] = {}
        for item, peak in zip(self._TAG_ORDER, self._VIRTUAL_PEAKS):
            phase = periodic_salience(t_virtual, peak, 24, alpha=self._activation_alpha)
            if phase > 0.0:
                signals[item] = Signal(fit=phase, claim=self._CLAIM_CAPS[item] * phase)
            elif phase < 0.0:
                signals[item] = Signal(fit=-min(1.0, -phase / self._NEGATIVE_FULL_EXCLUSION), claim=0.0)
        return DimensionEvaluation(dimension=self.dimension, signals=signals, details=details)
