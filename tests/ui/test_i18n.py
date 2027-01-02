from __future__ import annotations

import pytest

from configurations.profile_store import UnsupportedProfileVersion
from ui.i18n import Translator
from ui.startup_error import format_startup_error


def test_translator_switches_languages_ignores_none_and_rejects_invalid_inputs() -> None:
    tr = Translator("en")
    assert tr.lang == "en"
    assert tr.t("status_running") == "Status: Running"

    tr.set_language(None)
    assert tr.lang == "en"

    tr.set_language("zh")
    assert tr.lang == "zh"
    assert tr.t("status_running") == "调度状态: 运行中"

    with pytest.raises(ValueError, match="Unsupported language"):
        Translator("fr")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="Unsupported language"):
        tr.set_language("fr")
    with pytest.raises(ValueError, match="Invalid translation key"):
        tr.t("no_such_key")
    with pytest.raises(KeyError):
        tr.t("tray_active", wrong="x")


def test_format_startup_error_localizes_unsupported_profile_version() -> None:
    err = UnsupportedProfileVersion(r"C:\Tunalo\profile.json", 4)
    zh = format_startup_error(err, Translator("zh"))
    en = format_startup_error(err, Translator("en"))

    assert "4" in zh and "5" in zh and r"C:\Tunalo\profile.json" in zh
    assert "4" in en and "5" in en and r"C:\Tunalo\profile.json" in en
    assert "boom" in format_startup_error(RuntimeError("boom"), Translator("en"))
