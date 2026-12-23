"""Entry point for the IoT Smart Temperature Monitoring System."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

# Allow running directly via `python main.py` without installing the package
SRC_DIR = str(Path(__file__).resolve().parent / "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from temp_monitor import (  # noqa: E402
    DEFAULT_DB_NAME,
    TemperatureMonitor,
    create_server,
    init_database,
)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="IoT Smart Temperature Monitoring System with SQLite & Web Dashboard"
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Host interface for the web dashboard (default: 127.0.0.1; use 0.0.0.0 for LAN)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Port for the web dashboard (default: 8000)",
    )
    parser.add_argument(
        "--db",
        default=DEFAULT_DB_NAME,
        help=f"SQLite database path (default: {DEFAULT_DB_NAME})",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=35.0,
        help="Initial alert temperature threshold in °C (default: 35.0)",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=2.0,
        help="Initial sampling interval in seconds (default: 2.0)",
    )
    parser.add_argument(
        "--no-web",
        action="store_true",
        help="Run in console-only mode without starting the web dashboard",
    )
    parser.add_argument(
        "--web-only",
        action="store_true",
        help="Serve the web dashboard without starting the background temperature sampler",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    print("=" * 56)
    print("  IoT Smart Temperature Monitoring System")
    print("=" * 56)

    init_database(args.db)
    monitor = TemperatureMonitor(
        db_path=args.db,
        alert_threshold=args.threshold,
        sampling_rate=args.interval,
        verbose=True,
    )

    print(f"[INFO] Source   : {monitor.source_name}")
    print(f"[INFO] Database : {args.db}")
    cfg = monitor.get_config()
    print(
        f"[INFO] Settings : Threshold={cfg['alert_threshold']:.1f}°C | "
        f"Interval={cfg['sampling_rate']:.1f}s"
    )

    if args.no_web:
        monitor.start()
        print("[INFO] Running in console-only mode. Press Ctrl+C to stop.")
        try:
            while True:
                time.sleep(0.5)
        except KeyboardInterrupt:
            print("\n[INFO] Monitoring stopped by user.")
        finally:
            monitor.stop()
            print("[INFO] Cleanup complete. Goodbye!")
        return 0

    server = create_server(args.host, args.port, monitor, args.db)
    if not args.web_only:
        monitor.start()
    else:
        monitor.update_settings(monitoring_active=False)

    print(f"[INFO] Dashboard: http://{args.host}:{args.port}")
    print("[INFO] Press Ctrl+C to stop.")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[INFO] Shutting down server and monitor...")
    finally:
        server.server_close()
        monitor.stop()
        print("[INFO] Cleanup complete. Goodbye!")

    return 0


if __name__ == "__main__":
    sys.exit(main())
