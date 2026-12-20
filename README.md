# mymachealth

A zero-dependency Python package & local web dashboard that unifies the free macOS monitoring stack into a single interface:

1. **Stats** — Live CPU usage, memory breakdown (Active / Wired / Compressed / Swap), load averages, uptime, and thermal status.
2. **Disk Drill** — Internal drive SMART health (`diskutil`), protocol/SSD info, and APFS volume capacity.
3. **coconutBattery** — Battery charge, health %, cycle count, temperature (°C), capacity (mAh), wattage/voltage, and adapter details (`ioreg` + `pmset`).
4. **Blackmagic Disk Speed Test** — Built-in 256 MB uncached (`F_NOCACHE`) sequential write & read SSD benchmark, plus quick launcher.
5. **Startup Manager** — Inspects `~/Library/LaunchAgents`, `/Library/LaunchAgents`, and `/Library/LaunchDaemons`, shows live `launchctl` PIDs, reveals plists in Finder, and toggles user LaunchAgents.

---

## Installation

```bash
git clone https://github.com/ravikamma/mymachealth.git
cd mymachealth
pip3 install -e .
```

Or run directly without installing:

```bash
PYTHONPATH=src python3 -m mymachealth --open
```

---

## Usage

```bash
# Start on default port 4310 and open in your default browser
mymachealth --open

# Custom host/port
mymachealth --host 127.0.0.1 --port 8080
```

### CLI Options
- `--host` — Bind address (default: `127.0.0.1`)
- `--port` — Port number (default: `4310`)
- `--open` — Automatically open the dashboard URL in your default browser

---

## API Endpoints

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/api/overview` | Installed apps, system/CPU/memory/thermals, battery, and disk health |
| `GET` | `/api/startup` | User/system `LaunchAgents` and `LaunchDaemons` with `launchctl` status |
| `POST` | `/api/startup/toggle` | Enable or disable a user `LaunchAgent` plist |
| `POST` | `/api/startup/reveal` | Reveal a startup `.plist` file in Finder |
| `POST` | `/api/speedtest` | Run a 256 MB uncached (`F_NOCACHE`) sequential write/read SSD benchmark |
| `POST` | `/api/launch` | Launch installed companion apps (`Stats`, `Disk Drill`, `coconutBattery`, `Blackmagic`, or System Login Items) |

---

## Development & Testing

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## License

MIT
