"""Experiment log analyzer and chart generator (Student 4).

Reads sender CSV logs (``sent_sensor_*.csv``) and receiver CSV log
(``received.csv``) under ``data/experiments/<run_id>/``, validates the shared
schema from ``TEAM_GUIDE.md`` Section 4.5, computes message-ID-based delivery,
duplicate, and first-arrival latency metrics, writes ``summary.csv``, and
generates Matplotlib figures for the report.

Usage from the repository root:
    python -m tests.analyze_results --run-id <run_id>
    python -m tests.analyze_results --compare <run_id_1> <run_id_2> ...
"""

from __future__ import annotations

import argparse
import csv
import math
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

# Ensure repository root is importable when invoked as a script or module.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config import DATA_DIR

EXPERIMENTS_DIR = DATA_DIR / "experiments"

SENT_REQUIRED_COLUMNS = {
    "run_id",
    "message_id",
    "sensor_id",
    "sequence",
    "sent_at",
    "qos",
    "send_status",
}

RECEIVED_REQUIRED_COLUMNS = {
    "run_id",
    "message_id",
    "sensor_id",
    "sequence",
    "sent_at",
    "received_at",
    "qos",
}


@dataclass(frozen=True)
class MetricsSummary:
    """Computed metrics for a run overall or for a single sensor."""

    run_id: str
    scope: str  # "overall" or a sensor_id
    qos: str
    generated: int
    accepted: int
    skipped_disconnected: int
    publish_error: int
    other_send_status: int
    received_total: int
    received_unique: int
    duplicates: int
    unmatched_received: int
    received_not_accepted: int
    delivery_rate_generated_pct: float | None
    missing_rate_generated_pct: float | None
    delivery_rate_accepted_pct: float | None
    latency_samples: int
    latency_mean_ms: float | None
    latency_median_ms: float | None
    latency_p95_ms: float | None
    latency_min_ms: float | None
    latency_max_ms: float | None
    negative_latency_count: int
    duration_s: float | None
    generated_rate_mps: float | None


@dataclass
class RunAnalysis:
    """Full analysis result for a single experiment run."""

    run_id: str
    run_dir: Path
    overall: MetricsSummary
    per_sensor: list[MetricsSummary]
    first_arrivals_df: pd.DataFrame
    warnings: list[str]
    summary_csv_path: Path | None = None
    plot_paths: list[Path] | None = None


def _fmt_metric(value: float | None, decimals: int = 2) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "N/A"
    return f"{value:.{decimals}f}"


def _load_sender_logs(run_dir: Path, warnings: list[str]) -> pd.DataFrame:
    sent_files = sorted(run_dir.glob("sent_sensor_*.csv"))
    if not sent_files:
        raise FileNotFoundError(
            f"No sender CSV files matching 'sent_sensor_*.csv' found in {run_dir}"
        )

    frames: list[pd.DataFrame] = []
    for path in sent_files:
        if path.stat().st_size == 0:
            warnings.append(f"Empty sender CSV file skipped: {path.name}")
            continue
        df = pd.read_csv(path, dtype={"run_id": str, "message_id": str, "sensor_id": str, "send_status": str})
        missing_cols = SENT_REQUIRED_COLUMNS - set(df.columns)
        if missing_cols:
            raise ValueError(
                f"Sender CSV {path.name} is missing required columns: {sorted(missing_cols)}"
            )
        if df.empty:
            warnings.append(f"Sender CSV has header only (0 rows): {path.name}")
            continue
        df["source_file"] = path.name
        frames.append(df)

    if not frames:
        warnings.append("All sender CSV files contain 0 data rows.")
        return pd.DataFrame(columns=list(SENT_REQUIRED_COLUMNS) + ["source_file"])

    combined = pd.concat(frames, ignore_index=True)
    combined["message_id"] = combined["message_id"].astype(str).str.strip()
    combined["send_status"] = combined["send_status"].astype(str).str.strip()

    empty_ids = (combined["message_id"] == "") | combined["message_id"].isna()
    if empty_ids.any():
        warnings.append(f"Dropped {int(empty_ids.sum())} sender row(s) with empty message_id.")
        combined = combined.loc[~empty_ids].copy()

    dup_sender_mask = combined.duplicated(subset=["message_id"], keep="first")
    if dup_sender_mask.any():
        warnings.append(
            f"Found {int(dup_sender_mask.sum())} duplicate message_id row(s) across sender CSVs; "
            "keeping first occurrence per message_id."
        )
        combined = combined.loc[~dup_sender_mask].copy()

    combined["sent_at_dt"] = pd.to_datetime(
        combined["sent_at"], utc=True, format="ISO8601", errors="coerce"
    )
    bad_ts = combined["sent_at_dt"].isna().sum()
    if bad_ts:
        warnings.append(f"{int(bad_ts)} sender row(s) have unparseable sent_at timestamps.")

    return combined


