"""Unit tests for Student 1 modules: temperature sensor, shared publisher, and launcher."""

from __future__ import annotations

import argparse
import csv
from datetime import datetime
import json
from pathlib import Path
from types import SimpleNamespace
import unittest.mock as mock

import paho.mqtt.client as mqtt
import pytest

from config import SENSORS
from sensors import publisher, run_sensors, temperature


def test_temperature_generate_value_100_samples_in_bounds() -> None:
    bounds = SENSORS["sensor_01"]
    samples = [temperature.generate_value() for _ in range(100)]

    assert len(samples) == 100
    for val in samples:
        assert not isinstance(val, bool)
        assert isinstance(val, (int, float))
        assert bounds["min"] <= val <= bounds["max"]


def test_validate_run_id_accepts_safe_and_rejects_unsafe() -> None:
    assert publisher.validate_run_id("qos1_load-r1") == "qos1_load-r1"

    for bad_id in ["", "../escape", "bad/name", "space name", "semi;colon"]:
        with pytest.raises(argparse.ArgumentTypeError):
            publisher.validate_run_id(bad_id)


def test_validate_positive_interval_rejects_non_positive() -> None:
    assert publisher.validate_positive_interval("0.25") == 0.25

    for bad_val in ["0", "-1", "-0.5", "nan", "inf", "abc"]:
        with pytest.raises(argparse.ArgumentTypeError):
            publisher.validate_positive_interval(bad_val)


def test_build_measurement_matches_protocol_contract() -> None:
    msg = publisher.build_measurement(
        sensor_id="sensor_01",
        session_id="abc123session",
        sequence=1,
        generator=lambda: 24.5,
    )
    encoded = publisher.serialize_measurement(msg)
    decoded = json.loads(encoded)

    assert set(decoded.keys()) == {
        "message_id",
        "sensor_id",
        "type",
        "timestamp",
        "value",
        "unit",
        "sequence",
    }
    assert decoded["message_id"] == "abc123session-1"
    assert decoded["sensor_id"] == "sensor_01"
    assert decoded["type"] == "temperature"
    assert decoded["unit"] == "°C"
    assert decoded["value"] == 24.5
    assert decoded["sequence"] == 1

    parsed_ts = datetime.fromisoformat(decoded["timestamp"])
    assert parsed_ts.tzinfo is not None


def test_append_sent_csv_writes_header_once_and_appends_rows(tmp_path: Path) -> None:
    msg1 = publisher.build_measurement("sensor_01", "sess1", 1, lambda: 22.1)
    msg2 = publisher.build_measurement("sensor_01", "sess1", 2, lambda: 22.4)

    csv_path = publisher.append_sent_csv("unit_run", msg1, qos=1, send_status="accepted", data_dir=tmp_path)
    publisher.append_sent_csv("unit_run", msg2, qos=1, send_status="skipped_disconnected", data_dir=tmp_path)

    assert csv_path == tmp_path / "experiments" / "unit_run" / "sent_sensor_01.csv"

    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))

    assert rows[0] == [
        "run_id",
        "message_id",
        "sensor_id",
        "sequence",
        "sent_at",
        "qos",
        "send_status",
    ]
    assert len(rows) == 3
    assert rows[1][1] == "sess1-1"
    assert rows[1][6] == "accepted"
    assert rows[2][1] == "sess1-2"
    assert rows[2][6] == "skipped_disconnected"


def test_load_generator_lazy_loads_temperature_and_detects_missing_func() -> None:
    gen = publisher.load_generator("sensor_01")
    assert callable(gen)

    with mock.patch("sensors.publisher.import_module", return_value=SimpleNamespace()):
        with pytest.raises(RuntimeError, match="generate_value"):
            publisher.load_generator("sensor_02")


def test_publish_once_maps_connection_and_rc_states() -> None:
    disconnected_event = publisher.threading.Event()
    fake_client = mock.MagicMock()
    fake_client.is_connected.return_value = False

    status, info = publisher.publish_once(
        fake_client, disconnected_event, "sensors/sensor_01/telemetry", "{}", qos=1
    )
    assert status == "skipped_disconnected"
    assert info is None
    fake_client.publish.assert_not_called()

    connected_event = publisher.threading.Event()
    connected_event.set()
    fake_client.is_connected.return_value = True
    fake_client.publish.return_value = SimpleNamespace(rc=mqtt.MQTT_ERR_SUCCESS)

    status_ok, _ = publisher.publish_once(
        fake_client, connected_event, "sensors/sensor_01/telemetry", "{}", qos=1
    )
    assert status_ok == "accepted"


def test_run_sensors_builds_expected_command() -> None:
    cmd = run_sensors.build_publisher_command(
        sensor_id="sensor_01",
        qos=1,
        interval=2.0,
        run_id="demo_run",
        python_executable="python",
    )
    assert cmd == [
        "python",
        "-m",
        "sensors.publisher",
        "--id",
        "sensor_01",
        "--qos",
        "1",
        "--interval",
        "2.0",
        "--run-id",
        "demo_run",
    ]