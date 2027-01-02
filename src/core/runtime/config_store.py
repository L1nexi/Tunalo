from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, Protocol

from configurations.profile import Profile
from configurations.profile_compiler import ProfileCompiler
from configurations.profile_store import ProfileStore
from configurations.runtime_models import SchedulerConfig
from core.runtime.we_config import WEConfigProber
from core.runtime.we_path import validate_wallpaper_engine_path


def _validate_wallpaper_engine(we_exe_path: str) -> None:
    """Verify the Wallpaper Engine executable and config.json are usable.

    Raises:
        ValueError: If the Wallpaper Engine executable cannot be resolved.
        WEConfigReadError: If Wallpaper Engine configuration cannot be read.
    """
    if validate_wallpaper_engine_path(we_exe_path) is None:
        raise ValueError("wallpaper_engine_executable_not_found")
    WEConfigProber(we_exe_path).check_readable()


logger = logging.getLogger("Tunalo.Config")

type ProfileChangeListener = Callable[[Profile], None]


class ProfileNotFoundError(RuntimeError):
    """Raised when no committed Profile exists at startup."""


class ProfileAlreadyExists(RuntimeError):
    """Raised when first-run creation targets an existing Profile."""


class ProfileApplyFailed(RuntimeError):
    """Raised when a named Profile application stage fails."""

    def __init__(
        self,
        stage: Literal["compile", "persist"],
        cause: Exception,
    ):
        self.stage = stage
        self.cause = cause
        super().__init__(str(cause))


@dataclass(frozen=True)
class ConfigSnapshot:
    revision: int
    config: SchedulerConfig


class ConfigReader(Protocol):
    @property
    def revision(self) -> int: ...

    def get_config(self) -> SchedulerConfig | None: ...

    def get_config_snapshot(self) -> ConfigSnapshot | None: ...

    def get_scene_name(self, scene_id: str) -> str | None: ...


@dataclass(frozen=True)
class _PublishedProfile:
    revision: int
    profile: Profile
    config: SchedulerConfig


