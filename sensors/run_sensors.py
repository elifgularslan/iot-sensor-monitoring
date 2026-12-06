"""Multi-sensor process launcher for IoT Sensor Monitoring System.

Spawns an independent `python -m sensors.publisher` child process for each sensor
in config.SENSORS with shared experiment parameters, monitors child health, and
ensures clean termination without orphan processes on Ctrl+C or exit.
"""

from __future__ import annotations

import argparse
import logging
import subprocess
import sys
import time

from config import PUBLISH_INTERVAL, SENSORS
from sensors.publisher import validate_positive_interval, validate_run_id

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("sensors.run_sensors")

POLL_INTERVAL_S = 0.5
TERMINATE_TIMEOUT_S = 5.0


def build_publisher_command(
    sensor_id: str,
    qos: int,
    interval: float,
    run_id: str,
    python_executable: str = sys.executable,
) -> list[str]:
    """Construct the CLI command list to run one sensor publisher process."""
    return [
        python_executable,
        "-m",
        "sensors.publisher",
        "--id",
        sensor_id,
        "--qos",
        str(qos),
        "--interval",
        str(interval),
        "--run-id",
        run_id,
    ]


def terminate_processes(processes: dict[str, subprocess.Popen]) -> None:
    """Gracefully terminate all still-running child processes and kill stragglers."""
    running = {sid: proc for sid, proc in processes.items() if proc.poll() is None}
    if not running:
        return

    logger.info("Stopping active sensor processes: %s", ", ".join(running.keys()))
    for proc in running.values():
        try:
            proc.terminate()
        except OSError:
            pass

    deadline = time.monotonic() + TERMINATE_TIMEOUT_S
    for sid, proc in running.items():
        remaining = max(0.0, deadline - time.monotonic())
        try:
            proc.wait(timeout=remaining)
        except subprocess.TimeoutExpired:
            logger.warning("Force killing unresponsive process for %s (pid=%s)", sid, proc.pid)
            try:
                proc.kill()
                proc.wait(timeout=2.0)
            except OSError:
                pass


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse shared experiment parameters per TEAM_GUIDE Section 4.4 and 5.5."""
    parser = argparse.ArgumentParser(
        description="Launch all configured IoT sensor publishers as separate processes."
    )
    parser.add_argument(
        "--qos",
        type=int,
        choices=[0, 1],
        default=1,
        help="MQTT QoS level passed to all sensors (0 or 1, default: 1).",
    )
    parser.add_argument(
        "--interval",
        type=validate_positive_interval,
        default=float(PUBLISH_INTERVAL),
        help=f"Publish interval in seconds passed to all sensors (default: {PUBLISH_INTERVAL}).",
    )
    parser.add_argument(
        "--run-id",
        type=validate_run_id,
        default="demo",
        help="Experiment run identifier passed to all sensors (default: demo).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    processes: dict[str, subprocess.Popen] = {}
    reported_exits: dict[str, int] = {}

    logger.info(
        "Launching %d sensor publisher processes | run_id=%s qos=%d interval=%ss",
        len(SENSORS),
        args.run_id,
        args.qos,
        args.interval,
    )

    try:
        for sensor_id in SENSORS:
            cmd = build_publisher_command(
                sensor_id=sensor_id,
                qos=args.qos,
                interval=args.interval,
                run_id=args.run_id,
            )
            proc = subprocess.Popen(cmd)
            processes[sensor_id] = proc
            logger.info("Started %s (pid=%s)", sensor_id, proc.pid)

        while True:
            active_sensors: list[str] = []
            for sensor_id, proc in processes.items():
                retcode = proc.poll()
                if retcode is None:
                    active_sensors.append(sensor_id)
                elif sensor_id not in reported_exits:
                    reported_exits[sensor_id] = retcode
                    still_alive = [
                        sid for sid, p in processes.items() if p.poll() is None
                    ]
                    if retcode == 0:
                        logger.info(
                            "Process %s exited normally (code=0). Active sensors: %s",
                            sensor_id,
                            still_alive or "none",
                        )
                    else:
                        logger.error(
                            "Process %s exited with error (code=%s). "
                            "Remaining active sensors: %s",
                            sensor_id,
                            retcode,
                            still_alive or "none",
                        )

            if not active_sensors:
                logger.info("All sensor processes have finished.")
                break

            time.sleep(POLL_INTERVAL_S)

    except KeyboardInterrupt:
        logger.info("Shutdown requested (Ctrl+C). Stopping all sensor processes...")
    finally:
        terminate_processes(processes)
        logger.info("All child processes cleaned up.")

    return 1 if any(code != 0 for code in reported_exits.values()) else 0


if __name__ == "__main__":
    raise SystemExit(main())
