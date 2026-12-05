"""Unit tests for the pressure sensor, Streamlit dashboard, and result analyzer."""

import csv
import math
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from config import OFFLINE_TIMEOUT, SENSORS
from dashboard.app import (
    evaluate_sensor_status,
    load_dashboard_data,
    parse_utc_timestamp,
)
from dashboard.demo_data import CREATE_TABLE_SQL, create_demo_database
from sensors.pressure import generate_value
from tests.analyze_results import analyze_run, main as analyze_main


def test_pressure_generate_value_type_and_bounds():
    settings = SENSORS["sensor_04"]
    low, high = settings["min"], settings["max"]

    values = [generate_value() for _ in range(500)]

    assert all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in values)
    assert all(math.isfinite(v) for v in values)
    assert all(low <= v <= high for v in values)
    assert len(set(values)) > 1


def test_evaluate_sensor_status_states():
    now = datetime(2026, 12, 4, 12, 0, 30, tzinfo=timezone.utc)

    no_data = evaluate_sensor_status(None, None, now=now, offline_timeout=OFFLINE_TIMEOUT)
    assert no_data.state == "NO DATA"
    assert not no_data.is_stale

    online_exact = evaluate_sensor_status(
        last_received_at=now - timedelta(seconds=10),
        latest_sent_at=now - timedelta(seconds=10),
        now=now,
        offline_timeout=10,
    )
    assert online_exact.state == "ONLINE"
    assert not online_exact.is_stale

    offline = evaluate_sensor_status(
        last_received_at=now - timedelta(seconds=10.5),
        latest_sent_at=now - timedelta(seconds=11),
        now=now,
        offline_timeout=10,
    )
    assert offline.state == "OFFLINE"
    assert not offline.is_stale

    stale = evaluate_sensor_status(
        last_received_at=now - timedelta(seconds=2),
        latest_sent_at=now - timedelta(seconds=45),
        now=now,
        offline_timeout=10,
    )
    assert stale.state == "ONLINE"
    assert stale.is_stale

    skew = evaluate_sensor_status(
        last_received_at=now - timedelta(seconds=1),
        latest_sent_at=now + timedelta(seconds=5),
        now=now,
        offline_timeout=10,
    )
    assert skew.state == "ONLINE"
    assert skew.clock_skew_warning


def test_load_dashboard_missing_db_does_not_create_file(tmp_path):
    missing = tmp_path / "does_not_exist.db"
    snapshots, error = load_dashboard_data(db_path=missing)

    assert snapshots == []
    assert error is not None
    assert not missing.exists()


def test_load_dashboard_missing_table(tmp_path):
    empty_db = tmp_path / "empty.db"
    conn = sqlite3.connect(empty_db)
    conn.close()

    snapshots, error = load_dashboard_data(db_path=empty_db)
    assert snapshots == []
    assert error is not None and "measurements" in error


def test_load_dashboard_demo_covers_all_four_states(tmp_path):
    now = datetime(2026, 12, 4, 15, 0, 0, tzinfo=timezone.utc)
    demo_db = create_demo_database(db_path=tmp_path / "demo.db", now=now)

    snapshots, error = load_dashboard_data(db_path=demo_db, history_limit=50, now=now)
    assert error is None
    assert [s.sensor_id for s in snapshots] == list(SENSORS.keys())

    by_id = {s.sensor_id: s for s in snapshots}
    assert by_id["sensor_01"].status.state == "ONLINE"
    assert not by_id["sensor_01"].status.is_stale
    assert by_id["sensor_02"].status.state == "ONLINE"
    assert by_id["sensor_02"].status.is_stale
    assert by_id["sensor_03"].status.state == "NO DATA"
    assert by_id["sensor_03"].latest_value is None
    assert by_id["sensor_04"].status.state == "OFFLINE"


