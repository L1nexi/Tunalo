from __future__ import annotations

import pytest

from ui.tray import format_scene_names


@pytest.mark.parametrize(
    ("names", "expected"),
    [
        (["冬季"], "冬季"),
        (["工作", "冬季", "夜晚"], "工作 · 冬季 · 夜晚"),
        (["工作", "冬季", "夜晚", "雨天", "周末"], "工作 · 冬季 · 夜晚 +2"),
    ],
)
def test_scene_names_show_up_to_three_then_count_the_rest(names: list[str], expected: str) -> None:
    assert format_scene_names(names) == expected


def test_long_scene_names_are_truncated_by_display_width() -> None:
    assert format_scene_names(["一二三四五六七八", "一二三四五六七八九"]) == "一二三四五六七八 · 一二三四五六七…"
    assert format_scene_names(["Thunderstorm Night"]) == "Thunderstorm Ni…"
