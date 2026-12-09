"""Shared fixtures: every test gets its own data folder; a fake GitHub server runs on this computer."""
import hashlib
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import i18n  # noqa: E402


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("PPIFB_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("PPIFB_EXPORT_DIR", str(tmp_path / "exports"))
    monkeypatch.delenv("PPIFB_INSTALLED", raising=False)
    monkeypatch.delenv("PPIFB_UPDATE_API", raising=False)
    i18n.set_language("en")
    yield
    i18n.set_language("en")


class FakeGitHub:
    """Serves what api.github.com and the release download would, on 127.0.0.1."""

    def __init__(self):
        self.routes = {}
        self.hits = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                outer.hits.append(self.path)
                route = outer.routes.get(self.path)
                if route is None:
                    self.send_response(404)
                    self.end_headers()
                    return
                status, headers, body = route
                self.send_response(status)
                for k, v in headers.items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(body)

            do_HEAD = do_GET

        self.server = ThreadingHTTPServer(("0.0.0.0", 0), Handler)
        self.port = self.server.server_address[1]
        self.base = f"http://127.0.0.1:{self.port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def add(self, path, body, status=200, headers=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
            headers = {"Content-Type": "application/json", **(headers or {})}
        self.routes[path] = (status, headers or {}, body)

    def release(self, tag="v1.1.0", data=b"installer-bytes" * 1000, name=None, sidecar=True, digest=False,
                prerelease=False, repo="o/r", size=None, notes="Fixes and news"):
        name = name or f"PPI-FireBot_Setup_{tag.lstrip('v')}.exe"
        sha = hashlib.sha256(data).hexdigest()
        asset = {"name": name, "browser_download_url": f"{self.base}/dl/{name}", "size": len(data) if size is None else size}
        assets = [asset]
        if digest:
            asset["digest"] = "sha256:" + sha
        self.add(f"/dl/{name}", data)
        if sidecar:
            assets.append({"name": name + ".sha256", "browser_download_url": f"{self.base}/dl/{name}.sha256", "size": 90})
            self.add(f"/dl/{name}.sha256", f"{sha}  {name}\n".encode())
        self.add(f"/repos/{repo}/releases/latest", {
            "tag_name": tag, "html_url": f"https://github.com/{repo}/releases/tag/{tag}", "body": notes,
            "draft": False, "prerelease": prerelease, "assets": assets})
        return sha, name


@pytest.fixture
def github(monkeypatch):
    server = FakeGitHub()
    monkeypatch.setenv("PPIFB_UPDATE_API", server.base)
    yield server
    server.server.shutdown()
    server.server.server_close()
