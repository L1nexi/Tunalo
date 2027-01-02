from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from core.models.scene import Scenes
from core.models.scheduling import Action
from core.models.trace import TickTrace
from core.runtime.scheduler import StopReason
from tests.helpers import make_tick_trace
from ui.i18n import Translator
from ui.tray import TrayIcon, format_scene_names


class FakeTrayScheduler:
    paused = False
    stopping = False
    on_auto_resume: Callable[[], None] | None = None

    def __init__(self, trace: TickTrace | None = None) -> None:
        self.last_tick_trace = trace

    def pause(self, seconds: int | None = None) -> None:
        pass

    def resume(self) -> None:
        pass

    def get_pause_remaining(self) -> float | None:
        return None

    def apply_current_match_now(self) -> None:
        pass

    def stop(self, *, reason: StopReason = "user_quit", timeout: float | None = None) -> None:
        pass


class FakeIconBackend:
    def __init__(self, _name: str, icon: Any, _title: str, _menu: Any) -> None:
        self.icon = icon

    def notify(self, message: str, title: str | None = None) -> None:
        pass

    def update_menu(self) -> None:
        pass

    def stop(self) -> None:
        pass

    def run(self) -> None:
        pass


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


def test_tray_active_and_match_text_use_injected_resolver_and_fall_back_when_missing() -> None:
    translator = Translator("zh")
    trace = make_tick_trace(
        probabilities={"work": 0.6, "removed": 0.4},
        action=Action.APPLY,
        active_scenes=Scenes.from_distribution({"work": 1.0}),
    )
    tray_with_resolver = TrayIcon(
        FakeTrayScheduler(trace),
        translator=translator,
        scene_name_resolver=lambda scene_id: "工作" if scene_id == "work" else None,
        icon_factory=FakeIconBackend,
        icon_loader=lambda paused: f"icon:{paused}",
    )
    tray_without_resolver = TrayIcon(
        FakeTrayScheduler(trace),
        translator=translator,
        icon_factory=FakeIconBackend,
        icon_loader=lambda paused: f"icon:{paused}",
    )

    assert tray_with_resolver.get_active_text() == translator.t("tray_active", scene="工作")
    assert tray_with_resolver.get_match_text() == translator.t("tray_match", scene=f"工作 · {translator.t('scene_removed')}")
    assert tray_without_resolver.get_active_text() == translator.t("tray_active", scene=translator.t("scene_removed"))
