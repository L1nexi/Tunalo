from __future__ import annotations

from collections.abc import Callable
from typing import Any, Literal

from core.models.trace import TickTrace
from core.runtime.scheduler import StopReason
from ui.i18n import Translator
from ui.tray import TrayIcon


class FakeTrayScheduler:
    paused = False
    stopping = False
    last_tick_trace: TickTrace | None = None
    on_auto_resume: Callable[[], None] | None = None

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


def test_export_shows_privacy_dialog_before_opening_the_file() -> None:
    export_path = r"C:\data\schedule-history\schedule-history.json"
    events: list[tuple[str, str]] = []

    def show_message(kind: Literal["info", "error"], title: str, body: str) -> None:
        events.append((f"dialog:{kind}", body))

    tray = TrayIcon(
        FakeTrayScheduler(),
        translator=Translator("zh"),
        on_export_schedule_history=lambda: export_path,
        icon_factory=FakeIconBackend,
        icon_loader=lambda paused: f"icon:{paused}",
        show_message=show_message,
        open_file=lambda path: events.append(("open", path)),
        run_background=lambda task: task(),
    )

    tray.export_schedule_history()

    assert [kind for kind, _ in events] == ["dialog:info", "open"]
    assert export_path in events[0][1]
    assert "窗口标题" in events[0][1]
    assert events[1][1] == export_path


def test_export_still_opens_file_when_dialog_fails() -> None:
    export_path = r"C:\data\schedule-history\schedule-history.json"
    opened_paths: list[str] = []

    def failing_dialog(kind: Literal["info", "error"], title: str, body: str) -> None:
        raise RuntimeError("dialog failed")

    tray = TrayIcon(
        FakeTrayScheduler(),
        translator=Translator("en"),
        on_export_schedule_history=lambda: export_path,
        icon_factory=FakeIconBackend,
        icon_loader=lambda paused: f"icon:{paused}",
        show_message=failing_dialog,
        open_file=opened_paths.append,
        run_background=lambda task: task(),
    )

    tray.export_schedule_history()

    assert opened_paths == [export_path]
