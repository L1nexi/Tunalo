from __future__ import annotations

import io
from pathlib import Path

from core.runtime.config_store import ConfigStore
from server.app import build_api_app


def _get(app, path: str) -> tuple[str, dict[str, str], bytes]:
    env = {
        "REQUEST_METHOD": "GET",
        "PATH_INFO": path,
        "QUERY_STRING": "",
        "SERVER_NAME": "localhost",
        "SERVER_PORT": "8080",
        "wsgi.url_scheme": "http",
        "wsgi.input": io.BytesIO(b""),
        "wsgi.errors": io.StringIO(),
    }
    captured: dict[str, object] = {}

    def start_response(status: str, headers: list[tuple[str, str]], exc_info=None) -> None:
        captured["status"] = status
        captured["headers"] = {k.lower(): v for k, v in headers}

    body = b"".join(app(env, start_response))
    return str(captured.get("status", "")), dict(captured.get("headers", {})), body


def _make_spa_app(tmp_path: Path):
    dist = tmp_path / "dist"
    assets = dist / "assets"
    assets.mkdir(parents=True)
    (dist / "index.html").write_text("<html>SPA</html>", encoding="utf-8")
    (assets / "app.js").write_text("console.log('ok')", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("TOP SECRET", encoding="utf-8")
    return build_api_app(ConfigStore(str(tmp_path / "profile")), static_root=str(dist))


def test_spa_serves_existing_asset_and_falls_back_to_index(tmp_path: Path) -> None:
    app = _make_spa_app(tmp_path)

    status, _, body = _get(app, "/assets/app.js")
    assert status.startswith("200")
    assert b"console.log('ok')" in body

    status, _, body = _get(app, "/some/client/route")
    assert status.startswith("200")
    assert b"<html>SPA</html>" in body


def test_spa_redirects_setup_and_serves_setup_fallback(tmp_path: Path) -> None:
    app = _make_spa_app(tmp_path)

    status, headers, _ = _get(app, "/setup")
    assert status.startswith("302") or status.startswith("303")
    assert headers["location"].endswith("/setup/")

    status, _, body = _get(app, "/setup/step-1")
    assert status.startswith("200")
    assert b"<html>SPA</html>" in body


def test_spa_blocks_path_traversal(tmp_path: Path) -> None:
    app = _make_spa_app(tmp_path)

    for traversal_path in ("/../secret.txt", "/setup/../../secret.txt"):
        status, _, body = _get(app, traversal_path)
        assert status.startswith("403"), f"expected 403 for {traversal_path}, got {status}"
        assert b"TOP SECRET" not in body
