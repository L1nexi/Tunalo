from __future__ import annotations

import logging
import subprocess
from functools import partial
from pathlib import Path
from typing import NoReturn

import pytest

from core.models.scheduling import CommandResult
from core.runtime.executor import WEExecutor


class ExitedProcess:
    def __init__(self, args: list[str], *, returncode: int, **options: object) -> None:
        self.returncode = returncode

    def wait(self, timeout: float) -> int:
        return self.returncode


class HungProcess:
    def __init__(self, args: list[str], **options: object) -> None:
        self.args = args

    def wait(self, timeout: float) -> int:
        raise subprocess.TimeoutExpired(self.args, timeout)


def unreachable_wallpaper_engine(args: list[str], **options: object) -> NoReturn:
    raise OSError(f"[WinError 2] The system cannot find the file specified: {args[0]}")


@pytest.fixture
def executor(tmp_path: Path) -> WEExecutor:
    executable = tmp_path / "wallpaper64.exe"
    executable.touch()
    return WEExecutor(str(executable))


@pytest.mark.parametrize(
    "returncode, expected",
    [
        (0, CommandResult(ok=True)),
        (5, CommandResult(ok=False, error="playlist_not_found")),
        (1, CommandResult(ok=False, error="exit_code:1")),
    ],
)
def test_open_playlist_reports_whether_wallpaper_engine_accepted_the_playlist(
    executor: WEExecutor, monkeypatch: pytest.MonkeyPatch, returncode: int, expected: CommandResult
) -> None:
    monkeypatch.setattr("core.runtime.executor.subprocess.Popen", partial(ExitedProcess, returncode=returncode))

    assert executor.open_playlist("Focus") == expected


def test_open_playlist_reports_a_playlist_that_never_started_as_a_timeout(executor: WEExecutor, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("core.runtime.executor.subprocess.Popen", HungProcess)

    assert executor.open_playlist("Focus") == CommandResult(ok=False, error="timeout")


def test_open_playlist_reports_a_command_that_cannot_start_by_its_exception_type(executor: WEExecutor, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("core.runtime.executor.subprocess.Popen", unreachable_wallpaper_engine)

    assert executor.open_playlist("Focus") == CommandResult(ok=False, error="exception:OSError")


@pytest.mark.parametrize("returncode", [0xC000026B, 0x40010004])
def test_open_playlist_downgrades_windows_shutdown_exit_codes_to_warning(
    executor: WEExecutor,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    returncode: int,
) -> None:
    caplog.set_level(logging.WARNING, logger="Tunalo.Executor")
    monkeypatch.setattr("core.runtime.executor.subprocess.Popen", partial(ExitedProcess, returncode=returncode))

    assert executor.open_playlist("Focus") == CommandResult(ok=False, error="os_shutdown")
    records = [record for record in caplog.records if record.name == "Tunalo.Executor"]
    assert records
    assert all(record.levelno == logging.WARNING for record in records)


def test_executor_rejects_empty_path() -> None:
    with pytest.raises(ValueError):
        WEExecutor("")


def test_keep_alive_pings_wallpaper_engine_every_fifth_call(executor: WEExecutor, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[str]] = []

    class RecordingProcess:
        def __init__(self, args: list[str], **options: object) -> None:
            calls.append(list(args))

        def wait(self, timeout: float) -> int:
            return 0

    monkeypatch.setattr("core.runtime.executor.subprocess.Popen", RecordingProcess)

    for _ in range(4):
        executor.keep_alive()
    assert calls == []

    executor.keep_alive()
    assert len(calls) == 1
    assert calls[0][-1] == "getWallpaper"
