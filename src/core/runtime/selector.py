from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any, Literal

from configurations.runtime_models import MatchingConfig
from core.evaluators.base import Evaluator
from core.models.context import Context
from core.models.selection import Cue, Dimension, DimensionEvaluation, Selection
from core.models.situation import Situation


def calculate_distribution[SceneKey: str](
    evaluations: Sequence[DimensionEvaluation],
    situations: Mapping[SceneKey, Situation],
    preference_tiers: Sequence[Sequence[Dimension]] = (),
) -> Selection[SceneKey]:
    evals_by_dim = {evaluation.dimension: evaluation for evaluation in evaluations}

    def cue_fit(dim: Dimension, cue: Cue) -> float:
        evaluation = evals_by_dim.get(dim)
        return evaluation.signal_for(cue).fit if evaluation is not None else 0.0

    def cue_allow(dim: Dimension, cue: Cue) -> float:
        return 1.0 + min(0.0, cue_fit(dim, cue))

    def scene_dim_fit(situation: Situation, dim: Dimension) -> float:
        return max((max(0.0, cue_fit(dim, cue)) for cue in situation.cues_for(dim)), default=0.0)

    def scene_dim_claim(situation: Situation, dim: Dimension) -> float:
        evaluation = evals_by_dim.get(dim)
        if evaluation is None:
            return 0.0
        return max((evaluation.signal_for(cue).claim for cue in situation.cues_for(dim)), default=0.0)

    scene_compat: dict[SceneKey, float] = {}
    excluded_scenes: dict[SceneKey, frozenset[Cue]] = {}
    for scene_id, situation in situations.items():
        group_allows = {dim: max(cue_allow(dim, cue) for cue in cues) for dim, cues in situation.by_dimension().items()}
        compat = math.prod(group_allows.values())
        scene_compat[scene_id] = compat
        if compat == 0.0:
            excluded_scenes[scene_id] = frozenset(cue for dim, cues in situation.by_dimension().items() if group_allows[dim] == 0.0 for cue in cues)

    safe = {scene_id: situation for scene_id, situation in situations.items() if scene_compat[scene_id] > 0.0}
    if not safe:
        return Selection(
            probabilities={},
            evaluations=evals_by_dim,
            reason="no_safe_scenes",
            excluded_scenes=excluded_scenes,
            scene_compat=scene_compat,
        )

    active_candidates: dict[Dimension, dict[SceneKey, Situation]] = {}
    effective_claim: dict[Dimension, float] = {}
    for dim in Dimension:
        candidates = {scene_id: situation for scene_id, situation in safe.items() if situation.cues_for(dim) and scene_dim_fit(situation, dim) > 0.0}
        active_candidates[dim] = candidates
        effective_claim[dim] = max(
            (scene_dim_claim(situation, dim) * scene_compat[scene_id] for scene_id, situation in candidates.items()), default=0.0
        )

    tiers: list[list[Dimension]] = [list(tier) for tier in preference_tiers]
    listed = {dim for tier in tiers for dim in tier}
    unlisted = [dim for dim in Dimension if dim not in listed]
    if unlisted:
        tiers.append(unlisted)

    remaining = 1.0
    raw_budgets: dict[Dimension, float] = {}
    for tier in tiers:
        active_dims = [dim for dim in tier if effective_claim[dim] > 0.0]
        if not active_dims:
            continue
        tier_claim = 1.0 - math.prod(1.0 - effective_claim[dim] for dim in active_dims)
        take = remaining * tier_claim
        remaining -= take
        claim_sum = math.fsum(effective_claim[dim] for dim in active_dims)
        for dim in active_dims:
            raw_budgets[dim] = take * (effective_claim[dim] / claim_sum)

    total_raw = math.fsum(raw_budgets.values())
    probabilities = {scene_id: 0.0 for scene_id in situations}
    if total_raw > 0.0:
        reason = "cascade"
        budgets = {dim: share / total_raw for dim, share in raw_budgets.items()}
        for dim, budget in budgets.items():
            weights: dict[SceneKey, float] = {}
            for scene_id, situation in active_candidates[dim].items():
                dims = situation.dimensions
                fv = scene_dim_fit(situation, dim)
                f_sum = math.fsum(scene_dim_fit(situation, other) for other in dims)
                weights[scene_id] = scene_compat[scene_id] * fv * (f_sum * f_sum) / len(dims)
            w_total = math.fsum(weights.values())
            for scene_id, weight in weights.items():
                probabilities[scene_id] += budget * (weight / w_total)
    else:
        reason = "fallback"
        safe_dims = [dim for dim in Dimension if any(situation.cues_for(dim) for situation in safe.values())]
        budgets = {dim: 1.0 / len(safe_dims) for dim in safe_dims}
        for dim, budget in budgets.items():
            candidates = [scene_id for scene_id, situation in safe.items() if situation.cues_for(dim)]
            compat_total = math.fsum(scene_compat[scene_id] for scene_id in candidates)
            for scene_id in candidates:
                probabilities[scene_id] += budget * (scene_compat[scene_id] / compat_total)

    return Selection(
        probabilities=probabilities,
        evaluations=evals_by_dim,
        reason=reason,
        dimension_budgets=budgets,
        excluded_scenes=excluded_scenes,
        scene_compat=scene_compat,
    )