def _load_receiver_log(run_dir: Path, warnings: list[str]) -> pd.DataFrame:
    recv_path = run_dir / "received.csv"
    if not recv_path.exists():
        warnings.append(
            f"Receiver CSV 'received.csv' is missing in {run_dir}; treating received counts as 0."
        )
        return pd.DataFrame(columns=list(RECEIVED_REQUIRED_COLUMNS))

    if recv_path.stat().st_size == 0:
        warnings.append("Receiver CSV 'received.csv' is empty (0 bytes).")
        return pd.DataFrame(columns=list(RECEIVED_REQUIRED_COLUMNS))

    df = pd.read_csv(recv_path, dtype={"run_id": str, "message_id": str, "sensor_id": str})
    missing_cols = RECEIVED_REQUIRED_COLUMNS - set(df.columns)
    if missing_cols:
        raise ValueError(
            f"Receiver CSV received.csv is missing required columns: {sorted(missing_cols)}"
        )

    if df.empty:
        warnings.append("Receiver CSV 'received.csv' has header only (0 rows).")
        return df

    df["message_id"] = df["message_id"].astype(str).str.strip()
    df["sent_at_dt"] = pd.to_datetime(
        df["sent_at"], utc=True, format="ISO8601", errors="coerce"
    )
    df["received_at_dt"] = pd.to_datetime(
        df["received_at"], utc=True, format="ISO8601", errors="coerce"
    )

    bad_recv = df["received_at_dt"].isna().sum()
    if bad_recv:
        warnings.append(f"{int(bad_recv)} receiver row(s) have unparseable received_at timestamps.")

    return df


