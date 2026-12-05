import sqlite3
from pathlib import Path
from typing import Any

from config import DB_PATH


def _connect(db_path: Path | str = DB_PATH) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=5.0)
    conn.execute("PRAGMA busy_timeout = 5000;")
    return conn


def init_database(db_path: Path | str = DB_PATH) -> Path:
    """Initialize the SQLite database, enable WAL mode, and create the measurements table."""
    path = Path(db_path)
    conn = _connect(path)
    try:
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute(
            """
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
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_sensor_received
            ON measurements(sensor_id, received_at);
            """
        )
        conn.commit()
    finally:
        conn.close()
    return path


def insert_measurement(
    data: dict[str, Any],
    qos: int,
    received_at: str,
    db_path: Path | str = DB_PATH,
) -> bool:
    """Insert a validated measurement. Returns True if inserted, False if message_id already exists."""
    conn = _connect(db_path)
    try:
        cursor = conn.execute(
            """
            INSERT INTO measurements (
                message_id,
                sensor_id,
                sensor_type,
                value,
                unit,
                sent_at,
                received_at,
                qos,
                sequence
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(message_id) DO NOTHING;
            """,
            (
                data["message_id"],
                data["sensor_id"],
                data["type"],
                float(data["value"]),
                data["unit"],
                data["timestamp"],
                received_at,
                int(qos),
                int(data["sequence"]),
            ),
        )
        conn.commit()
        return cursor.rowcount == 1
    finally:
        conn.close()