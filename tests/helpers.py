from __future__ import annotations

import getpass
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Literal

from core.models.context import Context, SunTimesData, WeatherData, WindowData
from core.models.scene import Scenes
from core.models.scheduling import (
    Action,
    ActionResult,
    Decision,
    DecisionMode,
    DisturbanceEvaluation,
    FactualPlaylistState,
    FactualPlaylistStatus,
    ModeEvaluation,
    ScheduleResult,
    TimingEvaluation,
)
from core.models.selection import Cue, Dimension, DimensionEvaluation, Selection
from core.models.trace import TickTrace


def make_we_dir(
    tmp_path: Path,
    playlists: Sequence[tuple[str, Sequence[str]]] = (("WORK", ("item-1",)),),
    *,
    username: str | None = None,
) -> Path:
    """Create a fake Wallpaper Engine directory with executable and config.json."""
    executable = tmp_path / "wallpaper64.exe"
    executable.touch()
    owner = username if username is not None else getpass.getuser()
    config = {
        owner: {
            "general": {
                "playlists": [{"name": name, "items": list(items)} for name, items in playlists],
            }
        }
    }
    (tmp_path / "config.json").write_text(json.dumps(config), encoding="utf-8")
    return executable


def make_tick_trace(
    *,
    tick_id: int = 1,
    ts: float = 1000.0,
    paused: bool = False,
    pause_until: float = 0.0,
    window: WindowData | None = None,
    idle: float = 0.0,
    cpu: float = 0.0,
    fullscreen: bool = False,
    weather: WeatherData | None = None,
    sun_times: SunTimesData | None = None,
    evaluations: dict[Dimension, DimensionEvaluation] | None = None,
    probabilities: dict[str, float] | None = None,
    dimension_budgets: dict[Dimension, float] | None = None,
    evergreen_budget: float = 0.0,
    excluded_scenes: dict[str, frozenset[Cue]] | None = None,
    scene_compat: dict[str, float] | None = None,
    reason: Literal["cascade", "fallback", "no_safe_scenes", "evergreen_only"] = "cascade",
    mode: DecisionMode = DecisionMode.NORMAL,
    factual_playlist: FactualPlaylistState | None = None,
    action: Action = Action.NOOP,
    target: Scenes | None = None,
    active_scenes: Scenes | None = None,
    distance: float | None = None,
    reference_distance: float = 0.0,
    interval: float | None = 600.0,
    elapsed: float = 0.0,
    startup_remaining: float = 0.0,
    disturbance: DisturbanceEvaluation | None = None,
    action_result: ActionResult | None = None,
) -> TickTrace:
    """Build a valid TickTrace with sensible defaults and targeted overrides."""
    probs = probabilities if probabilities is not None else {}
    context = Context(
        window=window if window is not None else WindowData(),
        idle=idle,
        cpu=cpu,
        fullscreen=fullscreen,
        weather=weather,
        sun_times=sun_times,
    )
    selection = Selection(
        probabilities=probs,
        evaluations=evaluations if evaluations is not None else {},
        reason=reason,
        dimension_budgets=dimension_budgets if dimension_budgets is not None else {},
        evergreen_budget=evergreen_budget,
        excluded_scenes=excluded_scenes if excluded_scenes is not None else {},
        scene_compat=scene_compat if scene_compat is not None else {},
    )
    mode_evaluation = ModeEvaluation(
        mode=mode,
        factual_playlist=factual_playlist if factual_playlist is not None else FactualPlaylistState(status=FactualPlaylistStatus.NO_PLAYLIST),
    )
    decision = Decision(
        action=action,
        target=target if target is not None else Scenes(),
        timing=TimingEvaluation(
            active_scenes=active_scenes if active_scenes is not None else Scenes(),
            distance=distance,
            reference_distance=reference_distance,
            interval=interval,
            elapsed=elapsed,
            startup_remaining=startup_remaining,
        ),
        disturbance=disturbance if disturbance is not None else DisturbanceEvaluation(),
        probabilities=dict(probs),
    )
    schedule = ScheduleResult(
        context=context,
        selection=selection,
        mode_evaluation=mode_evaluation,
        decision=decision,
        action=action_result if action_result is not None else ActionResult(),
    )
    return TickTrace(
        tick_id=tick_id,
        ts=ts,
        paused=paused,
        pause_until=pause_until,
        schedule=schedule,
    )
