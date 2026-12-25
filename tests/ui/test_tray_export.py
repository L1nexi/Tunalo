from __future__ import annotations

import threading
from pathlib import Path
from tkinter import messagebox

import pytest

from app.event_logger import JsonlEventLogger
from core.runtime.profile_manager import ProfileManager
from core.runtime.scheduler import Scheduler
from ui import i18n
from ui.tray import TrayIcon


def _tray(tmp_path: Path) -> TrayIcon:
    scheduler = Scheduler(ProfileManager(str(tmp_path)), JsonlEventLogger(str(tmp_path), session_id="trayexp00001"))
    return TrayIcon(scheduler)


def test_export_shows_privacy_dialog_before_opening_the_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    export_file = tmp_path / "schedule-history.json"
    export_file.write_text("{}", encoding="utf-8")
    export_path = str(export_file)
    events: list[tuple[str, str]] = []
    opened = threading.Event()

    class _FakeRoot:
        def withdraw(self) -> None:
            pass

        def attributes(self, *_args: object) -> None:
            pass

        def destroy(self) -> None:
            pass

    def fake_showinfo(title: str, message: str) -> None:
        events.append(("dialog", message))

    def fake_startfile(path: str) -> None:
        events.append(("open", path))
        opened.set()

    monkeypatch.setattr("ui.tray.tk.Tk", _FakeRoot)
    monkeypatch.setattr(messagebox, "showinfo", fake_showinfo)
    monkeypatch.setattr("ui.tray.os.startfile", fake_startfile, raising=False)

    tray = _tray(tmp_path)
    tray.on_export_schedule_history = lambda: export_path
    previous_lang = i18n.current_lang
    try:
        i18n.set_language("zh")
        tray._on_export_schedule_history(tray.icon, None)
        assert opened.wait(timeout=5)
    finally:
        i18n.set_language(previous_lang)

    assert [kind for kind, _ in events] == ["dialog", "open"]
    assert export_path in events[0][1]
    assert "窗口标题" in events[0][1]
    assert events[1][1] == export_path


def test_export_still_opens_file_and_destroys_tk_root_when_dialog_fails(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    export_file = tmp_path / "schedule-history.json"
    export_file.write_text("{}", encoding="utf-8")
    export_path = str(export_file)
    destroyed: list[bool] = []
    opened_paths: list[str] = []
    opened = threading.Event()

    class _FakeRoot:
        def withdraw(self) -> None:
            pass

        def attributes(self, *_args: object) -> None:
            pass

        def destroy(self) -> None:
            destroyed.append(True)

    def failing_showinfo(title: str, message: str) -> None:
        raise RuntimeError("tk failed")

    def fake_startfile(path: str) -> None:
        opened_paths.append(path)
        opened.set()

    monkeypatch.setattr("ui.tray.tk.Tk", _FakeRoot)
    monkeypatch.setattr(messagebox, "showinfo", failing_showinfo)
    monkeypatch.setattr("ui.tray.os.startfile", fake_startfile, raising=False)

    tray = _tray(tmp_path)
    tray.on_export_schedule_history = lambda: export_path
    tray._on_export_schedule_history(tray.icon, None)
    assert opened.wait(timeout=5)

    assert destroyed == [True]
    assert opened_paths == [export_path]
