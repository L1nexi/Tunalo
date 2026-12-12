from __future__ import annotations

import argparse
import logging
import os
import random
import subprocess
import sys
from pathlib import Path

from dotenv import load_dotenv

from app.context import get_app_root
from app.instance import SingleInstance
from app.logging import setup_logger
from app.version import VERSION

# ── CLI ─────────────────────────────────────────────────────────


def _parse_args() -> argparse.Namespace:
    """Parse command-line arguments.

    Host-mode flags (user-facing):
        --config       Path to the config directory
        --api-port     Local API HTTP server port (0 = dynamic)

    Window subprocess flags (internal — suppressed from help):
        --window      Launch the webview window
        --port        API port of the in-process HTTP server
        --locale      UI language for the webview client

    """
    parser = argparse.ArgumentParser(description="Tunalo")
    parser.add_argument(
        "--config",
        default="config",
        help="Path to the configuration directory",
    )
    parser.add_argument(
        "--api-port",
        type=int,
        default=0,
        help="Local API HTTP server port (0 = dynamic)",
    )
    parser.add_argument("--window", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--setup", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--port", type=int, default=0, help=argparse.SUPPRESS)
    parser.add_argument("--locale", default="en", help=argparse.SUPPRESS)
    return parser.parse_args()


def _resolve_config_path(config_arg: str) -> str:
    if os.path.isabs(config_arg):
        return config_arg
    return os.path.join(get_app_root(), config_arg)


# ── Mode runners ────────────────────────────────────────────────


def _spawn_window_subprocess(port: int, config_dir: str, *, setup: bool = False) -> subprocess.Popen[bytes]:
    """Spawn a detached webview subprocess loading the local host URL."""
    from ui.i18n import current_lang

    cmd = [sys.executable]
    creationflags = 0
    if getattr(sys, "frozen", False):
        creationflags = subprocess.CREATE_NO_WINDOW
    else:
        cmd.append(os.path.join(get_app_root(), "main.py"))
    cmd.extend(("--window", f"--port={port}", f"--locale={current_lang}", f"--config={config_dir}"))
    if setup:
        cmd.append("--setup")
    return subprocess.Popen(cmd, creationflags=creationflags)


def _run_window(port: int, locale: str, config_dir: str, *, setup: bool = False) -> None:
    """Webview subprocess entry point."""
    from app.autostart import AutostartRegistration, build_autostart_command
    from ui.webview import AppWindow

    script = None if getattr(sys, "frozen", False) else Path(get_app_root()) / "main.py"
    autostart = AutostartRegistration(build_autostart_command(Path(sys.executable), Path(config_dir), script=script))
    path = "/setup/" if setup else "/"
    AppWindow(port, locale, autostart=autostart, path=path).create_and_block()


def _run_tray_mode(config_dir: str, logger: logging.Logger, api_port: int = 0) -> None:
    """Create scheduler, start the local API server, and block on the system
    tray icon.

    Error handling: log + native error dialog so the user sees it even
    though there's no console window.
    """
    from app.context import get_data_dir
    from app.event_logger import JsonlEventLogger
    from app.startup import ensure_initial_profile
    from app.weather_reminder import WeatherReminder
    from core.runtime.profile_manager import ProfileManager
    from core.runtime.scheduler import Scheduler
    from core.state.tick_history import TickHistoryStore
    from server.app import build_api_app
    from server.host import APIServer
    from ui.settings_window import SettingsWindowController
    from ui.tick_history import map_scene_catalog
    from ui.tick_history_export import export_tick_history
    from ui.tray import TrayIcon
    from ui.webview import focus_process_window

    data_dir = get_data_dir()
    profile_manager = ProfileManager(config_dir)
    scheduler = Scheduler(
        profile_manager=profile_manager,
        event_logger=JsonlEventLogger(data_dir),
    )
    tick_history = TickHistoryStore()
    api_server = APIServer(
        build_api_app(tick_history, profile_manager),
        requested_port=api_port,
    )

    def launch_setup() -> subprocess.Popen[bytes]:
        logger.info("No Profile found; opening first-run setup.")
        return _spawn_window_subprocess(api_server.port, config_dir, setup=True)

    try:
        try:
            api_server.start()
        except OSError as exc:
            logger.critical("Failed to start local API server: %s", exc, exc_info=True)
            TrayIcon.show_startup_error(exc)
            sys.exit(1)

        profile_ready = ensure_initial_profile(profile_manager, launch_setup)
        if not profile_ready:
            logger.info("First-run setup closed before completion.")
            return

        scheduler.initialize()
        scheduler.add_tick_listener(tick_history.update)

        tray = TrayIcon(scheduler)
        reminder = WeatherReminder(tray.notify_weather_unavailable)
        scheduler.add_tick_listener(reminder.on_tick)
        settings_window = SettingsWindowController(
            spawn=lambda: _spawn_window_subprocess(api_server.port, config_dir),
            focus=focus_process_window,
        )
        tray.on_show_settings = settings_window.show
        tray.on_export_tick_history = lambda: export_tick_history(
            tick_history,
            os.path.join(data_dir, "tick-history"),
            scenes=map_scene_catalog(profile_manager.get_profile()),
        )
        scheduler.start()
        tray.run()
    except Exception as exc:
        logger.critical("Failed to start application: %s", exc, exc_info=True)
        TrayIcon.show_startup_error(exc)
    finally:
        scheduler.stop()
        api_server.stop()


# ── Entry point ─────────────────────────────────────────────────


def main() -> None:
    load_dotenv(os.path.join(get_app_root(), ".env"), override=False)
    args = _parse_args()

    if args.window:
        setup_logger()
        _run_window(args.port, args.locale, _resolve_config_path(args.config), setup=args.setup)
        return

    single_instance = SingleInstance()
    try:
        is_primary = single_instance.acquire()
    except OSError:
        is_primary = True
    if not is_primary:
        return

    logger = setup_logger()
    logger.info("Tunalo v%s starting...", VERSION)

    random_seed = int.from_bytes(os.urandom(8), "big")
    random.seed(random_seed)
    logger.info("Random seed: %d", random_seed)

    config_dir = _resolve_config_path(args.config)
    _run_tray_mode(config_dir, logger, args.api_port)


if __name__ == "__main__":
    main()