_SHARE_TOLERANCE = 1e-9


def apply_evergreen[SceneKey: str](
    selection: Selection[SceneKey],
    evergreen_shares: Mapping[SceneKey, float],
) -> Selection[SceneKey]:
    if not evergreen_shares:
        return selection

    raw_total = math.fsum(evergreen_shares.values())
    if raw_total <= 0.0:
        return selection

    if not selection.scenes:
        context_cap = 0.0
    elif selection.scene_compat:
        context_cap = max(selection.scene_compat.values())
    else:
        context_cap = 1.0

    if raw_total >= 1.0 - _SHARE_TOLERANCE or context_cap <= 0.0:
        context_budget = 0.0
        evergreen_budget = 1.0
        reason: Literal["cascade", "fallback", "no_safe_scenes", "evergreen_only"] = "evergreen_only"
        probabilities = {scene_id: 0.0 for scene_id in selection.probabilities}
        dimension_budgets: dict[Dimension, float] = {}
    else:
        context_budget = (1.0 - raw_total) * context_cap
        evergreen_budget = 1.0 - context_budget
        reason = selection.reason
        probabilities = {scene_id: prob * context_budget for scene_id, prob in selection.probabilities.items()}
        dimension_budgets = {dim: budget * context_budget for dim, budget in selection.dimension_budgets.items()}

    for target_id, share in evergreen_shares.items():
        probabilities[target_id] = evergreen_budget * (share / raw_total)

    return Selection(
        probabilities=probabilities,
        evaluations=selection.evaluations,
        reason=reason,
        dimension_budgets=dimension_budgets,
        evergreen_budget=evergreen_budget,
        excluded_scenes=selection.excluded_scenes,
        scene_compat=selection.scene_compat,
    )


class Selector:
    def __init__(
        self,
        situations: Mapping[str, Situation],
        evaluators: list[Evaluator],
        config: MatchingConfig,
        evergreen_shares: Mapping[str, float] | None = None,
    ) -> None:
        self.situations = dict(situations)
        self.evaluators = evaluators
        self.config = config
        self.evergreen_shares = dict(evergreen_shares or {})

    def select(self, context: Context) -> Selection:
        evaluations = [evaluator.evaluate(context) for evaluator in self.evaluators]
        if self.situations:
            contextual = calculate_distribution(evaluations, self.situations, self.config.preference_tiers)
        else:
            contextual = Selection(
                probabilities={},
                evaluations={evaluation.dimension: evaluation for evaluation in evaluations},
                reason="no_safe_scenes",
            )
        return apply_evergreen(contextual, self.evergreen_shares)

    def export_state(self) -> dict[str, dict[str, Any]]:
        return {evaluator.dimension.value: evaluator.export_state() for evaluator in self.evaluators}

    def import_state(self, state: dict[str, dict[str, Any]]) -> None:
        for evaluator in self.evaluators:
            if (evaluator_state := state.get(evaluator.dimension.value)) is not None:
                evaluator.import_state(evaluator_state)
