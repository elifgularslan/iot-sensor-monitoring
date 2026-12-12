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

## T3 & T4 Experiment Results (Student 2)

| Run ID | QoS | Generated | Accepted | Skipped/Err | Unique Rcv | Duplicates | Delivery % (gen) | Delivery % (acc) | Median (ms) | p95 (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| t3_normal_qos0 | 0 | 244 | 244 | 0 | 244 | 0 | 100.00 | 100.00 | 2.02 | 39.61 |
| t3_normal_qos1 | 1 | 244 | 244 | 0 | 244 | 0 | 100.00 | 100.00 | 1.52 | 11.94 |
| t3_offline_qos0 | 0 | 244 | 244 | 0 | 204 | 0 | 83.61 | 83.61 | 12.14 | 31.77 |
| t3_offline_qos1 | 1 | 240 | 240 | 0 | 240 | 0 | 100.00 | 100.00 | 4.02 | 14504.48 |
| t4_broker_outage_qos1 | 1 | 244 | 200 | 44 | 200 | 0 | 81.97 | 100.00 | 1.02 | 25.34 |

### Key Observations & Wireshark Analysis
- **Wireshark (`mqtt` filter on loopback):**
  - `t3_wireshark_handshake.png`: Subscriber `CONNECT`/`CONNACK` and `SUBSCRIBE`/`SUBACK` (`sensors/+/telemetry`) followed by all four sensor clients connecting over TCP port 1883.
  - `t3_wireshark_qos0.png`: QoS 0 `PUBLISH` frames are sent without `PUBACK` acknowledgements.
  - `t3_wireshark_qos1.png`: Every QoS 1 `PUBLISH (id=...)` is paired with a `PUBACK (id=...)`, confirming application-layer delivery acknowledgement.
- **T3 Scenario A (Normal):** On a healthy local TCP loopback link, both QoS 0 and QoS 1 achieved 100.00% delivery with 0 duplicates and low median latency (2.02 ms vs. 1.52 ms).
- **T3 Scenario B (Offline Subscriber, 20 s outage, broker up):**
  - With `queue_qos0_messages false`, QoS 0 lost 40 messages (10 per sensor; 83.61% delivery) while the subscriber was offline.
  - With QoS 1 and a persistent session (`clean_session=False`), the broker queued all offline messages and delivered 240/240 (100.00%) upon reconnection; p95 latency rose to 14,504.48 ms (max ~20.2 s) due to queuing delay during the 20 s outage.
- **T4 (Broker Outage, 20 s):** During broker downtime, publishers logged 44 `skipped_disconnected` measurements (11 per sensor) without crashing. Once Mosquitto restarted, all four sensors and the subscriber automatically reconnected and delivered 200/200 accepted messages (100.00% accepted delivery, 0 duplicates).