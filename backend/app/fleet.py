"""Fleet-wide aggregation and batch ingestion."""
from __future__ import annotations

from collections import Counter
from pathlib import Path

import numpy as np

from app.ingestion import MAX_SCAN_FILE_MB, SUPPORTED_EXTENSIONS, ingest_path
from app.processing.engine import analyze_log
from app.store import store

RECOMMENDATION_KEYWORDS = {
    "propeller": "Inspect/replace propellers and balance motors",
    "compass": "Compass calibration and wiring inspection",
    "gps": "GPS antenna, shielding and RTK source-set review",
    "battery": "Battery capacity, cell balance and connector resistance test",
    "flight-controller": "Flight-controller soft-mount and fastener check",
    "ekf": "EKF covariance/innovation audit",
}


def analyze_batch(logs: list) -> dict:
    results = []
    for log in logs:
        analysis = analyze_log(log, store.get_airframe_profile(log.vehicle))
        store.add(log, analysis)
        results.append(analysis)
    return summarize(results)


def summarize(results: list[dict]) -> dict:
    if not results:
        return {
            "log_count": 0,
            "fleet_health_score": 100.0,
            "total_anomalies": 0,
            "severity_counts": {"low": 0, "medium": 0, "high": 0, "critical": 0},
            "anomalies_by_type": {},
            "worst_logs": [],
            "maintenance_recommendations": [],
            "logs": [],
            "fleet_baselines": [],
            "maintenance_trend": None,
        }
    severity = Counter()
    by_type = Counter()
    recs: Counter[str] = Counter()
    for result in results:
        severity.update(result["severity_counts"])
        by_type.update(result["anomalies_by_type"])
        for anomaly in result["anomalies"]:
            text = " ".join(anomaly.get("recommendations", [])).lower()
            for keyword, label in RECOMMENDATION_KEYWORDS.items():
                if keyword in text or keyword in anomaly["type"]:
                    recs[label] += 1
    worst = sorted(results, key=lambda r: (r["health_score"], -r["anomaly_count"]))[:10]
    vehicles: dict[str, list[dict]] = {}
    for result in results:
        vehicles.setdefault(result["vehicle"], []).append(result)
    baselines = []
    baseline_z: dict[str, float] = {}
    for vehicle, items in vehicles.items():
        health_values = [item["health_score"] for item in items]
        mean_health = float(np.mean(health_values))
        mean_anomalies = float(np.mean([item["anomaly_count"] for item in items]))
        std_health = float(np.std(health_values))
        for item in items:
            baseline_z[item["log_id"]] = (item["health_score"] - mean_health) / std_health if std_health > 1e-9 else 0.0
        worst_item = min(items, key=lambda item: item["health_score"])
        baselines.append(
            {
                "vehicle": vehicle,
                "log_count": len(items),
                "mean_health_score": round(mean_health, 1),
                "mean_anomaly_count": round(mean_anomalies, 1),
                "worst_log_id": worst_item["log_id"],
                "degrading": any(baseline_z[item["log_id"]] < -1.5 for item in items),
            }
        )
    ordered = sorted(results, key=lambda r: r["start_time_utc"])
    midpoint = max(1, len(ordered) // 2)
    first, second = ordered[:midpoint], ordered[midpoint:]
    trend = None
    if first and second:
        first_health = float(np.mean([item["health_score"] for item in first]))
        second_health = float(np.mean([item["health_score"] for item in second]))
        delta = second_health - first_health
        trend = {
            "direction": "improving" if delta > 1.0 else "degrading" if delta < -1.0 else "stable",
            "delta_health": round(delta, 1),
            "first_half_health": round(first_health, 1),
            "second_half_health": round(second_health, 1),
        }
    return {
        "log_count": len(results),
        "fleet_health_score": round(float(np.mean([r["health_score"] for r in results])), 1),
        "total_anomalies": sum(r["anomaly_count"] for r in results),
        "severity_counts": {k: severity.get(k, 0) for k in ("low", "medium", "high", "critical")},
        "anomalies_by_type": dict(by_type.most_common()),
        "worst_logs": [
            {
                "log_id": r["log_id"],
                "filename": r["filename"],
                "vehicle": r["vehicle"],
                "health_score": r["health_score"],
                "anomaly_count": r["anomaly_count"],
                "severity_counts": r["severity_counts"],
                "baseline_z": round(baseline_z.get(r["log_id"], 0.0), 2),
            }
            for r in worst
        ],
        "maintenance_recommendations": [
            {"action": action, "occurrences": count} for action, count in recs.most_common()
        ],
        "logs": [
            {
                "log_id": r["log_id"],
                "filename": r["filename"],
                "source": r["source"],
                "vehicle": r["vehicle"],
                "duration_s": r["duration_s"],
                "start_time_utc": r["start_time_utc"],
                "health_score": r["health_score"],
                "anomaly_count": r["anomaly_count"],
                "severity_counts": r["severity_counts"],
            }
            for r in results
        ],
        "fleet_baselines": baselines,
        "maintenance_trend": trend,
    }


def scan_directory(directory: str | Path, limit: int = 100) -> dict:
    root = Path(directory).resolve()
    if not root.is_dir():
        raise ValueError(f"not a directory: {root}")
    files = sorted(
        p
        for p in root.rglob("*")
        if p.is_file()
        and not p.is_symlink()
        and p.suffix.lower() in SUPPORTED_EXTENSIONS
        and p.resolve().is_relative_to(root)
    )[:limit]
    logs, errors = [], []
    for path in files:
        try:
            if path.stat().st_size > MAX_SCAN_FILE_MB * 1024 * 1024:
                raise ValueError(f"file exceeds {MAX_SCAN_FILE_MB} MB scan limit")
            logs.append(ingest_path(path))
        except Exception as exc:
            errors.append({"filename": str(path), "error": str(exc)})
    summary = analyze_batch(logs)
    summary["scanned_files"] = len(files)
    summary["errors"] = errors
    return summary