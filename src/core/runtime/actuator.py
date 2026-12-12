from __future__ import annotations

import random
from collections.abc import Mapping

from core.models.scene import SceneBinding, Scenes
from core.models.scheduling import Action, ActionResult, Decision
from core.runtime.executor import WEExecutor


class Actuator:
    def __init__(self, executor: WEExecutor, scene_bindings: Mapping[str, SceneBinding]) -> None:
        self.executor = executor
        self.scene_bindings = scene_bindings

    def act(self, decision: Decision) -> ActionResult:
        if decision.action == Action.APPLY:
            target_scenes = decision.target
        else:
            target_scenes = Scenes()

        if not target_scenes:
            return ActionResult()

        probabilities = {scene_id: decision.probabilities[scene_id] for scene_id in target_scenes.ids()}
        selected_scene = random.choices(list(probabilities.keys()), weights=list(probabilities.values()), k=1)[0]
        target_playlist = self.scene_bindings[selected_scene].playlist
        result = self.executor.open_playlist(target_playlist)

        return ActionResult(
            target_playlist=target_playlist,
            selected_scene=selected_scene,
            executed=result.ok,
            error=result.error,
        )
