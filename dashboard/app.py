"""Streamlit dashboard for the IoT Sensor Monitoring System (Student 4).

Reads the local SQLite database (read-only) populated by the MQTT subscriber,
displays latest readings, historical per-sensor charts, and ONLINE / OFFLINE /
NO DATA / STALE DATA status based on ``config.OFFLINE_TIMEOUT``.

Run from the repository root:
    python -m streamlit run dashboard/app.py
"""

from __future__ import annotations

import sqlite3
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

# Ensure repository root is importable when invoked via `streamlit run dashboard/app.py`.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config import DB_PATH, OFFLINE_TIMEOUT, PUBLISH_INTERVAL, SENSORS
from dashboard.demo_data import DEMO_DB_PATH, create_demo_database

SENSOR_LABELS = {
    "temperature": "Temperature",
    "humidity": "Relative Humidity",
    "light": "Illuminance",
    "pressure": "Atmospheric Pressure",
}

SENSOR_COLORS = {
    "sensor_01": "#d9534f",
    "sensor_02": "#0275d8",
    "sensor_03": "#f0ad4e",
    "sensor_04": "#5cb85c",
}


@dataclass(frozen=True)
class SensorStatus:
    """Computed liveness and freshness status for a single sensor."""

    state: str  # "NO DATA" | "ONLINE" | "OFFLINE"
    is_stale: bool
    inactivity_s: float | None
    measurement_age_s: float | None
    clock_skew_warning: bool
    description: str


@dataclass(frozen=True)
class SensorSnapshot:
    """Latest measurement, last arrival time, and history for one sensor."""

    sensor_id: str
    sensor_type: str
    unit: str
    min_val: float
    max_val: float
    latest_value: float | None
    latest_sent_at: datetime | None
    last_received_at: datetime | None
    latest_qos: int | None
    latest_sequence: int | None
    total_count: int
    status: SensorStatus
    history: pd.DataFrame


