# IoT Sensor Monitoring System

**Computer Networks — Project 12**  
An end-to-end publish–subscribe IoT telemetry monitoring system built with Python, MQTT 3.1.1 (Eclipse Mosquitto + Paho MQTT v2.x), SQLite (WAL mode), and Streamlit.

```text
4 Simulated Sensor Publishers (Python, MQTT 3.1.1 / TCP 1883)
        │
        ▼
Eclipse Mosquitto Broker (broker/mosquitto.conf)
        │  sensors/+/telemetry (QoS 1)
        ▼
Central Subscriber (backend/subscriber.py: validate -> received.csv -> deduplicate)
        │
        ▼
Local SQLite Database (data/sensors.db, WAL mode, PRIMARY KEY = message_id)
        │  read-only URI (mode=ro)
        ▼
Streamlit Dashboard (dashboard/app.py: 4 cards, 4 charts, ONLINE/OFFLINE/STALE, 2s refresh)
```

---

## 1. Prerequisites

- **Python 3.12+** (tested on Windows with Python 3.11.9, 3.12.10, and 3.13.12)
- **Git**
- **Eclipse Mosquitto 2.x** (tested with Mosquitto `2.0.22`) — required to run the local or LAN MQTT broker (`mosquitto`, `mosquitto_pub`, `mosquitto_sub`)
- **Wireshark** (with Npcap on Windows) — required for packet inspection (`tcp.port == 1883`, `mqtt`)

---

## 2. Installation & Setup

Clone the repository and run all commands from the **repository root**:

```powershell
git clone https://github.com/elifgularslan/iot-sensor-monitoring.git
cd iot-sensor-monitoring
```

Create an isolated virtual environment and install dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

> **Linux / macOS:** Use `python3 -m venv .venv` and `.venv/bin/python -m pip install -r requirements.txt`.

Verify the environment:

```powershell
.\.venv\Scripts\python.exe -c "import config, paho.mqtt.client, streamlit, pandas, matplotlib, sqlite3, pytest; print('Setup OK:', list(config.SENSORS.keys()))"
```

---

## 3. Running the Full System on One Machine (Localhost)

Open **four terminals** in the repository root (using the `.venv` Python):

### Terminal 1 — MQTT Broker (Mosquitto)
```powershell
mosquitto -c broker/mosquitto.conf -v
```

### Terminal 2 — Central Subscriber & SQLite Storage
```powershell
.\.venv\Scripts\python.exe -m backend.subscriber --run-id local_demo
```
Wait until the terminal logs `SUBACK received`.

### Terminal 3 — All Four Sensor Publishers
Launch all four sensors concurrently (`sensor_01` temperature, `sensor_02` humidity, `sensor_03` light, `sensor_04` pressure):
```powershell
.\.venv\Scripts\python.exe -m sensors.run_sensors --qos 1 --interval 2 --run-id local_demo
```
Or launch an individual sensor (useful for T6 single-sensor outage tests):
```powershell
.\.venv\Scripts\python.exe -m sensors.publisher --id sensor_04 --qos 1 --interval 2 --run-id local_demo
```

### Terminal 4 — Streamlit Live Dashboard
```powershell
.\.venv\Scripts\python.exe -m streamlit run dashboard/app.py
```
Open **`http://localhost:8501`** in your browser. The dashboard defaults to the live SQLite database (`data/sensors.db`) in strict read-only mode (`mode=ro`) and refreshes every 2 seconds (`@st.fragment(run_every="2s")`).

**Clean shutdown order:** Stop publishers (`Ctrl+C`) → allow a brief drain window (e.g., 15 s in experiments) → stop subscriber (`Ctrl+C`) → stop dashboard and Mosquitto.

---

## 4. Multi-Computer (LAN) Deployment

All participating machines must be on the same trusted local network (or private hotspot/VM bridge):

1. **Broker machine:** Find its local IPv4 address via `ipconfig` (e.g., `192.168.x.y`). Temporarily update `broker/mosquitto.conf` listener from `listener 1883 127.0.0.1` to `listener 1883 0.0.0.0` (do not expose to the public internet), allow inbound **TCP 1883** on the private LAN profile in Windows Firewall, and start `mosquitto -c broker/mosquitto.conf -v`.
2. **Client machines (Publishers & Subscriber):** Verify connectivity and set `MQTT_HOST` in each PowerShell terminal before starting Python processes:
   ```powershell
   Test-NetConnection <BROKER_LAN_IP> -Port 1883
   $env:MQTT_HOST = "<BROKER_LAN_IP>"
   ```
   *(Linux/macOS: `export MQTT_HOST=<BROKER_LAN_IP>`.)*
