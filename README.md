# IoT Smart Temperature Monitoring System 🌡️

A cross-platform Python application that monitors Raspberry Pi (or simulated) temperatures, persists readings locally with SQLite, and serves a real-time, offline-ready web dashboard — with **zero external runtime dependencies**.

## Features

- **Cross-Platform Sensor Detection:** Automatically reads real CPU temperature from `/sys/class/thermal/thermal_zone0/temp` on Raspberry Pi, or falls back to smooth random-walk simulation on Windows/macOS/Linux.
- **Live Web Dashboard:** Clean, responsive dark/light telemetry UI (`web/`) served directly by Python's built-in `ThreadingHTTPServer` — no Node.js build step or CDN required.
- **Interactive Trend Chart:** High-DPI canvas chart with selectable sample windows (`20`, `60`, `120`, `240`), dashed alert threshold line, highlighted alert points, and hover tooltip.
- **Runtime Controls:** Adjust the alert threshold, change the sampling interval, pause/resume monitoring, export logs to CSV, or clear logs from the browser. Settings persist in SQLite.
- **Reliable SQLite Storage:** WAL mode, indexed status filtering, parameterized queries, pagination, and graceful shutdown with optional `RPi.GPIO` cleanup.

## Project Structure

```text
RaspberryPi-TempMonitor/
├── main.py           # CLI entry point (web + monitor or console-only)
├── monitor.py        # Background temperature sampler & Pi detection
├── database.py       # SQLite storage layer (WAL mode, logs, settings)
├── server.py         # Threaded HTTP server & JSON REST API
├── web/
│   ├── index.html    # Dashboard layout
│   ├── styles.css    # Dark/light telemetry design system
│   └── app.js        # Live polling, canvas chart, controls & pagination
├── requirements.txt  # Zero required deps (optional Raspberry Pi packages)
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
   Open [http://127.0.0.1:8000](http://127.0.0.1:8000) in your browser.

   To access the dashboard from another device on your Raspberry Pi's local network:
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
| `--no-web` | `false` | Run in console-only mode without starting HTTP server |
| `--web-only` | `false` | Serve dashboard without starting background sampling |

## REST API Endpoints

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/api/health` | Simple server health check |
| `GET` | `/api/status` | Runtime config, source name, latest reading, and aggregate stats |
| `GET` | `/api/logs?limit=25&offset=0&status=ALL` | Paginated readings filtered by `ALL`, `NORMAL`, or `ALERT` |
| `GET` | `/api/chart?limit=60` | Chronological temperature series and window stats |
| `POST` | `/api/settings` | Update `alert_threshold`, `sampling_rate`, or `monitoring_active` |
| `POST` | `/api/logs/clear` | Delete all stored temperature logs |
| `GET` | `/api/export.csv` | Download all recorded readings as a CSV file |

## Raspberry Pi Deployment

On Raspberry Pi OS, no extra packages are required to read CPU temperature. If you also want GPIO alert hardware support, uncomment `RPi.GPIO` in `requirements.txt` and install it.