def parse_utc_timestamp(value: str | datetime | None) -> datetime | None:
    """Parse an ISO 8601 timestamp into a timezone-aware UTC datetime."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
    ts = pd.to_datetime(value, utc=True, format="ISO8601", errors="coerce")
    if pd.isna(ts):
        return None
    return ts.to_pydatetime()


def evaluate_sensor_status(
    last_received_at: datetime | None,
    latest_sent_at: datetime | None,
    now: datetime | None = None,
    offline_timeout: float = OFFLINE_TIMEOUT,
) -> SensorStatus:
    """Determine NO DATA / ONLINE / OFFLINE and STALE DATA status.

    Liveness is determined by ``last_received_at`` (when the subscriber last
    received a new unique measurement). Freshness of the physical reading is
    checked separately via ``latest_sent_at`` so queued old messages do not
    silently appear fresh.
    """
    current_time = now or datetime.now(timezone.utc)
    if current_time.tzinfo is None:
        current_time = current_time.replace(tzinfo=timezone.utc)

    if last_received_at is None:
        return SensorStatus(
            state="NO DATA",
            is_stale=False,
            inactivity_s=None,
            measurement_age_s=None,
            clock_skew_warning=False,
            description="No data received yet",
        )

    inactivity_s = (current_time - last_received_at).total_seconds()
    measurement_age_s = (
        (current_time - latest_sent_at).total_seconds()
        if latest_sent_at is not None
        else None
    )
    clock_skew_warning = (
        measurement_age_s is not None and measurement_age_s < -1.0
    )

    if inactivity_s <= offline_timeout:
        is_stale = (
            measurement_age_s is not None
            and measurement_age_s > offline_timeout
        )
        desc = (
            "Recent data received (measurement timestamp is old — possible queued delivery)"
            if is_stale
            else "Recent data received"
        )
        return SensorStatus(
            state="ONLINE",
            is_stale=is_stale,
            inactivity_s=inactivity_s,
            measurement_age_s=measurement_age_s,
            clock_skew_warning=clock_skew_warning,
            description=desc,
        )

    return SensorStatus(
        state="OFFLINE",
        is_stale=False,
        inactivity_s=inactivity_s,
        measurement_age_s=measurement_age_s,
        clock_skew_warning=clock_skew_warning,
        description="Data stream may be interrupted (observed inactivity)",
    )


def _open_readonly_connection(db_path: Path) -> sqlite3.Connection:
    """Open an existing SQLite database in strict read-only URI mode."""
    uri = f"{db_path.resolve().as_uri()}?mode=ro"
    return sqlite3.connect(uri, uri=True, timeout=2.0)


def load_dashboard_data(
    db_path: Path = DB_PATH,
    history_limit: int = 100,
    now: datetime | None = None,
) -> tuple[list[SensorSnapshot], str | None]:
    """Read per-sensor snapshots and recent history from SQLite (read-only).

    Returns ``(snapshots, error_message)``. Never writes to or creates the DB.
    """
    current_time = now or datetime.now(timezone.utc)

    if not db_path.exists():
        return [], f"Database file not found yet: {db_path}"

    conn: sqlite3.Connection | None = None
    try:
        conn = _open_readonly_connection(db_path)
        cursor = conn.cursor()

        table_exists = cursor.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='measurements'"
        ).fetchone()
        if table_exists is None:
            return [], "Database exists, but the `measurements` table has not been created yet."

        snapshots: list[SensorSnapshot] = []

        for sensor_id, cfg in SENSORS.items():
            total_count = int(
                cursor.execute(
                    "SELECT COUNT(*) FROM measurements WHERE sensor_id = ?",
                    (sensor_id,),
                ).fetchone()[0]
            )

            latest_row = cursor.execute(
                """
                SELECT value, unit, sent_at, received_at, qos, sequence
                FROM measurements
                WHERE sensor_id = ?
                ORDER BY sent_at DESC, sequence DESC, received_at DESC
                LIMIT 1
                """,
                (sensor_id,),
            ).fetchone()

            last_recv_row = cursor.execute(
                "SELECT MAX(received_at) FROM measurements WHERE sensor_id = ?",
                (sensor_id,),
            ).fetchone()

            history_df = pd.read_sql_query(
                """
                SELECT sent_at, received_at, value, unit, qos, sequence
                FROM measurements
                WHERE sensor_id = ?
                ORDER BY sent_at DESC
                LIMIT ?
                """,
                conn,
                params=(sensor_id, history_limit),
            )

            if not history_df.empty:
                history_df["sent_at"] = pd.to_datetime(
                    history_df["sent_at"], utc=True, format="ISO8601", errors="coerce"
                )
                history_df["received_at"] = pd.to_datetime(
                    history_df["received_at"], utc=True, format="ISO8601", errors="coerce"
                )
                history_df = history_df.dropna(subset=["sent_at"]).sort_values("sent_at")

            if latest_row is not None:
                latest_value = float(latest_row[0])
                latest_unit = str(latest_row[1])
                latest_sent_at = parse_utc_timestamp(latest_row[2])
                latest_qos = int(latest_row[4])
                latest_sequence = int(latest_row[5])
            else:
                latest_value = None
                latest_unit = str(cfg["unit"])
                latest_sent_at = None
                latest_qos = None
                latest_sequence = None

            last_received_at = (
                parse_utc_timestamp(last_recv_row[0])
                if last_recv_row is not None and last_recv_row[0] is not None
                else None
            )

            status = evaluate_sensor_status(
                last_received_at=last_received_at,
                latest_sent_at=latest_sent_at,
                now=current_time,
                offline_timeout=OFFLINE_TIMEOUT,
            )

            snapshots.append(
                SensorSnapshot(
                    sensor_id=sensor_id,
                    sensor_type=str(cfg["type"]),
                    unit=latest_unit,
                    min_val=float(cfg["min"]),
                    max_val=float(cfg["max"]),
                    latest_value=latest_value,
                    latest_sent_at=latest_sent_at,
                    last_received_at=last_received_at,
                    latest_qos=latest_qos,
                    latest_sequence=latest_sequence,
                    total_count=total_count,
                    status=status,
                    history=history_df,
                )
            )

        return snapshots, None

    except sqlite3.OperationalError as exc:
        msg = str(exc).lower()
        if "locked" in msg or "busy" in msg:
            return [], "Database is temporarily locked (write in progress). Will retry on next refresh."
        return [], f"SQLite read error: {exc}"
    except sqlite3.DatabaseError as exc:
        return [], f"Database error: {exc}"
    finally:
        if conn is not None:
            conn.close()


def _format_utc(dt: datetime | None) -> str:
    if dt is None:
        return "—"
    return dt.astimezone(timezone.utc).strftime("%H:%M:%S UTC")


def _format_seconds(seconds: float | None) -> str:
    if seconds is None:
        return "—"
    return f"{seconds:.1f} s"


def _status_badge(status: SensorStatus) -> str:
    if status.state == "ONLINE":
        badge = ":green[**ONLINE**]"
        if status.is_stale:
            badge += " · :orange[**STALE DATA**]"
        return badge
    if status.state == "OFFLINE":
        return ":red[**OFFLINE**]"
    return ":gray[**NO DATA**]"


def _render_sensor_card(snap: SensorSnapshot) -> None:
    label = SENSOR_LABELS.get(snap.sensor_type, snap.sensor_type.title())
    with st.container(border=True):
        st.markdown(f"#### {label}")
        st.caption(f"`{snap.sensor_id}` · `{snap.sensor_type}`")
        st.markdown(_status_badge(snap.status))

        value_text = (
            f"{snap.latest_value:.2f} {snap.unit}"
            if snap.latest_value is not None
            else "—"
        )
        st.metric(label="Latest Reading", value=value_text)

        st.markdown(
            f"- **Last received (`received_at`):** {_format_utc(snap.last_received_at)} "
            f"({_format_seconds(snap.status.inactivity_s)} ago)\n"
            f"- **Measurement time (`sent_at`):** {_format_utc(snap.latest_sent_at)} "
            f"(age: {_format_seconds(snap.status.measurement_age_s)})\n"
            f"- **QoS / Seq / Records:** "
            f"{snap.latest_qos if snap.latest_qos is not None else '—'} / "
            f"{snap.latest_sequence if snap.latest_sequence is not None else '—'} / "
            f"{snap.total_count}"
        )

        if snap.status.is_stale:
            st.warning(
                "Recent arrival detected, but the measurement timestamp exceeds "
                "the freshness threshold (possible queued delivery).",
                icon="⚠️",
            )
        if snap.status.clock_skew_warning:
            st.info(
                "Measurement timestamp is ahead of local clock "
                "(possible clock skew between devices).",
                icon="ℹ️",
            )
        st.caption(snap.status.description)


def _render_sensor_chart(snap: SensorSnapshot) -> None:
    label = SENSOR_LABELS.get(snap.sensor_type, snap.sensor_type.title())
    with st.container(border=True):
        st.markdown(f"**{label} (`{snap.sensor_id}`)** — Unit: `{snap.unit}`")
        if snap.history.empty:
            st.info("No historical measurements for this sensor yet.")
            return

        fig, ax = plt.subplots(figsize=(6, 2.8))
        color = SENSOR_COLORS.get(snap.sensor_id, "#3366cc")
        ax.plot(
            snap.history["sent_at"],
            snap.history["value"],
            marker="o",
            markersize=3.5,
            linewidth=1.6,
            color=color,
        )
        ax.set_xlabel("Measurement Time (UTC)")
        ax.set_ylabel(f"{label} ({snap.unit})")
        ax.grid(True, linestyle="--", alpha=0.35)
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M:%S"))
        fig.autofmt_xdate(rotation=25)
        fig.tight_layout()

        st.pyplot(fig, width="stretch")
        plt.close(fig)


def render_dashboard_content(
    db_path: Path,
    history_limit: int,
    is_demo: bool,
) -> None:
    """Render the live dashboard body (cards, charts, and recent rows)."""
    now_utc = datetime.now(timezone.utc)

    if is_demo:
        st.warning(
            f"**DEMO DATA MODE** — Displaying temporary demo database (`{db_path.name}`). "
            "Switch to **Real Database (`sensors.db`)** in the sidebar for live MQTT measurements.",
            icon="⚠️",
        )

    snapshots, error = load_dashboard_data(
        db_path=db_path,
        history_limit=history_limit,
        now=now_utc,
    )

    if error is not None:
        st.info(error)
        st.caption(
            f"Last checked: {now_utc.strftime('%Y-%m-%d %H:%M:%S UTC')} · "
            f"Target DB: `{db_path}`"
        )
        return

    online_count = sum(1 for s in snapshots if s.status.state == "ONLINE")
    offline_count = sum(1 for s in snapshots if s.status.state == "OFFLINE")
    nodata_count = sum(1 for s in snapshots if s.status.state == "NO DATA")
    total_rows = sum(s.total_count for s in snapshots)

    s1, s2, s3, s4, s5 = st.columns(5)
    s1.metric("ONLINE", online_count)
    s2.metric("OFFLINE", offline_count)
    s3.metric("NO DATA", nodata_count)
    s4.metric("Total Readings", total_rows)
    s5.metric("UTC Clock", now_utc.strftime("%H:%M:%S"))

    st.subheader("Sensor Status Cards")
    card_cols = st.columns(len(snapshots))
    for col, snap in zip(card_cols, snapshots):
        with col:
            _render_sensor_card(snap)

    st.subheader("Historical Measurement Charts")
    for row_start in range(0, len(snapshots), 2):
        chart_cols = st.columns(2)
        for col, snap in zip(chart_cols, snapshots[row_start : row_start + 2]):
            with col:
                _render_sensor_chart(snap)

    with st.expander("Latest Readings Summary (Table)", expanded=False):
        summary_rows: list[dict[str, Any]] = [
            {
                "sensor_id": s.sensor_id,
                "type": s.sensor_type,
                "status": f"{s.status.state}{' (STALE)' if s.status.is_stale else ''}",
                "latest_value": s.latest_value,
                "unit": s.unit,
                "sent_at_utc": _format_utc(s.latest_sent_at),
                "received_at_utc": _format_utc(s.last_received_at),
                "inactivity_s": (
                    round(s.status.inactivity_s, 1)
                    if s.status.inactivity_s is not None
                    else None
                ),
                "total_rows": s.total_count,
            }
            for s in snapshots
        ]
        st.dataframe(pd.DataFrame(summary_rows), width="stretch", hide_index=True)

    st.caption(
        f"Thresholds — Publish interval: {PUBLISH_INTERVAL}s · "
        f"Offline timeout: {OFFLINE_TIMEOUT}s · "
        "Note: OFFLINE reflects observed inactivity only and does not by itself "
        "prove that a sensor is physically powered off."
    )


@st.fragment(run_every="2s")
def _live_dashboard_fragment(db_path: Path, history_limit: int, is_demo: bool) -> None:
    render_dashboard_content(db_path, history_limit, is_demo)


def main() -> None:
    st.set_page_config(
        page_title="IoT Sensor Monitoring Dashboard",
        layout="wide",
    )

    st.title("IoT Sensor Monitoring Dashboard")
    st.caption(
        "Computer Networks — Project 12 | MQTT Publisher → Mosquitto Broker → "
        "Subscriber → SQLite → Streamlit Dashboard"
    )

    with st.sidebar:
        st.header("Settings")
        data_source = st.radio(
            "Data Source",
            options=["Real Database (sensors.db)", "Demo Database (dashboard_demo.db)"],
            index=0,
        )
        is_demo = data_source.startswith("Demo")
        active_db = DEMO_DB_PATH if is_demo else DB_PATH

        if is_demo:
            if st.button("Generate / Refresh Demo Data", width="stretch"):
                create_demo_database(DEMO_DB_PATH)
                st.success("Demo database refreshed.")
            elif not DEMO_DB_PATH.exists():
                create_demo_database(DEMO_DB_PATH)

        history_limit = st.slider(
            "Historical readings per sensor",
            min_value=20,
            max_value=500,
            value=100,
            step=20,
        )
        auto_refresh = st.checkbox("Auto-refresh (2s)", value=True)
        st.divider()
        st.caption(f"Active DB: `{active_db}`")

    if auto_refresh:
        _live_dashboard_fragment(active_db, history_limit, is_demo)
    else:
        render_dashboard_content(active_db, history_limit, is_demo)


if __name__ == "__main__":
    main()
