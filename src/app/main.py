from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from app.context import get_app_root, get_data_dir
from app.instance import SingleInstance
from app.logging import setup_logger
from app.version import VERSION


def _parse_args() -> argparse.Namespace:
    """Parse command-line arguments.

    Host-mode flags (user-facing):
        --config       Path to the config directory
        --api-port     Local API HTTP server port (0 = dynamic)

    Window subprocess flags (internal — suppressed from help):
        --window      Launch the webview window
        --setup       Open the minimal setup path gate
        --onboarding  Start with the dismissible onboarding spotlight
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
    parser.add_argument("--onboarding", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--port", type=int, default=0, help=argparse.SUPPRESS)
    parser.add_argument("--locale", default="en", help=argparse.SUPPRESS)
    return parser.parse_args()


def _resolve_config_path(config_arg: str) -> str:
    if os.path.isabs(config_arg):
        return config_arg
    return os.path.join(get_app_root(), config_arg)


def _run_window(port: int, locale: str, config_dir: str, *, setup: bool = False, onboarding: bool = False) -> None:
    """Webview subprocess entry point."""
    from app.autostart import AutostartRegistration, build_autostart_command
    from ui.webview import AppWindow

    script = None if getattr(sys, "frozen", False) else Path(get_app_root()) / "main.py"
    autostart = AutostartRegistration(build_autostart_command(Path(sys.executable), Path(config_dir), script=script))
    path = "/setup/" if setup else "/"
    AppWindow(port, locale, autostart=autostart, path=path, onboarding=onboarding).create_and_block()


def main() -> None:
    load_dotenv(os.path.join(get_app_root(), ".env"), override=False)
    args = _parse_args()

    if args.window:
        setup_logger()
        _run_window(args.port, args.locale, _resolve_config_path(args.config), setup=args.setup, onboarding=args.onboarding)
        return

    single_instance = SingleInstance()
    try:
        is_primary = single_instance.acquire()
    except OSError:
        is_primary = True
    if not is_primary:
        return

    setup_logger()
    from app.session import AppSession

    config_dir = _resolve_config_path(args.config)
    AppSession(config_dir, get_data_dir(), api_port=args.api_port, app_version=VERSION).run()


if __name__ == "__main__":
    main()
