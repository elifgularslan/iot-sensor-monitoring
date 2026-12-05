import csv
import json
import math
import socket
import sqlite3
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import paho.mqtt.client as mqtt
import pytest

from backend.database import init_database, insert_measurement
from backend.subscriber import (
    RECEIVED_CSV_HEADER,
    build_mqtt_client,
    process_message,
    validate_message,
    validate_run_id,
)
from config import BROKER_HOST, BROKER_PORT, SENSORS
from sensors.light import generate_value as generate_light_value


def _make_valid_payload(
    message_id: str = "test-session-1",
    sensor_id: str = "sensor_03",
    value: float = 420.5,
    sequence: int = 1,
    timestamp: str = "2026-12-01T12:00:00+00:00",
) -> dict:
    cfg = SENSORS[sensor_id]
    return {
        "message_id": message_id,
        "sensor_id": sensor_id,
        "type": cfg["type"],
        "timestamp": timestamp,
        "value": value,
        "unit": cfg["unit"],
        "sequence": sequence,
    }


def _broker_is_reachable(host: str = BROKER_HOST, port: int = BROKER_PORT) -> bool:
    try:
        with socket.create_connection((host, port), timeout=1.0):
            return True
    except OSError:
        return False


# --- Unit tests (no MQTT broker required) ---


def test_light_sensor_range_and_type():
    cfg = SENSORS["sensor_03"]
    values = [generate_light_value() for _ in range(100)]
    assert all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in values)
    assert all(cfg["min"] <= v <= cfg["max"] for v in values)


def test_database_init_and_deduplication(tmp_path: Path):
    db_file = tmp_path / "test_sensors.db"
    init_database(db_file)

    sample = _make_valid_payload(message_id="dup-check-1")
    first = insert_measurement(sample, qos=1, received_at="2026-12-01T12:00:01+00:00", db_path=db_file)
    second = insert_measurement(sample, qos=1, received_at="2026-12-01T12:00:02+00:00", db_path=db_file)

    # Re-initializing must not wipe existing records
    init_database(db_file)

    assert first is True
    assert second is False

    with sqlite3.connect(db_file) as conn:
        count = conn.execute("SELECT COUNT(*) FROM measurements").fetchone()[0]
    assert count == 1


def test_validate_message_accepts_and_normalizes_utc():
    payload = _make_valid_payload(timestamp="2026-12-01T15:00:00+03:00")
    ok, normalized, reason = validate_message(payload, "sensors/sensor_03/telemetry")
    assert ok is True
    assert reason == ""
    assert normalized is not None
    assert normalized["timestamp"] == "2026-12-01T12:00:00+00:00"


@pytest.mark.parametrize(
    "mutator,topic",
    [
        (lambda d: d.pop("message_id"), "sensors/sensor_03/telemetry"),
        (lambda d: d.update({"message_id": "   "}), "sensors/sensor_03/telemetry"),
        (lambda d: d.update({"sensor_id": "sensor_99"}), "sensors/sensor_99/telemetry"),
        (lambda d: None, "sensors/sensor_01/telemetry"),  # topic mismatch
        (lambda d: d.update({"type": "temperature"}), "sensors/sensor_03/telemetry"),
        (lambda d: d.update({"unit": "hPa"}), "sensors/sensor_03/telemetry"),
        (lambda d: d.update({"value": True}), "sensors/sensor_03/telemetry"),
        (lambda d: d.update({"value": math.nan}), "sensors/sensor_03/telemetry"),
        (lambda d: d.update({"value": math.inf}), "sensors/sensor_03/telemetry"),
        (lambda d: d.update({"sequence": 0}), "sensors/sensor_03/telemetry"),
        (lambda d: d.update({"timestamp": "2026-12-01T12:00:00"}), "sensors/sensor_03/telemetry"),  # no tz
    ],
)
def test_validate_message_rejects_invalid_cases(mutator, topic):
    payload = _make_valid_payload()
    mutator(payload)
    ok, normalized, reason = validate_message(payload, topic)
    assert ok is False
    assert normalized is None
    assert reason != ""


