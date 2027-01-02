from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from core.models.trace import TickTrace
from core.runtime.scheduler import StopReason
from ui.i18n import Language, Translator
from ui.tray import TrayIcon


class FakeTrayScheduler:
    paused = False
    last_tick_trace: TickTrace | None = None
    on_auto_resume: Callable[[], None] | None = None

    def __init__(self) -> None:
        self.stopping = False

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


@pytest.mark.parametrize(
    ("language", "message"),
    [
        ("zh", "自上次成功获取天气信息已经过了 2 小时。可能是网络或者代理问题？"),
        ("en", "It has been 2 hours since weather information was last retrieved successfully. Could it be a network or proxy issue?"),
    ],
)
def test_weather_notification_uses_translator_language_and_is_silent_while_stopping(
    language: Language,
    message: str,
) -> None:
    notifications: list[tuple[str, str | None]] = []

    class RecordingIcon:
        def __init__(self, _name: str, icon: Any, _title: str, _menu: Any) -> None:
            self.icon = icon

        def notify(self, text: str, title: str | None = None) -> None:
            notifications.append((text, title))

        def update_menu(self) -> None:
            pass

        def stop(self) -> None:
            pass

        def run(self) -> None:
            pass

    scheduler = FakeTrayScheduler()
    tray = TrayIcon(
        scheduler,
        translator=Translator(language),
        icon_factory=RecordingIcon,
        icon_loader=lambda paused: f"icon:{paused}",
    )

    tray.notify_weather_unavailable(2)
    scheduler.stopping = True
    tray.notify_weather_unavailable(2)

    assert notifications == [(message, "Tunalo")]
