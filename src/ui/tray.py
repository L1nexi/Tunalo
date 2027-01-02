from __future__ import annotations

import logging
import os
import threading
import tkinter as tk
import unicodedata
from collections.abc import Callable
from tkinter import ttk
from typing import Any, Literal, Protocol

import pystray

from app.context import get_app_root
from app.version import VERSION
from core.models.scene import Scenes
from core.models.trace import TickTrace
from core.runtime.scheduler import StopReason
from ui.i18n import Translator
from ui.icon_assets import load_tray_icon as _load_tray_icon
from ui.startup_error import format_startup_error

logger = logging.getLogger("Tunalo.Tray")

PAUSE_PRESETS = [
    ("pause_30m", 30 * 60),
    ("pause_2h", 2 * 3600),
    ("pause_12h", 12 * 3600),
    ("pause_24h", 24 * 3600),
    ("pause_48h", 48 * 3600),
    ("pause_1w", 7 * 24 * 3600),
]

MAX_VISIBLE_SCENES = 3
MAX_SCENE_NAME_WIDTH = 16
SCENE_SEPARATOR = " · "
_WM_QUERYENDSESSION = 0x0011
_WM_ENDSESSION = 0x0016
_OS_SHUTDOWN_JOIN_TIMEOUT = 3.5


class TrayScheduler(Protocol):
    @property
    def paused(self) -> bool: ...

    @property
    def stopping(self) -> bool: ...

    @property
    def last_tick_trace(self) -> TickTrace | None: ...

    on_auto_resume: Callable[[], None] | None

    def pause(self, seconds: int | None = None) -> None: ...

    def resume(self) -> None: ...

    def get_pause_remaining(self) -> float | None: ...

    def apply_current_match_now(self) -> None: ...

    def stop(self, *, reason: StopReason = "user_quit", timeout: float | None = None) -> None: ...


class TrayIconBackend(Protocol):
    icon: Any

    def notify(self, message: str, title: str | None = None) -> None: ...

    def update_menu(self) -> None: ...

    def stop(self) -> None: ...

    def run(self) -> None: ...


type IconFactory = Callable[[str, Any, str, Any], TrayIconBackend]
type MessagePresenter = Callable[[Literal["info", "error"], str, str], None]
type BackgroundTaskRunner = Callable[[Callable[[], None]], None]


def _create_pystray_icon(name: str, icon: Any, title: str, menu: Any) -> TrayIconBackend:
    return pystray.Icon(name, icon, title, menu=menu)


def _open_file(path: str) -> None:
    if os.path.exists(path):
        os.startfile(path)


def _start_daemon_thread(task: Callable[[], None]) -> None:
    threading.Thread(target=task, daemon=True).start()


def _char_width(char: str) -> int:
    return 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1


def truncate_scene_name(name: str) -> str:
    if sum(_char_width(char) for char in name) <= MAX_SCENE_NAME_WIDTH:
        return name
    budget = MAX_SCENE_NAME_WIDTH - 1
    kept: list[str] = []
    for char in name:
        budget -= _char_width(char)
        if budget < 0:
            break
        kept.append(char)
    return "".join(kept) + "…"


def format_scene_names(names: list[str]) -> str:
    visible = SCENE_SEPARATOR.join(truncate_scene_name(name) for name in names[:MAX_VISIBLE_SCENES])
    hidden = len(names) - MAX_VISIBLE_SCENES
    return f"{visible} +{hidden}" if hidden > 0 else visible


def _show_messagebox(kind: Literal["info", "error"], title: str, body: str) -> None:
    root: tk.Tk | None = None
    try:
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        from tkinter import messagebox

        if kind == "error":
            messagebox.showerror(title, body)
        else:
            messagebox.showinfo(title, body)
    finally:
        if root is not None:
            root.destroy()


