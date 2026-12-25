from __future__ import annotations

import logging
import os
import subprocess

from core.models.scheduling import CommandResult

logger = logging.getLogger("Tunalo.Executor")

WE_CONTROL_TIMEOUT_SECONDS = 3.0
KEEP_ALIVE_INTERVAL = 5
_WINDOWS_SHUTDOWN_EXIT_CODES = frozenset({0xC000026B, 0x40010004})


class WEExecutor:
    def __init__(self, we_path: str):
        """Create an executor for the given Wallpaper Engine executable.

        Raises:
            ValueError: If *we_path* is empty or does not point to an existing file.
        """
        if not we_path or not os.path.isfile(we_path):
            raise ValueError("WEExecutor requires a resolved Wallpaper Engine executable path")
        self.we_path = we_path
        self._keep_alive_tick = 0

    def keep_alive(self) -> None:
        self._keep_alive_tick += 1
        if self._keep_alive_tick % KEEP_ALIVE_INTERVAL != 0:
            return
        self._run_command(["getWallpaper"])

    def _run_command(self, args: list[str]) -> CommandResult:
        """-control 参数默认会先拉起 WE，随后执行命令。
        拉起时间小于 0.5s，这使得我们在除了在 WE 安全恢复后弹窗以外的场景无需做复杂的 WE 保活

        使用 Popen + wait(timeout) 而非 subprocess.run(timeout)，避免超时时 kill 子进程。
        当 WE 处于安全启动弹窗时 -control 命令会挂起，如果 kill 子进程会把 WE 本身也杀掉，
        导致 keep_alive 反复拉起又杀死 WE 的循环。
        """
        cmd = [self.we_path, "-control"] + args
        try:
            startupinfo = None
            if os.name == "nt":
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW

            proc = subprocess.Popen(
                cmd,
                startupinfo=startupinfo,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            try:
                proc.wait(timeout=WE_CONTROL_TIMEOUT_SECONDS)
            except subprocess.TimeoutExpired:
                logger.warning(
                    "WE control command timed out after %.1fs: %s",
                    WE_CONTROL_TIMEOUT_SECONDS,
                    args,
                )
                return CommandResult(ok=False, error="timeout")

            if proc.returncode != 0:
                if proc.returncode == 5:
                    logger.warning(
                        f"WE Error 5, cannot find selected playlist '{args[-1]}'. \
                            Check playlist spelling and try renaming playlist to English. Command: {args}"
                    )
                    return CommandResult(ok=False, error="playlist_not_found")
                if proc.returncode in _WINDOWS_SHUTDOWN_EXIT_CODES:
                    logger.warning(
                        "WE command aborted during Windows logoff/shutdown: return code %d, args: %s",
                        proc.returncode,
                        args,
                    )
                    return CommandResult(ok=False, error="os_shutdown")
                logger.error(f"Error executing command: return code {proc.returncode}, args: {args}")
                return CommandResult(ok=False, error=f"exit_code:{proc.returncode}")

            logger.debug(f"Executed: {' '.join(cmd)}")
            return CommandResult(ok=True)
        except Exception as e:
            logger.error(f"Unexpected error executing command: {e}")
            return CommandResult(ok=False, error=f"exception:{type(e).__name__}")

    def open_playlist(self, playlist_name: str) -> CommandResult:
        return self._run_command(["openPlaylist", "-playlist", playlist_name])
