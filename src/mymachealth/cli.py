"""CLI entry point for mymachealth."""

from __future__ import annotations

import argparse
import threading
import webbrowser

from .server import serve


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
    return parser


def main(argv: list[str] | None = None) -> int:
    """Start the mymachealth HTTP dashboard server."""
    args = build_parser().parse_args(argv)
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
