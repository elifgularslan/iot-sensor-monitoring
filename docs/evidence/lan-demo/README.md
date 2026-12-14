# Multi-Computer (2-PC LAN) Live Demonstration Evidence

- **Date:** 14 December 2026
- **Run ID:** `lan_demo_2pc`
- **Network:** Shared local Wi-Fi network (two physical Windows laptops)
- **Broker:** Eclipse Mosquitto `2.0.22` (`MQTT 3.1.1`, `QoS 1`, `interval = 2.0 s`, temporary `listener 1883 0.0.0.0` reverted to `127.0.0.1` after test)

## Machine Roles & Topology

| Host | Local IPv4 | Running Components |
|---|---|---|
| **PC 1** | `10.7.84.213` | Mosquitto broker (`:1883`), central subscriber (`backend/subscriber.py`), WAL SQLite (`data/sensors.db`), Streamlit dashboard (`:8501`, `--server.address 0.0.0.0`), `sensor_03` (light), `sensor_04` (pressure) |
| **PC 2** | `10.7.86.104` | Remote `sensor_01` (temperature) & `sensor_02` (humidity) via `$env:MQTT_HOST = "10.7.84.213"`, remote web browser viewing `http://10.7.84.213:8501` |

## Key Observed Results (`summary.csv`)

- **Connectivity check:** `Test-NetConnection 10.7.84.213 -Port 1883` from PC 2 returned `TcpTestSucceeded : True`.
- **Overall matched delivery:** `2054 / 2054` (`100.00%`), `0` duplicates, `0` skipped/errors over `1104.6 s` (~18.4 min), median latency **`13.40 ms`**, p95 **`32.65 ms`** (`0` negative latencies).
  - *(Note: 92 additional rows in `received.csv` arrived after PC 2's sender CSVs were copied and were cleanly isolated as `unmatched_received` by `tests/analyze_results.py`.)*
- **Remote (PC 2 over Wi-Fi) vs. Local (PC 1) latency comparison:**
  - `sensor_01` (PC 2 → PC 1): `481/481` (`100.00%`), median **`18.63 ms`**, p95 **`49.43 ms`**
  - `sensor_02` (PC 2 → PC 1): `476/476` (`100.00%`), median **`18.67 ms`**, p95 **`48.42 ms`**
  - `sensor_03` (PC 1 local): `553/553` (`100.00%`), median **`9.25 ms`**, p95 **`20.13 ms`**
  - `sensor_04` (PC 1 local): `544/544` (`100.00%`), median **`5.38 ms`**, p95 **`14.71 ms`**

## Evidence Files
- `summary.csv`, `analyze_output.txt`
- `plots/delivery_breakdown.png`, `plots/latency_distribution.png`
- `screenshots/lan_broker_remote_connect.png` (Mosquitto accepting `10.7.86.104` for `publisher-sensor_01` & `publisher-sensor_02`)
- `screenshots/lan_broker_all_four_publish.jpg` (All 4 sensors live QoS 1 `PUBLISH`/`PUBACK` + `PINGREQ`/`PINGRESP`)
- `screenshots/lan_pc2_sensor02_terminal.jpg` (PC 2 terminal with `$env:MQTT_HOST = "10.7.84.213"` publishing `sensor_02`)
- `screenshots/lan_pc2_dashboard_cards.jpg` (PC 2 browser at `http://10.7.84.213:8501` showing all 4 cards `ONLINE`)
- `screenshots/lan_pc2_dashboard_charts.jpg` (PC 2 browser at `http://10.7.84.213:8501` showing all 4 live historical charts)
