from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, Protocol

from configurations.profile import Profile, WeatherProfile
from core.runtime.config_store import ConfigStore, ProfileApplyFailed, ProfileNotFoundError
from core.runtime.we_path import resolve_wallpaper_engine_path

logger = logging.getLogger("Tunalo.Startup")


class SetupProcess(Protocol):
    def wait(self) -> int: ...


@dataclass(frozen=True)
class StartupResult:
    ready: bool
    open_onboarding: bool


def ensure_initial_profile(
    config_store: ConfigStore,
    launch_setup: Callable[[], SetupProcess],
    *,
    resolve_we_path: Callable[[str], str | None] = resolve_wallpaper_engine_path,
    default_language: Literal["zh", "en"] | None = None,
) -> StartupResult:
    """Ensure an initial Profile exists, auto-creating one when WE is detected.

    Falls back to the minimal setup window when Wallpaper Engine cannot be
    located automatically or its configuration cannot be read.

    Raises:
        Exception: If Profile loading or setup launch fails unexpectedly.
    """

    try:
        config_store.load_initial_profile()
        return StartupResult(ready=True, open_onboarding=False)
    except ProfileNotFoundError:
        pass

    detected_path = resolve_we_path("")
    if detected_path is not None:
        initial = Profile(
            wallpaper_engine_path=detected_path,
            language=default_language,
            weather=WeatherProfile(location=None),
        )
        try:
            config_store.create_initial_profile(initial)
            logger.info("Auto-created initial Profile using detected Wallpaper Engine path: %s", detected_path)
            return StartupResult(ready=True, open_onboarding=True)
        except ProfileApplyFailed as exc:
            logger.info("Auto-creating initial Profile failed (%s); falling back to minimal setup.", exc.stage)

    setup_process = launch_setup()
    setup_process.wait()

    try:
        config_store.load_initial_profile()
    except ProfileNotFoundError:
        return StartupResult(ready=False, open_onboarding=False)
    return StartupResult(ready=True, open_onboarding=True)
