# IoT Sensor Monitoring System — Project Report

**Course:** Computer Networks — Project 12  
**Repository:** [elifgularslan/iot-sensor-monitoring](https://github.com/elifgularslan/iot-sensor-monitoring)  
**Team Members:**
- Elif Gül Arslan (`B231202061`)
- Rana İrem Özen (`B241202002`)
- Vildan Karaca (`B231202027`)
- Ayşenur Yılmaz (`B231202019`)

**Date:** December 2026

> **Status:** Complete final report covering all six single-machine live experiments (**T1–T6**), the **two-computer physical LAN demonstration (`lan_demo_2pc`)**, automated tests (`38 passed`), Wireshark packet captures, and analysis charts. All numbers are verified directly from generated CSV logs and broker/dashboard evidence.

---

## 1. Objective and Scope

The objective of this project is to design, implement, and experimentally evaluate an end-to-end IoT environmental monitoring system based on the **publish–subscribe** communication model using **MQTT 3.1.1**. Multiple independent sensor nodes transmit telemetry measurements over TCP/IP to a central broker, where a subscriber validates, deduplicates, and persists the data into a local database for real-time and historical visualization.

To focus on application- and transport-layer networking behavior without physical microcontroller hardware (such as ESP32 boards), four environmental sensors are simulated as independent Python processes:

| Sensor ID | Measurement Type | Unit | Configured Range | Simulation Method |
|---|---|---|---|---|
| `sensor_01` | Temperature (`temperature`) | `°C` | `18 – 35` | Uniform random (`random.uniform`) |
| `sensor_02` | Relative Humidity (`humidity`) | `%` | `30 – 80` | Uniform random (`random.uniform`) |
| `sensor_03` | Illuminance (`light`) | `lux` | `100 – 1000` | Uniform random (`random.uniform`) |
| `sensor_04` | Atmospheric Pressure (`pressure`) | `hPa` | `980 – 1040` | Bounded random walk (`1013.25 ± 1.5 hPa`) |

Although the numerical sensor values are software-simulated rather than physical readings, all network traffic consists of genuine **MQTT 3.1.1** packets carried over **TCP port 1883**. While an off-the-shelf broker (**Eclipse Mosquitto 2.0.22**) is used in accordance with the course guidelines, all core system components—the shared publisher, multi-process launcher, central subscriber, validation/deduplication pipeline, SQLite storage layer, Streamlit dashboard, and experiment analyzer—were developed from scratch by the team. The evaluation covers normal operation (**T1**), load variation (**T2**), controlled QoS 0 vs. QoS 1 comparison with Wireshark analysis (**T3**), broker outage and automatic reconnection (**T4**), duplicate and malformed message handling (**T5**), and single-sensor connectivity loss and recovery (**T6**).

---

## 2. Design

### 2.1. System Architecture and Network Layers

```mermaid
flowchart LR
    S1["sensor_01 (Temperature)"] -->|MQTT 3.1.1 / TCP 1883| B["Eclipse Mosquitto Broker"]
    S2["sensor_02 (Humidity)"] -->|MQTT 3.1.1 / TCP 1883| B
    S3["sensor_03 (Light)"] -->|MQTT 3.1.1 / TCP 1883| B
    S4["sensor_04 (Pressure)"] -->|MQTT 3.1.1 / TCP 1883| B
    B -->|sensors/+/telemetry QoS 1| SUB["Central Python Subscriber"]
    SUB -->|WAL SQLite Write| DB[("data/sensors.db")]
    SUB -->|Raw Arrival Log| RCSV["received.csv"]
    DB -->|Read-Only URI mode=ro| UI["Streamlit Dashboard :8501"]
    UI -->|HTTP / WebSocket| BR["Web Browser"]
```

- **Protocol Stack:** MQTT operates at the application layer over TCP (transport layer, port `1883`) and IPv4 (network layer). Publishers are decoupled from subscribers: sensors only know the broker address (`config.BROKER_HOST`, configurable via the `MQTT_HOST` environment variable; `127.0.0.1` for localhost tests and the broker's LAN IPv4 address for multi-PC tests).
- **Client Isolation:** All four sensors reuse a single publisher implementation (`sensors/publisher.py`), but each runs as an independent OS process with a unique MQTT client ID (`publisher-sensor_01` through `publisher-sensor_04`) and its own TCP connection.
- **Storage and UI Separation:** SQLite is local file storage rather than a network database. Consequently, `backend/subscriber.py` (writer) and `dashboard/app.py` (read-only reader) run on the same host, while remote browsers access the dashboard over HTTP/WebSocket on TCP port `8501`.

### 2.2. Topic Tree and Message Format

```text
sensors/
├── sensor_01/telemetry
├── sensor_02/telemetry
├── sensor_03/telemetry
└── sensor_04/telemetry
```

The central subscriber subscribes to the single-level wildcard topic `sensors/+/telemetry` with `QoS 1`. Publishers always set `retain=False`. Each payload is a UTF-8 encoded JSON object containing seven mandatory fields:

```json
{
  "message_id": "6d2099d643954ffc95fea3bb3a211ba3-1",
  "sensor_id": "sensor_01",
  "type": "temperature",
  "timestamp": "2026-12-06T12:43:18.794643+00:00",
  "value": 20.67,
  "unit": "°C",
  "sequence": 1
}
```

- `message_id` (`<session_uuid>-<sequence>`): Combines a per-process `uuid.uuid4().hex` session identifier with a monotonically increasing sequence number. This prevents ID collisions across publisher restarts, enables application-layer deduplication on QoS 1 retransmissions, and allows exact sent-to-received matching in experiment logs.
- `timestamp`: UTC ISO 8601 generation time recorded at the publisher, compared against subscriber `received_at` for end-to-end latency and data freshness analysis.

### 2.3. Broker Configuration (`broker/mosquitto.conf`)

Mosquitto is configured to isolate experimental variables cleanly:
- `listener 1883 127.0.0.1`: Restricts local tests to the loopback interface (updated to `0.0.0.0` on a trusted private LAN with firewall scoping for multi-PC tests).
- `allow_anonymous true`: Simplifies controlled laboratory testing (explicitly noted as unsuitable for production in Section 6).
- `persistence false`: Disables saving broker session state to disk across restarts so in-memory persistent sessions (`clean_session=False`) during an active broker (T3) remain cleanly separated from full broker restarts (T4).
- `queue_qos0_messages false`: Explicitly prevents queuing QoS 0 messages for offline subscribers, providing a controlled contrast with QoS 1 queuing in T3.
- `connection_messages true` and `log_type all`: Produces complete broker logs for `CONNECT/CONNACK`, `SUBSCRIBE/SUBACK`, `PUBLISH`, and `PUBACK` verification.

### 2.4. Database Schema and Data Timeliness Design

The SQLite database (`data/sensors.db`, WAL mode) defines a `measurements` table with columns `message_id TEXT PRIMARY KEY NOT NULL`, `sensor_id TEXT`, `sensor_type TEXT`, `value REAL`, `unit TEXT`, `sent_at TEXT`, `received_at TEXT`, `qos INTEGER`, and `sequence INTEGER`, indexed on `(sensor_id, received_at)`.

The dashboard intentionally separates **liveness** from **measurement freshness**:
- **Latest value selection:** Ordered by `sent_at DESC` so delayed messages flushed from a broker QoS 1 queue cannot overwrite a newer reading on the card.
- **Liveness detection:** Compares `now_utc - MAX(received_at)` against `config.OFFLINE_TIMEOUT = 10 s` (five times the default `2 s` publish interval to tolerate transient jitter without false alarms): no records → `NO DATA`, `<= 10 s` → `ONLINE`, `> 10 s` → `OFFLINE`. If an `ONLINE` sensor's newest `sent_at` is older than `10 s`, an additional **`STALE DATA`** warning is displayed.

---

## 3. Implementation

- **Sensors and Shared Publisher (`sensors/`):** Each sensor module (`temperature.py`, `humidity.py`, `light.py`, `pressure.py`) exposes only a parameterless `generate_value()` function reading bounds from `config.SENSORS` without opening network connections on import. `sensors/publisher.py` lazy-loads the selected sensor via `importlib`, uses **Paho MQTT v2.x** (`CallbackAPIVersion.VERSION2`) with **MQTT 3.1.1**, exponential reconnect backoff (`1–10 s`), a `time.monotonic()` drift-free loop, and logs every generated reading to `data/experiments/<run_id>/sent_<sensor_id>.csv` with status `accepted`, `skipped_disconnected`, or `publish_error`. `sensors/run_sensors.py` launches and cleanly terminates all four independent sensor processes via `subprocess.Popen`.
- **Central Subscriber and SQLite Storage (`backend/`):** `backend/subscriber.py` connects with `clean_session=False` and a run-scoped persistent client ID (`central-subscriber-<run_id>`), re-subscribing to `sensors/+/telemetry` (`QoS 1`) in `on_connect`. Each incoming payload undergoes strict validation (UTF-8 decoding, JSON object structure, all 7 required fields, known `sensor_id`, topic–payload match, configured type/unit match, finite numeric `value`, positive integer `sequence`, and timezone-aware ISO 8601 `timestamp` normalized to UTC). Invalid payloads are logged to `subscriber_errors.log` without interrupting service. Valid arrivals are appended to `received.csv` **before** deduplication, after which `backend/database.py` (WAL mode, `busy_timeout=5000`) persists unique readings using `INSERT ... ON CONFLICT(message_id) DO NOTHING`.
- **Dashboard and Result Analyzer (`dashboard/app.py`, `tests/analyze_results.py`):** The Streamlit dashboard opens `data/sensors.db` in strict read-only URI mode (`?mode=ro`), handles missing files/tables or transient write locks gracefully, queries each configured sensor individually (avoiding global `LIMIT` starvation under load), renders four unit-isolated Matplotlib time-series charts (`plt.close` on each render), and refreshes via `@st.fragment(run_every="2s")`. An isolated demo database generator (`dashboard/demo_data.py`) supports offline UI testing behind an explicit `DEMO DATA MODE` banner. `tests/analyze_results.py` matches sender and receiver CSVs by `message_id`, computes generated and Paho-accepted delivery rates (`N/A` on zero denominator), duplicates, unmatched foreign IDs, first-arrival latency (`mean`, `median`, `p95`, `min`, `max`) with explicit negative-latency/clock-skew warnings, and exports `summary.csv` and Matplotlib comparison charts.
- **Automated Verification:** All **38 unit and live MQTT integration tests** across `test_publisher.py`, `test_qos.py`, `test_connection.py`, and `test_dashboard.py` pass when Mosquitto is running (`38 passed`).

---

## 4. Test Methodology

### 4.1. Common Test Environment
Single-machine live experiments were executed on Windows using Python 3.11–3.13, **Mosquitto 2.0.22**, MQTT 3.1.1, and `127.0.0.1:1883`. Each run used a unique `run_id`, verified subscriber `SUBACK` before starting publishers, waited a `15 s` post-publish drain window, and computed metrics via `python -m tests.analyze_results`. Packet captures were collected on the Windows Npcap loopback adapter in Wireshark using display filters `mqtt` (and `tcp.port == 1883`, `mqtt.msgtype == 1/2/3/4/8/9`) to isolate MQTT control and telemetry frames.

### 4.2. T1 — Normal Operation (`t1-normal-2s`)
- **Initial conditions:** Mosquitto active on `127.0.0.1:1883`; subscriber connected with `SUBACK`; no publishers running.
- **Steps:** Launch 4 independent publishers (`QoS 1`, `interval = 2.0 s`, 60 readings/sensor = 240 total over `120 s`), verify live dashboard reads during streaming, wait `15 s`, and analyze CSVs and SQLite counts.
- **Expected result:** 100% delivery, 0 duplicates, low latency, and all 4 sensors `ONLINE` on the dashboard.

### 4.3. T2 — Load / Traffic Variation (`t2-load-2s`, `t2-load-1s`, `t2-load-025s`)
- **Initial conditions:** Identical to T1 (`4 sensors`, `QoS 1`, `120 s` publish window).
- **Single varied parameter:** `--interval` decreased across `2.0 s` (~2 msg/s), `1.0 s` (~4 msg/s), and `0.25 s` (~16 msg/s), compared with `tests.analyze_results --compare`.
- **Expected result:** Sustained 100% delivery within host capacity, accompanied by rising median and p95 end-to-end latency under heavier traffic.

### 4.4. T3 — Controlled QoS 0 vs. QoS 1 Comparison & Wireshark
- **Scenario A (Normal):** `t3_normal_qos0` and `t3_normal_qos1` (`4 sensors`, `2.0 s`, `120 s`). Expected: ~100% delivery on healthy TCP loopback for both QoS levels; Wireshark shows no `PUBACK` for QoS 0 and a matching `PUBACK` per `PUBLISH` for QoS 1.
- **Scenario B (Offline Subscriber, Broker Active):** `t3_offline_qos0` and `t3_offline_qos1`. During active publishing, only the subscriber is stopped for `20 s` and restarted with the same `run_id` / `client_id` (`clean_session=False`). Expected: message loss during the outage under QoS 0 (`queue_qos0_messages false`); 100% queued delivery with elevated p95 latency upon reconnect under QoS 1.

### 4.5. T4 — Broker Outage and Automatic Reconnection (`t4_broker_outage_qos1`)
- **Initial conditions:** 4 sensors (`QoS 1`, `2.0 s`) and subscriber running normally.
- **Steps:** Stop Mosquitto for `20 s` mid-run and restart it without manually restarting publishers or subscriber.
- **Expected result:** Publishers remain alive and log `skipped_disconnected` during downtime; all clients automatically reconnect once the broker returns and deliver 100% of accepted readings.

### 4.6. T5 — Duplicate and Corrupted Message Handling (`t5-live-5cd9168a`)
- **Initial conditions:** Mosquitto active; subscriber running against a fresh SQLite database with `SUBACK` confirmed; normal sensor publishers stopped.
- **Steps:** Publish 6 sequential test payloads: (1) valid `sensor_03` reading, (2) exact duplicate `message_id`, (3) malformed JSON, (4) JSON missing `unit`, (5) topic–payload mismatch (`sensor_03` payload on `sensors/sensor_02/telemetry`), and (6) new valid recovery reading.
- **Expected result:** 3 raw valid arrivals in `received.csv`, 3 rejections in `subscriber_errors.log`, exactly 2 unique rows in SQLite, and uninterrupted subscriber operation.

### 4.7. T6 — Single Sensor Connectivity Loss and Recovery (`t6-sensor04-stop-reconnect`)
- **Initial conditions:** Mosquitto, subscriber, and 4 independent publisher processes (`QoS 1`, `2.0 s`) running; dashboard polling every `2.0 s`.
- **Steps:** After `30 s` baseline streaming, stop only `sensor_04` for `25 s`, then restart `sensor_04` with the same `--run-id` and stream until `t = 85 s` (+ `15 s` drain).
- **Expected result:** Dashboard marks `sensor_04` as `OFFLINE` within `10–12 s` of its last received message while `sensor_01..03` stay continuously `ONLINE`; restart generates a fresh session UUID with 0 duplicates and recovers to `ONLINE` promptly.

### 4.8. Multi-Computer (2-PC LAN) Demonstration (`lan_demo_2pc`)
- **Initial conditions:** Two physical Windows laptops connected to the same local Wi-Fi network: **PC 1 (`10.7.84.213`)** hosting Mosquitto (`listener 1883 0.0.0.0`, Windows Firewall inbound TCP `1883` and `8501` allowed on the Private profile only), `backend/subscriber.py`, WAL SQLite, Streamlit (`--server.address 0.0.0.0`), `sensor_03`, and `sensor_04`; **PC 2 (`10.7.86.104`)** configured with `$env:MQTT_HOST = "10.7.84.213"` to run `sensor_01`, `sensor_02`, and a remote browser pointing to `http://10.7.84.213:8501`.
- **Steps:** Verified TCP reachability from PC 2 via `Test-NetConnection 10.7.84.213 -Port 1883`, launched the subscriber and dashboard on PC 1, started `sensor_03`/`sensor_04` on PC 1 and `sensor_01`/`sensor_02` on PC 2 (`QoS 1`, `interval = 2.0 s`, `run_id = lan_demo_2pc`), observed live updates in PC 2's browser, collected sender CSVs from both hosts into one run folder, analyzed with `tests/analyze_results.py`, and reverted `broker/mosquitto.conf` back to `127.0.0.1`.
- **Expected result:** Remote sensors connect from PC 2's LAN IP (`10.7.86.104`), all four sensors appear `ONLINE` in PC 2's browser at `http://10.7.84.213:8501`, and Wi-Fi LAN sensors exhibit slightly higher end-to-end latency than local PC 1 sensors while preserving 100% delivery.

---

## 5. Findings

### 5.1. Master Measurement Summary (T1, T2, T3, T4, and T6 — Verified `summary.csv` Outputs)

| Run ID | Scenario | QoS | Interval (s) | Generated | Accepted | Skipped/Err | Unique Rcv | Duplicates | Delivery % (Gen) | Delivery % (Acc) | Median (ms) | p95 (ms) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `t1-normal-2s` | T1 Normal | 1 | 2.0 | 240 | 240 | 0 | 240 | 0 | 100.00 | 100.00 | 3.92 | 14.81 |
| `t2-load-2s` | T2-A Load (~2 msg/s) | 1 | 2.0 | 240 | 240 | 0 | 240 | 0 | 100.00 | 100.00 | 1.12 | 6.58 |
| `t2-load-1s` | T2-B Load (~4 msg/s) | 1 | 1.0 | 480 | 480 | 0 | 480 | 0 | 100.00 | 100.00 | 1.52 | 15.05 |
| `t2-load-025s` | T2-C Load (~16 msg/s) | 1 | 0.25 | 1920 | 1920 | 0 | 1920 | 0 | 100.00 | 100.00 | 8.58 | 26.07 |
| `t3_normal_qos0` | T3-A Normal QoS 0 | 0 | 2.0 | 244 | 244 | 0 | 244 | 0 | 100.00 | 100.00 | 2.02 | 39.61 |
| `t3_normal_qos1` | T3-A Normal QoS 1 | 1 | 2.0 | 244 | 244 | 0 | 244 | 0 | 100.00 | 100.00 | 1.52 | 11.94 |
| `t3_offline_qos0` | T3-B Offline Sub QoS 0 | 0 | 2.0 | 244 | 244 | 0 | 204 | 0 | 83.61 | 83.61 | 12.14 | 31.77 |
| `t3_offline_qos1` | T3-B Offline Sub QoS 1 | 1 | 2.0 | 240 | 240 | 0 | 240 | 0 | 100.00 | 100.00 | 4.02 | 14504.48 |
| `t4_broker_outage_qos1` | T4 Broker Outage (20s) | 1 | 2.0 | 244 | 200 | 44 | 200 | 0 | 81.97 | 100.00 | 1.02 | 25.34 |
| `t6-sensor04-stop-reconnect` | T6 Single Sensor Outage | 1 | 2.0 | 159 | 159 | 0 | 159 | 0 | 100.00 | 100.00 | 0.90 | 2.67 |
| `lan_demo_2pc` | 2-PC Wi-Fi LAN Demo | 1 | 2.0 | 2054 | 2054 | 0 | 2054 | 0 | 100.00 | 100.00 | 13.40 | 32.65 |

### 5.2. Normal Operation (T1) and Load Variation (T2)
- In **T1**, all four sensors delivered `60/60` readings (`240/240`, `100.00%`, `0` duplicates). Live dashboard verification confirmed all four sensors reported `ONLINE` with increasing SQLite row counts (`7 → 10` during streaming; `60` per sensor at completion).
- In **T2**, increasing aggregate publication rate from `2` to `4` and `16 msg/s` preserved `100.00%` delivery with `0` duplicates, while median latency rose from `1.12` to `1.52` and `8.58 ms` and p95 latency rose monotonically from **`6.58`** to **`15.05`** and **`26.07 ms`**. This demonstrates that the tested rates remained within local capacity while increased write/broker contention widened tail latency.
- **Evidence plots:** [`comparison_delivery_rate.png`](evidence/student1/live-t1-t2/t2-comparison/comparison_delivery_rate.png) · [`comparison_latency.png`](evidence/student1/live-t1-t2/t2-comparison/comparison_latency.png).

### 5.3. QoS 0 vs. QoS 1 (T3), Broker Outage (T4), and Wireshark Analysis
- **Wireshark captures:**
  - [`t3_wireshark_handshake.png`](evidence/student2/t3_wireshark_handshake.png) confirms TCP port `1883` `CONNECT/CONNACK`, wildcard `SUBSCRIBE/SUBACK` (`sensors/+/telemetry`), `PINGREQ/PINGRESP`, and four concurrent sensor connections.
  - [`t3_wireshark_qos0.png`](evidence/student2/t3_wireshark_qos0.png) vs. [`t3_wireshark_qos1.png`](evidence/student2/t3_wireshark_qos1.png) confirms that QoS 0 `PUBLISH` packets carry no packet ID and trigger no `PUBACK`, whereas every QoS 1 `PUBLISH (id=...)` is paired with a corresponding `PUBACK (id=...)`.
- **T3-A vs. T3-B:** On an uninterrupted loopback TCP connection, QoS 0 and QoS 1 both achieved `100.00%` delivery. When the subscriber was offline for `20 s` while Mosquitto remained up, QoS 0 lost **40 messages** (10 per sensor; **`83.61%`** delivery), whereas QoS 1 with `clean_session=False` queued all offline messages at the broker and delivered **`240/240` (`100.00%`)** after reconnection, causing p95 latency to spike to **`14,504.48 ms`** (max `~20.2 s`) due to intentional broker queuing delay.
- **T4 (20 s Broker Outage):** While Mosquitto was down, publishers logged **`44 skipped_disconnected`** readings (11 per sensor) without crashing. Upon broker restart, all clients automatically reconnected and delivered **`200/200` (`100.00%` of accepted; `81.97%` of generated)** with `0` duplicates.
- **Evidence plot:** [`t3_qos_comparison.png`](evidence/student4/t3_qos_comparison.png).

### 5.4. Duplicate/Invalid Messages (T5) and Single Sensor Outage (T6)

**T5 Live Validation (`t5-live-5cd9168a`):**

| Step / Published Payload | Subscriber Outcome | `received.csv` Count | `subscriber_errors.log` Count | SQLite Row Count |
|---|---|---:|---:|---:|
| 1. Valid `sensor_03` (`450.25 lux`) | `Saved` | 1 | 0 | 1 |
| 2. Exact duplicate `message_id` | `Duplicate` | 2 | 0 | 1 |
| 3. Malformed JSON | `INVALID_JSON` | 2 | 1 | 1 |
| 4. Missing `unit` field | `VALIDATION_ERROR` | 2 | 2 | 1 |
| 5. Topic–sensor mismatch | `VALIDATION_ERROR` | 2 | 3 | 1 |
| 6. New valid `sensor_03` (`452.50 lux`) | `Saved` | 3 | 3 | 2 |

All six MQTT publishes received broker `PUBACK`, yet only the two unique valid readings entered SQLite; the duplicate remained visible in `received.csv` while rejected payloads were safely logged without crashing the subscriber.

**T6 Single-Sensor Stop & Reconnect Timeline (`t6-sensor04-stop-reconnect`):**

| Fault Event | Last Received (UTC) | `OFFLINE` Observed (UTC) | Detection Time (s) | Restarted (UTC) | First New Arrival (UTC) | `ONLINE` Observed (UTC) | Recovery Time (s) |
|---|---|---|---|---|---|---|---|
| `sensor_04` stopped (25 s) | `18:21:49.414` | `18:22:01.305` | **`11.891`** | `18:22:16.338` | `18:22:16.482` | `18:22:17.345` | **`1.007`** |

Throughout the `25 s` outage of `sensor_04`, `sensor_01`, `sensor_02`, and `sensor_03` remained continuously **`ONLINE`** (`43/43` each). Restarting `sensor_04` under the same `--run-id` created a new session UUID (`65d29ba3...`, distinct from `f47a82a8...`), yielding `0` duplicates across all `30` pressure measurements and restoring `ONLINE` status in `1.007 s`.
- **Evidence plot:** [`t6_sensor04_timeline.png`](evidence/student4/live-t6/plots/t6_sensor04_timeline.png).

### 5.5. Multi-Computer (2-PC LAN) Demonstration Findings (`lan_demo_2pc`)
On 14 December 2026, two physical Windows laptops communicated over a shared Wi-Fi network (`PC 1 = 10.7.84.213`, `PC 2 = 10.7.86.104`). `Test-NetConnection 10.7.84.213 -Port 1883` returned `TcpTestSucceeded : True`, and Mosquitto logged remote client connections directly from PC 2's IPv4 address (`10.7.86.104:62792` for `publisher-sensor_01` and `10.7.86.104:51053` for `publisher-sensor_02`). Across an 18.4-minute run (`1104.6 s`), all **`2054/2054`** matched measurements were delivered (**`100.00%`**, `0` duplicates, `0` negative latencies; 92 trailing rows received after PC 2's sender CSVs were copied were cleanly isolated as `unmatched_received`).

| Sensor | Source Host | Matched Gen / Rcv | Delivery % | Median Latency (ms) | p95 Latency (ms) |
|---|---|---:|---:|---:|---:|
| `sensor_01` (Temperature) | **PC 2 (`10.7.86.104`, Wi-Fi LAN)** | `481 / 481` | 100.00 | **18.63** | **49.43** |
| `sensor_02` (Humidity) | **PC 2 (`10.7.86.104`, Wi-Fi LAN)** | `476 / 476` | 100.00 | **18.67** | **48.42** |
| `sensor_03` (Light) | **PC 1 (`10.7.84.213`, local)** | `553 / 553` | 100.00 | **9.25** | **20.13** |
| `sensor_04` (Pressure) | **PC 1 (`10.7.84.213`, local)** | `544 / 544` | 100.00 | **5.38** | **14.71** |

Remote Wi-Fi publishers on PC 2 exhibited ~`9–13 ms` higher median latency (`18.6–18.7 ms` vs. `5.4–9.3 ms`) and higher p95 tail latency (`~49 ms` vs. `15–20 ms`) than local publishers on PC 1, reflecting wireless medium access delay plus any small inter-host OS clock offset. Meanwhile, PC 2's browser rendered all four sensors as `ONLINE` with live updating time-series charts over HTTP (`http://10.7.84.213:8501`).
- **Evidence:** [`lan_broker_remote_connect.png`](evidence/lan-demo/screenshots/lan_broker_remote_connect.png) · [`lan_broker_all_four_publish.jpg`](evidence/lan-demo/screenshots/lan_broker_all_four_publish.jpg) · [`lan_pc2_sensor02_terminal.jpg`](evidence/lan-demo/screenshots/lan_pc2_sensor02_terminal.jpg) · [`lan_pc2_dashboard_cards.jpg`](evidence/lan-demo/screenshots/lan_pc2_dashboard_cards.jpg) · [`lan_pc2_dashboard_charts.jpg`](evidence/lan-demo/screenshots/lan_pc2_dashboard_charts.jpg) · [`delivery_breakdown.png`](evidence/lan-demo/plots/delivery_breakdown.png) · [`latency_distribution.png`](evidence/lan-demo/plots/latency_distribution.png).

---

## 6. Evaluation

1. **Transport Reliability (TCP) vs. Application Semantics (MQTT QoS 0/1):** T3-A confirms that over an uninterrupted TCP link, TCP's own ACKs and retransmissions already prevent packet loss for both QoS 0 and QoS 1. T3-B isolates the true advantage of MQTT QoS 1 combined with persistent sessions (`clean_session=False`): it bridges subscriber-side disconnections across separate TCP connections (`100.00%` vs. `83.61%`), trading higher delivery latency (`p95 = 14.5 s`) for zero data loss.
2. **Broker `PUBACK` vs. End-to-End Persistence:** Receiving a Paho `accepted` return code or a broker `PUBACK` only confirms the publisher-to-broker hop, not subscriber validation or SQLite commit. T5 explicitly illustrated this distinction: all 6 publishes received `PUBACK`, while only 2 valid unique records were committed to SQLite.
3. **Timeout-Based Offline Detection vs. MQTT LWT:** Marking a sensor `OFFLINE` after `10 s` of inactivity (`received_at`) indicates interrupted data flow rather than definitive proof of physical power-off (a broker outage in T4 affects all four cards simultaneously, whereas a single-sensor stop in T6 isolates only `sensor_04`). While MQTT's **Last Will and Testament (LWT)** detects abrupt TCP drops rapidly, it would not trigger if a sensor process froze while keeping its TCP socket alive; timeout monitoring directly observes end-to-end telemetry freshness. Combined with the `2 s` dashboard polling interval, the theoretical detection window is `10–12 s`, directly confirmed by the `11.891 s` T6 measurement.
4. **Limitations:**
   - **Clock synchronization:** Single-machine tests share one system clock; across multiple physical PCs, uncompensated clock skew can bias one-way latency (`received_at - sent_at`) and `STALE DATA` checks (reported transparently as warnings by both `dashboard/app.py` and `tests/analyze_results.py`).
   - **Security:** Unencrypted TCP `1883` and `allow_anonymous true` are appropriate only for isolated lab testing; production deployment is vulnerable to eavesdropping and spoofed telemetry.
   - **Simulation & single repetitions:** Sensor streams are software-simulated and each local fault/load scenario was executed once; repeating runs three times would provide tighter confidence intervals.
5. **Remaining / Future Work:** Enable TLS (`port 8883`) with client authentication and topic ACLs, replace simulated generators with physical microcontroller sensors (e.g., ESP32), add NTP clock-offset calibration for distributed latency experiments, and scale to 10+ concurrent physical clients.

---

## 7. Contributions and Resources

### 7.1. Individual Contributions

| Team Member | Student ID | Code & Testing Contributions | Experiments & Report Contributions |
|---|---|---|---|
| **Elif Gül Arslan** | `B231202061` | `sensors/temperature.py`, `sensors/publisher.py`, `sensors/run_sensors.py`, `tests/test_publisher.py`, initial repo scaffold & `TEAM_GUIDE.md` | Live T1 (Normal) & T2 (Load) experiments (`docs/evidence/student1/`), Report Sections 1, 3 (publisher), and 6 draft |
| **Rana İrem Özen** | `B241202002` | `sensors/humidity.py`, `broker/mosquitto.conf`, `tests/test_qos.py` | Live T3 (QoS 0/1) & T4 (Broker Outage) experiments, Wireshark captures (`docs/evidence/student2/`), Report Sections 2 (network/broker) and 4/5 (T3–T4) draft |
| **Vildan Karaca** | `B231202027` | `sensors/light.py`, `backend/database.py`, `backend/subscriber.py`, `tests/test_connection.py` | Live T5 (Duplicate & Invalid) validation (`docs/evidence/student3/`), live T1/T2 run execution, Report Sections 3 (backend/SQLite) and 5 (T5) draft |
| **Ayşenur Yılmaz** | `B231202019` | `sensors/pressure.py`, `dashboard/app.py`, `dashboard/demo_data.py`, `tests/analyze_results.py`, `tests/test_dashboard.py` | Live T6 (Single Sensor Outage/Reconnect) experiment, T3 & T6 report plots (`docs/evidence/student4/`), PR reviews (`#3`, `#8`, `#10`, `#11`), `README.md`, consolidated `FINAL_REPORT.md`, and presentation plan |

### 7.2. External Resources, Libraries, and AI Assistance Disclosure
- **OASIS MQTT Version 3.1.1 Specification:** https://docs.oasis-open.org/mqtt/mqtt/v3.1.1/os/mqtt-v3.1.1-os.html
- **Eclipse Mosquitto (v2.0.22, MSYS2 Windows package) & `mosquitto.conf` manual:** https://mosquitto.org/man/mosquitto-conf-5.html
- **Eclipse Paho MQTT Python Client (v2.x):** https://eclipse.dev/paho/files/paho.mqtt.python/html/
- **Streamlit (`st.fragment`) Documentation:** https://docs.streamlit.io/develop/api-reference/execution-flow/st.fragment
- **Python `sqlite3` Standard Library:** https://docs.python.org/3/library/sqlite3.html
- **Pandas, Matplotlib, and pytest Documentation:** https://pandas.pydata.org/docs/ · https://matplotlib.org/stable/ · https://docs.pytest.org/
- **Wireshark User's Guide:** https://www.wireshark.org/docs/wsug_html_chunked/
- **AI Assistance Disclosure:** Team members used AI coding assistants (Codex and Antigravity) to assist with module implementation, unit test design, experiment automation, and report drafting/editing. All generated code, automated tests (`38 passed`), live experiment measurements, and report claims were executed, inspected, and verified by the team members, and each student is prepared to explain their modules and the end-to-end system design during the live demonstration.
