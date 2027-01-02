from __future__ import annotations

import logging
import os
import random
import subprocess
import sys
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from app.context import get_app_root
from app.event_logger import JsonlEventLogger
from app.version import VERSION
from app.weather_reminder import WeatherReminder
from configurations.profile import Profile, WeatherProfile
from core.runtime.config_store import ConfigStore, ProfileApplyFailed, ProfileNotFoundError
from core.runtime.scheduler import Scheduler
from core.runtime.we_path import detect_wallpaper_engine_path
from core.state.action_events import ActionEventWriter
from core.state.persisted import PersistedStateStore
from core.state.schedule_history import ScheduleHistoryStore
from server.app import build_api_app
from server.host import APIServer
from ui.i18n import Language, Translator
from ui.schedule_history import ScheduleHistoryExporter
from ui.settings_window import SettingsWindowController
from ui.tray import TrayIcon
from ui.webview import focus_process_window

logger = logging.getLogger("Tunalo")


@dataclass(frozen=True)
class StartupOutcome:
    ready: bool
    open_onboarding: bool


def ensure_initial_profile(
    config_store: ConfigStore,
    *,
    run_setup: Callable[[], object],
    detect_we_path: Callable[[], str | None] = detect_wallpaper_engine_path,
    default_language: Language | None = None,
) -> StartupOutcome:
    """Ensure an initial Profile exists, auto-creating one when WE is detected.

    Falls back to ``run_setup`` when Wallpaper Engine cannot be located
    automatically or its configuration cannot be read.

    Raises:
        Exception: If Profile loading or setup launch fails unexpectedly.
    """
    try:
        config_store.load_initial_profile()
        return StartupOutcome(ready=True, open_onboarding=False)
    except ProfileNotFoundError:
        pass

    detected_path = detect_we_path()
    if detected_path is not None:
        initial = Profile(
            wallpaper_engine_path=detected_path,
            language=default_language,
            weather=WeatherProfile(location=None),
        )
        try:
            config_store.create_initial_profile(initial)
            logger.info("Auto-created initial Profile using detected Wallpaper Engine path: %s", detected_path)
            return StartupOutcome(ready=True, open_onboarding=True)
        except ProfileApplyFailed as exc:
            logger.info("Auto-creating initial Profile failed (%s); falling back to minimal setup.", exc.stage)

    logger.info("No Profile found; opening first-run setup.")
    run_setup()

    try:
        config_store.load_initial_profile()
    except ProfileNotFoundError:
        return StartupOutcome(ready=False, open_onboarding=False)
    return StartupOutcome(ready=True, open_onboarding=True)


class AppSession:
    """Wire and run a single tray-mode application session."""

    def __init__(
        self,
        config_dir: str,
        data_dir: str,
        *,
        api_port: int = 0,
        app_version: str = VERSION,
        session_id: str | None = None,
        translator: Translator | None = None,
    ) -> None:
        self.config_dir = config_dir
        self.data_dir = data_dir
        self.api_port = api_port
        self.app_version = app_version
        self.session_id = session_id if session_id is not None else uuid.uuid4().hex[:12]
        self._translator = translator

    def _spawn_window_subprocess(self, port: int, locale: str, *, setup: bool = False, onboarding: bool = False) -> subprocess.Popen[bytes]:
        """Spawn a detached webview subprocess loading the local host URL."""
        cmd = [sys.executable]
        creationflags = 0
        if getattr(sys, "frozen", False):
            creationflags = subprocess.CREATE_NO_WINDOW
        else:
            cmd.append(os.path.join(get_app_root(), "main.py"))
        cmd.extend(("--window", f"--port={port}", f"--locale={locale}", f"--config={self.config_dir}"))
        if setup:
            cmd.append("--setup")
        if onboarding:
            cmd.append("--onboarding")
        return subprocess.Popen(cmd, creationflags=creationflags)

    def run(self) -> None:
        """Create scheduler, start the local API server, and block on the system tray icon."""
        translator = self._translator if self._translator is not None else Translator.from_system()
        logger.info("Tunalo v%s starting (session=%s)...", self.app_version, self.session_id)
        random_seed = int.from_bytes(os.urandom(8), "big")
        random.seed(random_seed)
        logger.info("Random seed: %d", random_seed)

        config_store = ConfigStore(
            self.config_dir,
            on_profile_published=lambda profile: translator.set_language(profile.language),
        )
        event_logger = JsonlEventLogger(self.data_dir, session_id=self.session_id)
        scheduler = Scheduler(
            config_reader=config_store,
            event_logger=event_logger,
            app_version=self.app_version,
            state_store=PersistedStateStore(Path(self.data_dir) / "state.json"),
        )
        schedule_history = ScheduleHistoryStore()
        api_server = APIServer(
            build_api_app(config_store),
            requested_port=self.api_port,
        )

        try:
            try:
                api_server.start()
            except OSError as exc:
                logger.critical("Failed to start local API server: %s", exc, exc_info=True)
                TrayIcon.show_startup_error(exc, translator)
                sys.exit(1)

            startup = ensure_initial_profile(
                config_store,
                run_setup=lambda: self._spawn_window_subprocess(api_server.port, translator.lang, setup=True).wait(),
                default_language=translator.lang,
            )
            if not startup.ready:
                logger.info("First-run setup closed before completion.")
                return

            scheduler.initialize()
            scheduler.add_tick_listener(ActionEventWriter(event_logger, scene_name_resolver=config_store.get_scene_name).on_tick)
            scheduler.add_tick_listener(schedule_history.update)

            pending_onboarding = startup.open_onboarding

            def spawn_settings() -> subprocess.Popen[bytes]:
                nonlocal pending_onboarding
                open_onboarding = pending_onboarding
                pending_onboarding = False
                return self._spawn_window_subprocess(api_server.port, translator.lang, onboarding=open_onboarding)

            settings_window = SettingsWindowController(
                spawn=spawn_settings,
                focus=focus_process_window,
            )
            exporter = ScheduleHistoryExporter(
                schedule_history,
                self.data_dir,
                config_store,
                session_id=self.session_id,
            )
            tray = TrayIcon(
                scheduler,
                translator=translator,
                scene_name_resolver=config_store.get_scene_name,
                on_show_settings=settings_window.show,
                on_export_schedule_history=exporter.export,
            )
            reminder = WeatherReminder(tray.notify_weather_unavailable)
            scheduler.add_tick_listener(reminder.on_tick)

            scheduler.start()
            if startup.open_onboarding:
                settings_window.show()
            tray.run()
        except Exception as exc:
            logger.critical("Failed to start application: %s", exc, exc_info=True)
            TrayIcon.show_startup_error(exc, translator)
        finally:
            scheduler.stop(reason="app_exit")
            api_server.stop()
