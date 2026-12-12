from __future__ import annotations

from core.models.scene import Scenes


def test_scene_pool_equality_ignores_order() -> None:
    assert Scenes(["day_work", "rain"]) == Scenes(["rain", "day_work"])


def test_scene_pool_from_distribution_ranks_by_probability_and_drops_zero() -> None:
    scenes = Scenes.from_distribution({"rain": 0.2, "winter": 0.5, "night": 0.0, "work": 0.3})

    assert scenes.ids() == ["winter", "work", "rain"]
