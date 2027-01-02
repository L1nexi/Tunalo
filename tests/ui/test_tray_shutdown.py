from __future__ import annotations

from collections.abc import Callable
from typing import Any

from core.models.trace import TickTrace
from core.runtime.scheduler import StopReason
from ui.i18n import Translator
from ui.tray import _OS_SHUTDOWN_JOIN_TIMEOUT, TrayIcon


class FakeTrayScheduler:
    def __init__(self) -> None:
        self.paused = False
        self.stopping = False
        self.last_tick_trace: TickTrace | None = None
        self.on_auto_resume: Callable[[], None] | None = None
        self.stop_calls: list[tuple[StopReason, float | None]] = []

    def pause(self, seconds: int | None = None) -> None:
        self.paused = True

    def resume(self) -> None:
        self.paused = False

    def get_pause_remaining(self) -> float | None:
        return None

    def apply_current_match_now(self) -> None:
        pass

    def stop(self, *, reason: StopReason = "user_quit", timeout: float | None = None) -> None:
        self.stop_calls.append((reason, timeout))


class FakeIconBackend:
    def __init__(self, _name: str, icon: Any, _title: str, _menu: Any) -> None:
        self.icon = icon
        self.stopped = False

    def notify(self, message: str, title: str | None = None) -> None:
        pass

    def update_menu(self) -> None:
        pass

    def stop(self) -> None:
        self.stopped = True

    def run(self) -> None:
        pass


def _make_tray() -> tuple[TrayIcon, FakeTrayScheduler, FakeIconBackend]:
    scheduler = FakeTrayScheduler()
    created: list[FakeIconBackend] = []

    def icon_factory(name: str, icon: Any, title: str, menu: Any) -> FakeIconBackend:
        backend = FakeIconBackend(name, icon, title, menu)
        created.append(backend)
        return backend

    tray = TrayIcon(
        scheduler,
        translator=Translator("en"),
        icon_factory=icon_factory,
        icon_loader=lambda paused: f"icon:{paused}",
    )
    return tray, scheduler, created[0]


def test_query_end_session_allows_shutdown_without_stopping_scheduler() -> None:
    tray, scheduler, icon = _make_tray()

    assert tray.handle_query_end_session(0, 0) == 1
    assert scheduler.stop_calls == []
    assert icon.stopped is False


def test_end_session_cancelled_does_not_stop_scheduler_or_icon() -> None:
    tray, scheduler, icon = _make_tray()

    assert tray.handle_end_session(0, 0) == 0
    assert scheduler.stop_calls == []
    assert icon.stopped is False


def test_end_session_confirmed_stops_scheduler_with_os_shutdown_reason_and_timeout() -> None:
    tray, scheduler, icon = _make_tray()

    assert tray.handle_end_session(1, 0) == 0
    assert scheduler.stop_calls == [("os_shutdown", _OS_SHUTDOWN_JOIN_TIMEOUT)]
    assert icon.stopped is True
