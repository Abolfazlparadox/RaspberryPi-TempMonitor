"""End-to-end tests for storage, temperature monitor, and HTTP REST API."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = str(ROOT_DIR / "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from temp_monitor import TemperatureMonitor, create_server, init_database  # noqa: E402


class TestDashboardAPI(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self._tmpdir.name, "test_logs.db")
        init_database(self.db_path)
        self.monitor = TemperatureMonitor(
            db_path=self.db_path,
            alert_threshold=35.0,
            sampling_rate=1.0,
            verbose=False,
        )
        for _ in range(6):
            self.monitor.sample_once()

        self.server = create_server("127.0.0.1", 0, self.monitor, self.db_path)
        self.port = self.server.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}"
        self._thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self._thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.monitor.stop()
        self._tmpdir.cleanup()

    def _get(self, path: str) -> tuple[int, str, bytes]:
        with urllib.request.urlopen(self.base_url + path) as resp:
            return resp.status, resp.headers.get("Content-Type", ""), resp.read()

    def _post_json(self, path: str, payload: dict) -> tuple[int, dict]:
        req = urllib.request.Request(
            self.base_url + path,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    def test_static_assets_served(self) -> None:
        status, ctype, body = self._get("/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", ctype)
        self.assertIn(b"Pi TempMonitor", body)

        status, ctype, _ = self._get("/styles.css")
        self.assertEqual(status, 200)
        self.assertIn("text/css", ctype)

        status, ctype, _ = self._get("/app.js")
        self.assertEqual(status, 200)
        self.assertIn("javascript", ctype)

    def test_path_traversal_blocked(self) -> None:
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._get("/../main.py")
        self.assertIn(ctx.exception.code, (403, 404))

    def test_health_and_status(self) -> None:
        status, _, body = self._get("/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["status"], "ok")

        status, _, body = self._get("/api/status")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual(data["stats"]["total_count"], 6)
        self.assertIsNotNone(data["latest"])
        self.assertEqual(data["alert_threshold"], 35.0)

    def test_logs_pagination_and_chart(self) -> None:
        status, _, body = self._get("/api/logs?limit=2&offset=0&status=ALL")
        self.assertEqual(status, 200)
        logs = json.loads(body)
        self.assertEqual(len(logs["items"]), 2)
        self.assertEqual(logs["total"], 6)

        status, _, body = self._get("/api/chart?limit=10")
        self.assertEqual(status, 200)
        chart = json.loads(body)
        self.assertEqual(len(chart["series"]), 6)

    def test_settings_update_and_validation(self) -> None:
        status, updated = self._post_json(
            "/api/settings",
            {"alert_threshold": 41.5, "sampling_rate": 5.0, "monitoring_active": False},
        )
        self.assertEqual(status, 200)
        self.assertEqual(updated["alert_threshold"], 41.5)
        self.assertEqual(updated["sampling_rate"], 5.0)
        self.assertFalse(updated["monitoring_active"])

        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._post_json("/api/settings", {"alert_threshold": 250})
        self.assertEqual(ctx.exception.code, 400)

    def test_csv_export_and_clear(self) -> None:
        status, ctype, body = self._get("/api/export.csv")
        self.assertEqual(status, 200)
        self.assertIn("text/csv", ctype)
        self.assertIn(b"temperature_c", body)

        status, cleared = self._post_json("/api/logs/clear", {})
        self.assertEqual(status, 200)
        self.assertEqual(cleared["deleted"], 6)


if __name__ == "__main__":
    unittest.main()