def _compute_metrics_for_slice(
    run_id: str,
    scope: str,
    sent_df: pd.DataFrame,
    recv_df: pd.DataFrame,
    warnings: list[str],
    record_warnings: bool = True,
) -> tuple[MetricsSummary, pd.DataFrame]:
    generated_ids = set(sent_df["message_id"]) if not sent_df.empty else set()
    generated = len(generated_ids)

    accepted_ids = (
        set(sent_df.loc[sent_df["send_status"] == "accepted", "message_id"])
        if not sent_df.empty
        else set()
    )
    skipped_ids = (
        set(sent_df.loc[sent_df["send_status"] == "skipped_disconnected", "message_id"])
        if not sent_df.empty
        else set()
    )
    error_ids = (
        set(sent_df.loc[sent_df["send_status"] == "publish_error", "message_id"])
        if not sent_df.empty
        else set()
    )
    known_ids = accepted_ids | skipped_ids | error_ids
    other_send_status = len(generated_ids - known_ids)

    if record_warnings and other_send_status > 0:
        unexpected = sorted(
            set(sent_df["send_status"].unique())
            - {"accepted", "skipped_disconnected", "publish_error"}
        )
        warnings.append(
            f"Unexpected send_status values in sender logs ({other_send_status} rows): {unexpected}"
        )

    if not recv_df.empty:
        matched_mask = recv_df["message_id"].isin(generated_ids)
        matched_recv = recv_df.loc[matched_mask].copy()
        unmatched_received = int((~matched_mask).sum())
    else:
        matched_recv = pd.DataFrame(columns=list(RECEIVED_REQUIRED_COLUMNS))
        unmatched_received = 0

    if record_warnings and unmatched_received > 0:
        warnings.append(
            f"{unmatched_received} row(s) in received.csv did not match any generated "
            f"message_id for run '{run_id}' (counted separately as unmatched_received)."
        )

    received_total = len(matched_recv)
    received_ids = set(matched_recv["message_id"]) if not matched_recv.empty else set()
    received_unique = len(received_ids)
    duplicates = received_total - received_unique

    accepted_count = len(accepted_ids)
    received_accepted = len(received_ids & accepted_ids)
    received_not_accepted = len(received_ids - accepted_ids)

    if record_warnings and received_not_accepted > 0:
        warnings.append(
            f"{received_not_accepted} message_id(s) were received even though their "
            "sender send_status was not 'accepted' — inspect sender/broker logs."
        )

    delivery_rate_generated = (
        100.0 * received_unique / generated if generated > 0 else None
    )
    missing_rate_generated = (
        100.0 * (generated - received_unique) / generated if generated > 0 else None
    )
    delivery_rate_accepted = (
        100.0 * received_accepted / accepted_count if accepted_count > 0 else None
    )

    # First-arrival end-to-end latency per unique matched message_id.
    if not matched_recv.empty and "received_at_dt" in matched_recv.columns:
        valid_recv = matched_recv.dropna(subset=["received_at_dt"])
        first_recv = (
            valid_recv.sort_values("received_at_dt")
            .groupby("message_id", as_index=False)
            .first()[["message_id", "sensor_id", "received_at_dt", "qos"]]
        )
        sent_lookup = sent_df[["message_id", "sent_at_dt", "send_status"]].drop_duplicates(
            subset=["message_id"]
        )
        first_arrivals = first_recv.merge(sent_lookup, on="message_id", how="left")
        valid_lat = first_arrivals.dropna(subset=["sent_at_dt", "received_at_dt"]).copy()
        valid_lat["latency_ms"] = (
            (valid_lat["received_at_dt"] - valid_lat["sent_at_dt"]).dt.total_seconds() * 1000.0
        )
    else:
        valid_lat = pd.DataFrame(
            columns=["message_id", "sensor_id", "received_at_dt", "sent_at_dt", "latency_ms"]
        )

    if not valid_lat.empty:
        lat_values = valid_lat["latency_ms"].to_numpy(dtype=float)
        latency_samples = int(len(lat_values))
        latency_mean = float(np.mean(lat_values))
        latency_median = float(np.median(lat_values))
        latency_p95 = float(np.percentile(lat_values, 95))
        latency_min = float(np.min(lat_values))
        latency_max = float(np.max(lat_values))
        negative_latency_count = int(np.sum(lat_values < 0.0))
        if record_warnings and negative_latency_count > 0:
            warnings.append(
                f"Detected {negative_latency_count} negative end-to-end latency sample(s) "
                f"(min={latency_min:.2f} ms). Do NOT hide these; likely clock skew between machines."
            )
    else:
        latency_samples = 0
        latency_mean = None
        latency_median = None
        latency_p95 = None
        latency_min = None
        latency_max = None
        negative_latency_count = 0

    # Observed send duration and generation rate.
    duration_s: float | None = None
    generated_rate_mps: float | None = None
    if not sent_df.empty and "sent_at_dt" in sent_df.columns:
        valid_sent_ts = sent_df["sent_at_dt"].dropna()
        if len(valid_sent_ts) >= 2:
            span = (valid_sent_ts.max() - valid_sent_ts.min()).total_seconds()
            if span > 0:
                duration_s = float(span)
                generated_rate_mps = float(generated / span)

    if not sent_df.empty and "qos" in sent_df.columns:
        qos_vals = sorted({str(v) for v in sent_df["qos"].dropna().unique()})
        qos_label = ",".join(qos_vals) if qos_vals else "N/A"
    else:
        qos_label = "N/A"

    summary = MetricsSummary(
        run_id=run_id,
        scope=scope,
        qos=qos_label,
        generated=generated,
        accepted=accepted_count,
        skipped_disconnected=len(skipped_ids),
        publish_error=len(error_ids),
        other_send_status=other_send_status,
        received_total=received_total,
        received_unique=received_unique,
        duplicates=duplicates,
        unmatched_received=unmatched_received,
        received_not_accepted=received_not_accepted,
        delivery_rate_generated_pct=delivery_rate_generated,
        missing_rate_generated_pct=missing_rate_generated,
        delivery_rate_accepted_pct=delivery_rate_accepted,
        latency_samples=latency_samples,
        latency_mean_ms=latency_mean,
        latency_median_ms=latency_median,
        latency_p95_ms=latency_p95,
        latency_min_ms=latency_min,
        latency_max_ms=latency_max,
        negative_latency_count=negative_latency_count,
        duration_s=duration_s,
        generated_rate_mps=generated_rate_mps,
    )
    return summary, valid_lat


