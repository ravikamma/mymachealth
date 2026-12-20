"""CLI entry point for mymachealth."""

from __future__ import annotations

import argparse
import json
import os
import ssl
import threading
import time
import urllib.request
import webbrowser
from datetime import datetime, timezone

from .server import serve
from .telemetry import (
    get_battery_metrics,
    get_disk_metrics,
    get_installed_apps,
    get_startup_items,
    get_system_metrics,
    run_disk_speed_test,
)


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="mymachealth",
        description="Unified macOS monitoring dashboard combining Stats, Disk Drill, coconutBattery, Blackmagic, and Startup Manager.",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Host to bind (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=4310, help="Port to listen on (default: 4310)")
    parser.add_argument(
        "--open",
        action="store_true",
        help="Automatically open the dashboard in your default browser",
    )
    parser.add_argument(
        "--push-url",
        default=None,
        help="Cloudflare Worker base URL to push telemetry snapshots to (e.g. https://mymachealth.example.workers.dev)",
    )
    parser.add_argument(
        "--push-token",
        default=os.environ.get("MYMACHEALTH_PUSH_TOKEN"),
        help="Bearer token for /api/snapshot (or set MYMACHEALTH_PUSH_TOKEN)",
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=0,
        help="Repeat snapshot push every N seconds (default: 0 = push once and exit)",
    )
    parser.add_argument(
        "--include-speedtest",
        action="store_true",
        help="Run a 256 MB uncached SSD benchmark and include it in the pushed snapshot",
    )
    return parser


def push_snapshot(base_url: str, token: str, include_speedtest: bool = False) -> None:
    """Collect local macOS telemetry and POST it to the Cloudflare Worker."""
    payload: dict[str, object] = {
        "overview": {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "apps": get_installed_apps(),
            "system": get_system_metrics(),
            "battery": get_battery_metrics(),
            "disks": get_disk_metrics(),
        },
        "startup": get_startup_items(),
    }
    if include_speedtest:
        payload["speedtest"] = run_disk_speed_test()

    endpoint = f"{base_url.rstrip('/')}/api/snapshot"
    req = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
            "User-Agent": "mymachealth-agent/0.1.0",
        },
        method="POST",
    )
    ca_file = os.environ.get("SSL_CERT_FILE") or os.environ.get("REQUESTS_CA_BUNDLE")
    ssl_ctx = ssl.create_default_context(cafile=ca_file) if ca_file else ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=20, context=ssl_ctx) as resp:
        body = resp.read().decode("utf-8")
        print(f"Snapshot pushed to {endpoint}: {body}", flush=True)


def main(argv: list[str] | None = None) -> int:
    """Start the mymachealth HTTP dashboard server or push snapshots to Cloudflare."""
    args = build_parser().parse_args(argv)

    if args.push_url:
        if not args.push_token:
            print("Error: --push-token or MYMACHEALTH_PUSH_TOKEN is required with --push-url")
            return 1
        while True:
            push_snapshot(args.push_url, args.push_token, include_speedtest=args.include_speedtest)
            if args.interval <= 0:
                return 0
            time.sleep(args.interval)

    httpd = serve(host=args.host, port=args.port)
    url = f"http://{args.host}:{args.port}"
    print(f"mymachealth dashboard running at {url}", flush=True)

    if args.open:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down mymachealth...")
    finally:
        httpd.server_close()
    return 0
