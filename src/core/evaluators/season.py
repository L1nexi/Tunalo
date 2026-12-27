from __future__ import annotations

from configurations.runtime_models import SeasonEvaluatorConfig
from core.evaluators.base import Evaluator
from core.math_utils import periodic_salience
from core.models.context import Context
from core.models.selection import Dimension, DimensionEvaluation, SeasonDetails, SemanticItem, Signal

_SEASON_ITEMS = (SemanticItem.SPRING, SemanticItem.SUMMER, SemanticItem.AUTUMN, SemanticItem.WINTER)
_CLAIM_CAP = 0.4
_NEGATIVE_FULL_EXCLUSION = 0.5


class SeasonEvaluator(Evaluator):
    dimension: Dimension = Dimension.SEASON

    def __init__(self, config: SeasonEvaluatorConfig) -> None:
        self._peaks = {"spring": config.spring_peak, "summer": config.summer_peak, "autumn": config.autumn_peak, "winter": config.winter_peak}
        self._half_width = config.plateau_half_width
        self._activation_alpha = config.activation_alpha

    def evaluate(self, context: Context) -> DimensionEvaluation:
        signals: dict[SemanticItem, Signal] = {}
        for item in _SEASON_ITEMS:
            phase = periodic_salience(
                context.time.tm_yday,
                self._peaks[item],
                365,
                plateau_half_width=self._half_width,
                alpha=self._activation_alpha,
            )
            if phase > 0.0:
                signals[item] = Signal(fit=phase, claim=_CLAIM_CAP * phase)
            elif phase < 0.0:
                signals[item] = Signal(fit=-min(1.0, -phase / _NEGATIVE_FULL_EXCLUSION), claim=0.0)
        return DimensionEvaluation(
            dimension=self.dimension,
            signals=signals,
            details=SeasonDetails(day_of_year=context.time.tm_yday, peaks=self._peaks.copy()),
        )
