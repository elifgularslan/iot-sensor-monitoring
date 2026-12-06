"""Shared MQTT publisher and experiment CSV logger for simulated IoT sensors.

Loads only the requested sensor module dynamically, constructs protocol-compliant
JSON telemetry messages, publishes them over MQTT 3.1.1 using Paho MQTT 2.x, and
records every generated measurement in per-sensor experiment CSV logs.
"""

from __future__ import annotations

import argparse
import csv
from importlib import import_module
import json
import logging
import math
import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
import uuid

import paho.mqtt.client as mqtt

from config import (
    BROKER_HOST,
    BROKER_PORT,
    DATA_DIR,
    PUBLISH_INTERVAL,
    SENSORS,
    TOPIC_PREFIX,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("sensors.publisher")

MODULES: dict[str, str] = {
    "sensor_01": "sensors.temperature",
    "sensor_02": "sensors.humidity",
    "sensor_03": "sensors.light",
    "sensor_04": "sensors.pressure",
}

SENT_CSV_HEADER = [
    "run_id",
    "message_id",
    "sensor_id",
    "sequence",
    "sent_at",
    "qos",
    "send_status",
]

RUN_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")
INITIAL_CONNACK_TIMEOUT_S = 3.0


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO 8601 format (+00:00)."""
    return datetime.now(timezone.utc).isoformat()


def validate_run_id(run_id: str) -> str:
    """Ensure run_id is safe to use as an experiment folder name."""
    if not isinstance(run_id, str) or not RUN_ID_PATTERN.match(run_id):
        raise argparse.ArgumentTypeError(
            "run-id yalnızca harf, rakam, alt çizgi (_) ve tire (-) içerebilir."
        )
    return run_id


def validate_positive_interval(raw_value: str) -> float:
    """Ensure publish interval is a finite positive number."""
    try:
        interval = float(raw_value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("interval sayısal bir değer olmalıdır.") from exc

    if not math.isfinite(interval) or interval <= 0:
        raise argparse.ArgumentTypeError("interval sıfırdan büyük pozitif bir sayı olmalıdır.")
    return interval


def validate_positive_count(raw_value: str) -> int:
    """Ensure optional message count is a positive integer."""
    try:
        count = int(raw_value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("count tam sayı olmalıdır.") from exc

    if count < 1:
        raise argparse.ArgumentTypeError("count en az 1 olmalıdır.")
    return count


def load_generator(sensor_id: str) -> Callable[[], int | float]:
    """Dynamically import only the selected sensor's generate_value function."""
    if sensor_id not in SENSORS or sensor_id not in MODULES:
        raise ValueError(f"Bilinmeyen sensor_id: {sensor_id!r}")

    module_name = MODULES[sensor_id]
    module = import_module(module_name)
    generator = getattr(module, "generate_value", None)
    if not callable(generator):
        raise RuntimeError(
            f"{module_name} modülünde henüz çağrılabilir bir 'generate_value()' "
            f"fonksiyonu tanımlanmamış ({sensor_id})."
        )
    return generator


def build_topic(sensor_id: str) -> str:
    """Build the MQTT topic string for a given sensor_id."""
    return f"{TOPIC_PREFIX}/{sensor_id}/telemetry"


def build_measurement(
    sensor_id: str,
    session_id: str,
    sequence: int,
    generator: Callable[[], int | float],
    timestamp: str | None = None,
) -> dict[str, Any]:
    """Generate one sensor reading and package it according to docs/protocol.md."""
    raw_value = generator()
    if isinstance(raw_value, bool) or not isinstance(raw_value, (int, float)) or not math.isfinite(raw_value):
        raise ValueError(
            f"{sensor_id} generate_value() geçersiz sayısal değer döndürdü: {raw_value!r}"
        )

    sensor_cfg = SENSORS[sensor_id]
    sent_at = timestamp or utc_now_iso()
    return {
        "message_id": f"{session_id}-{sequence}",
        "sensor_id": sensor_id,
        "type": sensor_cfg["type"],
        "timestamp": sent_at,
        "value": raw_value,
        "unit": sensor_cfg["unit"],
        "sequence": sequence,
    }


def serialize_measurement(message: dict[str, Any]) -> str:
    """Serialize measurement dict to compact UTF-8 JSON text."""
    return json.dumps(message, ensure_ascii=False)


def append_sent_csv(
    run_id: str,
    message: dict[str, Any],
    qos: int,
    send_status: str,
    data_dir: Path | str = DATA_DIR,
) -> Path:
    """Append one generated measurement row to data/experiments/<run_id>/sent_<sensor_id>.csv."""
    exp_dir = Path(data_dir) / "experiments" / run_id
    exp_dir.mkdir(parents=True, exist_ok=True)

    sensor_id = message["sensor_id"]
    csv_path = exp_dir / f"sent_{sensor_id}.csv"
    write_header = not csv_path.exists() or csv_path.stat().st_size == 0

    with csv_path.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        if write_header:
            writer.writerow(SENT_CSV_HEADER)
        writer.writerow(
            [
                run_id,
                message["message_id"],
                sensor_id,
                message["sequence"],
                message["timestamp"],
                int(qos),
                send_status,
            ]
        )
        handle.flush()

    return csv_path


def create_mqtt_client(
    sensor_id: str,
    connected_event: threading.Event,
) -> mqtt.Client:
    """Configure a Paho MQTT 2.x client using MQTT v3.1.1 and reconnect backoff."""
    client_id = f"publisher-{sensor_id}"
    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id=client_id,
        protocol=mqtt.MQTTv311,
    )
    client.reconnect_delay_set(min_delay=1, max_delay=10)

    def on_connect(client_obj, userdata, flags, reason_code, properties):
        if not reason_code.is_failure:
            connected_event.set()
            logger.info(
                "Connected to broker %s:%s | client_id=%s reason_code=%s",
                BROKER_HOST,
                BROKER_PORT,
                client_id,
                reason_code,
            )
        else:
            connected_event.clear()
            logger.error(
                "Broker connection rejected | client_id=%s reason_code=%s",
                client_id,
                reason_code,
            )

    def on_disconnect(client_obj, userdata, disconnect_flags, reason_code, properties):
        connected_event.clear()
        logger.warning(
            "Disconnected from broker | client_id=%s reason_code=%s (auto-reconnect active)",
            client_id,
            reason_code,
        )

    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    return client


