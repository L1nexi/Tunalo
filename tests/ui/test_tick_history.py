from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from core.models.context import Context, SunTimesData
from core.models.scene import Scenes
from core.models.scheduling import (
    Action,
    ActionResult,
    Decision,
    DecisionMode,
    DisturbanceEvaluation,
    ModeEvaluation,
    ScheduleResult,
    TimingEvaluation,
)
from core.models.selection import Selection
from core.models.trace import TickTrace
from core.state.tick_history import TickHistoryStore, TickHistoryWindow
from ui.tick_history_export import (
    TickHistoryJsonFormatter,
    export_tick_history,
    redact_tick_history_payload,
)


def test_tick_history_json_formatter_uses_tick_window_contract() -> None:
    content = TickHistoryJsonFormatter.format(TickHistoryWindow(live_tick_id=None, traces=()))

    assert json.loads(content) == {"liveTickId": None, "ticks": []}
    assert content.endswith("\n")


def test_tick_history_export_redacts_only_credentials_and_location() -> None:
    payload = {
        "apiKey": "secret",
        "location": {"name": "上海", "latitude": 31.2, "longitude": 121.5},
        "window": {"process": "code.exe", "title": "Private project"},
        "playlist": {"name": "Night"},
    }

    assert redact_tick_history_payload(payload) == {
        "apiKey": "[REDACTED]",
        "location": "[REDACTED]",
        "window": {"process": "code.exe", "title": "Private project"},
        "playlist": {"name": "Night"},
    }


def test_export_tick_history_writes_timestamped_json(tmp_path: Path) -> None:
    store = TickHistoryStore()
    store.update(
        TickTrace(
            tick_id=7,
            ts=1.0,
            paused=False,
            pause_until=0.0,
            schedule=ScheduleResult(
                context=Context(sun_times=SunTimesData(sunrise=1714800000, sunset=1714843200)),
                selection=Selection(probabilities={}, salience={}, reason="no_safe_scenes"),
                mode_evaluation=ModeEvaluation(mode=DecisionMode.NORMAL),
                decision=Decision(
                    action=Action.NOOP,
                    target=Scenes(),
                    timing=TimingEvaluation(
                        active_scenes=Scenes(),
                        distance=None,
                        reference_distance=0.25,
                        interval=None,
                        elapsed=0.0,
                        startup_remaining=0.0,
                    ),
                    disturbance=DisturbanceEvaluation(),
                ),
                action=ActionResult(),
            ),
        )
    )

    path = export_tick_history(
        store,
        str(tmp_path),
        now=datetime(2026, 9, 5, 1, 2, 3, 456789, tzinfo=UTC),
    )

    assert path == str(tmp_path / "tick-history-20260905T010203.456789Z.json")
    payload = json.loads((tmp_path / "tick-history-20260905T010203.456789Z.json").read_text(encoding="utf-8"))
    assert payload["liveTickId"] == 7
    assert payload["ticks"][0]["summary"]["tickId"] == 7
    assert payload["ticks"][0]["think"]["decision"]["mode"] == "normal"
    assert payload["ticks"][0]["sense"]["sunTimes"] == {"available": True, "sunrise": 1714800000, "sunset": 1714843200}
    assert payload["ticks"][0]["sense"]["weather"] == {"available": False, "type": None}
