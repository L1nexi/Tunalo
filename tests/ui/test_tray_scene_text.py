from __future__ import annotations

from pathlib import Path

import pytest

from app.event_logger import JsonlEventLogger
from core.runtime.config_store import ConfigStore
from core.runtime.scheduler import Scheduler
from ui import i18n
from ui.tray import TrayIcon, format_scene_names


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


def test_tray_scene_name_uses_injected_resolver_and_falls_back_when_missing(tmp_path: Path) -> None:
    scheduler = Scheduler(ConfigStore(str(tmp_path)), JsonlEventLogger(str(tmp_path)))
    previous_lang = i18n.current_lang
    try:
        i18n.set_language("zh")
        tray_with_resolver = TrayIcon(scheduler, scene_name_resolver=lambda scene_id: "工作" if scene_id == "work" else None)
        tray_without_resolver = TrayIcon(scheduler)

        assert tray_with_resolver._scene_name("work") == "工作"
        assert tray_with_resolver._scene_name("removed") == i18n.t("scene_removed")
        assert tray_without_resolver._scene_name("work") == i18n.t("scene_removed")
    finally:
        i18n.set_language(previous_lang)
