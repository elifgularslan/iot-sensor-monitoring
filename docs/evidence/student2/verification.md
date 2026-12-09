# Student 2 — Broker, Humidity Sensor & QoS Setup Verification

- **Date:** 2026-12-08
- **Branch:** `feature/network`
- **OS / Python:** Windows, Python 3.12.10

## 1. Local Broker Test (`broker/mosquitto.conf`)
- **Command 1:** `mosquitto -c broker/mosquitto.conf -v`
- **Command 2:** `mosquitto_sub -h 127.0.0.1 -p 1883 -t "sensors/#" -v`
- **Command 3:** `mosquitto_pub -h 127.0.0.1 -p 1883 -t "sensors/test" -m "Hello MQTT"`
- **Observed Result:** Broker accepted `SUBSCRIBE`/`SUBACK`, received `PUBLISH` (10 bytes) on `sensors/test`, and delivered `sensors/test Hello MQTT` to the subscriber.

## 2. Humidity Sensor & Live MQTT Publish Test
- **Range Test:** `python -c "from sensors.humidity import generate_value; print([generate_value() for _ in range(10)])"`
  - Sample output: `[39.45, 54.41, 37.53, 77.58, 59.62, 61.98, 49.95, 37.59, 67.74, 75.91]` (all within 30–80%).
- **Live Publish:** `python -m sensors.publisher --id sensor_02 --qos 1 --interval 2 --run-id humidity_test`
  - Observed Result: Published JSON payloads to `sensors/sensor_02/telemetry` with `qos=1`, `unit="%"`, `status=accepted`, received live by `mosquitto_sub`.

## 3. Automated Test Suite
- **Command:** `pytest`
- **Observed Result:** `38 passed in 9.62s` (`test_connection.py`, `test_dashboard.py`, `test_publisher.py`, `test_qos.py`).