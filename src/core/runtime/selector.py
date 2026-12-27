from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

from configurations.runtime_models import MatchingConfig
from core.evaluators.base import Evaluator
from core.models.association import Association
from core.models.context import Context
from core.models.selection import Dimension, DimensionEvaluation, Selection, SemanticItem


def calculate_distribution[SceneKey: str](
    evaluations: Sequence[DimensionEvaluation],
    associations: Mapping[SceneKey, Association],
    preference_tiers: Sequence[Sequence[Dimension]] = (),
) -> Selection[SceneKey]:
    evals_by_dim = {evaluation.dimension: evaluation for evaluation in evaluations}

    def item_fit(dim: Dimension, item: SemanticItem) -> float:
        evaluation = evals_by_dim.get(dim)
        return evaluation.signal_for(item).fit if evaluation is not None else 0.0

    def item_allow(dim: Dimension, item: SemanticItem) -> float:
        return 1.0 + min(0.0, item_fit(dim, item))

    def scene_dim_fit(assoc: Association, dim: Dimension) -> float:
        return max((max(0.0, item_fit(dim, item)) for item in assoc[dim]), default=0.0)

    def scene_dim_claim(assoc: Association, dim: Dimension) -> float:
        evaluation = evals_by_dim.get(dim)
        if evaluation is None:
            return 0.0
        return max((evaluation.signal_for(item).claim for item in assoc[dim]), default=0.0)

    scene_compat: dict[SceneKey, float] = {}
    excluded_scenes: dict[SceneKey, frozenset[SemanticItem]] = {}
    for scene_id, assoc in associations.items():
        group_allows = {dim: max(item_allow(dim, item) for item in alts) for dim, alts in assoc.items()}
        compat = math.prod(group_allows.values())
        scene_compat[scene_id] = compat
        if compat == 0.0:
            excluded_scenes[scene_id] = frozenset(item for dim, alts in assoc.items() if group_allows[dim] == 0.0 for item in alts)

    safe = {scene_id: assoc for scene_id, assoc in associations.items() if scene_compat[scene_id] > 0.0}
    if not safe:
        return Selection(
            probabilities={},
            evaluations=evals_by_dim,
            reason="no_safe_scenes",
            excluded_scenes=excluded_scenes,
            scene_compat=scene_compat,
        )

    active_candidates: dict[Dimension, dict[SceneKey, Association]] = {}
    effective_claim: dict[Dimension, float] = {}
    for dim in Dimension:
        candidates = {scene_id: assoc for scene_id, assoc in safe.items() if dim in assoc and scene_dim_fit(assoc, dim) > 0.0}
        active_candidates[dim] = candidates
        effective_claim[dim] = max((scene_dim_claim(assoc, dim) * scene_compat[scene_id] for scene_id, assoc in candidates.items()), default=0.0)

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
    probabilities = {scene_id: 0.0 for scene_id in associations}
    if total_raw > 0.0:
        reason = "cascade"
        budgets = {dim: share / total_raw for dim, share in raw_budgets.items()}
        for dim, budget in budgets.items():
            weights: dict[SceneKey, float] = {}
            for scene_id, assoc in active_candidates[dim].items():
                fv = scene_dim_fit(assoc, dim)
                f_sum = math.fsum(scene_dim_fit(assoc, other) for other in assoc)
                weights[scene_id] = scene_compat[scene_id] * fv * (f_sum * f_sum) / len(assoc)
            w_total = math.fsum(weights.values())
            for scene_id, weight in weights.items():
                probabilities[scene_id] += budget * (weight / w_total)
    else:
        reason = "fallback"
        safe_dims = [dim for dim in Dimension if any(dim in assoc for assoc in safe.values())]
        budgets = {dim: 1.0 / len(safe_dims) for dim in safe_dims}
        for dim, budget in budgets.items():
            candidates = [scene_id for scene_id, assoc in safe.items() if dim in assoc]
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


class Selector:
    def __init__(self, associations: Mapping[str, Association], evaluators: list[Evaluator], config: MatchingConfig) -> None:
        self.associations = dict(associations)
        self.evaluators = evaluators
        self.config = config

    def select(self, context: Context) -> Selection:
        evaluations = [evaluator.evaluate(context) for evaluator in self.evaluators]
        return calculate_distribution(evaluations, self.associations, self.config.preference_tiers)

    def export_state(self) -> dict[str, dict[str, Any]]:
        return {evaluator.dimension.value: evaluator.export_state() for evaluator in self.evaluators}

    def import_state(self, state: dict[str, dict[str, Any]]) -> None:
        for evaluator in self.evaluators:
            if (evaluator_state := state.get(evaluator.dimension.value)) is not None:
                evaluator.import_state(evaluator_state)