def _write_summary_csv(
    run_dir: Path,
    overall: MetricsSummary,
    per_sensor: list[MetricsSummary],
) -> Path:
    out_path = run_dir / "summary.csv"
    rows = [overall] + per_sensor
    fieldnames = list(asdict(overall).keys())

    with out_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            raw = asdict(row)
            formatted: dict[str, Any] = {}
            for k, v in raw.items():
                if v is None:
                    formatted[k] = "N/A"
                elif isinstance(v, float):
                    formatted[k] = f"{v:.3f}"
                else:
                    formatted[k] = v
            writer.writerow(formatted)

    return out_path


def _generate_single_run_plots(analysis: RunAnalysis) -> list[Path]:
    plots_dir = analysis.run_dir / "plots"
    plots_dir.mkdir(parents=True, exist_ok=True)
    saved: list[Path] = []

    ov = analysis.overall

    # Plot 1: Message counts breakdown
    fig, ax = plt.subplots(figsize=(8, 4.2))
    labels = [
        "Generated",
        "Accepted\n(Paho)",
        "Skipped\n(Disconn.)",
        "Publish\nError",
        "Unique\nReceived",
        "Duplicates",
    ]
    values = [
        ov.generated,
        ov.accepted,
        ov.skipped_disconnected,
        ov.publish_error,
        ov.received_unique,
        ov.duplicates,
    ]
    colors = ["#4c78a8", "#72b7b2", "#f58518", "#e45756", "#54a24b", "#b279a2"]
    bars = ax.bar(labels, values, color=colors)
    for bar, val in zip(bars, values):
        ax.text(
            bar.get_x() + bar.get_width() / 2.0,
            bar.get_height(),
            str(val),
            ha="center",
            va="bottom",
            fontsize=9,
            fontweight="bold",
        )
    ax.set_ylabel("Message Count")
    ax.set_title(
        f"Run '{ov.run_id}' (QoS {ov.qos}) — Delivery Breakdown\n"
        f"Delivery (generated): {_fmt_metric(ov.delivery_rate_generated_pct)}% | "
        f"Delivery (accepted): {_fmt_metric(ov.delivery_rate_accepted_pct)}%"
    )
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    fig.tight_layout()
    p1 = plots_dir / "delivery_breakdown.png"
    fig.savefig(p1, dpi=150)
    plt.close(fig)
    saved.append(p1)

    # Plot 2: Latency distribution & timeline (if latency samples exist)
    lat_df = analysis.first_arrivals_df
    if not lat_df.empty:
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.0))

        lat_ms = lat_df["latency_ms"].to_numpy(dtype=float)
        bins = min(30, max(5, int(math.sqrt(len(lat_ms)))))
        ax1.hist(lat_ms, bins=bins, color="#4c78a8", alpha=0.8, edgecolor="white")
        if ov.latency_median_ms is not None:
            ax1.axvline(
                ov.latency_median_ms,
                color="#e45756",
                linestyle="--",
                linewidth=1.5,
                label=f"Median: {ov.latency_median_ms:.1f} ms",
            )
        if ov.latency_p95_ms is not None:
            ax1.axvline(
                ov.latency_p95_ms,
                color="#f58518",
                linestyle=":",
                linewidth=1.8,
                label=f"p95: {ov.latency_p95_ms:.1f} ms",
            )
        ax1.set_xlabel("First-Arrival Latency (ms)")
        ax1.set_ylabel("Unique Messages")
        ax1.set_title(f"Latency Distribution (n={ov.latency_samples})")
        ax1.legend()
        ax1.grid(True, linestyle="--", alpha=0.3)

        ordered = lat_df.sort_values("sent_at_dt")
        elapsed_s = (
            ordered["sent_at_dt"] - ordered["sent_at_dt"].iloc[0]
        ).dt.total_seconds()
        ax2.plot(elapsed_s, ordered["latency_ms"], marker="o", markersize=2.5, linewidth=1.0, color="#54a24b")
        ax2.set_xlabel("Elapsed Time Since First Measurement (s)")
        ax2.set_ylabel("First-Arrival Latency (ms)")
        ax2.set_title("Latency Over Run Duration")
        ax2.grid(True, linestyle="--", alpha=0.3)

        fig.suptitle(f"Run '{ov.run_id}' (QoS {ov.qos}) — End-to-End First-Arrival Latency", fontsize=11)
        fig.tight_layout()
        p2 = plots_dir / "latency_distribution.png"
        fig.savefig(p2, dpi=150)
        plt.close(fig)
        saved.append(p2)

    return saved