def test_process_message_duplicate_invalid_and_recovery(tmp_path: Path):
    db_file = tmp_path / "sensors.db"
    data_dir = tmp_path / "data"
    run_id = "unit_t5"
    init_database(db_file)

    msg1 = json.dumps(_make_valid_payload(message_id="id-1", sequence=1)).encode("utf-8")
    msg2 = json.dumps(_make_valid_payload(message_id="id-2", sequence=2, value=610.0)).encode("utf-8")
    topic = "sensors/sensor_03/telemetry"

    # 1. Valid message -> saved
    assert process_message(msg1, topic, 1, run_id, db_path=db_file, data_dir=data_dir) == "saved"
    # 2. Same message_id again -> logged in received.csv, skipped in DB
    assert process_message(msg1, topic, 1, run_id, db_path=db_file, data_dir=data_dir) == "duplicate"
    # 3. Malformed JSON -> rejected, does not stop processing
    assert process_message(b"not-json", topic, 1, run_id, db_path=db_file, data_dir=data_dir) == "invalid"
    # 4. Invalid UTF-8 -> rejected safely
    assert process_message(b"\xff\xfe", topic, 1, run_id, db_path=db_file, data_dir=data_dir) == "invalid"
    # 5. Next valid message -> saved normally
    assert process_message(msg2, topic, 1, run_id, db_path=db_file, data_dir=data_dir) == "saved"

    # Verify DB has 2 unique rows
    with sqlite3.connect(db_file) as conn:
        rows = conn.execute("SELECT message_id, value FROM measurements ORDER BY sequence").fetchall()
    assert rows == [("id-1", 420.5), ("id-2", 610.0)]

    # Verify received.csv kept all 3 valid raw arrivals (including the duplicate)
    csv_path = data_dir / "experiments" / run_id / "received.csv"
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        csv_rows = list(csv.reader(handle))
    assert csv_rows[0] == RECEIVED_CSV_HEADER
    assert len(csv_rows) == 4  # header + 3 valid arrivals
    assert [row[1] for row in csv_rows[1:]] == ["id-1", "id-1", "id-2"]

    # Verify error log captured invalid payloads
    err_log = data_dir / "experiments" / run_id / "subscriber_errors.log"
    err_text = err_log.read_text(encoding="utf-8")
    assert "INVALID_JSON" in err_text
    assert "INVALID_UTF8" in err_text


def test_run_id_validation_and_client_setup(tmp_path: Path):
    assert validate_run_id("qos1_test-01") == "qos1_test-01"
    with pytest.raises(ValueError):
        validate_run_id("../bad run")

    client = build_mqtt_client("demo_run", db_path=tmp_path / "db.sqlite", data_dir=tmp_path)
    assert isinstance(client, mqtt.Client)
    assert client.on_connect is not None
    assert client.on_subscribe is not None
    assert client.on_disconnect is not None
    assert client.on_message is not None


# --- Optional live MQTT integration test (requires running broker) ---


@pytest.mark.skipif(
    not _broker_is_reachable(),
    reason=f"MQTT broker not reachable at {BROKER_HOST}:{BROKER_PORT}; start Mosquitto to run live test.",
)
def test_live_mqtt_subscriber_receives_and_deduplicates(tmp_path: Path):
    db_file = tmp_path / "live.db"
    data_dir = tmp_path / "data"
    run_id = f"live_{uuid.uuid4().hex[:8]}"
    init_database(db_file)

    sub = build_mqtt_client(run_id=run_id, db_path=db_file, data_dir=data_dir)
    sub.connect(BROKER_HOST, BROKER_PORT, keepalive=10)
    sub.loop_start()
    time.sleep(0.5)

    pub = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id=f"test-pub-{run_id}",
        protocol=mqtt.MQTTv311,
    )
    pub.connect(BROKER_HOST, BROKER_PORT, keepalive=10)
    pub.loop_start()

    try:
        msg_id = f"live-{uuid.uuid4().hex}"
        payload = _make_valid_payload(
            message_id=msg_id,
            timestamp=datetime.now(timezone.utc).isoformat(),
        )
        encoded = json.dumps(payload)
        topic = "sensors/sensor_03/telemetry"

        pub.publish(topic, encoded, qos=1).wait_for_publish(timeout=3)
        pub.publish(topic, encoded, qos=1).wait_for_publish(timeout=3)
        pub.publish(topic, "broken-json", qos=1).wait_for_publish(timeout=3)

        deadline = time.time() + 3.0
        csv_path = data_dir / "experiments" / run_id / "received.csv"
        while time.time() < deadline:
            if csv_path.exists() and len(csv_path.read_text(encoding="utf-8").splitlines()) >= 3:
                break
            time.sleep(0.1)

        with sqlite3.connect(db_file) as conn:
            count = conn.execute(
                "SELECT COUNT(*) FROM measurements WHERE message_id = ?", (msg_id,)
            ).fetchone()[0]
        assert count == 1
        assert len(csv_path.read_text(encoding="utf-8").splitlines()) >= 3
    finally:
        pub.loop_stop()
        pub.disconnect()
        sub.loop_stop()
        sub.disconnect()