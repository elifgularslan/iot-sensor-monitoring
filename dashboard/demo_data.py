"""Temporary demo SQLite database generator for testing dashboard/app.py.

Writes ONLY to ``data/dashboard_demo.db`` (never touches ``config.DB_PATH``)
using the exact ``measurements`` schema agreed in ``docs/protocol.md``.
"""

from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from config import DATA_DIR, SENSORS

DEMO_DB_PATH = DATA_DIR / "dashboard_demo.db"

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS measurements (
    message_id TEXT PRIMARY KEY NOT NULL,
    sensor_id TEXT NOT NULL,
    sensor_type TEXT NOT NULL,
    value REAL NOT NULL,
    unit TEXT NOT NULL,
    sent_at TEXT NOT NULL,
    received_at TEXT NOT NULL,
    qos INTEGER NOT NULL,
    sequence INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sensor_received
ON measurements(sensor_id, received_at);
"""


def create_demo_database(
    db_path: Path = DEMO_DB_PATH,
    now: datetime | None = None,
) -> Path:
    """Create (or reset) a demo SQLite DB covering ONLINE, STALE, NO DATA, OFFLINE."""
    current_time = now or datetime.now(timezone.utc)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    rows: list[tuple[str, str, str, float, str, str, str, int, int]] = []
    session = uuid.uuid4().hex[:8]

    # 1) sensor_01 (temperature): ONLINE — fresh measurements up to 2s ago.
    temp_cfg = SENSORS["sensor_01"]
    for seq in range(1, 21):
        age = (20 - seq) * 2 + 2
        sent_dt = current_time - timedelta(seconds=age)
        recv_dt = sent_dt + timedelta(milliseconds=35)
        val = round(23.0 + (seq % 6) * 0.45, 2)
        rows.append((
            f"demo-{session}-s1-{seq}",
            "sensor_01",
            temp_cfg["type"],
            val,
            temp_cfg["unit"],
            sent_dt.isoformat(),
            recv_dt.isoformat(),
            1,
            seq,
        ))

    # 2) sensor_02 (humidity): ONLINE + STALE DATA — arrived 3s ago, but sent 45s ago
    #    (simulates queued QoS 1 messages flushed after a subscriber reconnect).
    hum_cfg = SENSORS["sensor_02"]
    for seq in range(1, 13):
        sent_age = 45 + (12 - seq) * 2
        sent_dt = current_time - timedelta(seconds=sent_age)
        recv_dt = current_time - timedelta(seconds=3 + (12 - seq) * 0.2)
        val = round(50.0 + (seq % 5) * 1.3, 2)
        rows.append((
            f"demo-{session}-s2-{seq}",
            "sensor_02",
            hum_cfg["type"],
            val,
            hum_cfg["unit"],
            sent_dt.isoformat(),
            recv_dt.isoformat(),
            1,
            seq,
        ))

    # 3) sensor_03 (light): NO DATA — intentionally omitted to test NO DATA state.

    # 4) sensor_04 (pressure): OFFLINE — last received 25s ago (> OFFLINE_TIMEOUT=10s).
    press_cfg = SENSORS["sensor_04"]
    for seq in range(1, 16):
        age = 25 + (15 - seq) * 2
        sent_dt = current_time - timedelta(seconds=age)
        recv_dt = sent_dt + timedelta(milliseconds=42)
        val = round(1012.5 + (seq % 7) * 0.35, 2)
        rows.append((
            f"demo-{session}-s4-{seq}",
            "sensor_04",
            press_cfg["type"],
            val,
            press_cfg["unit"],
            sent_dt.isoformat(),
            recv_dt.isoformat(),
            1,
            seq,
        ))

    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(CREATE_TABLE_SQL)
        conn.execute("DELETE FROM measurements")
        conn.executemany(
            """
            INSERT INTO measurements (
                message_id, sensor_id, sensor_type, value, unit,
                sent_at, received_at, qos, sequence
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        conn.commit()
    finally:
        conn.close()

    return db_path


if __name__ == "__main__":
    created = create_demo_database()
    print(f"Demo database created at: {created}")
