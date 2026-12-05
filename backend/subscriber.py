import argparse
import csv
import json
import logging
import math
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import paho.mqtt.client as mqtt

from backend.database import init_database, insert_measurement
from config import (
    BROKER_HOST,
    BROKER_PORT,
    DATA_DIR,
    DB_PATH,
    SENSORS,
    SUBSCRIBE_TOPIC,
    TOPIC_PREFIX,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("backend.subscriber")

REQUIRED_FIELDS = {
    "message_id",
    "sensor_id",
    "type",
    "timestamp",
    "value",
    "unit",
    "sequence",
}

RECEIVED_CSV_HEADER = [
    "run_id",
    "message_id",
    "sensor_id",
    "sequence",
    "sent_at",
    "received_at",
    "qos",
]

RUN_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def validate_run_id(run_id: str) -> str:
    if not isinstance(run_id, str) or not RUN_ID_PATTERN.match(run_id):
        raise ValueError(
            "run_id must contain only letters, digits, underscores, or hyphens."
        )
    return run_id


def validate_message(
    data: Any,
    topic: str,
) -> tuple[bool, dict[str, Any] | None, str]:
    """Validate message schema, types, topic consistency, and UTC timestamp."""
    if not isinstance(data, dict):
        return False, None, "JSON payload must be an object."

    missing = REQUIRED_FIELDS - set(data.keys())
    if missing:
        return False, None, f"Missing required fields: {sorted(missing)}"

    message_id = data["message_id"]
    if not isinstance(message_id, str) or not message_id.strip():
        return False, None, "message_id must be a non-empty string."

    sensor_id = data["sensor_id"]
    if not isinstance(sensor_id, str) or sensor_id not in SENSORS:
        return False, None, f"Unknown or invalid sensor_id: {sensor_id!r}"

    expected_topic = f"{TOPIC_PREFIX}/{sensor_id}/telemetry"
    if topic != expected_topic:
        return (
            False,
            None,
            f"Topic mismatch: expected {expected_topic!r}, got {topic!r}",
        )

    sensor_cfg = SENSORS[sensor_id]
    if data["type"] != sensor_cfg["type"]:
        return (
            False,
            None,
            f"Type mismatch for {sensor_id}: expected {sensor_cfg['type']!r}, got {data['type']!r}",
        )

    if data["unit"] != sensor_cfg["unit"]:
        return (
            False,
            None,
            f"Unit mismatch for {sensor_id}: expected {sensor_cfg['unit']!r}, got {data['unit']!r}",
        )

    value = data["value"]
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return False, None, f"value must be a finite number, got {value!r}"

    sequence = data["sequence"]
    if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 1:
        return False, None, f"sequence must be a positive integer, got {sequence!r}"

    raw_ts = data["timestamp"]
    if not isinstance(raw_ts, str) or not raw_ts.strip():
        return False, None, "timestamp must be a non-empty ISO 8601 string."

    try:
        parsed_ts = datetime.fromisoformat(raw_ts.replace("Z", "+00:00"))
    except ValueError:
        return False, None, f"Invalid ISO 8601 timestamp: {raw_ts!r}"

    if parsed_ts.tzinfo is None or parsed_ts.utcoffset() is None:
        return False, None, f"Timestamp must include timezone info: {raw_ts!r}"

    normalized = {
        "message_id": message_id.strip(),
        "sensor_id": sensor_id,
        "type": sensor_cfg["type"],
        "timestamp": parsed_ts.astimezone(timezone.utc).isoformat(),
        "value": float(value),
        "unit": sensor_cfg["unit"],
        "sequence": sequence,
    }
    return True, normalized, ""


def _experiment_dir(run_id: str, data_dir: Path | str = DATA_DIR) -> Path:
    exp_dir = Path(data_dir) / "experiments" / run_id
    exp_dir.mkdir(parents=True, exist_ok=True)
    return exp_dir


def append_received_csv(
    run_id: str,
    data: dict[str, Any],
    received_at: str,
    qos: int,
    data_dir: Path | str = DATA_DIR,
) -> Path:
    """Append a valid raw MQTT arrival to received.csv before deduplication."""
    csv_path = _experiment_dir(run_id, data_dir) / "received.csv"
    write_header = not csv_path.exists() or csv_path.stat().st_size == 0

    with csv_path.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        if write_header:
            writer.writerow(RECEIVED_CSV_HEADER)
        writer.writerow(
            [
                run_id,
                data["message_id"],
                data["sensor_id"],
                data["sequence"],
                data["timestamp"],
                received_at,
                int(qos),
            ]
        )
        handle.flush()
    return csv_path


def _log_error_event(
    run_id: str,
    category: str,
    topic: str,
    reason: str,
    received_at: str,
    data_dir: Path | str = DATA_DIR,
) -> None:
    log_path = _experiment_dir(run_id, data_dir) / "subscriber_errors.log"
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(f"{received_at} | {category} | topic={topic} | {reason}\n")
        handle.flush()


def process_message(
    payload: bytes,
    topic: str,
    qos: int,
    run_id: str,
    db_path: Path | str = DB_PATH,
    data_dir: Path | str = DATA_DIR,
    received_at: str | None = None,
) -> str:
    """Decode, validate, log raw arrival, and insert into SQLite."""
    arrival_ts = received_at or utc_now_iso()

    try:
        decoded = payload.decode("utf-8")
    except UnicodeDecodeError as exc:
        reason = f"Invalid UTF-8 payload: {exc}"
        logger.warning("Rejected message on %s: %s", topic, reason)
        _log_error_event(run_id, "INVALID_UTF8", topic, reason, arrival_ts, data_dir)
        return "invalid"

    try:
        raw_data = json.loads(decoded)
    except json.JSONDecodeError as exc:
        reason = f"Invalid JSON: {exc}"
        logger.warning("Rejected message on %s: %s", topic, reason)
        _log_error_event(run_id, "INVALID_JSON", topic, reason, arrival_ts, data_dir)
        return "invalid"

    is_valid, normalized, reason = validate_message(raw_data, topic)
    if not is_valid or normalized is None:
        logger.warning("Rejected message on %s: %s", topic, reason)
        _log_error_event(run_id, "VALIDATION_ERROR", topic, reason, arrival_ts, data_dir)
        return "invalid"

    # Log raw valid arrival BEFORE deduplication and DB insertion.
    append_received_csv(run_id, normalized, arrival_ts, qos, data_dir=data_dir)

    try:
        inserted = insert_measurement(normalized, qos, arrival_ts, db_path=db_path)
    except sqlite3.Error as exc:
        reason = f"SQLite insert failed for {normalized['message_id']}: {exc}"
        logger.error(reason)
        _log_error_event(run_id, "DB_ERROR", topic, reason, arrival_ts, data_dir)
        return "db_error"

    if inserted:
        logger.info(
            "Saved | sensor=%s id=%s value=%s %s qos=%s seq=%s",
            normalized["sensor_id"],
            normalized["message_id"],
            normalized["value"],
            normalized["unit"],
            qos,
            normalized["sequence"],
        )
        return "saved"

    logger.info(
        "Duplicate | sensor=%s id=%s qos=%s seq=%s",
        normalized["sensor_id"],
        normalized["message_id"],
        qos,
        normalized["sequence"],
    )
    return "duplicate"


def build_mqtt_client(
    run_id: str,
    db_path: Path | str = DB_PATH,
    data_dir: Path | str = DATA_DIR,
) -> mqtt.Client:
    client_id = f"central-subscriber-{run_id}"
    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id=client_id,
        clean_session=False,
        protocol=mqtt.MQTTv311,
    )
    client.reconnect_delay_set(min_delay=1, max_delay=10)

    def on_connect(client_obj, userdata, flags, reason_code, properties):
        if not reason_code.is_failure:
            logger.info(
                "Connected to broker %s:%s | client_id=%s session_present=%s",
                BROKER_HOST,
                BROKER_PORT,
                client_id,
                flags.session_present,
            )
            result, mid = client_obj.subscribe(SUBSCRIBE_TOPIC, qos=1)
            logger.info(
                "Requested subscription to %s (qos=1) | rc=%s mid=%s",
                SUBSCRIBE_TOPIC,
                result,
                mid,
            )
        else:
            logger.error("Broker connection failed: reason_code=%s", reason_code)

    def on_subscribe(client_obj, userdata, mid, reason_code_list, properties):
        logger.info(
            "SUBACK received | mid=%s granted=%s",
            mid,
            [str(code) for code in reason_code_list],
        )

    def on_disconnect(client_obj, userdata, disconnect_flags, reason_code, properties):
        logger.warning(
            "Disconnected from broker | client_id=%s reason_code=%s",
            client_id,
            reason_code,
        )

    def on_message(client_obj, userdata, msg):
        try:
            process_message(
                payload=msg.payload,
                topic=msg.topic,
                qos=msg.qos,
                run_id=run_id,
                db_path=db_path,
                data_dir=data_dir,
            )
        except Exception as exc:
            logger.exception("Unexpected error while handling message on %s: %s", msg.topic, exc)

    client.on_connect = on_connect
    client.on_subscribe = on_subscribe
    client.on_disconnect = on_disconnect
    client.on_message = on_message
    return client


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Central MQTT subscriber for IoT Sensor Monitoring System."
    )
    parser.add_argument(
        "--run-id",
        default="demo",
        help="Experiment run identifier (letters, digits, _, -).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    run_id = validate_run_id(args.run_id)

    db_file = init_database(DB_PATH)
    logger.info("Database initialized at %s", db_file)

    client = build_mqtt_client(run_id=run_id, db_path=DB_PATH, data_dir=DATA_DIR)
    logger.info(
        "Starting subscriber | run_id=%s broker=%s:%s",
        run_id,
        BROKER_HOST,
        BROKER_PORT,
    )

    client.connect_async(BROKER_HOST, BROKER_PORT, keepalive=10)
    try:
        client.loop_forever(retry_first_connection=True)
    except KeyboardInterrupt:
        logger.info("Shutdown requested (Ctrl+C). Disconnecting cleanly...")
    finally:
        client.disconnect()
        client.loop_stop()
        logger.info("Subscriber stopped.")


if __name__ == "__main__":
    main()