def publish_once(
    client: mqtt.Client,
    connected_event: threading.Event,
    topic: str,
    payload: str,
    qos: int,
) -> tuple[str, mqtt.MQTTMessageInfo | None]:
    """Publish payload if connected and map Paho result code to contract send_status."""
    if not connected_event.is_set() or not client.is_connected():
        return "skipped_disconnected", None

    try:
        info = client.publish(topic, payload, qos=qos, retain=False)
    except Exception as exc:
        logger.error("Unexpected exception during publish on %s: %s", topic, exc)
        return "publish_error", None

    if info.rc == mqtt.MQTT_ERR_SUCCESS:
        return "accepted", info
    if info.rc == mqtt.MQTT_ERR_NO_CONN:
        return "skipped_disconnected", info

    logger.error("Publish failed on %s with rc=%s", topic, info.rc)
    return "publish_error", info


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments per TEAM_GUIDE Section 4.4 and 5.2."""
    parser = argparse.ArgumentParser(
        description="Shared MQTT sensor publisher for IoT Sensor Monitoring System."
    )
    parser.add_argument(
        "--id",
        dest="sensor_id",
        required=True,
        choices=sorted(SENSORS.keys()),
        help="Sensor identifier defined in config.SENSORS (e.g. sensor_01).",
    )
    parser.add_argument(
        "--qos",
        type=int,
        choices=[0, 1],
        default=1,
        help="MQTT QoS level (0 or 1, default: 1).",
    )
    parser.add_argument(
        "--interval",
        type=validate_positive_interval,
        default=float(PUBLISH_INTERVAL),
        help=f"Publish interval in seconds (positive number, default: {PUBLISH_INTERVAL}).",
    )
    parser.add_argument(
        "--run-id",
        type=validate_run_id,
        default="demo",
        help="Safe experiment run identifier (letters, digits, _, -).",
    )
    parser.add_argument(
        "--count",
        type=validate_positive_count,
        default=None,
        help="Optional number of measurements to generate before exiting (for testing).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Generate and print JSON messages without connecting to MQTT or writing CSV.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    sensor_id: str = args.sensor_id
    qos: int = args.qos
    interval: float = args.interval
    run_id: str = args.run_id

    generator = load_generator(sensor_id)
    topic = build_topic(sensor_id)
    session_id = uuid.uuid4().hex
    sequence = 0

    if args.dry_run:
        logger.info(
            "Starting DRY-RUN | run_id=%s sensor=%s topic=%s interval=%ss session=%s",
            run_id,
            sensor_id,
            topic,
            interval,
            session_id,
        )
        try:
            while args.count is None or sequence < args.count:
                sequence += 1
                msg = build_measurement(sensor_id, session_id, sequence, generator)
                payload = serialize_measurement(msg)
                print(f"[{topic}] {payload}", flush=True)
                if args.count is not None and sequence >= args.count:
                    break
                time.sleep(interval)
        except KeyboardInterrupt:
            logger.info("Dry-run stopped by user (Ctrl+C).")
        return 0

    connected_event = threading.Event()
    client = create_mqtt_client(sensor_id=sensor_id, connected_event=connected_event)
    last_publish_info: mqtt.MQTTMessageInfo | None = None

    logger.info(
        "Starting publisher | run_id=%s sensor=%s client_id=publisher-%s "
        "broker=%s:%s topic=%s qos=%s interval=%ss",
        run_id,
        sensor_id,
        sensor_id,
        BROKER_HOST,
        BROKER_PORT,
        topic,
        qos,
        interval,
    )

    client.connect_async(BROKER_HOST, BROKER_PORT, keepalive=10)
    client.loop_start()

    if not connected_event.wait(timeout=INITIAL_CONNACK_TIMEOUT_S):
        logger.warning(
            "No CONNACK within %.1fs from %s:%s; continuing measurement loop "
            "(unsent readings will be logged as skipped_disconnected while retrying).",
            INITIAL_CONNACK_TIMEOUT_S,
            BROKER_HOST,
            BROKER_PORT,
        )

    next_tick = time.monotonic()
    try:
        while args.count is None or sequence < args.count:
            sequence += 1
            msg = build_measurement(sensor_id, session_id, sequence, generator)
            payload = serialize_measurement(msg)

            send_status, pub_info = publish_once(
                client=client,
                connected_event=connected_event,
                topic=topic,
                payload=payload,
                qos=qos,
            )
            if pub_info is not None and send_status == "accepted":
                last_publish_info = pub_info

            csv_path = append_sent_csv(
                run_id=run_id,
                message=msg,
                qos=qos,
                send_status=send_status,
            )

            logger.info(
                "run=%s | seq=%d | id=%s | ts=%s | val=%s %s | qos=%d | status=%s",
                run_id,
                sequence,
                msg["message_id"],
                msg["timestamp"],
                msg["value"],
                msg["unit"],
                qos,
                send_status,
            )

            if args.count is not None and sequence >= args.count:
                logger.info("Completed %d measurement(s). CSV: %s", sequence, csv_path)
                break

            next_tick += interval
            sleep_s = next_tick - time.monotonic()
            if sleep_s > 0:
                time.sleep(sleep_s)
            else:
                next_tick = time.monotonic()
    except KeyboardInterrupt:
        logger.info("Shutdown requested (Ctrl+C) for %s. Closing cleanly...", sensor_id)
    finally:
        if last_publish_info is not None and connected_event.is_set():
            try:
                last_publish_info.wait_for_publish(timeout=1.0)
            except (ValueError, RuntimeError):
                pass
        client.disconnect()
        client.loop_stop()
        logger.info("Publisher stopped cleanly (%s).", sensor_id)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
