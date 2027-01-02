from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from typing import Literal

from app.version import VERSION
from configurations.runtime_models import SchedulerConfig
from core.models.event import EventLogger, EventType
from core.models.trace import TickTrace
from core.runtime.config_store import ConfigReader, ProfileNotFoundError
from core.runtime.engine import Engine
from core.state.persisted import PersistedState, PersistedStateStore
from core.state.scheduler import SchedulerState

logger = logging.getLogger("Tunalo.Core")
type TickListener = Callable[[TickTrace], None]
type StopReason = Literal["user_quit", "os_shutdown", "app_exit"]


class Scheduler:
    def __init__(
        self,
        config_reader: ConfigReader,
        event_logger: EventLogger,
        app_version: str = VERSION,
        *,
        state_store: PersistedStateStore | None = None,
        engine_factory: Callable[[SchedulerConfig], Engine] = Engine.from_config,
        tick_interval: float = 1.0,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.event_logger = event_logger
        self.initialized = False
        self.running = False
        self.thread: threading.Thread | None = None
        self.stop_event = threading.Event()
        self._state_lock = threading.RLock()
        self._config_reader = config_reader
        self._applied_revision = 0
        self._app_version = app_version
        self._state_store = state_store
        self._engine_factory = engine_factory
        self._tick_interval = tick_interval
        self.engine: Engine | None = None

        self.on_auto_resume: Callable[[], None] | None = None
        self._tick_listeners: list[TickListener] = []

        self.state = SchedulerState(clock=clock)

    @property
    def paused(self) -> bool:
        return self.state.paused

    @property
    def stopping(self) -> bool:
        return self.stop_event.is_set()

    @property
    def last_tick_trace(self) -> TickTrace | None:
        return self.state.last_tick_trace

    def initialize(self) -> None:
        """Build the initial engine from the published config snapshot.

        Raises:
            ProfileNotFoundError: If no config snapshot has been published.
        """
        snapshot = self._config_reader.get_config_snapshot()
        if snapshot is None:
            raise ProfileNotFoundError("profile is not loaded")
        self.engine = self._engine_factory(snapshot.config)
        self._applied_revision = snapshot.revision
        if self._state_store is not None:
            persisted = self._state_store.load()
            self.state.restore_persisted_state(persisted)
            if persisted.engine:
                self.engine.import_persisted_state(persisted.engine)

        logger.info("Scheduler initialized successfully.")
        self.initialized = True

    def start(self) -> None:
        if self.running:
            logger.warning("Scheduler is already running.")
            return

        assert self.initialized and self.engine is not None, "Scheduler must be initialized before start."

        self.running = True
        self.stop_event.clear()
        self.event_logger.write(EventType.START, {"version": self._app_version, "config": self.engine.config.diagnostic_summary()})
        self.thread = threading.Thread(target=self._run_loop, daemon=True)
        self.thread.start()
        logger.info("Scheduler started.")

    def stop(self, *, reason: StopReason = "user_quit", timeout: float | None = None) -> None:
        if not self.running:
            return
        self.running = False
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=timeout)
        self._persist_state()
        self.event_logger.write(EventType.STOP, {"reason": reason})
        logger.info("Scheduler stopped (reason=%s).", reason)

    def pause(self, seconds: int | None = None) -> None:
        with self._state_lock:
            self.state.pause(seconds)
            self._persist_state()
            self.event_logger.write(EventType.PAUSE, {"duration": seconds})

    def resume(self) -> None:
        with self._state_lock:
            if not self.state.resume():
                return
            self._persist_state()
            self.event_logger.write(EventType.RESUME, {})

    def add_tick_listener(self, listener: TickListener) -> None:
        self._tick_listeners.append(listener)

    def get_pause_remaining(self) -> float | None:
        with self._state_lock:
            return self.state.get_pause_remaining()

    def _persist_state(self) -> None:
        if self._state_store is None:
            return
        engine_state = self.engine.export_persisted_state() if self.engine is not None else self._state_store.load().engine
        self._state_store.save(
            PersistedState(
                paused=self.state.paused,
                pause_until=self.state.pause_until,
                engine=engine_state,
            )
        )

    def _run_loop(self) -> None:
        while not self.stop_event.is_set():
            try:
                with self._state_lock:
                    self._sync_config()
                    if self.stop_event.is_set():
                        break
                    self._maybe_auto_resume()
                    assert self.engine is not None
                    self.engine.ensure_we_alive(paused=self.state.paused)
                    schedule = self.engine.schedule(
                        paused=self.state.paused,
                        manual_requested=self.state.consume_manual_apply_request(),
                    )
                    trace = self.state.commit(schedule)
                    self._notify_tick_listeners(trace)

            except Exception:
                logger.exception("Error in main loop")

            self.stop_event.wait(self._tick_interval)

    def _sync_config(self) -> None:
        if self._config_reader.revision == self._applied_revision:
            return
        snapshot = self._config_reader.get_config_snapshot()
        if snapshot is None or snapshot.revision == self._applied_revision:
            return
        assert self.engine is not None
        try:
            replacement = self.engine.prepare_replacement(snapshot.config)
            self.engine.install_replacement(replacement)
        except Exception:
            logger.exception(
                "Failed to migrate engine state for config revision %d; rebuilding fresh engine.",
                snapshot.revision,
            )
            self.engine = self._engine_factory(snapshot.config)
        self._applied_revision = snapshot.revision
        self.event_logger.write(
            EventType.PROFILE_UPDATED,
            {"tick_id": self.state.tick_id, "config": self.engine.config.diagnostic_summary()},
        )

    def _maybe_auto_resume(self) -> None:
        if not self.state.maybe_auto_resume():
            return

        self._persist_state()
        self.event_logger.write(EventType.RESUME, {})
        if self.on_auto_resume:
            try:
                self.on_auto_resume()
            except Exception:
                logger.exception("on_auto_resume hook failed")

    def apply_current_match_now(self) -> None:
        logger.info("Manual apply requested.")
        with self._state_lock:
            self.state.request_manual_apply()

    def _notify_tick_listeners(self, trace: TickTrace) -> None:
        for listener in list(self._tick_listeners):
            try:
                listener(trace)
            except Exception:
                logger.exception("tick listener failed")