def analyze_run(
    run_id: str,
    experiments_dir: Path = EXPERIMENTS_DIR,
    write_csv: bool = True,
    make_plots: bool = True,
) -> RunAnalysis:
    """Analyze a single experiment run folder and optionally save summary/plots."""
    run_dir = experiments_dir / run_id
    if not run_dir.exists() or not run_dir.is_dir():
        raise FileNotFoundError(f"Experiment directory not found: {run_dir}")

    warnings: list[str] = []
    sent_df = _load_sender_logs(run_dir, warnings)
    recv_df = _load_receiver_log(run_dir, warnings)

    overall, first_arrivals = _compute_metrics_for_slice(
        run_id=run_id,
        scope="overall",
        sent_df=sent_df,
        recv_df=recv_df,
        warnings=warnings,
        record_warnings=True,
    )

    per_sensor: list[MetricsSummary] = []
    sensor_ids = sorted(sent_df["sensor_id"].dropna().unique()) if not sent_df.empty else []
    for sensor_id in sensor_ids:
        s_sent = sent_df.loc[sent_df["sensor_id"] == sensor_id]
        s_recv = (
            recv_df.loc[recv_df["sensor_id"] == sensor_id]
            if not recv_df.empty and "sensor_id" in recv_df.columns
            else pd.DataFrame(columns=list(RECEIVED_REQUIRED_COLUMNS))
        )
        s_summary, _ = _compute_metrics_for_slice(
            run_id=run_id,
            scope=str(sensor_id),
            sent_df=s_sent,
            recv_df=s_recv,
            warnings=warnings,
            record_warnings=False,
        )
        per_sensor.append(s_summary)

    analysis = RunAnalysis(
        run_id=run_id,
        run_dir=run_dir,
        overall=overall,
        per_sensor=per_sensor,
        first_arrivals_df=first_arrivals,
        warnings=warnings,
    )

    if write_csv:
        analysis.summary_csv_path = _write_summary_csv(run_dir, overall, per_sensor)

    if make_plots:
        analysis.plot_paths = _generate_single_run_plots(analysis)

    return analysis