def test_latest_measurement_uses_sent_at_not_received_at(tmp_path):
    """An old queued reading arriving later must not overwrite a newer measurement."""
    db_path = tmp_path / "queue_order.db"
    now = datetime(2026, 12, 4, 16, 0, 0, tzinfo=timezone.utc)

    newer_sent = now - timedelta(seconds=5)
    newer_recv = now - timedelta(seconds=4)
    older_sent = now - timedelta(seconds=50)
    later_recv = now - timedelta(seconds=1)  # Arrived AFTER the newer measurement!

    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(CREATE_TABLE_SQL)
        conn.executemany(
            """
            INSERT INTO measurements (
                message_id, sensor_id, sensor_type, value, unit,
                sent_at, received_at, qos, sequence
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    "m-new",
                    "sensor_04",
                    "pressure",
                    1015.5,
                    "hPa",
                    newer_sent.isoformat(),
                    newer_recv.isoformat(),
                    1,
                    2,
                ),
                (
                    "m-old-queued",
                    "sensor_04",
                    "pressure",
                    1001.0,
                    "hPa",
                    older_sent.isoformat(),
                    later_recv.isoformat(),
                    1,
                    1,
                ),
            ],
        )
        conn.commit()
    finally:
        conn.close()

    snapshots, error = load_dashboard_data(db_path=db_path, now=now)
    assert error is None
    s4 = next(s for s in snapshots if s.sensor_id == "sensor_04")
    assert s4.latest_value == 1015.5
    assert s4.latest_sent_at == parse_utc_timestamp(newer_sent.isoformat())
    assert s4.last_received_at == parse_utc_timestamp(later_recv.isoformat())
    assert s4.status.state == "ONLINE"
    assert not s4.status.is_stale


def test_fast_sensor_does_not_hide_slow_sensor(tmp_path):
    """Per-sensor queries prevent a high-rate sensor from crowding out others."""
    db_path = tmp_path / "rates.db"
    now = datetime(2026, 12, 4, 17, 0, 0, tzinfo=timezone.utc)

    rows = []
    for i in range(1, 151):
        t = (now - timedelta(seconds=151 - i)).isoformat()
        rows.append((f"fast-{i}", "sensor_01", "temperature", 24.0, "°C", t, t, 1, i))
    t4 = (now - timedelta(seconds=3)).isoformat()
    rows.append(("slow-1", "sensor_04", "pressure", 1013.2, "hPa", t4, t4, 1, 1))

    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(CREATE_TABLE_SQL)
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

    snapshots, error = load_dashboard_data(db_path=db_path, history_limit=20, now=now)
    assert error is None
    by_id = {s.sensor_id: s for s in snapshots}
    assert by_id["sensor_01"].total_count == 150
    assert len(by_id["sensor_01"].history) == 20
    assert by_id["sensor_04"].total_count == 1
    assert by_id["sensor_04"].latest_value == 1013.2
    assert by_id["sensor_04"].status.state == "ONLINE"


def _write_csv(path, fieldnames, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def test_analyze_results_guide_verification_example(tmp_path):
    """Exact verification example from TEAM_GUIDE.md Section 8.5.

    5 generated (4 accepted, 1 skipped_disconnected); 3 of 4 accepted received
    with 1 duplicate (4 total matched arrivals), plus 1 foreign unmatched ID.
    Expected: delivery(gen)=60%, missing(gen)=40%, delivery(acc)=75%, dup=1.
    """
    run_id = "guide_example"
    run_dir = tmp_path / run_id
    t0 = datetime(2026, 12, 5, 12, 0, 0, tzinfo=timezone.utc)

    sent_cols = ["run_id", "message_id", "sensor_id", "sequence", "sent_at", "qos", "send_status"]
    recv_cols = ["run_id", "message_id", "sensor_id", "sequence", "sent_at", "received_at", "qos"]

    sent_rows = [
        {"run_id": run_id, "message_id": "m1", "sensor_id": "sensor_01", "sequence": 1, "sent_at": (t0 + timedelta(seconds=0)).isoformat(), "qos": 1, "send_status": "accepted"},
        {"run_id": run_id, "message_id": "m2", "sensor_id": "sensor_01", "sequence": 2, "sent_at": (t0 + timedelta(seconds=2)).isoformat(), "qos": 1, "send_status": "accepted"},
        {"run_id": run_id, "message_id": "m3", "sensor_id": "sensor_04", "sequence": 1, "sent_at": (t0 + timedelta(seconds=4)).isoformat(), "qos": 1, "send_status": "accepted"},
        {"run_id": run_id, "message_id": "m4", "sensor_id": "sensor_04", "sequence": 2, "sent_at": (t0 + timedelta(seconds=6)).isoformat(), "qos": 1, "send_status": "accepted"},
        {"run_id": run_id, "message_id": "m5", "sensor_id": "sensor_04", "sequence": 3, "sent_at": (t0 + timedelta(seconds=8)).isoformat(), "qos": 1, "send_status": "skipped_disconnected"},
    ]
    _write_csv(run_dir / "sent_sensor_01.csv", sent_cols, sent_rows[:2])
    _write_csv(run_dir / "sent_sensor_04.csv", sent_cols, sent_rows[2:])

    recv_rows = [
        # m1 arrives at +20 ms, then duplicate arrives at +500 ms (first arrival must win)
        {"run_id": run_id, "message_id": "m1", "sensor_id": "sensor_01", "sequence": 1, "sent_at": sent_rows[0]["sent_at"], "received_at": (t0 + timedelta(seconds=0, milliseconds=20)).isoformat(), "qos": 1},
        {"run_id": run_id, "message_id": "m1", "sensor_id": "sensor_01", "sequence": 1, "sent_at": sent_rows[0]["sent_at"], "received_at": (t0 + timedelta(seconds=0, milliseconds=500)).isoformat(), "qos": 1},
        # m2 arrives at +40 ms
        {"run_id": run_id, "message_id": "m2", "sensor_id": "sensor_01", "sequence": 2, "sent_at": sent_rows[1]["sent_at"], "received_at": (t0 + timedelta(seconds=2, milliseconds=40)).isoformat(), "qos": 1},
        # m3 arrives at +60 ms; m4 is lost; m5 was skipped
        {"run_id": run_id, "message_id": "m3", "sensor_id": "sensor_04", "sequence": 1, "sent_at": sent_rows[2]["sent_at"], "received_at": (t0 + timedelta(seconds=4, milliseconds=60)).isoformat(), "qos": 1},
        # Foreign ID from another manual test (must not inflate delivery rate)
        {"run_id": run_id, "message_id": "foreign-99", "sensor_id": "sensor_01", "sequence": 99, "sent_at": t0.isoformat(), "received_at": (t0 + timedelta(milliseconds=10)).isoformat(), "qos": 1},
    ]
    _write_csv(run_dir / "received.csv", recv_cols, recv_rows)

    result = analyze_run(run_id, experiments_dir=tmp_path, write_csv=True, make_plots=True)
    ov = result.overall

    assert ov.generated == 5
    assert ov.accepted == 4
    assert ov.skipped_disconnected == 1
    assert ov.publish_error == 0
    assert ov.received_total == 4
    assert ov.received_unique == 3
    assert ov.duplicates == 1
    assert ov.unmatched_received == 1
    assert ov.delivery_rate_generated_pct == pytest.approx(60.0)
    assert ov.missing_rate_generated_pct == pytest.approx(40.0)
    assert ov.delivery_rate_accepted_pct == pytest.approx(75.0)
    assert ov.latency_samples == 3
    assert ov.latency_mean_ms == pytest.approx(40.0)
    assert ov.latency_median_ms == pytest.approx(40.0)
    assert ov.negative_latency_count == 0
    assert result.summary_csv_path is not None and result.summary_csv_path.exists()
    assert result.plot_paths is not None and len(result.plot_paths) == 2
    assert all(p.exists() for p in result.plot_paths)


def test_analyze_results_negative_latency_and_zero_denominator(tmp_path):
    """Negative latency must be warned (not hidden); zero denominator -> N/A."""
    run_id = "edge_cases"
    run_dir = tmp_path / run_id
    t0 = datetime(2026, 12, 5, 13, 0, 0, tzinfo=timezone.utc)

    sent_cols = ["run_id", "message_id", "sensor_id", "sequence", "sent_at", "qos", "send_status"]
    recv_cols = ["run_id", "message_id", "sensor_id", "sequence", "sent_at", "received_at", "qos"]

    _write_csv(
        run_dir / "sent_sensor_04.csv",
        sent_cols,
        [
            {"run_id": run_id, "message_id": "neg1", "sensor_id": "sensor_04", "sequence": 1, "sent_at": t0.isoformat(), "qos": 0, "send_status": "skipped_disconnected"},
        ],
    )
    _write_csv(
        run_dir / "received.csv",
        recv_cols,
        [
            # Received timestamp earlier than sent_at -> negative latency (-150 ms)
            {"run_id": run_id, "message_id": "neg1", "sensor_id": "sensor_04", "sequence": 1, "sent_at": t0.isoformat(), "received_at": (t0 - timedelta(milliseconds=150)).isoformat(), "qos": 0},
        ],
    )

    result = analyze_run(run_id, experiments_dir=tmp_path, write_csv=True, make_plots=False)
    ov = result.overall
    assert ov.accepted == 0
    assert ov.delivery_rate_accepted_pct is None
    assert ov.received_not_accepted == 1
    assert ov.negative_latency_count == 1
    assert ov.latency_min_ms == pytest.approx(-150.0)
    assert any("negative" in w.lower() for w in result.warnings)
    assert any("not 'accepted'" in w for w in result.warnings)

    csv_text = result.summary_csv_path.read_text(encoding="utf-8")
    assert "N/A" in csv_text


def test_analyze_results_missing_columns_raises(tmp_path):
    run_dir = tmp_path / "bad_schema"
    _write_csv(run_dir / "sent_sensor_01.csv", ["run_id", "message_id"], [{"run_id": "bad_schema", "message_id": "x1"}])

    with pytest.raises(ValueError, match="missing required columns"):
        analyze_run("bad_schema", experiments_dir=tmp_path, write_csv=False, make_plots=False)


def test_analyze_results_compare_cli(tmp_path):
    sent_cols = ["run_id", "message_id", "sensor_id", "sequence", "sent_at", "qos", "send_status"]
    recv_cols = ["run_id", "message_id", "sensor_id", "sequence", "sent_at", "received_at", "qos"]
    t0 = datetime(2026, 12, 5, 14, 0, 0, tzinfo=timezone.utc)

    for run_id, qos, drop_second in [("qos0_r1", 0, True), ("qos1_r1", 1, False)]:
        rdir = tmp_path / run_id
        s_rows = [
            {"run_id": run_id, "message_id": f"{run_id}-1", "sensor_id": "sensor_04", "sequence": 1, "sent_at": t0.isoformat(), "qos": qos, "send_status": "accepted"},
            {"run_id": run_id, "message_id": f"{run_id}-2", "sensor_id": "sensor_04", "sequence": 2, "sent_at": (t0 + timedelta(seconds=2)).isoformat(), "qos": qos, "send_status": "accepted"},
        ]
        _write_csv(rdir / "sent_sensor_04.csv", sent_cols, s_rows)
        r_rows = [
            {"run_id": run_id, "message_id": f"{run_id}-1", "sensor_id": "sensor_04", "sequence": 1, "sent_at": t0.isoformat(), "received_at": (t0 + timedelta(milliseconds=25)).isoformat(), "qos": qos},
        ]
        if not drop_second:
            r_rows.append(
                {"run_id": run_id, "message_id": f"{run_id}-2", "sensor_id": "sensor_04", "sequence": 2, "sent_at": (t0 + timedelta(seconds=2)).isoformat(), "received_at": (t0 + timedelta(seconds=2, milliseconds=35)).isoformat(), "qos": qos}
            )
        _write_csv(rdir / "received.csv", recv_cols, r_rows)

    exit_code = analyze_main(["--compare", "qos0_r1", "qos1_r1", "--experiments-dir", str(tmp_path)])
    assert exit_code == 0
    comp_dir = tmp_path / "comparisons"
    assert (comp_dir / "comparison_summary.csv").exists()
    assert (comp_dir / "comparison_delivery_rate.png").exists()
    assert (comp_dir / "comparison_latency.png").exists()
