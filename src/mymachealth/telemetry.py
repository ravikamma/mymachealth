"""macOS system, battery, disk, speedtest, and startup telemetry collectors."""

from __future__ import annotations

import fcntl
import os
import plistlib
import re
import socket
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

ALLOWED_APPS: dict[str, dict[str, str]] = {
    "stats": {"name": "Stats", "bundle": "Stats.app"},
    "disk-drill": {"name": "Disk Drill", "bundle": "Disk Drill.app"},
    "coconutbattery": {"name": "coconutBattery", "bundle": "coconutBattery.app"},
    "blackmagic": {
        "name": "Blackmagic Disk Speed Test",
        "bundle": "Blackmagic Disk Speed Test.app",
    },
}


def run_cmd(cmd: list[str], timeout: float = 6.0) -> str:
    """Run a command safely and return stdout (or empty string on failure)."""
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return proc.stdout or ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def find_app_path(bundle_name: str) -> str | None:
    """Locate an installed .app bundle in /Applications or ~/Applications."""
    candidates = [
        Path("/Applications") / bundle_name,
        Path.home() / "Applications" / bundle_name,
    ]
    for candidate in candidates:
        if candidate.exists():
            return str(candidate)
    return None


def get_installed_apps() -> dict[str, dict[str, Any]]:
    """Return installation status for the 5 monitoring tools."""
    result: dict[str, dict[str, Any]] = {}
    for key, info in ALLOWED_APPS.items():
        app_path = find_app_path(info["bundle"])
        result[key] = {
            "name": info["name"],
            "installed": app_path is not None,
            "path": app_path,
        }
    result["startup-manager"] = {
        "name": "Startup Manager",
        "installed": True,
        "path": "System Settings → Login Items & LaunchAgents",
    }
    return result


def get_uptime_seconds() -> float:
    """Read system uptime in seconds via sysctl kern.boottime."""
    raw = run_cmd(["sysctl", "-n", "kern.boottime"])
    match = re.search(r"sec\s*=\s*(\d+)", raw)
    if match:
        boot_ts = int(match.group(1))
        return max(0.0, time.time() - boot_ts)
    return 0.0


def get_system_metrics() -> dict[str, Any]:
    """Collect CPU, memory, swap, load, uptime, and thermal metrics."""
    with ThreadPoolExecutor(max_workers=8) as pool:
        f_chip = pool.submit(run_cmd, ["sysctl", "-n", "machdep.cpu.brand_string"])
        f_model = pool.submit(run_cmd, ["sysctl", "-n", "hw.model"])
        f_mem = pool.submit(run_cmd, ["sysctl", "-n", "hw.memsize"])
        f_os = pool.submit(run_cmd, ["sw_vers", "-productVersion"])
        f_top = pool.submit(run_cmd, ["top", "-l", "1", "-n", "0"])
        f_vm = pool.submit(run_cmd, ["vm_stat"])
        f_swap = pool.submit(run_cmd, ["sysctl", "-n", "vm.swapusage"])
        f_therm = pool.submit(run_cmd, ["pmset", "-g", "therm"])

    cpu_brand = f_chip.result().strip() or "Apple Silicon"
    model = f_model.result().strip() or "Mac"
    mem_size_str = f_mem.result().strip()
    os_ver = f_os.result().strip()
    top_out = f_top.result()
    vm_out = f_vm.result()
    swap_out = f_swap.result()
    therm_out = f_therm.result()

    cpu = {"user": 0.0, "sys": 0.0, "idle": 100.0}
    cpu_match = re.search(
        r"CPU usage:\s*([\d.]+)%\s*user,\s*([\d.]+)%\s*sys,\s*([\d.]+)%\s*idle",
        top_out,
    )
    if cpu_match:
        cpu = {
            "user": float(cpu_match.group(1)),
            "sys": float(cpu_match.group(2)),
            "idle": float(cpu_match.group(3)),
        }

    page_match = re.search(r"page size of (\d+) bytes", vm_out)
    page_size = int(page_match.group(1)) if page_match else 16384

    def get_pages(label: str) -> int:
        m = re.search(rf"{re.escape(label)}:\s+(\d+)\.", vm_out)
        return int(m.group(1)) * page_size if m else 0

    total_mem = int(mem_size_str) if mem_size_str.isdigit() else 0
    active_mem = get_pages("Pages active")
    wired_mem = get_pages("Pages wired down")
    compressed_mem = get_pages("Pages occupied by compressor")
    free_mem = get_pages("Pages free") + get_pages("Pages speculative")
    used_mem = active_mem + wired_mem + compressed_mem

    swap_used = re.search(r"used\s*=\s*([\d.]+[MGK]?)", swap_out, re.I)
    swap_total = re.search(r"total\s*=\s*([\d.]+[MGK]?)", swap_out, re.I)

    thermal_warnings = [line.strip() for line in therm_out.splitlines() if line.strip()]

    return {
        "hostname": socket.gethostname(),
        "model": model,
        "chip": cpu_brand,
        "cores": os.cpu_count() or 1,
        "osVersion": os_ver,
        "uptimeSeconds": get_uptime_seconds(),
        "loadAvg": list(os.getloadavg()),
        "cpu": cpu,
        "memory": {
            "totalBytes": total_mem,
            "usedBytes": used_mem,
            "activeBytes": active_mem,
            "wiredBytes": wired_mem,
            "compressedBytes": compressed_mem,
            "freeBytes": free_mem,
            "usedPercent": round((used_mem / total_mem) * 100, 1) if total_mem > 0 else 0.0,
            "swapUsed": swap_used.group(1) if swap_used else "0M",
            "swapTotal": swap_total.group(1) if swap_total else "0M",
        },
        "thermal": thermal_warnings,
    }


