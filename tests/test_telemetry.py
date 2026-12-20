"""Unit tests for mymachealth telemetry and CLI."""

from __future__ import annotations

import unittest

from mymachealth.cli import build_parser
from mymachealth.telemetry import (
    get_battery_metrics,
    get_disk_metrics,
    get_installed_apps,
    get_startup_items,
    get_system_metrics,
)


class TestTelemetry(unittest.TestCase):
    def test_installed_apps_contains_all_five_modules(self) -> None:
        apps = get_installed_apps()
        for key in ("stats", "disk-drill", "coconutbattery", "blackmagic", "startup-manager"):
            self.assertIn(key, apps)
            self.assertIn("name", apps[key])
            self.assertIn("installed", apps[key])

    def test_system_metrics_shape(self) -> None:
        sys_info = get_system_metrics()
        self.assertIn("chip", sys_info)
        self.assertIn("cpu", sys_info)
        self.assertIn("memory", sys_info)
        self.assertGreater(sys_info["memory"]["totalBytes"], 0)

    def test_battery_and_disk_metrics(self) -> None:
        batt = get_battery_metrics()
        self.assertIn("present", batt)
        disk = get_disk_metrics()
        self.assertIn("smartStatus", disk)
        self.assertIn("volume", disk)

    def test_startup_items(self) -> None:
        startup = get_startup_items()
        self.assertIsInstance(startup.get("items"), list)

    def test_cli_parser_defaults(self) -> None:
        args = build_parser().parse_args([])
        self.assertEqual(args.host, "127.0.0.1")
        self.assertEqual(args.port, 4310)
        self.assertFalse(args.open)


if __name__ == "__main__":
    unittest.main()