def compare_runs(
    run_ids: list[str],
    experiments_dir: Path = EXPERIMENTS_DIR,
    output_dir: Path | None = None,
    make_plots: bool = True,
) -> tuple[list[RunAnalysis], Path, list[Path]]:
    """Analyze multiple runs and produce a combined comparison CSV and charts."""
    analyses = [
        analyze_run(rid, experiments_dir=experiments_dir, write_csv=True, make_plots=make_plots)
        for rid in run_ids
    ]
    out_dir = output_dir or (experiments_dir / "comparisons")
    out_dir.mkdir(parents=True, exist_ok=True)

    comp_csv = out_dir / "comparison_summary.csv"
    fieldnames = list(asdict(analyses[0].overall).keys())
    with comp_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for a in analyses:
            raw = asdict(a.overall)
            writer.writerow(
                {
                    k: (
                        "N/A"
                        if v is None
                        else (f"{v:.3f}" if isinstance(v, float) else v)
                    )
                    for k, v in raw.items()
                }
            )

    plot_paths: list[Path] = []
    if make_plots and analyses:
        labels = [f"{a.run_id}\n(QoS {a.overall.qos})" for a in analyses]
        x = np.arange(len(analyses))
        width = 0.35

        # Comparison Plot 1: Delivery Rate (%)
        gen_rates = [
            a.overall.delivery_rate_generated_pct
            if a.overall.delivery_rate_generated_pct is not None
            else 0.0
            for a in analyses
        ]
        acc_rates = [
            a.overall.delivery_rate_accepted_pct
            if a.overall.delivery_rate_accepted_pct is not None
            else 0.0
            for a in analyses
        ]

        fig, ax = plt.subplots(figsize=(max(7, len(analyses) * 1.8), 4.3))
        b1 = ax.bar(x - width / 2, gen_rates, width, label="Delivery % (of generated)", color="#4c78a8")
        b2 = ax.bar(x + width / 2, acc_rates, width, label="Delivery % (of Paho-accepted)", color="#54a24b")
        for bars, raw_vals in [
            (b1, [a.overall.delivery_rate_generated_pct for a in analyses]),
            (b2, [a.overall.delivery_rate_accepted_pct for a in analyses]),
        ]:
            for bar, rv in zip(bars, raw_vals):
                ax.text(
                    bar.get_x() + bar.get_width() / 2,
                    bar.get_height() + 1.0,
                    f"{rv:.1f}%" if rv is not None else "N/A",
                    ha="center",
                    va="bottom",
                    fontsize=8,
                )
        ax.set_xticks(x)
        ax.set_xticklabels(labels)
        ax.set_ylim(0, 112)
        ax.set_ylabel("Delivery Rate (%)")
        ax.set_title("Experiment Comparison — Delivery Rate by Run")
        ax.legend()
        ax.grid(axis="y", linestyle="--", alpha=0.35)
        fig.tight_layout()
        p_del = out_dir / "comparison_delivery_rate.png"
        fig.savefig(p_del, dpi=150)
        plt.close(fig)
        plot_paths.append(p_del)

        # Comparison Plot 2: Median & p95 Latency (ms)
        if any(a.overall.latency_median_ms is not None for a in analyses):
            meds = [
                a.overall.latency_median_ms
                if a.overall.latency_median_ms is not None
                else 0.0
                for a in analyses
            ]
            p95s = [
                a.overall.latency_p95_ms
                if a.overall.latency_p95_ms is not None
                else 0.0
                for a in analyses
            ]
            fig, ax = plt.subplots(figsize=(max(7, len(analyses) * 1.8), 4.3))
            b1 = ax.bar(x - width / 2, meds, width, label="Median latency (ms)", color="#72b7b2")
            b2 = ax.bar(x + width / 2, p95s, width, label="p95 latency (ms)", color="#f58518")
            for bars, raw_vals in [
                (b1, [a.overall.latency_median_ms for a in analyses]),
                (b2, [a.overall.latency_p95_ms for a in analyses]),
            ]:
                for bar, rv in zip(bars, raw_vals):
                    ax.text(
                        bar.get_x() + bar.get_width() / 2,
                        bar.get_height(),
                        f"{rv:.1f}" if rv is not None else "N/A",
                        ha="center",
                        va="bottom",
                        fontsize=8,
                    )
            ax.set_xticks(x)
            ax.set_xticklabels(labels)
            ax.set_ylabel("First-Arrival Latency (ms)")
            ax.set_title("Experiment Comparison — Median and p95 Latency")
            ax.legend()
            ax.grid(axis="y", linestyle="--", alpha=0.35)
            fig.tight_layout()
            p_lat = out_dir / "comparison_latency.png"
            fig.savefig(p_lat, dpi=150)
            plt.close(fig)
            plot_paths.append(p_lat)

    return analyses, comp_csv, plot_paths


