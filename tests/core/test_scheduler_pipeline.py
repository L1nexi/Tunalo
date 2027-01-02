from __future__ import annotations

from pathlib import Path

import pytest

from core.state.persisted import PersistedState, PersistedStateStore
from core.state.scheduler import SchedulerState


def test_manual_apply_request_is_consumed_once() -> None:
    s = SchedulerState()
    s.request_manual_apply()
    assert s.consume_manual_apply_request() is True
    assert s.consume_manual_apply_request() is False


@pytest.mark.parametrize("seconds, expected_remaining", [(None, None), (60, 60.0)])
def test_paused_state_survives_reload(seconds: int | None, expected_remaining: float | None) -> None:
    now = [1000.0]
    state = SchedulerState(clock=lambda: now[0])
    state.pause(seconds)

    persisted = PersistedState(paused=state.paused, pause_until=state.pause_until)
    restored = SchedulerState(clock=lambda: now[0])
    restored.restore_persisted_state(persisted)
    assert restored.paused
    assert restored.get_pause_remaining() == expected_remaining


@pytest.mark.parametrize("automatic", [False, True])
def test_resumed_state_survives_reload(automatic: bool) -> None:
    now = [1000.0]
    state = SchedulerState(clock=lambda: now[0])
    state.pause(60)

    if automatic:
        now[0] = 1061.0
        assert state.maybe_auto_resume()
    else:
        assert state.resume()

    assert not state.resume()
    restored = SchedulerState(clock=lambda: now[0])
    restored.restore_persisted_state(PersistedState(paused=state.paused, pause_until=state.pause_until))
    assert not restored.paused


def test_restore_expired_timed_pause_starts_running() -> None:
    state = SchedulerState(clock=lambda: 2000.0)
    state.restore_persisted_state(PersistedState(paused=True, pause_until=1500.0))
    assert not state.paused
    assert state.pause_until == 0.0


def test_persisted_state_store_round_trip_and_missing_default(tmp_path: Path) -> None:
    store = PersistedStateStore(tmp_path / "nested" / "state.json")
    assert store.load() == PersistedState()

    expected = PersistedState(paused=True, pause_until=1234.5, engine={"weather": {"fresh_since": 100.0}})
    store.save(expected)
    assert store.load() == expected


@pytest.mark.parametrize("content", ["{not valid json", '{"paused": "not-a-bool"}'])
def test_persisted_state_store_falls_back_to_default_on_corrupt_file(tmp_path: Path, caplog: pytest.LogCaptureFixture, content: str) -> None:
    path = tmp_path / "state.json"
    path.write_text(content, encoding="utf-8")
    store = PersistedStateStore(path)

    loaded = store.load()

    assert loaded == PersistedState()
    assert any("Invalid state.json" in record.getMessage() for record in caplog.records)


def test_persisted_state_store_logs_warning_when_save_fails(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    blocker = tmp_path / "state.json"
    blocker.mkdir()
    store = PersistedStateStore(blocker)

    store.save(PersistedState(paused=True))

    assert any("Failed to write state.json" in record.getMessage() for record in caplog.records)
