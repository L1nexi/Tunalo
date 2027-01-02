from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from configurations.runtime_models import SchedulerConfig
from core.evaluators import ActivityEvaluator, Evaluator, SeasonEvaluator, TimeEvaluator, WeatherEvaluator
from core.models.scene import SceneBinding
from core.models.scheduling import ScheduleResult
from core.models.selection import Dimension
from core.runtime.actuator import Actuator
from core.runtime.context_manager import ContextManager
from core.runtime.controller import Controller
from core.runtime.deduce_mode import deduce_mode
from core.runtime.executor import WEExecutor
from core.runtime.selector import Selector
from core.runtime.we_config import WEConfigProber
from core.sensors import (
    CpuSensor,
    FullscreenSensor,
    IdleSensor,
    Sensor,
    SunTimesSensor,
    TimeSensor,
    WeatherSensor,
    WindowSensor,
)

logger = logging.getLogger("Tunalo.Runtime")


@dataclass(frozen=True)
class EngineReplacement:
    executor: WEExecutor
    context_manager: ContextManager
    selector: Selector
    actuator: Actuator
    controller: Controller
    config: SchedulerConfig
    we_config_prober: WEConfigProber


class Engine:
    """Config-bound runtime for sensing, matching, probing, and acting."""

    def __init__(self, replacement: EngineReplacement) -> None:
        self.install_replacement(replacement)

    @classmethod
    def from_config(cls, config: SchedulerConfig) -> Engine:
        """Build and install a complete runtime from a verified config."""

        engine = cls(cls._build_components(config))
        logger.info("Built runtime with %d scenes.", len(config.scenes))
        return engine

    def prepare_replacement(self, config: SchedulerConfig) -> EngineReplacement:
        """Build a replacement and import state without changing this engine.

        Raises:
            RuntimeError: If a runtime component rejects the imported state.
        """

        context_state = self.context_manager.export_state()
        selector_state = self.selector.export_state()
        controller_state = self.controller.export_state()
        prepared = self._build_components(config)
        prepared.context_manager.import_state(context_state)
        prepared.selector.import_state(selector_state)
        prepared.controller.import_state(controller_state)
        return prepared

    def install_replacement(self, replacement: EngineReplacement) -> None:
        """Install a prepared replacement at the caller's safe boundary."""

        self.executor = replacement.executor
        self.context_manager = replacement.context_manager
        self.selector = replacement.selector
        self.actuator = replacement.actuator
        self.controller = replacement.controller
        self.we_config_prober = replacement.we_config_prober
        self.config = replacement.config

    def export_persisted_state(self) -> dict[str, Any]:
        weather = self.selector.export_state().get(Dimension.WEATHER.value, {})
        return {"weather": weather} if weather else {}

    def import_persisted_state(self, state: Mapping[str, Any]) -> None:
        weather = state.get("weather")
        if isinstance(weather, dict):
            self.selector.import_state({Dimension.WEATHER.value: weather})

    def schedule(
        self,
        paused: bool,
        manual_requested: bool,
    ) -> ScheduleResult:
        context = self.context_manager.sense()
        selection = self.selector.select(context)
        mode_evaluation = deduce_mode(
            factual=self.we_config_prober.probe_playlist(),
            paused=paused,
            manual_requested=manual_requested,
        )
        decision = self.controller.decide_action(mode_evaluation.mode, context, selection)
        action = self.actuator.act(decision)
        if action.executed:
            self.controller.notify_executed(decision)
        return ScheduleResult(
            context=context,
            selection=selection,
            mode_evaluation=mode_evaluation,
            decision=decision,
            action=action,
        )

    def ensure_we_alive(self, paused: bool = False) -> None:
        if paused:
            return
        self.executor.keep_alive()

    @staticmethod
    def _build_components(config: SchedulerConfig) -> EngineReplacement:
        executor = WEExecutor(config.wallpaper_engine_path)

        context_manager = ContextManager()
        sensors: list[Sensor] = [
            WindowSensor(),
            IdleSensor(),
            CpuSensor(window=config.disturbance.cpu_sample_window),
            TimeSensor(),
        ]
        if config.disturbance.pause_on_fullscreen:
            sensors.append(FullscreenSensor())
        weather_cfg = config.evaluators.weather
        if weather_cfg.lat is not None and weather_cfg.lon is not None:
            sensors.append(WeatherSensor(weather_cfg))
            sensors.append(SunTimesSensor(weather_cfg.lat, weather_cfg.lon))
        for sensor in sensors:
            context_manager.register_sensor(sensor)

        evaluators: list[Evaluator] = [
            ActivityEvaluator(config.evaluators.activity),
            TimeEvaluator(config.evaluators.time),
            SeasonEvaluator(config.evaluators.season),
            WeatherEvaluator(),
        ]

        scene_situations = {scene_id: scene.situation for scene_id, scene in config.scenes.items()}
        evergreen_shares = {evergreen_id: entry.share for evergreen_id, entry in config.evergreen.items()}
        selector = Selector(scene_situations, evaluators, config.matching, evergreen_shares)
        controller = Controller(config.timing, config.disturbance, scene_situations)
        scene_bindings = {
            **{scene_id: SceneBinding(playlist=scene.playlist) for scene_id, scene in config.scenes.items()},
            **{evergreen_id: SceneBinding(playlist=entry.playlist) for evergreen_id, entry in config.evergreen.items()},
        }
        actuator = Actuator(executor, scene_bindings)

        return EngineReplacement(
            executor=executor,
            context_manager=context_manager,
            selector=selector,
            actuator=actuator,
            controller=controller,
            config=config,
            we_config_prober=WEConfigProber(config.wallpaper_engine_path),
        )
