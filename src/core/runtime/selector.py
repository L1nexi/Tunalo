from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

from configurations.runtime_models import MatchingConfig
from core.models.association import Association
from core.models.context import Context
from core.models.selection import ContextVariable, PolicyOutput, Selection, SemanticItem
from core.policies.base import Policy


def calculate_distribution[SceneKey: str](
    outputs: Sequence[PolicyOutput],
    associations: Mapping[SceneKey, Association],
    preference_tiers: Sequence[Sequence[ContextVariable]] = (),
) -> Selection[SceneKey]:
    outputs_by_var = {output.variable: output for output in outputs}

    def item_fit(var: ContextVariable, item: SemanticItem) -> float:
        output = outputs_by_var.get(var)
        return output.signal_for(item).fit if output is not None else 0.0

    def item_allow(var: ContextVariable, item: SemanticItem) -> float:
        return 1.0 + min(0.0, item_fit(var, item))

    def scene_var_fit(assoc: Association, var: ContextVariable) -> float:
        return max((max(0.0, item_fit(var, item)) for item in assoc[var]), default=0.0)

    def scene_var_claim(assoc: Association, var: ContextVariable) -> float:
        output = outputs_by_var.get(var)
        if output is None:
            return 0.0
        return max((output.signal_for(item).claim for item in assoc[var]), default=0.0)

    scene_compat: dict[SceneKey, float] = {}
    excluded_scenes: dict[SceneKey, frozenset[SemanticItem]] = {}
    for scene_id, assoc in associations.items():
        group_allows = {var: max(item_allow(var, item) for item in alts) for var, alts in assoc.items()}
        compat = math.prod(group_allows.values())
        scene_compat[scene_id] = compat
        if compat == 0.0:
            excluded_scenes[scene_id] = frozenset(item for var, alts in assoc.items() if group_allows[var] == 0.0 for item in alts)

    safe = {scene_id: assoc for scene_id, assoc in associations.items() if scene_compat[scene_id] > 0.0}
    if not safe:
        return Selection(
            probabilities={},
            policy_outputs=outputs_by_var,
            reason="no_safe_scenes",
            excluded_scenes=excluded_scenes,
            scene_compat=scene_compat,
        )

    active_candidates: dict[ContextVariable, dict[SceneKey, Association]] = {}
    effective_claim: dict[ContextVariable, float] = {}
    for var in ContextVariable:
        candidates = {scene_id: assoc for scene_id, assoc in safe.items() if var in assoc and scene_var_fit(assoc, var) > 0.0}
        active_candidates[var] = candidates
        effective_claim[var] = max((scene_var_claim(assoc, var) * scene_compat[scene_id] for scene_id, assoc in candidates.items()), default=0.0)

    tiers: list[list[ContextVariable]] = [list(tier) for tier in preference_tiers]
    listed = {var for tier in tiers for var in tier}
    unlisted = [var for var in ContextVariable if var not in listed]
    if unlisted:
        tiers.append(unlisted)

    remaining = 1.0
    raw_budgets: dict[ContextVariable, float] = {}
    for tier in tiers:
        active_vars = [var for var in tier if effective_claim[var] > 0.0]
        if not active_vars:
            continue
        tier_claim = 1.0 - math.prod(1.0 - effective_claim[var] for var in active_vars)
        take = remaining * tier_claim
        remaining -= take
        claim_sum = math.fsum(effective_claim[var] for var in active_vars)
        for var in active_vars:
            raw_budgets[var] = take * (effective_claim[var] / claim_sum)

    total_raw = math.fsum(raw_budgets.values())
    probabilities = {scene_id: 0.0 for scene_id in associations}
    if total_raw > 0.0:
        reason = "cascade"
        budgets = {var: share / total_raw for var, share in raw_budgets.items()}
        for var, budget in budgets.items():
            weights: dict[SceneKey, float] = {}
            for scene_id, assoc in active_candidates[var].items():
                fv = scene_var_fit(assoc, var)
                f_sum = math.fsum(scene_var_fit(assoc, other) for other in assoc)
                weights[scene_id] = scene_compat[scene_id] * fv * (f_sum * f_sum) / len(assoc)
            w_total = math.fsum(weights.values())
            for scene_id, weight in weights.items():
                probabilities[scene_id] += budget * (weight / w_total)
    else:
        reason = "fallback"
        safe_vars = [var for var in ContextVariable if any(var in assoc for assoc in safe.values())]
        budgets = {var: 1.0 / len(safe_vars) for var in safe_vars}
        for var, budget in budgets.items():
            candidates = [scene_id for scene_id, assoc in safe.items() if var in assoc]
            compat_total = math.fsum(scene_compat[scene_id] for scene_id in candidates)
            for scene_id in candidates:
                probabilities[scene_id] += budget * (scene_compat[scene_id] / compat_total)

    return Selection(
        probabilities=probabilities,
        policy_outputs=outputs_by_var,
        reason=reason,
        variable_budgets=budgets,
        excluded_scenes=excluded_scenes,
        scene_compat=scene_compat,
    )


class Selector:
    def __init__(self, associations: Mapping[str, Association], policies: list[Policy], config: MatchingConfig) -> None:
        self.associations = dict(associations)
        self.policies = policies
        self.config = config

    def select(self, context: Context) -> Selection:
        outputs = [policy.evaluate(context) for policy in self.policies]
        return calculate_distribution(outputs, self.associations, self.config.preference_tiers)

    def export_state(self) -> dict[str, dict[str, Any]]:
        return {policy.variable.value: policy.export_state() for policy in self.policies}

    def import_state(self, state: dict[str, dict[str, Any]]) -> None:
        for policy in self.policies:
            if (policy_state := state.get(policy.variable.value)) is not None:
                policy.import_state(policy_state)
