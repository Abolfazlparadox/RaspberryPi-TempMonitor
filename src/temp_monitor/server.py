"""Zero-dependency HTTP server serving the web dashboard and JSON REST API."""

from __future__ import annotations

import csv
import io
import json
import mimetypes
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from .database import (
    clear_logs,
    get_all_logs_for_export,
    get_chart_series,
    get_latest_reading,
    get_logs,
    get_stats,
)
from .monitor import TemperatureMonitor

WEB_DIR = (Path(__file__).resolve().parents[2] / "web").resolve()
MAX_REQUEST_BODY_BYTES = 16 * 1024  # 16 KB


def _safe_int(raw: str | None, default: int, min_val: int, max_val: int) -> int:
    if raw is None:
        return default
    try:
        val = int(raw)
    except ValueError:
        return default
    return max(min_val, min(max_val, val))


def _csv_safe(value: Any) -> str:
    text = str(value)
    if text and text[0] in ("=", "+", "-", "@"):
        return "'" + text
    return text


def create_handler(monitor: TemperatureMonitor, db_path: str):
    """Build a request handler class bound to the monitor instance and DB path."""

    class DashboardHandler(BaseHTTPRequestHandler):
        server_version = "TempMonitorHTTP/1.0"

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            # Silence noisy polling access logs; errors still print via log_error
            return

        def _send_json(self, status: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _read_json_body(self) -> dict[str, Any]:
            length_raw = self.headers.get("Content-Length", "0")
            try:
                length = int(length_raw)
            except ValueError as exc:
                raise ValueError("Invalid Content-Length header") from exc
            if length < 0 or length > MAX_REQUEST_BODY_BYTES:
                raise ValueError("Request body too large")
            if length == 0:
                return {}
            raw = self.rfile.read(length)
            try:
                parsed = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ValueError("Invalid JSON payload") from exc
            if not isinstance(parsed, dict):
                raise ValueError("JSON body must be an object")
            return parsed

        def _serve_static(self, rel_path: str) -> None:
            target_rel = "index.html" if rel_path in ("", "/") else rel_path.lstrip("/")
            candidate = (WEB_DIR / target_rel).resolve()

            # Prevent path traversal outside web/
            try:
                candidate.relative_to(WEB_DIR)
            except ValueError:
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "Forbidden"})
                return

            if not candidate.is_file():
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
                return

            content_type, _ = mimetypes.guess_type(str(candidate))
            if content_type is None:
                content_type = "application/octet-stream"
            if content_type.startswith(("text/", "application/javascript")):
                content_type = f"{content_type}; charset=utf-8"

            data = candidate.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(data)

        def _handle_export_csv(self) -> None:
            rows = get_all_logs_for_export(db_path)
            buffer = io.StringIO()
            writer = csv.writer(buffer)
            writer.writerow(["id", "timestamp", "temperature_c", "status"])
            for row in rows:
                writer.writerow(
                    [
                        row["id"],
                        _csv_safe(row["timestamp"]),
                        f"{float(row['temperature']):.2f}",
                        _csv_safe(row["status"]),
                    ]
                )
            data = buffer.getvalue().encode("utf-8-sig")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header(
                "Content-Disposition",
                'attachment; filename="temperature_logs.csv"',
            )
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path
            params = parse_qs(parsed.query)

            try:
                if path == "/api/health":
                    self._send_json(HTTPStatus.OK, {"status": "ok"})
                    return

                if path == "/api/status":
                    config = monitor.get_config()
                    latest = get_latest_reading(db_path)
                    stats_all = get_stats(db_path)
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            **config,
                            "latest": latest,
                            "stats": stats_all,
                        },
                    )
                    return

                if path == "/api/logs":
                    limit = _safe_int(params.get("limit", [None])[0], 25, 1, 500)
                    offset = _safe_int(params.get("offset", [None])[0], 0, 0, 1_000_000)
                    status_filter = (params.get("status", ["ALL"])[0] or "ALL").upper()
                    if status_filter not in ("ALL", "NORMAL", "ALERT"):
                        status_filter = "ALL"
                    rows, total = get_logs(
                        db_path, limit=limit, offset=offset, status=status_filter
                    )
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "items": rows,
                            "total": total,
                            "limit": limit,
                            "offset": offset,
                            "status": status_filter,
                        },
                    )
                    return

                if path == "/api/chart":
                    limit = _safe_int(params.get("limit", [None])[0], 60, 10, 500)
                    series = get_chart_series(db_path, limit=limit)
                    stats = get_stats(db_path, window=limit)
                    config = monitor.get_config()
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "series": series,
                            "stats": stats,
                            "alert_threshold": config["alert_threshold"],
                        },
                    )
                    return

                if path == "/api/export.csv":
                    self._handle_export_csv()
                    return

                if path.startswith("/api/"):
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "API endpoint not found"})
                    return

                self._serve_static(path)
            except Exception as exc:
                self._send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"error": f"Server error: {exc}"},
                )

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path

            try:
                if path == "/api/settings":
                    body = self._read_json_body()
                    threshold: float | None = None
                    rate: float | None = None
                    active: bool | None = None

                    if "alert_threshold" in body:
                        try:
                            threshold = float(body["alert_threshold"])
                        except (TypeError, ValueError) as exc:
                            raise ValueError("alert_threshold must be a number") from exc
                        if not (1.0 <= threshold <= 120.0):
                            raise ValueError("alert_threshold must be between 1 and 120 °C")

                    if "sampling_rate" in body:
                        try:
                            rate = float(body["sampling_rate"])
                        except (TypeError, ValueError) as exc:
                            raise ValueError("sampling_rate must be a number") from exc
                        if not (0.5 <= rate <= 300.0):
                            raise ValueError("sampling_rate must be between 0.5 and 300 seconds")

                    if "monitoring_active" in body:
                        if not isinstance(body["monitoring_active"], bool):
                            raise ValueError("monitoring_active must be a boolean")
                        active = body["monitoring_active"]

                    updated = monitor.update_settings(
                        alert_threshold=threshold,
                        sampling_rate=rate,
                        monitoring_active=active,
                    )
                    self._send_json(HTTPStatus.OK, updated)
                    return

                if path == "/api/logs/clear":
                    deleted = clear_logs(db_path)
                    self._send_json(HTTPStatus.OK, {"deleted": deleted})
                    return

                self._send_json(HTTPStatus.NOT_FOUND, {"error": "API endpoint not found"})
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except Exception as exc:
                self._send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"error": f"Server error: {exc}"},
                )

    return DashboardHandler


def create_server(
    host: str,
    port: int,
    monitor: TemperatureMonitor,
    db_path: str,
) -> ThreadingHTTPServer:
    """Create and configure the threaded HTTP server."""
    handler = create_handler(monitor, db_path)
    server = ThreadingHTTPServer((host, port), handler)
    server.daemon_threads = True
    return server
