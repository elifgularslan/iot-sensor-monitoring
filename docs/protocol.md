# Shared interface (proposal)

Topic: `sensors/<sensor_id>/telemetry`; subscription: `sensors/+/telemetry`.

Example JSON:
```json
{"message_id":"session-uuid-1","sensor_id":"sensor_01","type":"temperature","timestamp":"2026-12-01T12:00:00+00:00","value":24.5,"unit":"°C","sequence":1}
```

Use UTC timestamps, unique message IDs across process restarts, and retain=false. Publisher QoS is configurable (0/1), subscriber requests QoS 1. Deduplicate by message_id. Default interval 2 seconds, inactivity threshold 10 seconds. Inactivity is not proof of physical disconnection.

Proposed SQLite table `measurements`: message_id TEXT PRIMARY KEY, sensor_id TEXT, sensor_type TEXT, value REAL, unit TEXT, sent_at TEXT, received_at TEXT, qos INTEGER, sequence INTEGER. Store timestamps in UTC. Backend owns writes; dashboard reads locally.

For experiments record generated messages and raw valid arrivals separately, before deduplication. Distinguish skipped sends while disconnected from delivery failures. Keep run identifiers and actual timestamps. These are design choices, not implemented features.
