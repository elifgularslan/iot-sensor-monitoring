# IoT Sensor Monitoring System

Computer Networks — Project 12. Four simulated sensors, MQTT, SQLite and Streamlit. This repository is an initial scaffold, not a working monitoring application yet.

## Setup
Install Python 3.12 and Git. From the project root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

Linux/macOS: use `.venv/bin/python` instead. Select the virtual environment in VS Code. Mosquitto must be installed separately for local broker testing.

## Team responsibilities
| Person | Sensor | Module | Experiment |
|---|---|---|---|
| 1 | Temperature | Publisher | Normal operation and load |
| 2 | Humidity | Broker/network | QoS 0/1 |
| 3 | Light | Subscriber/database | Duplicate and invalid messages |
| 4 | Pressure | Dashboard | Offline and reconnect |

## Common interface
Each sensor module will expose `generate_value()` returning a number. The shared publisher will construct messages and publish to `sensors/<sensor_id>/telemetry`. See `docs/protocol.md`. All team members should agree on changes to this interface before merging.

## Workflow
Create a feature branch, commit changes, open a pull request into main. Run commands from the repository root. Do not commit virtual environments or runtime data. Keep selected experiment evidence under docs/evidence.

## Project requirements
Compare QoS 0 and 1, test normal operation, load, sensor disconnection, broker outage and reconnect. Record generated and received message IDs, timestamps and duplicates. Demonstrate across physical computers or VMs. Document external resources and AI assistance in the final report.
