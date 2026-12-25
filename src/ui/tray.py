import logging
import os
import threading
import tkinter as tk
import unicodedata
from collections.abc import Callable
from tkinter import ttk
from typing import Literal

import pystray

from app.context import get_app_root
from app.version import VERSION
from core.models.scene import Scenes
from core.runtime.scheduler import Scheduler
from ui.i18n import t
from ui.icon_assets import load_tray_icon
from ui.startup_error import format_startup_error

logger = logging.getLogger("Tunalo.Tray")

# Preset pause durations: (i18n_key, seconds).
# Keys must exist in utils/i18n.py translation table.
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
    def __init__(self, on_confirm):
        self._on_confirm = on_confirm

    def show(self):
        root = tk.Tk()
        root.title(t("dialog_title"))
        root.resizable(False, False)
        root.attributes("-topmost", True)
        # Clicking the X button simply closes the dialog (same as Cancel).
        root.protocol("WM_DELETE_WINDOW", root.destroy)

        frame = ttk.Frame(root, padding=16)
        frame.grid(sticky="nsew")

        # ── Spinbox rows: (i18n_key, max_value) ──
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
            # Auto-focus the first spinbox so the user can type immediately.
            if row == 0:
                spinbox.focus_set()

        days_var, hours_var, mins_var = tk_vars

        # ── Helpers ──
        def _total_seconds() -> int:
            try:
                return days_var.get() * 86400 + hours_var.get() * 3600 + mins_var.get() * 60
            except (tk.TclError, ValueError):
                return 0

        def _on_ok(_event=None):
            total = _total_seconds()
            root.destroy()
            if total > 0:
                self._on_confirm(total)

        def _on_cancel(_event=None):
            root.destroy()

        # ── Buttons ──
        btn_frame = ttk.Frame(frame)
        btn_frame.grid(
            row=len(field_defs),
            column=0,
            columnspan=2,
            pady=(12, 0),
        )
        ttk.Button(btn_frame, text=t("ok"), command=_on_ok, width=8).pack(
            side="left",
            padx=4,
        )
        ttk.Button(btn_frame, text=t("cancel"), command=_on_cancel, width=8).pack(
            side="left",
            padx=4,
        )

        # ── Keyboard shortcuts ──
        root.bind("<Return>", _on_ok)
        root.bind("<Escape>", _on_cancel)

        # ── Centre on screen ──
        root.update_idletasks()
        w = root.winfo_reqwidth()
        h = root.winfo_reqheight()
        x = (root.winfo_screenwidth() - w) // 2
        y = (root.winfo_screenheight() - h) // 2
        root.geometry(f"+{x}+{y}")

        root.mainloop()


# ── System Tray Icon ─────────────────────────────────────────────


