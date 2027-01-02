from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from app.autostart import AutostartRegistration
from ui.appearance import AppearanceStore
from ui.i18n import Translator
from ui.webview import AppWindow, _forward_native_close, _WindowAPI, focus_process_window


def _make_api(tmp_path: Path, *, opened: list[str] | None = None, destroyed: list[bool] | None = None) -> _WindowAPI:
    return _WindowAPI(
        AppearanceStore(tmp_path / "appearance.json"),
        AutostartRegistration("dummy.exe", registry_path=r"Software\Tunalo.Tests.Unused"),
        open_url=(opened.append if opened is not None else lambda _url: None),
        destroy_window=(lambda: destroyed.append(True)) if destroyed is not None else None,
    )


@pytest.mark.parametrize("url", ["https://example.com/docs", "http://127.0.0.1:8080/health"])
def test_open_external_allows_absolute_http_and_https_urls(tmp_path: Path, url: str) -> None:
    opened: list[str] = []
    api = _make_api(tmp_path, opened=opened)

    api.open_external(url)

    assert opened == [url]


@pytest.mark.parametrize("url", ["file:///C:/Windows/win.ini", "javascript:alert(1)", "/relative/path", "https:///missing-host", ""])
def test_open_external_rejects_unsafe_or_relative_urls(tmp_path: Path, url: str) -> None:
    opened: list[str] = []
    api = _make_api(tmp_path, opened=opened)

    with pytest.raises(ValueError, match="HTTP"):
        api.open_external(url)
    assert opened == []


def test_forward_native_close_fails_open_vetoes_when_ready_and_allows_after_close(tmp_path: Path) -> None:
    scripts: list[str] = []
    destroyed: list[bool] = []

    class FakeWindow:
        def evaluate_js(self, script: str) -> None:
            scripts.append(script)

        def destroy(self) -> None:
            destroyed.append(True)

    api = _make_api(tmp_path, destroyed=destroyed)
    window: Any = FakeWindow()

    assert _forward_native_close(window, api, run_background=lambda fn: fn()) is True
    assert scripts == []

    api.page_ready()
    assert _forward_native_close(window, api, run_background=lambda fn: fn()) is False
    assert scripts == ["window.dispatchEvent(new CustomEvent('tunalo:native-close-request'))"]

    api.close()
    assert destroyed == [True]
    assert _forward_native_close(window, api, run_background=lambda fn: fn()) is True


def test_forward_native_close_destroys_window_when_js_forward_fails(tmp_path: Path) -> None:
    destroyed: list[bool] = []

    class BrokenWindow:
        def evaluate_js(self, _script: str) -> None:
            raise RuntimeError("webview disconnected")

        def destroy(self) -> None:
            destroyed.append(True)

    api = _make_api(tmp_path)
    api.page_ready()

    assert _forward_native_close(BrokenWindow(), api, run_background=lambda fn: fn()) is False  # type: ignore[arg-type]
    assert destroyed == [True]
    assert _forward_native_close(BrokenWindow(), api, run_background=lambda fn: fn()) is True  # type: ignore[arg-type]


def test_app_window_builds_localized_title_and_onboarding_url(tmp_path: Path) -> None:
    autostart = AutostartRegistration("dummy.exe", registry_path=r"Software\Tunalo.Tests.Unused")
    zh = AppWindow(38417, "zh", autostart=autostart, path="/setup/", appearance=AppearanceStore(tmp_path / "a.json"), onboarding=True)
    en = AppWindow(38417, "en", autostart=autostart, path="/", appearance=AppearanceStore(tmp_path / "b.json"), onboarding=False)

    assert zh.url == "http://127.0.0.1:38417/setup/?locale=zh&onboarding=1"
    assert zh.title == Translator("zh").t("setup_title")
    assert en.url == "http://127.0.0.1:38417/?locale=en"
    assert en.title == Translator("en").t("setup_title")


def test_focus_process_window_edge_cases() -> None:
    class FakeUser32:
        def __init__(self, windows: list[tuple[int, int, bool]]) -> None:
            self._windows = windows
            self.focused: list[int] = []

        def EnumWindows(self, callback, _param) -> None:
            for hwnd, _pid, _visible in self._windows:
                if not callback(hwnd, 0):
                    return

        def GetWindowThreadProcessId(self, hwnd: int, owner_process) -> None:
            for win_hwnd, pid, _visible in self._windows:
                if win_hwnd == hwnd:
                    owner_process._obj.value = pid

        def IsWindowVisible(self, hwnd: int) -> bool:
            return any(visible for win_hwnd, _pid, visible in self._windows if win_hwnd == hwnd)

        def IsIconic(self, _hwnd: int) -> bool:
            return False

        def SetForegroundWindow(self, hwnd: int) -> bool:
            self.focused.append(hwnd)
            return True

    assert focus_process_window(10, platform="linux", child_pids_provider=lambda _pid: [], user32=FakeUser32([])) is False
    assert focus_process_window(10, platform="win32", child_pids_provider=lambda _pid: [], user32=FakeUser32([(1, 10, False)])) is False
    assert focus_process_window(10, platform="win32", child_pids_provider=lambda _pid: [], user32=FakeUser32([(1, 99, True)])) is False
