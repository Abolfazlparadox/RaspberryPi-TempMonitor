"""Cross-platform temperature monitor with Raspberry Pi support and simulation."""

from __future__ import annotations

import os
import random
import threading
import time
from typing import Any

from .database import (
    DEFAULT_DB_NAME,
    get_latest_reading,
    load_settings,
    log_temperature,
    save_setting,
)

THERMAL_ZONE_PATH = "/sys/class/thermal/thermal_zone0/temp"

try:
    import RPi.GPIO as GPIO  # type: ignore[import-not-found]

    HAS_GPIO = True
except ImportError:
    GPIO = None
    HAS_GPIO = False


def detect_raspberry_pi() -> bool:
    """Return True when running on hardware exposing the Linux thermal zone or GPIO."""
    return HAS_GPIO or os.path.exists(THERMAL_ZONE_PATH)


def read_pi_cpu_temperature() -> float | None:
    """Read CPU temperature in °C from the Raspberry Pi thermal zone file."""
    try:
        with open(THERMAL_ZONE_PATH, "r", encoding="utf-8") as fh:
            raw = fh.read().strip()
        return round(int(raw) / 1000.0, 2)
    except (OSError, ValueError):
        return None


class TemperatureMonitor:
    """Background temperature sampler that persists readings to SQLite."""

    def __init__(
        self,
        db_path: str = DEFAULT_DB_NAME,
        alert_threshold: float = 35.0,
        sampling_rate: float = 2.0,
        verbose: bool = True,
    ) -> None:
        self.db_path = db_path
        self.verbose = verbose
        self.is_raspberry_pi = detect_raspberry_pi()
        self.source_name = (
            "Raspberry Pi Sensor" if self.is_raspberry_pi else "Hardware Simulation"
        )
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._started_at = time.time()

        # Load persisted settings if available
        saved = load_settings(self.db_path)
        self._alert_threshold = self._parse_float(
            saved.get("alert_threshold"), alert_threshold, 1.0, 120.0
        )
        self._sampling_rate = self._parse_float(
            saved.get("sampling_rate"), sampling_rate, 0.5, 300.0
        )
        self._active = True
        self._sim_temp = 27.5
        self._sim_direction = 1.0
        self._previous_temp: float | None = None
        latest = get_latest_reading(self.db_path)
        if latest is not None:
            self._sim_temp = max(20.0, min(44.0, float(latest["temperature"])))
            self._previous_temp = float(latest["temperature"])

    @staticmethod
    def _parse_float(
        value: str | None, fallback: float, min_val: float, max_val: float
    ) -> float:
        if value is None:
            return fallback
        try:
            parsed = float(value)
        except ValueError:
            return fallback
        if min_val <= parsed <= max_val:
            return parsed
        return fallback

    def read_temperature(self) -> float:
        """Read temperature from Raspberry Pi thermal zone or simulate smoothly."""
        if self.is_raspberry_pi:
            real_temp = read_pi_cpu_temperature()
            if real_temp is not None:
                return real_temp

        # Smooth random walk with occasional upward drift so alerts are testable
        if random.random() < 0.08:
            self._sim_direction *= -1.0
        drift = random.uniform(-0.9, 1.15) * self._sim_direction
        spike = random.uniform(2.5, 5.0) if random.random() < 0.09 else 0.0
        self._sim_temp = self._sim_temp + drift + spike

        if self._sim_temp > 43.5:
            self._sim_temp = random.uniform(38.0, 42.0)
            self._sim_direction = -1.0
        elif self._sim_temp < 21.0:
            self._sim_temp = random.uniform(22.0, 25.0)
            self._sim_direction = 1.0

        return round(self._sim_temp, 2)

    def get_config(self) -> dict[str, Any]:
        with self._lock:
            return {
                "alert_threshold": self._alert_threshold,
                "sampling_rate": self._sampling_rate,
                "monitoring_active": self._active,
                "is_raspberry_pi": self.is_raspberry_pi,
                "source_name": self.source_name,
                "uptime_seconds": int(time.time() - self._started_at),
                "previous_temp": self._previous_temp,
                "db_path": os.path.basename(self.db_path),
            }

    def update_settings(
        self,
        alert_threshold: float | None = None,
        sampling_rate: float | None = None,
        monitoring_active: bool | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            if alert_threshold is not None:
                self._alert_threshold = round(float(alert_threshold), 1)
                save_setting("alert_threshold", str(self._alert_threshold), self.db_path)
            if sampling_rate is not None:
                self._sampling_rate = round(float(sampling_rate), 1)
                save_setting("sampling_rate", str(self._sampling_rate), self.db_path)
            if monitoring_active is not None:
                self._active = bool(monitoring_active)
        return self.get_config()

    def sample_once(self) -> dict[str, Any]:
        """Take one reading, persist it to SQLite, and return the record."""
        temp = self.read_temperature()
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        with self._lock:
            threshold = self._alert_threshold
            self._previous_temp = temp

        status = "ALERT" if temp > threshold else "NORMAL"
        row_id = log_temperature(timestamp, temp, status, self.db_path)

        if self.verbose:
            if status == "ALERT":
                print(
                    f"[ALERT] [{timestamp}] Overheating! {temp:.2f}°C "
                    f"(threshold: {threshold:.1f}°C)"
                )
            else:
                print(f"[INFO]  [{timestamp}] Temp: {temp:.2f}°C | Status: {status}")

        return {
            "id": row_id,
            "timestamp": timestamp,
            "temperature": temp,
            "status": status,
        }

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            with self._lock:
                active = self._active
                interval = self._sampling_rate

            if active:
                try:
                    self.sample_once()
                except Exception as exc:  # pragma: no cover - defensive runtime guard
                    print(f"[ERROR] Failed to sample temperature: {exc}")

            # Wait responsively so shutdown and interval changes happen promptly
            self._stop_event.wait(interval)

    def start(self) -> None:
        """Start the background sampling thread."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop, name="temp-monitor-worker", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        """Stop background sampling and clean up GPIO resources if active."""
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=3.0)
        if HAS_GPIO and GPIO is not None:
            try:
                GPIO.cleanup()
            except Exception:
                pass
