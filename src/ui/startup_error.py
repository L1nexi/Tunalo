from __future__ import annotations

from configurations.profile_store import UnsupportedProfileVersion
from ui.i18n import Translator


def format_startup_error(error: Exception, translator: Translator) -> str:
    """Return the user-facing startup failure message."""
    detail = str(error)
    if isinstance(error, UnsupportedProfileVersion):
        detail = translator.t(
            "startup_profile_version_error",
            version=error.version,
            supported_version=error.supported_version,
            path=error.path,
        )
    return translator.t("startup_error_body", detail=detail)