def get_battery_metrics() -> dict[str, Any]:
    """Collect battery health, cycle count, temperature, and power telemetry."""
    with ThreadPoolExecutor(max_workers=2) as pool:
        f_pmset = pool.submit(run_cmd, ["pmset", "-g", "batt"])
        f_ioreg = pool.submit(run_cmd, ["ioreg", "-rn", "AppleSmartBattery", "-a"])

    pmset_out = f_pmset.result()
    ioreg_xml = f_ioreg.result()

    batt_data: dict[str, Any] | None = None
    if ioreg_xml.strip().startswith("<?xml"):
        try:
            parsed = plistlib.loads(ioreg_xml.encode("utf-8"))
            if isinstance(parsed, list) and parsed:
                batt_data = parsed[0]
        except Exception:
            batt_data = None

    if not batt_data:
        return {"present": False}

    battery_inner = batt_data.get("BatteryData") or {}
    adapter_details = batt_data.get("AdapterDetails") or {}

    design_cap = batt_data.get("DesignCapacity") or battery_inner.get("DesignCapacity")
    max_cap = batt_data.get("NominalChargeCapacity") or batt_data.get("AppleRawMaxCapacity")
    health_percent = (
        min(100.0, round((max_cap / design_cap) * 100, 1))
        if design_cap and max_cap
        else None
    )

    raw_temp = batt_data.get("Temperature")
    temp_c = round(raw_temp / 100.0, 1) if isinstance(raw_temp, (int, float)) else None

    raw_voltage = batt_data.get("Voltage")
    voltage_v = round(raw_voltage / 1000.0, 2) if isinstance(raw_voltage, (int, float)) else None

    amperage_ma = batt_data.get("Amperage")
    watts = (
        round(abs((voltage_v * amperage_ma) / 1000.0), 1)
        if voltage_v is not None and isinstance(amperage_ma, (int, float))
        else None
    )

    time_match = re.search(r"(\d+:\d+)\s+remaining", pmset_out)
    source_match = re.search(r"Now drawing from '([^']+)'", pmset_out)

    return {
        "present": True,
        "chargePercent": batt_data.get("CurrentCapacity"),
        "healthPercent": health_percent,
        "cycleCount": batt_data.get("CycleCount") or battery_inner.get("CycleCount"),
        "designCycleCount": batt_data.get("DesignCycleCount9C") or 1000,
        "nominalCapacityMah": max_cap,
        "designCapacityMah": design_cap,
        "temperatureC": temp_c,
        "voltageV": voltage_v,
        "amperageMa": amperage_ma,
        "watts": watts,
        "isCharging": bool(batt_data.get("IsCharging")),
        "externalConnected": bool(batt_data.get("ExternalConnected")),
        "adapterName": adapter_details.get("Name"),
        "adapterWatts": adapter_details.get("Watts"),
        "powerSource": source_match.group(1) if source_match else None,
        "timeRemaining": time_match.group(1) if time_match else None,
    }