class CustomPauseDialog:
    def __init__(self, on_confirm: Callable[[int], None], translator: Translator) -> None:
        self._on_confirm = on_confirm
        self._translator = translator

    def show(self) -> None:
        t = self._translator.t
        root = tk.Tk()
        root.title(t("dialog_title"))
        root.resizable(False, False)
        root.attributes("-topmost", True)
        root.protocol("WM_DELETE_WINDOW", root.destroy)

        frame = ttk.Frame(root, padding=16)
        frame.grid(sticky="nsew")

        field_defs = [("days", 365), ("hours", 23), ("minutes", 59)]
        tk_vars = []
        for row, (label_key, max_val) in enumerate(field_defs):
            ttk.Label(frame, text=t(label_key)).grid(
                row=row,
                column=0,
                sticky="e",
                padx=(0, 8),
                pady=4,
            )
            var = tk.IntVar(value=0)
            spinbox = ttk.Spinbox(
                frame,
                from_=0,
                to=max_val,
                width=6,
                textvariable=var,
                wrap=False,
            )
            spinbox.grid(row=row, column=1, pady=4)
            tk_vars.append(var)
            if row == 0:
                spinbox.focus_set()

        days_var, hours_var, mins_var = tk_vars

        def _total_seconds() -> int:
            try:
                return days_var.get() * 86400 + hours_var.get() * 3600 + mins_var.get() * 60
            except (tk.TclError, ValueError):
                return 0

        def _on_ok(_event: object = None) -> None:
            total = _total_seconds()
            root.destroy()
            if total > 0:
                self._on_confirm(total)

        def _on_cancel(_event: object = None) -> None:
            root.destroy()

        btn_frame = ttk.Frame(frame)
        btn_frame.grid(
            row=len(field_defs),
            column=0,
            columnspan=2,
            pady=(12, 0),
        )
        ttk.Button(btn_frame, text=t("ok"), command=_on_ok, width=8).pack(side="left", padx=4)
        ttk.Button(btn_frame, text=t("cancel"), command=_on_cancel, width=8).pack(side="left", padx=4)

        root.bind("<Return>", _on_ok)
        root.bind("<Escape>", _on_cancel)

        root.update_idletasks()
        w = root.winfo_reqwidth()
        h = root.winfo_reqheight()
        x = (root.winfo_screenwidth() - w) // 2
        y = (root.winfo_screenheight() - h) // 2
        root.geometry(f"+{x}+{y}")

        root.mainloop()