class TrayIcon:
    """
    **Icon image** is synced via ``_sync_icon()``:
    - Direct call from pystray-thread menu handlers.
    - Via ``scheduler.on_auto_resume`` hook when a timed pause expires.
    """

    def __init__(
        self,
        scheduler: Scheduler,
        *,
        scene_name_resolver: Callable[[str], str | None] | None = None,
    ) -> None:
        self.scheduler = scheduler
        self._resolve_scene_name = scene_name_resolver
        self._last_paused_state = scheduler.paused
        self.on_show_settings: Callable[[], None] | None = None
        self.on_export_schedule_history: Callable[[], str] | None = None
        # Let the scheduler notify us when a timed pause auto-expires.
        self.scheduler.on_auto_resume = self._sync_icon
        self.icon = pystray.Icon(
            "Tunalo",
            load_tray_icon(paused=scheduler.paused),
            "Tunalo",
            menu=self._build_menu(),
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
        self.icon.notify(t("weather_update_overdue", hours=hours), "Tunalo")

    @staticmethod
    def show_startup_error(error: Exception) -> None:
        try:
            _show_messagebox("error", t("startup_error_title"), format_startup_error(error))
        except Exception:
            pass  # tkinter unavailable — error already in log

    # ── Helpers ──────────────────────────────────────────────────

    def _open_file(self, path: str):
        if os.path.exists(path):
            os.startfile(path)

    def _sync_icon(self):
        current = self.scheduler.paused
        if current != self._last_paused_state:
            self.icon.icon = load_tray_icon(paused=current)
            self._last_paused_state = current
        # Always rebuild the Win32 HMENU so dynamic text / visibility
        # reflects the latest scheduler state (harmless if redundant).
        self.icon.update_menu()

    def _on_pause_wrapper(self, seconds: int | None = None):
        """
        Returns a pystray-compatible handler that pauses for *seconds*.
        ``None`` means indefinite pause.
        """

        def handler(icon, item):
            self.scheduler.pause(seconds)
            self._sync_icon()

        return handler

    def _on_resume(self, icon, item):
        self.scheduler.resume()
        self._sync_icon()

    def _on_custom_pause(self, icon, item):
        """Opens the custom-duration dialog in a dedicated thread."""

        def _show():
            def on_confirm(total_seconds: int):
                self.scheduler.pause(total_seconds)
                self._sync_icon()

            CustomPauseDialog(on_confirm).show()

        threading.Thread(target=_show, daemon=True).start()

    def _on_open_logs(self, icon, item):
        log_path = os.path.join(get_app_root(), "logs", "scheduler.log")
        self._open_file(log_path)

    def _on_show_about(self, icon, item):
        def _show() -> None:
            try:
                _show_messagebox("info", t("about_title"), t("about_body", version=VERSION))
            except Exception:
                logger.exception("Failed to show about dialog")

        threading.Thread(target=_show, daemon=True).start()

    def _on_show_settings(self, icon, item):
        if self.on_show_settings:
            self.on_show_settings()

    def _notify_export_and_open(self, path: str) -> None:
        try:
            _show_messagebox("info", t("schedule_history_privacy_title"), t("schedule_history_privacy_body", path=path))
        except Exception:
            logger.exception("Failed to show schedule history export notice")
        finally:
            self._open_file(path)

    def _on_export_schedule_history(self, icon, item):
        if self.on_export_schedule_history is None:
            return
        try:
            path = self.on_export_schedule_history()
        except Exception:
            logger.exception("Failed to export recent schedule history")
            return
        threading.Thread(target=self._notify_export_and_open, args=(path,), daemon=True).start()

    def _on_apply_current_match_now(self, icon, item):
        self.scheduler.apply_current_match_now()

    def _on_exit(self, icon, item):
        self.scheduler.stop(reason="user_quit")
        icon.stop()

    # ── Status formatting ────────────────────────────────────────

    def _get_status_text(self) -> str:
        if not self.scheduler.paused:
            return t("status_running")

        remaining = self.scheduler.get_pause_remaining()
        if remaining is None:
            return t("status_paused")

        # Format remaining time: e.g. "2d 3h 15m" or "45s"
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

    def _scene_name(self, scene_id: str) -> str:
        name = self._resolve_scene_name(scene_id) if self._resolve_scene_name is not None else None
        return name if name is not None else t("scene_removed")

    def _scenes_text(self, scenes: Scenes) -> str:
        return format_scene_names([self._scene_name(scene_id) for scene_id in scenes.ids()])

    def _current_match(self) -> Scenes:
        trace = self.scheduler.last_tick_trace
        return trace.schedule.selection.scenes if trace is not None else Scenes()

    def _get_active_text(self) -> str:
        trace = self.scheduler.last_tick_trace
        scenes = trace.schedule.target if trace is not None else Scenes()
        active = self._scenes_text(scenes) if scenes else t("tray_outside_configured_scenes")
        return t("tray_active", scene=active)

    def _can_apply_match(self) -> bool:
        return bool(self._current_match())

    def _get_match_text(self) -> str:
        scenes = self._current_match()
        match = self._scenes_text(scenes) if scenes else t("tray_no_schedulable_target")
        return t("tray_match", scene=match)

    # ── Menu construction ────────────────────────────────────────

    def _build_menu(self) -> pystray.Menu:
        # -- Pause submenu: Indefinitely + presets + custom --
        pause_items = [
            pystray.MenuItem(t("pause_indefinitely"), self._on_pause_wrapper(None)),
            pystray.Menu.SEPARATOR,
        ]
        for key, seconds in PAUSE_PRESETS:
            pause_items.append(pystray.MenuItem(t(key), self._on_pause_wrapper(seconds)))
        pause_items.append(pystray.Menu.SEPARATOR)
        pause_items.append(pystray.MenuItem(t("pause_custom"), self._on_custom_pause))

        items = [
            # Status — callable text, re-evaluated on every menu open
            pystray.MenuItem(
                lambda item: self._get_status_text(),
                lambda icon, item: None,
                enabled=False,
            ),
            pystray.MenuItem(
                lambda item: self._get_active_text(),
                lambda icon, item: None,
                enabled=False,
            ),
            pystray.MenuItem(
                lambda item: self._get_match_text(),
                lambda icon, item: None,
                enabled=False,
            ),
            # Resume — visible only when paused (callable)
            pystray.MenuItem(
                t("resume"),
                self._on_resume,
                visible=lambda item: self.scheduler.paused,
            ),
            # Pause submenu
            pystray.MenuItem(t("pause"), pystray.Menu(*pause_items)),
            pystray.MenuItem(
                t("tray_apply_match"),
                self._on_apply_current_match_now,
                enabled=lambda item: self._can_apply_match(),
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                t("settings_show"),
                self._on_show_settings,
                visible=lambda item: self.on_show_settings is not None,
            ),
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

    # ── Entry point ──────────────────────────────────────────────

    def run(self) -> None:
        """Starts the tray icon. Blocks the calling thread."""
        self.icon.run()

    def _patch_menu_refresh(self):
        """
        Monkey-patches pystray's Win32 WM_NOTIFY handler so that
        ``_update_menu()`` is called right before every right-click
        popup.  This ensures dynamic menu text (e.g. remaining pause
        time) is always freshly evaluated.
        """
        try:
            from pystray._util import win32 as _w32

            _original = self.icon._message_handlers[_w32.WM_NOTIFY]

            def _notify_with_refresh(wparam, lparam):
                if self.icon._menu_handle and lparam == _w32.WM_RBUTTONUP:
                    self.icon._update_menu()
                _original(wparam, lparam)

            self.icon._message_handlers[_w32.WM_NOTIFY] = _notify_with_refresh
        except Exception:
            logger.debug("Menu-refresh patch not applied (pystray internals may have changed)")

    def _install_session_end_handlers(self) -> None:
        try:
            handlers = self.icon._message_handlers

            def _on_query_end_session(wparam: int, lparam: int) -> int:
                return 1

            def _on_end_session(wparam: int, lparam: int) -> int:
                if wparam:
                    logger.info("Windows session ending; stopping scheduler.")
                    self.scheduler.stop(reason="os_shutdown", timeout=_OS_SHUTDOWN_JOIN_TIMEOUT)
                    self.icon.stop()
                return 0

            handlers[_WM_QUERYENDSESSION] = _on_query_end_session
            handlers[_WM_ENDSESSION] = _on_end_session
        except Exception:
            logger.debug("Session-end handlers not installed (pystray internals may have changed)")