class ConfigStore(ConfigReader):
    """Own Profile persistence, compilation, and versioned snapshot publishing."""

    def __init__(
        self,
        config_dir: str,
        *,
        on_profile_published: ProfileChangeListener | None = None,
        we_validator: Callable[[str], None] = _validate_wallpaper_engine,
    ) -> None:
        self._store = ProfileStore(config_dir)
        self._snapshot: _PublishedProfile | None = None
        self._write_lock = threading.Lock()
        self._snapshot_lock = threading.Lock()
        self._on_profile_published = on_profile_published
        self._we_validator = we_validator

    @property
    def revision(self) -> int:
        with self._snapshot_lock:
            return 0 if self._snapshot is None else self._snapshot.revision

    def load_initial_profile(self) -> None:
        """Load, compile, and publish the committed Profile before startup.

        Idempotent when a Profile snapshot has already been published (for
        example right after first-run setup creation).

        Raises:
            ProfileNotFoundError: If no committed Profile exists.
            ProfileStoreError: If the committed Profile cannot be read.
            WEConfigReadError: If Wallpaper Engine configuration cannot be read.
            ValueError: If the Wallpaper Engine executable cannot be resolved.
        """
        published: Profile | None = None
        with self._write_lock:
            if self._snapshot is not None:
                return
            profile = self._store.load()
            if profile is None:
                raise ProfileNotFoundError(f"Profile not found at: {self._store.path}")
            config = self._compile(profile)
            with self._snapshot_lock:
                self._snapshot = _PublishedProfile(revision=1, profile=profile, config=config)
            published = profile

        self._notify_published(published)

    def get_profile(self) -> Profile | None:
        with self._snapshot_lock:
            if self._snapshot is None:
                return None
            return self._snapshot.profile.model_copy(deep=True)

    def get_config(self) -> SchedulerConfig | None:
        with self._snapshot_lock:
            if self._snapshot is None:
                return None
            return self._snapshot.config.model_copy(deep=True)

    def get_config_snapshot(self) -> ConfigSnapshot | None:
        with self._snapshot_lock:
            if self._snapshot is None:
                return None
            return ConfigSnapshot(
                revision=self._snapshot.revision,
                config=self._snapshot.config.model_copy(deep=True),
            )

    def get_scene_name(self, scene_id: str) -> str | None:
        with self._snapshot_lock:
            if self._snapshot is None:
                return None
            scene = self._snapshot.config.scenes.get(scene_id)
            if scene is not None:
                return scene.name
            evergreen = self._snapshot.config.evergreen.get(scene_id)
            return evergreen.playlist if evergreen is not None else None

    def has_committed_profile(self) -> bool:
        """Check loaded and persisted initial Profile state.

        Raises:
            ProfileStoreError: If the persisted Profile cannot be read.
        """
        with self._write_lock:
            return self._has_committed_profile()

    def _has_committed_profile(self) -> bool:
        with self._snapshot_lock:
            if self._snapshot is not None:
                return True
        return self._store.load() is not None

    def create_initial_profile(self, profile: Profile) -> Profile:
        """Validate, persist, and publish the first Profile.

        Raises:
            ProfileAlreadyExists: If a committed or loaded Profile already
                exists.
            ProfileApplyFailed: If compilation or persistence fails.
            ProfileStoreError: If an existing Profile cannot be read.
        """
        with self._write_lock:
            if self._has_committed_profile():
                raise ProfileAlreadyExists("profile is already committed")

            committed, config = self._commit(profile)
            with self._snapshot_lock:
                self._snapshot = _PublishedProfile(revision=1, profile=committed, config=config)
            logger.info("Created initial Profile.")

        self._notify_published(committed)
        return committed.model_copy(deep=True)

    def replace_profile(self, profile: Profile) -> Profile:
        """Compile, persist, and atomically publish a replacement Profile.

        Raises:
            ProfileNotFoundError: If no Profile has been loaded or created.
            ProfileApplyFailed: If compilation or persistence fails.
        """
        with self._write_lock:
            with self._snapshot_lock:
                current = self._snapshot
            if current is None:
                raise ProfileNotFoundError("profile is not loaded")

            weather_changed = current.profile.weather != profile.weather
            logger.debug("Profile replace started: weather_changed=%s", weather_changed)

            committed, config = self._commit(profile)
            next_revision = current.revision + 1
            with self._snapshot_lock:
                self._snapshot = _PublishedProfile(revision=next_revision, profile=committed, config=config)
            logger.info("Replaced Profile: revision=%d weather_changed=%s", next_revision, weather_changed)

        self._notify_published(committed)
        return committed.model_copy(deep=True)

    def _compile(self, profile: Profile) -> SchedulerConfig:
        """Compile a Profile after validating the configured Wallpaper Engine path.

        Raises:
            ValueError: If the Wallpaper Engine executable cannot be resolved.
            WEConfigReadError: If Wallpaper Engine configuration cannot be read.
        """
        self._we_validator(profile.wallpaper_engine_path)
        return ProfileCompiler.compile(profile)

    def _commit(self, profile: Profile) -> tuple[Profile, SchedulerConfig]:
        """Compile and persist one Profile update.

        Raises:
            ProfileApplyFailed: If compilation or persistence fails.
        """
        try:
            config = self._compile(profile)
        except Exception as exc:
            raise ProfileApplyFailed("compile", exc) from exc
        logger.debug("Profile apply compiled")

        try:
            committed = self._store.commit(profile)
        except Exception as exc:
            raise ProfileApplyFailed("persist", exc) from exc
        logger.debug("Profile apply persisted")

        return committed, config

    def _notify_published(self, profile: Profile) -> None:
        if self._on_profile_published is None:
            return
        try:
            self._on_profile_published(profile.model_copy(deep=True))
        except Exception:
            logger.exception("Profile change listener failed")
