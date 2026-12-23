# Architecture Overview

`RaspberryPi-TempMonitor` is a zero-dependency Python application designed to run smoothly on both a Raspberry Pi and a standard desktop environment (Windows, macOS, Linux).

## System Diagram

```text
+---------------------------------------------------------------+
|                         main.py (CLI)                         |
|   Parses flags, initializes SQLite, wires monitor & server    |
+------------------------+-------------------------+------------+
                         |                         |
                         v                         v
+------------------------+--------+   +------------+------------+
|  src/temp_monitor/monitor.py    |   | src/temp_monitor/       |
|  Background Sampling Thread     |   | server.py               |
|  - Raspberry Pi thermal zone    |   | ThreadingHTTPServer     |
|    (/sys/class/thermal/...)     |   | - JSON REST API         |
|  - Smooth random-walk simulator |   | - CSV export            |
|  - Thread-safe config lock      |   | - Static file server    |
+------------------------+--------+   +------------+------------+
                         |                         |
                         v                         v
             +-----------+-------------------------+-----------+
             |           src/temp_monitor/database.py          |
             |      SQLite (WAL mode, busy_timeout=5000)       |
             |      Tables: temp_logs (indexed), settings      |
             +-------------------------------------------------+
                                       ^
                                       | HTTP (JSON / CSV)
                                       v
             +-------------------------------------------------+
             |                  web/ Frontend                  |
             |   index.html  |  styles.css  |  app.js          |
             |   Offline-ready, responsive Canvas dashboard    |
             +-------------------------------------------------+
```

## Module Responsibilities

- **`main.py`**: Thin entry point that adds `src/` to `sys.path`, parses CLI flags, initializes storage, and manages graceful shutdown.
- **`src/temp_monitor/database.py`**: Encapsulates all SQLite access using context managers, WAL journaling for safe concurrent read/write, parameterized queries, and indexes on `temp_logs(status)`.
- **`src/temp_monitor/monitor.py`**: Manages hardware detection (`RPi.GPIO` or Linux thermal zone), periodic temperature sampling in a daemon thread, alert detection, and live configuration updates persisted to SQLite.
- **`src/temp_monitor/server.py`**: Serves static assets strictly from `web/` (with path-traversal protection) and exposes JSON API endpoints for telemetry, charts, settings, log management, and CSV export.
- **`web/`**: Zero-build, zero-CDN frontend featuring dark/light theming, live KPI cards, high-DPI HTML5 Canvas charting with interactive tooltips, runtime settings controls, status filtering, and pagination.
- **`tests/test_api.py`**: End-to-end `unittest` suite covering static serving, path-traversal protection, pagination, settings persistence/validation, CSV export, and log clearing using isolated temporary databases.

## Concurrency & Reliability

- SQLite runs with `PRAGMA journal_mode=WAL;` and `busy_timeout=5000` so the background sampler can write while the HTTP server reads without lock errors.
- `TemperatureMonitor` guards mutable config (`alert_threshold`, `sampling_rate`, `monitoring_active`) with a `threading.Lock` and waits on a `threading.Event` for responsive shutdowns.
- All HTTP POST bodies are size-limited (`16 KB`) and validated before updating runtime state or SQLite.
