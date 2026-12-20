"""HTTP server for the mymachealth unified dashboard."""

from __future__ import annotations

import json
import mimetypes
import os
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .telemetry import (
    ALLOWED_APPS,
    find_app_path,
    get_battery_metrics,
    get_disk_metrics,
    get_installed_apps,
    get_startup_items,
    get_system_metrics,
    run_cmd,
    run_disk_speed_test,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"


class DashboardHandler(BaseHTTPRequestHandler):
    """Serves the dashboard static assets and JSON telemetry endpoints."""

    server_version = "mymachealth/0.1.0"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        if length > 64 * 1024:
            raise ValueError("Request body too large")
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw) if raw else {}

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/api/overview":
            payload = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "apps": get_installed_apps(),
                "system": get_system_metrics(),
                "battery": get_battery_metrics(),
                "disks": get_disk_metrics(),
            }
            return self._send_json(HTTPStatus.OK, payload)

        if parsed.path == "/api/startup":
            return self._send_json(HTTPStatus.OK, get_startup_items())

        req_path = "/index.html" if parsed.path == "/" else parsed.path
        target = (STATIC_DIR / req_path.lstrip("/")).resolve()
        if not str(target).startswith(str(STATIC_DIR)) or not target.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "Not found")
            return

        mime, _ = mimetypes.guess_type(str(target))
        content = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{mime or 'application/octet-stream'}; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        try:
            if parsed.path == "/api/speedtest":
                return self._send_json(HTTPStatus.OK, run_disk_speed_test())

            body = self._read_json_body()

            if parsed.path == "/api/startup/reveal":
                item_path = Path(body.get("itemPath", "")).resolve()
                allowed_roots = [
                    (Path.home() / "Library" / "LaunchAgents").resolve(),
                    Path("/Library/LaunchAgents").resolve(),
                    Path("/Library/LaunchDaemons").resolve(),
                ]
                if not any(root in item_path.parents for root in allowed_roots) or not item_path.exists():
                    return self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid startup item path"})
                run_cmd(["open", "-R", str(item_path)])
                return self._send_json(HTTPStatus.OK, {"ok": True})

            if parsed.path == "/api/startup/toggle":
                item_path = Path(body.get("itemPath", "")).resolve()
                user_agents = (Path.home() / "Library" / "LaunchAgents").resolve()
                if user_agents not in item_path.parents or not item_path.exists():
                    return self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"error": "Only user LaunchAgents can be toggled safely."},
                    )
                if item_path.name.endswith(".plist"):
                    run_cmd(["launchctl", "unload", str(item_path)])
                    os.rename(item_path, f"{item_path}.disabled")
                    return self._send_json(HTTPStatus.OK, {"ok": True, "enabled": False})
                if item_path.name.endswith(".plist.disabled"):
                    enabled_path = str(item_path)[: -len(".disabled")]
                    os.rename(item_path, enabled_path)
                    run_cmd(["launchctl", "load", enabled_path])
                    return self._send_json(HTTPStatus.OK, {"ok": True, "enabled": True})
                return self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Unsupported file type"})

            if parsed.path == "/api/launch":
                app_key = body.get("app")
                if app_key == "startup-manager":
                    run_cmd(["open", "x-apple.systempreferences:com.apple.LoginItems-Settings.extension"])
                    return self._send_json(
                        HTTPStatus.OK,
                        {"ok": True, "launched": "System Settings Login Items"},
                    )
                info = ALLOWED_APPS.get(str(app_key))
                if not info:
                    return self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Unknown app key"})
                app_path = find_app_path(info["bundle"])
                if not app_path:
                    if app_key == "blackmagic":
                        run_cmd(["open", "macappstore://apps.apple.com/app/id425264550"])
                        return self._send_json(HTTPStatus.OK, {"ok": True, "openedStore": True})
                    return self._send_json(HTTPStatus.NOT_FOUND, {"error": f"{info['name']} is not installed"})
                run_cmd(["open", "-a", app_path])
                return self._send_json(HTTPStatus.OK, {"ok": True, "launched": info["name"]})

            self.send_error(HTTPStatus.NOT_FOUND, "Not found")
        except Exception as exc:
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})


def serve(host: str = "127.0.0.1", port: int = 4310) -> ThreadingHTTPServer:
    """Create and return the configured ThreadingHTTPServer."""
    return ThreadingHTTPServer((host, port), DashboardHandler)
