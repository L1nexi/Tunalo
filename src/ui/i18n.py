from __future__ import annotations

import locale
import logging
import os
from typing import Any, Literal

logger = logging.getLogger("Tunalo.I18n")

type Language = Literal["zh", "en"]
type Lang = Language

_ZH: dict[str, str] = {
    "status_running": "调度状态: 运行中",
    "status_paused": "调度状态: 已暂停",
    "status_paused_remaining": "调度状态: 已暂停 (剩余 {remaining})",
    "tray_active": "当前活跃: {scene}",
    "tray_match": "当前匹配: {scene}",
    "tray_outside_configured_scenes": "不在已配置场景中",
    "tray_no_schedulable_target": "无可调度目标",
    "tray_apply_match": "应用当前匹配",
    "scene_removed": "已移除的场景",
    "weather_update_overdue": "自上次成功获取天气信息已经过了 {hours} 小时。可能是网络或者代理问题？",
    "resume": "恢复",
    "pause": "暂停...",
    "pause_indefinitely": "保持暂停",
    "pause_30m": "30 分钟",
    "pause_2h": "2 小时",
    "pause_12h": "12 小时",
    "pause_24h": "24 小时",
    "pause_48h": "48 小时",
    "pause_1w": "1 周",
    "pause_custom": "自定义...",
    "open_logs": "打开日志",
    "about": "关于",
    "about_title": "关于 Tunalo",
    "about_body": "Tunalo\n版本：{version}",
    "exit": "退出",
    "dialog_title": "自定义暂停时长",
    "days": "天:",
    "hours": "小时:",
    "minutes": "分钟:",
    "ok": "确定",
    "cancel": "取消",
    "startup_error_title": "启动失败",
    "startup_error_body": "调度器启动失败。\n\n{detail}\n\n请查看日志获取详情。",
    "startup_profile_version_error": ("配置文件版本不兼容。\n\n当前配置版本：{version} ，可用版本： {supported_version} 。\n\n配置文件：{path}"),
    "setup_title": "Tunalo 设置",
    "settings_show": "设置",
    "schedule_history_export": "导出近期调度记录",
    "schedule_history_privacy_title": "导出近期调度记录",
    "schedule_history_privacy_body": "近期调度记录已导出至：\n{path}\n\n导出文件包含前台窗口标题与进程名，对外分享前请注意隐私。",
}

_EN: dict[str, str] = {
    "status_running": "Status: Running",
    "status_paused": "Status: Paused",
    "status_paused_remaining": "Status: Paused ({remaining} left)",
    "tray_active": "Active: {scene}",
    "tray_match": "Match: {scene}",
    "tray_outside_configured_scenes": "Outside configured scenes",
    "tray_no_schedulable_target": "No schedulable target found",
    "tray_apply_match": "Apply Current Match",
    "scene_removed": "Removed scene",
    "weather_update_overdue": (
        "It has been {hours} hours since weather information was last retrieved successfully. Could it be a network or proxy issue?"
    ),
    "resume": "Resume",
    "pause": "Pause...",
    "pause_indefinitely": "Indefinitely",
    "pause_30m": "30 Minutes",
    "pause_2h": "2 Hours",
    "pause_12h": "12 Hours",
    "pause_24h": "24 Hours",
    "pause_48h": "48 Hours",
    "pause_1w": "1 Week",
    "pause_custom": "Custom...",
    "open_logs": "Open Logs",
    "about": "About",
    "about_title": "About Tunalo",
    "about_body": "Tunalo\nVersion: {version}",
    "exit": "Exit",
    "dialog_title": "Custom Pause Duration",
    "days": "Days:",
    "hours": "Hours:",
    "minutes": "Minutes:",
    "ok": "OK",
    "cancel": "Cancel",
    "startup_error_title": "Startup Failed",
    "startup_error_body": "Scheduler failed to start.\n\n{detail}\n\nCheck the log for details.",
    "startup_profile_version_error": (
        "The configuration file version is incompatible.\n\n"
        "Current version: {version}; supported version: {supported_version}.\n\n"
        "Configuration file: {path}"
    ),
    "setup_title": "Tunalo Setup",
    "settings_show": "Settings",
    "schedule_history_export": "Export recent schedule history",
    "schedule_history_privacy_title": "Export Recent Schedule History",
    "schedule_history_privacy_body": (
        "Recent schedule history has been exported to:\n{path}\n\n"
        "This file contains foreground window titles and process names. Please review before sharing."
    ),
}

_TRANSLATIONS: dict[Lang, dict[str, str]] = {
    "zh": _ZH,
    "en": _EN,
}


def detect_system_language() -> Language:
    """Detect the preferred UI language from environment variables or OS locale."""
    for var in ("LANGUAGE", "LANG", "LC_ALL", "LC_MESSAGES"):
        val = os.environ.get(var, "")
        if val:
            return "zh" if val.startswith("zh") else "en"

    try:
        locale.setlocale(locale.LC_ALL, "")
        loc, _ = locale.getlocale()
    except Exception:
        return "en"

    return "zh" if loc and (loc.startswith("zh") or "chinese" in loc.lower()) else "en"


def _validate_translations() -> None:
    en_keys = set(_EN)
    zh_keys = set(_ZH)

    missing_in_zh = en_keys - zh_keys
    extra_in_zh = zh_keys - en_keys

    if missing_in_zh:
        raise ValueError(f"Missing zh translations: {sorted(missing_in_zh)}")

    if extra_in_zh:
        raise ValueError(f"Extra zh translations: {sorted(extra_in_zh)}")


_validate_translations()

_VALID_LANGS: frozenset[str] = frozenset(_TRANSLATIONS)


class Translator:
    """Stateful localized string lookup scoped to an explicit language instance."""

    def __init__(self, lang: Language = "en") -> None:
        """Initialize the translator for ``lang``.

        Raises:
            ValueError: If ``lang`` is not a supported language code.
        """
        if lang not in _VALID_LANGS:
            raise ValueError(f"Unsupported language {lang!r}; expected one of {sorted(_VALID_LANGS)}")
        self._lang: Language = lang

    @classmethod
    def from_system(cls) -> Translator:
        return cls(detect_system_language())

    @property
    def lang(self) -> Language:
        return self._lang

    def set_language(self, lang: str | None) -> None:
        """Override the translator language; ``None`` leaves it unchanged.

        Raises:
            ValueError: If a non-null ``lang`` is not supported.
        """
        if lang is None:
            return
        if lang not in _VALID_LANGS:
            raise ValueError(f"Unsupported language {lang!r}; expected one of {sorted(_VALID_LANGS)}")
        self._lang = lang  # type: ignore[assignment]
        logger.info("Language overridden to: %s", lang)

    def t(self, key: str, **kwargs: Any) -> str:
        """Return the translated text for ``key``.

        Raises:
            ValueError: If ``key`` does not exist in the translation table.
            KeyError: If a required format placeholder is missing.
        """
        text = _TRANSLATIONS[self._lang].get(key)
        if text is None:
            logger.error("Invalid translation key : %s", key)
            raise ValueError(f"Invalid translation key {key}")

        if kwargs:
            try:
                text = text.format(**kwargs)
            except KeyError:
                logger.error("Fail to format translation key: %s", text)
                raise

        return text