def get_disk_metrics() -> dict[str, Any]:
    """Collect SMART status and APFS volume capacity."""
    with ThreadPoolExecutor(max_workers=2) as pool:
        f_info = pool.submit(run_cmd, ["diskutil", "info", "disk0"])
        f_df = pool.submit(run_cmd, ["df", "-k", "/System/Volumes/Data"])

    disk_info = f_info.result()
    df_out = f_df.result()

    def field(label: str) -> str | None:
        m = re.search(rf"{re.escape(label)}:\s+(.+)", disk_info)
        return m.group(1).strip() if m else None

    volume: dict[str, Any] = {
        "totalBytes": 0,
        "usedBytes": 0,
        "availableBytes": 0,
        "usedPercent": 0.0,
        "mount": "/",
    }
    lines = [line for line in df_out.strip().splitlines() if line.strip()]
    if len(lines) >= 2:
        parts = lines[1].split()
        if len(parts) >= 6:
            blocks = int(parts[1]) * 1024
            used = int(parts[2]) * 1024
            avail = int(parts[3]) * 1024
            volume = {
                "filesystem": parts[0],
                "totalBytes": blocks,
                "usedBytes": used,
                "availableBytes": avail,
                "usedPercent": round(((blocks - avail) / blocks) * 100, 1) if blocks > 0 else 0.0,
                "mount": " ".join(parts[5:]),
            }

    return {
        "deviceName": field("Device / Media Name") or "Internal SSD",
        "protocol": field("Protocol") or "NVMe / Apple Fabric",
        "smartStatus": field("SMART Status") or "Unknown",
        "solidState": field("Solid State") == "Yes",
        "diskSize": field("Disk Size") or "Unknown",
        "volume": volume,
    }


def get_startup_items() -> dict[str, list[dict[str, Any]]]:
    """List user/system LaunchAgents and LaunchDaemons with live launchctl state."""
    dirs = [
        ("User LaunchAgent", Path.home() / "Library" / "LaunchAgents", True),
        ("System LaunchAgent", Path("/Library/LaunchAgents"), False),
        ("System LaunchDaemon", Path("/Library/LaunchDaemons"), False),
    ]

    launchctl_out = run_cmd(["launchctl", "list"])
    running_map: dict[str, dict[str, Any]] = {}
    for line in launchctl_out.splitlines()[1:]:
        parts = re.split(r"\t+", line.strip())
        if len(parts) >= 3:
            pid = None if parts[0] == "-" else int(parts[0])
            running_map[parts[2]] = {"pid": pid, "status": parts[1]}

    items: list[dict[str, Any]] = []
    for scope, directory, editable in dirs:
        if not directory.exists():
            continue
        try:
            files = sorted(
                f
                for f in os.listdir(directory)
                if f.endswith(".plist") or f.endswith(".plist.disabled")
            )
        except OSError:
            continue

        for file in files:
            full_path = directory / file
            label = re.sub(r"\.plist(\.disabled)?$", "", file)
            disabled_by_rename = file.endswith(".disabled")
            live = running_map.get(label)
            items.append(
                {
                    "label": label,
                    "file": file,
                    "path": str(full_path),
                    "scope": scope,
                    "editable": editable,
                    "enabled": not disabled_by_rename,
                    "running": bool(live and live["pid"] is not None),
                    "pid": live["pid"] if live else None,
                }
            )

    return {"items": items}


def run_disk_speed_test(size_mb: int = 256) -> dict[str, Any]:
    """Run an uncached (F_NOCACHE) sequential write & read SSD benchmark."""
    f_nocache = 48
    chunk_size = 4 * 1024 * 1024
    chunk = b"\x5a" * chunk_size
    total_bytes = size_mb * 1024 * 1024
    chunks = total_bytes // chunk_size

    fd, temp_path = tempfile.mkstemp(prefix="mymachealth_bench_", suffix=".bin")
    os.close(fd)

    try:
        w_fd = os.open(temp_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
        try:
            fcntl.fcntl(w_fd, f_nocache, 1)
            t0 = time.perf_counter()
            for _ in range(chunks):
                os.write(w_fd, chunk)
            os.fsync(w_fd)
            t1 = time.perf_counter()
        finally:
            os.close(w_fd)

        r_fd = os.open(temp_path, os.O_RDONLY)
        try:
            fcntl.fcntl(r_fd, f_nocache, 1)
            t2 = time.perf_counter()
            while os.read(r_fd, chunk_size):
                pass
            t3 = time.perf_counter()
        finally:
            os.close(r_fd)

        write_mb_s = round((total_bytes / (1024 * 1024)) / max(1e-6, t1 - t0), 1)
        read_mb_s = round((total_bytes / (1024 * 1024)) / max(1e-6, t3 - t2), 1)
        return {"writeMBs": write_mb_s, "readMBs": read_mb_s, "sizeMB": size_mb}
    finally:
        if os.path.exists(temp_path):
            os.unlink(temp_path)
