# RaspberryPi TempMonitor 🌡️

A cross-platform IoT temperature monitoring system built with Python, SQLite, and a zero-dependency web dashboard. Automatically reads CPU temperature on a Raspberry Pi or falls back to smooth hardware simulation on Windows, macOS, and Linux.

![Pi TempMonitor Dashboard](docs/screenshots/dashboard.png)

## Features

- **Cross-Platform Sensor Detection:** Reads real CPU temperature from `/sys/class/thermal/thermal_zone0/temp` on Raspberry Pi (with optional `RPi.GPIO` cleanup), or simulates realistic drift on non-Pi systems.
- **Offline-Ready Web Dashboard:** Clean, responsive dark/light telemetry UI (`web/`) served directly by Python's built-in `ThreadingHTTPServer` — no Node.js build step or external CDN required.
- **Interactive Trend Chart:** High-DPI HTML5 Canvas chart with selectable windows (`20`, `60`, `120`, `240`), alert threshold line, highlighted alert markers, and hover tooltips.
- **Live Controls & Persistence:** Adjust the alert threshold, change sampling intervals, pause/resume monitoring, filter/paginate logs, export CSV, or clear logs right from the browser. Settings persist in SQLite.
- **Zero External Dependencies:** Runs purely on the Python 3.9+ standard library (`sqlite3`, `http.server`, `threading`, `csv`).

## Project Structure

```text
RaspberryPi-TempMonitor/
├── main.py                     # CLI entry point (dashboard + monitor)
├── src/
│   └── temp_monitor/
│       ├── __init__.py         # Package exports
│       ├── database.py         # SQLite storage layer (WAL mode, logs, settings)
│       ├── monitor.py          # Background sampler & Raspberry Pi detection
│       └── server.py           # Threaded HTTP server & REST API
├── web/
│   ├── index.html              # Dashboard layout
│   ├── styles.css              # Dark/light telemetry design system
│   └── app.js                  # Live polling, Canvas chart & controls
├── docs/
│   ├── ARCHITECTURE.md         # System design & concurrency notes
│   ├── API.md                  # REST API reference
│   └── screenshots/
│       └── dashboard.png       # Dashboard preview screenshot
├── tests/
│   └── test_api.py             # End-to-end API & storage unit tests
├── requirements.txt            # Zero required deps (optional RPi.GPIO note)
└── README.md
```

## Quick Start

1. **Clone the repository:**
   ```bash
   git clone https://github.com/Abolfazlparadox/RaspberryPi-TempMonitor.git
   cd RaspberryPi-TempMonitor
   ```

2. **(Optional) Create and activate a virtual environment:**
   ```bash
   python -m venv .venv
   # Windows (PowerShell)
   .venv\Scripts\Activate.ps1
   # Linux / macOS / Raspberry Pi
   source .venv/bin/activate
   ```

3. **Run the monitor and web dashboard:**
   ```bash
   python main.py
   ```
   Open **http://127.0.0.1:8000** in your browser.

   To expose the dashboard on your Raspberry Pi's local network:
   ```bash
   python main.py --host 0.0.0.0 --port 8000
   ```

## CLI Options

| Flag | Default | Description |
| --- | --- | --- |
| `--host` | `127.0.0.1` | Host interface for the web server |
| `--port` | `8000` | Port for the web server |
| `--db` | `system_logs.db` | Path to the SQLite database file |
| `--threshold` | `35.0` | Initial alert temperature threshold (°C) |
| `--interval` | `2.0` | Initial sampling interval (seconds) |
| `--no-web` | `false` | Console-only monitoring without starting HTTP server |
| `--web-only` | `false` | Serve dashboard without starting background sampling |

## Running Tests

```bash
python -m unittest discover -s tests -v
```

## Documentation

- [Architecture Overview](docs/ARCHITECTURE.md)
- [REST API Reference](docs/API.md)

## Raspberry Pi Deployment

On Raspberry Pi OS, no extra packages are needed to read CPU temperature. If you also use GPIO pins for physical alert hardware, uncomment `RPi.GPIO` in `requirements.txt` and install it.