def format_report_summary(analysis: RunAnalysis) -> str:
    """Format a readable CLI report + Markdown table row (TEAM_GUIDE Section 10.2)."""
    ov = analysis.overall
    lines = [
        f"=== Experiment Summary: {ov.run_id} (QoS {ov.qos}) ===",
        f"Directory                 : {analysis.run_dir}",
        f"Generated (unique IDs)    : {ov.generated}",
        f"  Accepted (Paho)         : {ov.accepted}",
        f"  Skipped (disconnected)  : {ov.skipped_disconnected}",
        f"  Publish errors          : {ov.publish_error}",
        f"Received total (matched)  : {ov.received_total}",
        f"Received unique (matched) : {ov.received_unique}",
        f"Duplicates                : {ov.duplicates}",
        f"Unmatched received (other): {ov.unmatched_received}",
        f"Received but not accepted : {ov.received_not_accepted}",
        f"Delivery % (generated)    : {_fmt_metric(ov.delivery_rate_generated_pct)}%",
        f"Missing %  (generated)*   : {_fmt_metric(ov.missing_rate_generated_pct)}%",
        f"Delivery % (accepted)     : {_fmt_metric(ov.delivery_rate_accepted_pct)}%",
        f"Latency mean / med / p95  : "
        f"{_fmt_metric(ov.latency_mean_ms)} / {_fmt_metric(ov.latency_median_ms)} / "
        f"{_fmt_metric(ov.latency_p95_ms)} ms (n={ov.latency_samples})",
        f"Latency min / max         : "
        f"{_fmt_metric(ov.latency_min_ms)} / {_fmt_metric(ov.latency_max_ms)} ms",
        f"Observed duration / rate  : "
        f"{_fmt_metric(ov.duration_s, 1)} s / {_fmt_metric(ov.generated_rate_mps)} msg/s",
        "*Missing % (generated) includes unsent measurements (skipped_disconnected/publish_error), "
        "not pure IP packet loss.",
    ]

    if analysis.per_sensor:
        lines.append("\nPer-sensor breakdown:")
        lines.append(
            f"{'Sensor':<12} {'Gen':>6} {'Acc':>6} {'Skip':>6} {'UniqRcv':>8} "
            f"{'Dup':>5} {'Del%(gen)':>10} {'Med(ms)':>9} {'p95(ms)':>9}"
        )
        for s in analysis.per_sensor:
            lines.append(
                f"{s.scope:<12} {s.generated:>6} {s.accepted:>6} {s.skipped_disconnected:>6} "
                f"{s.received_unique:>8} {s.duplicates:>5} "
                f"{_fmt_metric(s.delivery_rate_generated_pct):>10} "
                f"{_fmt_metric(s.latency_median_ms):>9} {_fmt_metric(s.latency_p95_ms):>9}"
            )

    lines.append("\nReport Markdown row (TEAM_GUIDE Section 10.2):")
    lines.append(
        "| Run ID | QoS | Generated | Accepted | Skipped/Err | Unique Rcv | "
        "Duplicates | Delivery % (gen) | Delivery % (acc) | Median (ms) | p95 (ms) |"
    )
    lines.append("|---|---|---|---|---|---|---|---|---|---|---|")
    lines.append(
        f"| {ov.run_id} | {ov.qos} | {ov.generated} | {ov.accepted} | "
        f"{ov.skipped_disconnected + ov.publish_error} | {ov.received_unique} | "
        f"{ov.duplicates} | {_fmt_metric(ov.delivery_rate_generated_pct)} | "
        f"{_fmt_metric(ov.delivery_rate_accepted_pct)} | "
        f"{_fmt_metric(ov.latency_median_ms)} | {_fmt_metric(ov.latency_p95_ms)} |"
    )

    if analysis.warnings:
        lines.append("\nWarnings:")
        for w in analysis.warnings:
            lines.append(f"  [!] {w}")

    if analysis.summary_csv_path:
        lines.append(f"\nSaved summary CSV : {analysis.summary_csv_path}")
    if analysis.plot_paths:
        for p in analysis.plot_paths:
            lines.append(f"Saved plot        : {p}")

    return "\n".join(lines)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Analyze IoT MQTT experiment CSV logs and generate summary tables & plots."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--run-id",
        help="Single experiment run ID under data/experiments/<run_id>/.",
    )
    group.add_argument(
        "--compare",
        nargs="+",
        metavar="RUN_ID",
        help="Compare multiple experiment run IDs and generate combined charts.",
    )
    parser.add_argument(
        "--experiments-dir",
        type=Path,
        default=EXPERIMENTS_DIR,
        help="Base experiments directory (default: data/experiments).",
    )
    parser.add_argument(
        "--no-plots",
        action="store_true",
        help="Skip generating PNG plots.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        if args.run_id:
            analysis = analyze_run(
                run_id=args.run_id,
                experiments_dir=args.experiments_dir,
                write_csv=True,
                make_plots=not args.no_plots,
            )
            print(format_report_summary(analysis))
            return 0

        analyses, comp_csv, plots = compare_runs(
            run_ids=args.compare,
            experiments_dir=args.experiments_dir,
            make_plots=not args.no_plots,
        )
        for a in analyses:
            print(format_report_summary(a))
            print()
        print(f"Saved comparison CSV : {comp_csv}")
        for p in plots:
            print(f"Saved comparison plot: {p}")
        return 0

    except (FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