class TrayIcon:
    """System tray host wrapping scheduler controls and dynamic status text."""

    def __init__(
        self,
        scheduler: TrayScheduler,
        *,
        translator: Translator | None = None,
        scene_name_resolver: Callable[[str], str | None] | None = None,
        on_show_settings: Callable[[], None] | None = None,
        on_export_schedule_history: Callable[[], str] | None = None,
        icon_factory: IconFactory = _create_pystray_icon,
        icon_loader: Callable[[bool], Any] = _load_tray_icon,
        show_message: MessagePresenter = _show_messagebox,
        open_file: Callable[[str], None] = _open_file,
        run_background: BackgroundTaskRunner = _start_daemon_thread,
    ) -> None:
        self.scheduler = scheduler
        self._translator = translator if translator is not None else Translator.from_system()
        self._resolve_scene_name = scene_name_resolver
        self._last_paused_state = scheduler.paused
        self.on_show_settings = on_show_settings
        self.on_export_schedule_history = on_export_schedule_history
        self._icon_loader = icon_loader
        self._show_message = show_message
        self._open_file_fn = open_file
        self._run_background = run_background
        self.scheduler.on_auto_resume = self._sync_icon
        self.icon: TrayIconBackend = icon_factory(
            "Tunalo",
            self._icon_loader(scheduler.paused),
            "Tunalo",
            self._build_menu(),
        )
        self._patch_menu_refresh()
        self._install_session_end_handlers()

    def notify_weather_unavailable(self, hours: int) -> None:
        """Show the weather-update timeout through a system notification.

        Raises:
            Exception: If formatting or native notification delivery fails.
        """
        if self.scheduler.stopping:
            return
        self.icon.notify(self._translator.t("weather_update_overdue", hours=hours), "Tunalo")

    def export_schedule_history(self) -> None:
        """Export retained schedule history, show the privacy notice, and open the file."""
        if self.on_export_schedule_history is None:
            return
        try:
            path = self.on_export_schedule_history()
        except Exception:
            logger.exception("Failed to export recent schedule history")
            return
        self._run_background(lambda: self._notify_export_and_open(path))

    def handle_query_end_session(self, wparam: int = 0, lparam: int = 0) -> int:
        return 1

    def handle_end_session(self, wparam: int, lparam: int = 0) -> int:
        if wparam:
            logger.info("Windows session ending; stopping scheduler.")
            self.scheduler.stop(reason="os_shutdown", timeout=_OS_SHUTDOWN_JOIN_TIMEOUT)
            self.icon.stop()
        return 0

    def get_status_text(self) -> str:
        t = self._translator.t
        if not self.scheduler.paused:
            return t("status_running")

        remaining = self.scheduler.get_pause_remaining()
        if remaining is None:
            return t("status_paused")

        r = int(remaining)
        days, r = divmod(r, 86400)
        hours, r = divmod(r, 3600)
        minutes, seconds = divmod(r, 60)
        parts = []
        if days > 0:
            parts.append(f"{days}d")
        if hours > 0:
            parts.append(f"{hours}h")
        if days == 0 and hours == 0 and minutes == 0:
            parts.append(f"{seconds}s")
        else:
            parts.append(f"{minutes}m")
        return t("status_paused_remaining", remaining=" ".join(parts))

    def get_active_text(self) -> str:
        trace = self.scheduler.last_tick_trace
        scenes = trace.schedule.target if trace is not None else Scenes()
        active = self._scenes_text(scenes) if scenes else self._translator.t("tray_outside_configured_scenes")
        return self._translator.t("tray_active", scene=active)

    def get_match_text(self) -> str:
        scenes = self._current_match()
        match = self._scenes_text(scenes) if scenes else self._translator.t("tray_no_schedulable_target")
        return self._translator.t("tray_match", scene=match)

    @staticmethod
    def show_startup_error(
        error: Exception,
        translator: Translator | None = None,
        *,
        show_message: MessagePresenter = _show_messagebox,
    ) -> None:
        active_translator = translator if translator is not None else Translator.from_system()
        try:
            show_message("error", active_translator.t("startup_error_title"), format_startup_error(error, active_translator))
        except Exception:
            pass

    def _open_file(self, path: str) -> None:
        self._open_file_fn(path)

    def _sync_icon(self) -> None:
        current = self.scheduler.paused
        if current != self._last_paused_state:
            self.icon.icon = self._icon_loader(current)
            self._last_paused_state = current
        self.icon.update_menu()

    def _on_pause_wrapper(self, seconds: int | None = None):
        def handler(icon: Any, item: Any) -> None:
            self.scheduler.pause(seconds)
            self._sync_icon()

        return handler

    def _on_resume(self, icon: Any, item: Any) -> None:
        self.scheduler.resume()
        self._sync_icon()

    def _on_custom_pause(self, icon: Any, item: Any) -> None:
        def _show() -> None:
            def on_confirm(total_seconds: int) -> None:
                self.scheduler.pause(total_seconds)
                self._sync_icon()

            CustomPauseDialog(on_confirm, self._translator).show()

        self._run_background(_show)

    def _on_open_logs(self, icon: Any, item: Any) -> None:
        log_path = os.path.join(get_app_root(), "logs", "scheduler.log")
        self._open_file(log_path)

    def _on_show_about(self, icon: Any, item: Any) -> None:
        def _show() -> None:
            try:
                self._show_message("info", self._translator.t("about_title"), self._translator.t("about_body", version=VERSION))
            except Exception:
                logger.exception("Failed to show about dialog")

        self._run_background(_show)

    def _on_show_settings(self, icon: Any, item: Any) -> None:
        if self.on_show_settings:
            self.on_show_settings()

    def _notify_export_and_open(self, path: str) -> None:
        try:
            self._show_message(
                "info",
                self._translator.t("schedule_history_privacy_title"),
                self._translator.t("schedule_history_privacy_body", path=path),
            )
        except Exception:
            logger.exception("Failed to show schedule history export notice")
        finally:
            self._open_file(path)

    def _on_export_schedule_history(self, icon: Any, item: Any) -> None:
        self.export_schedule_history()

    def _on_apply_current_match_now(self, icon: Any, item: Any) -> None:
        self.scheduler.apply_current_match_now()

    def _on_exit(self, icon: Any, item: Any) -> None:
        self.scheduler.stop(reason="user_quit")
        icon.stop()

    def _scene_name(self, scene_id: str) -> str:
        name = self._resolve_scene_name(scene_id) if self._resolve_scene_name is not None else None
        return name if name is not None else self._translator.t("scene_removed")

    def _scenes_text(self, scenes: Scenes) -> str:
        return format_scene_names([self._scene_name(scene_id) for scene_id in scenes.ids()])

    def _current_match(self) -> Scenes:
        trace = self.scheduler.last_tick_trace
        return trace.schedule.selection.scenes if trace is not None else Scenes()

    def _can_apply_match(self) -> bool:
        return bool(self._current_match())

    def _build_menu(self) -> pystray.Menu:
        t = self._translator.t
        pause_items = [
            pystray.MenuItem(t("pause_indefinitely"), self._on_pause_wrapper(None)),
            pystray.Menu.SEPARATOR,
        ]
        for key, seconds in PAUSE_PRESETS:
            pause_items.append(pystray.MenuItem(t(key), self._on_pause_wrapper(seconds)))
        pause_items.append(pystray.Menu.SEPARATOR)
        pause_items.append(pystray.MenuItem(t("pause_custom"), self._on_custom_pause))

        items = [
            pystray.MenuItem(lambda item: self.get_status_text(), lambda icon, item: None, enabled=False),
            pystray.MenuItem(lambda item: self.get_active_text(), lambda icon, item: None, enabled=False),
            pystray.MenuItem(lambda item: self.get_match_text(), lambda icon, item: None, enabled=False),
            pystray.MenuItem(t("resume"), self._on_resume, visible=lambda item: self.scheduler.paused),
            pystray.MenuItem(t("pause"), pystray.Menu(*pause_items)),
            pystray.MenuItem(t("tray_apply_match"), self._on_apply_current_match_now, enabled=lambda item: self._can_apply_match()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(t("settings_show"), self._on_show_settings, visible=lambda item: self.on_show_settings is not None),
            pystray.MenuItem(
                t("schedule_history_export"),
                self._on_export_schedule_history,
                visible=lambda item: self.on_export_schedule_history is not None,
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(t("open_logs"), self._on_open_logs),
            pystray.MenuItem(t("about"), self._on_show_about),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(t("exit"), self._on_exit),
        ]

        return pystray.Menu(*items)

    def _patch_menu_refresh(self) -> None:
        try:
            from pystray._util import win32 as _w32

            handlers = self.icon._message_handlers  # type: ignore[attr-defined]
            original = handlers[_w32.WM_NOTIFY]

            def _notify_with_refresh(wparam: int, lparam: int) -> None:
                if self.icon._menu_handle and lparam == _w32.WM_RBUTTONUP:  # type: ignore[attr-defined]
                    self.icon._update_menu()  # type: ignore[attr-defined]
                original(wparam, lparam)

            handlers[_w32.WM_NOTIFY] = _notify_with_refresh
        except Exception:
            logger.debug("Menu-refresh patch not applied (pystray internals may have changed)")

    def _install_session_end_handlers(self) -> None:
        try:
            handlers = self.icon._message_handlers  # type: ignore[attr-defined]
            handlers[_WM_QUERYENDSESSION] = self.handle_query_end_session
            handlers[_WM_ENDSESSION] = self.handle_end_session
        except Exception:
            logger.debug("Session-end handlers not installed (pystray internals may have changed)")

    def run(self) -> None:
        """Starts the tray icon. Blocks the calling thread."""
        self.icon.run()
