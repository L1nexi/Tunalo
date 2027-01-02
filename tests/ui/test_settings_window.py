from __future__ import annotations

import logging
from functools import partial

import pytest

from ui.settings_window import SettingsWindowController
from ui.webview import focus_process_window


class FakeWindowProcess:
    def __init__(self, process_id: int, exit_code: int | None = None):
        self.pid = process_id
        self.exit_code = exit_code

    def poll(self) -> int | None:
        return self.exit_code


def test_show_starts_settings_window_when_none_exists():
    process = FakeWindowProcess(42)
    spawned: list[FakeWindowProcess] = []
    controller = SettingsWindowController(
        spawn=lambda: spawned.append(process) or process,
        focus=lambda _process_id: True,
    )

    controller.show()

    assert spawned == [process]


def test_show_focuses_existing_settings_window_without_starting_another():
    process = FakeWindowProcess(42)
    spawned: list[FakeWindowProcess] = []
    focused: list[int] = []
    controller = SettingsWindowController(
        spawn=lambda: spawned.append(process) or process,
        focus=lambda process_id: focused.append(process_id) or True,
    )

    controller.show()
    controller.show()

    assert spawned == [process]
    assert focused == [42]


def test_show_restarts_settings_window_after_previous_process_exits():
    first = FakeWindowProcess(42)
    replacement = FakeWindowProcess(84)
    pending = iter((first, replacement))
    spawned: list[FakeWindowProcess] = []
    focused: list[int] = []

    def spawn() -> FakeWindowProcess:
        process = next(pending)
        spawned.append(process)
        return process

    controller = SettingsWindowController(
        spawn=spawn,
        focus=lambda process_id: focused.append(process_id) or True,
    )

    controller.show()
    first.exit_code = 0
    controller.show()

    assert spawned == [first, replacement]
    assert focused == []


def test_show_reports_focus_failure_without_starting_duplicate(caplog):
    process = FakeWindowProcess(42)
    spawned: list[FakeWindowProcess] = []
    controller = SettingsWindowController(
        spawn=lambda: spawned.append(process) or process,
        focus=lambda _process_id: False,
    )

    controller.show()
    with caplog.at_level(logging.WARNING, logger="Tunalo.SettingsWindow"):
        controller.show()

    assert spawned == [process]
    assert "Failed to focus settings window process 42" in caplog.text


@pytest.mark.parametrize("state", ["normal", "maximized", "minimized", "minimized_from_maximized"])
def test_show_focuses_window_owned_by_settings_child_process(state: str) -> None:
    child_pid = 9001

    class WindowsBoundary:
        def __init__(self) -> None:
            self.foreground_windows: list[int] = []
            self.state = state

        def EnumWindows(self, callback, _param) -> None:
            callback(101, 0)

        def GetWindowThreadProcessId(self, _window, owner_process) -> None:
            owner_process._obj.value = child_pid

        def IsWindowVisible(self, _window) -> bool:
            return True

        def IsIconic(self, _window: int) -> bool:
            return self.state in {"minimized", "minimized_from_maximized"}

        def ShowWindow(self, _window: int, command: int) -> bool:
            if command == 9:
                self.state = "maximized" if self.state == "minimized_from_maximized" else "normal"
            return True

        def SetForegroundWindow(self, window: int) -> bool:
            self.foreground_windows.append(window)
            return True

    boundary = WindowsBoundary()
    spawned: list[FakeWindowProcess] = []
    controller = SettingsWindowController(
        spawn=lambda: spawned.append(FakeWindowProcess(1000)) or spawned[-1],
        focus=partial(
            focus_process_window,
            platform="win32",
            child_pids_provider=lambda _pid: [child_pid],
            user32=boundary,
        ),
    )

    controller.show()
    controller.show()

    assert len(spawned) == 1
    assert boundary.foreground_windows == [101]
    assert boundary.state == ("maximized" if state in {"maximized", "minimized_from_maximized"} else "normal")