3. **Subscriber & Dashboard machine:** SQLite is local storage, so `backend.subscriber` and `dashboard/app.py` must run on the **same machine**. To view the dashboard from another computer on the LAN, allow inbound **TCP 8501** on the private LAN profile and start Streamlit with:
   ```powershell
   .\.venv\Scripts\python.exe -m streamlit run dashboard/app.py --server.address 0.0.0.0
   ```
   Access it from any LAN browser at `http://<SUBSCRIBER_PC_IP>:8501`.
4. **Clock synchronization:** Synchronize OS clocks before multi-PC tests; any residual clock skew is reported transparently by both the dashboard and `tests/analyze_results.py`.

---

## 5. Running Automated Tests & Experiment Analysis

### Unit & Live Integration Tests (`pytest`)
- Without Mosquitto running (`37 passed, 1 skipped`):
  ```powershell
  .\.venv\Scripts\python.exe -m pytest -v
  ```
- With Mosquitto running (`38 passed`):
  ```powershell
  .\.venv\Scripts\python.exe -m pytest -v
  ```

### Experiment Log Analysis & Plots
Each experiment writes `sent_sensor_01..04.csv` and `received.csv` under `data/experiments/<run_id>/`.

- Analyze a single run (outputs CLI summary, Markdown table row, `summary.csv`, and PNG plots):
  ```powershell
  .\.venv\Scripts\python.exe -m tests.analyze_results --run-id <run_id>
  ```
- Compare multiple runs (e.g., T2 load levels or T3 QoS 0 vs QoS 1):
  ```powershell
  .\.venv\Scripts\python.exe -m tests.analyze_results --compare <run_id_1> <run_id_2> <run_id_3>
  ```

---

## 6. Repository Structure

```text
iot-sensor-monitoring/
├── config.py                   # Shared broker, topic, interval, timeout, and sensor definitions
├── requirements.txt            # Python dependencies (paho-mqtt, streamlit, pandas, matplotlib, pytest)
├── broker/
│   └── mosquitto.conf          # Local Mosquitto broker configuration
├── sensors/
│   ├── temperature.py          # sensor_01 (18–35 °C)
│   ├── humidity.py             # sensor_02 (30–80 %)
│   ├── light.py                # sensor_03 (100–1000 lux)
│   ├── pressure.py             # sensor_04 (980–1040 hPa)
│   ├── publisher.py            # Shared MQTT 3.1.1 publisher + sent CSV logger
│   └── run_sensors.py          # Multi-process launcher for all 4 sensors
├── backend/
│   ├── database.py             # WAL-mode SQLite schema + message_id deduplication
│   └── subscriber.py           # Central MQTT subscriber + validation + received.csv logger
├── dashboard/
│   ├── app.py                  # Read-only Streamlit live dashboard (ONLINE/OFFLINE/STALE)
│   └── demo_data.py            # Isolated demo DB generator (data/dashboard_demo.db)
├── tests/
│   ├── test_publisher.py       # Publisher, temperature, and launcher tests
│   ├── test_qos.py             # Humidity, broker config, and QoS harness tests
│   ├── test_connection.py      # Light sensor, SQLite, validation, and live MQTT tests
│   ├── test_dashboard.py       # Pressure sensor, dashboard logic, and analyzer tests
│   └── analyze_results.py      # Experiment CSV metrics calculator and chart generator
└── docs/
    ├── protocol.md             # Shared topic, JSON, SQLite, and CSV interface contract
    ├── FINAL_REPORT.md         # Consolidated project report draft (7-section course structure)
    ├── PRESENTATION_PLAN.md    # 10–15 minute live demo & oral defense guide
    ├── evidence/               # Curated experiment logs, CSV summaries, plots, and Wireshark captures
    └── report-parts/           # Individual report contributions (student1..4.md)
```

---

## 7. Team Responsibilities

| Member | Student ID | Sensor | Core Module(s) | Experiment Leadership |
|---|---|---|---|---|
| Elif Gül Arslan | `B231202061` | `sensor_01` (Temperature) | `sensors/publisher.py`, `sensors/run_sensors.py`, `tests/test_publisher.py` | T1 (Normal), T2 (Load) |
| Rana İrem Özen | `B241202002` | `sensor_02` (Humidity) | `broker/mosquitto.conf`, `tests/test_qos.py`, Wireshark analysis | T3 (QoS 0/1), T4 (Broker Outage) |
| Vildan Karaca | `B231202027` | `sensor_03` (Light) | `backend/database.py`, `backend/subscriber.py`, `tests/test_connection.py` | T5 (Duplicate & Invalid Messages) |
| Ayşenur Yılmaz | `B231202019` | `sensor_04` (Pressure) | `dashboard/app.py`, `dashboard/demo_data.py`, `tests/analyze_results.py`, `tests/test_dashboard.py` | T6 (Sensor Outage & Reconnect), Combined Charts |

See [`docs/FINAL_REPORT.md`](docs/FINAL_REPORT.md) for full design details, T1–T6 experimental findings, evaluation, and resource/AI disclosures.
