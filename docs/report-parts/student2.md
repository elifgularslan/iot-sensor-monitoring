# Student 2 — Network Design, Broker Configuration & Humidity Sensor

## 1. Broker Selection and Configuration (`broker/mosquitto.conf`)
Eclipse Mosquitto was selected as the MQTT 3.1.1 broker for local and LAN testing. The local configuration uses:
- `listener 1883 127.0.0.1`: Binds the broker to the local loopback interface on TCP port 1883 for initial isolated testing. (For multi-PC LAN experiments, this will be updated to the host's trusted LAN IPv4 address or `0.0.0.0` with firewall rules restricted to the local network.)
- `allow_anonymous true`: Allows unauthenticated clients in the controlled lab environment. **Limitation:** Not suitable for production deployments; TLS and username/password authentication would be required in real-world use.
- `persistence false`: Prevents saving session state to disk across broker restarts. In-memory persistent sessions (`clean_session=False`) remain active while the broker is running, allowing clean separation between offline-subscriber tests (T3) and broker-outage tests (T4).
- `queue_qos0_messages false`: Explicitly disables queuing of QoS 0 messages for disconnected subscribers, ensuring a clear contrast with QoS 1 queued delivery in T3.
- `connection_messages true` and `log_type all`: Enables verbose broker logs for verifying `CONNECT`, `CONNACK`, `SUBSCRIBE`, `SUBACK`, `PUBLISH`, and `PUBACK` events.

## 2. Topic Tree and Shared Publisher Architecture
All four simulated sensors share the common MQTT publisher (`sensors/publisher.py`) while keeping sensor logic isolated in separate modules (`generate_value()`). Each sensor publishes to `sensors/<sensor_id>/telemetry`, and the central subscriber listens via the single-level wildcard `sensors/+/telemetry`.

## 3. Humidity Sensor Simulation (`sensors/humidity.py`)
`sensor_02` simulates relative humidity values between 30% and 80% (`config.SENSORS["sensor_02"]`) using `round(random.uniform(min, max), 2)`. It returns only a numeric float without opening its own network connection; unit (`%`), UTC timestamp, and `message_id` are attached by the common publisher.

## 4. Planned Experiments (Pending Full-Team Execution)
- **T3 (QoS 0 vs QoS 1):** Normal operation and offline-subscriber (broker-up) comparison with Wireshark packet captures (`tcp.port == 1883`, `mqtt`, `mqtt.msgtype == 3/4`).
- **T4 (Broker Outage & Reconnect):** Stopping and restarting Mosquitto while publishers and subscriber remain running to observe `skipped_disconnected` logging and automatic reconnect behavior.