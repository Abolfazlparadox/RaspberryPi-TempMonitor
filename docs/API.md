# REST API Reference

Base URL (default): `http://127.0.0.1:8000`

All JSON responses use `Content-Type: application/json; charset=utf-8` and `Cache-Control: no-store`.

## Health Check

### `GET /api/health`
Returns server liveness.

```json
{ "status": "ok" }
```

## Status & Telemetry

### `GET /api/status`
Returns current monitor configuration, hardware source, latest reading, and all-time aggregate statistics.

```json
{
  "alert_threshold": 35.0,
  "sampling_rate": 2.0,
  "monitoring_active": true,
  "is_raspberry_pi": false,
  "source_name": "Hardware Simulation",
  "uptime_seconds": 42,
  "previous_temp": 28.45,
  "db_path": "system_logs.db",
  "latest": {
    "id": 19,
    "timestamp": "2026-06-09 12:43:49",
    "temperature": 21.79,
    "status": "NORMAL"
  },
  "stats": {
    "total_count": 19,
    "alert_count": 7,
    "normal_count": 12,
    "alert_rate": 36.8,
    "avg_temp": 31.85,
    "min_temp": 20.03,
    "max_temp": 43.85
  }
}
```

## Logs

### `GET /api/logs`
Returns paginated readings ordered newest-first.

| Query Param | Default | Range / Values | Description |
| --- | --- | --- | --- |
| `limit` | `25` | `1` – `500` | Number of rows per page |
| `offset` | `0` | `>= 0` | Pagination offset |
| `status` | `ALL` | `ALL`, `NORMAL`, `ALERT` | Optional status filter |

### `POST /api/logs/clear`
Deletes all rows from `temp_logs` and resets the autoincrement counter. Saved settings are preserved.

```json
{ "deleted": 19 }
```

## Chart Series

### `GET /api/chart`
Returns the most recent readings in chronological order along with window statistics.

| Query Param | Default | Range | Description |
| --- | --- | --- | --- |
| `limit` | `60` | `10` – `500` | Number of recent points to return |

## Settings

### `POST /api/settings`
Updates and persists runtime configuration. All fields are optional.

```json
{
  "alert_threshold": 38.0,
  "sampling_rate": 5.0,
  "monitoring_active": true
}
```

Validation rules:
- `alert_threshold`: number between `1` and `120` (°C)
- `sampling_rate`: number between `0.5` and `300` (seconds)
- `monitoring_active`: boolean

Invalid payloads return HTTP `400 Bad Request` with `{ "error": "..." }`.

## Export

### `GET /api/export.csv`
Downloads all temperature logs ordered chronologically as `temperature_logs.csv` (`Content-Type: text/csv; charset=utf-8`).
