"""Detection engine: runs every signal-processing detector over a flight log."""
from __future__ import annotations

from app.models import FlightLog
from app.processing import actuator, battery, ekf, extra, gps, vibration
from app.processing.common import SEVERITY_ORDER, SEVERITY_PENALTY, Anomaly

DETECTORS = {
    "ekf_innovation_divergence": ekf.detect,
    "imu_vibration_clipping": vibration.detect,
    "gps_spoof_or_drop": gps.detect,
    "battery_sag_under_load": battery.detect,
    "compass_interference": extra.compass_detect,
    "baro_innovation_divergence": extra.baro_detect,
    "airspeed_innovation_divergence": extra.airspeed_detect,
    "ekf_axis_innovation": extra.ekf_axis_detect,
    "rc_link_loss": extra.rc_detect,
    "battery_cell_delta": extra.battery_cell_detect,
    "actuator_saturation": actuator.detect,
}


def analyze_log(log: FlightLog, profile: dict | None = None) -> dict:
    profile = profile or {}
    anomalies: list[Anomaly] = []
    for detector in DETECTORS.values():
        try:
            anomalies.extend(detector(log, profile))
        except Exception as exc:  # a bad channel must never take down the pipeline
            anomalies.append(
                Anomaly(
                    id=f"{log.log_id}:detector-error",
                    type="detector_error",
                    severity="low",
                    score=0.0,
                    start_s=0.0,
                    end_s=log.duration_s,
                    peak_s=0.0,
                    title="Detector unavailable",
                    detail=f"Detector failed safely: {exc}",
                    recommendations=["Verify log completeness and sensor topics."],
                )
            )
    anomalies.sort(key=lambda a: (a.start_s, -SEVERITY_ORDER[a.severity]))
    health = max(0.0, 100.0 - sum(SEVERITY_PENALTY[a.severity] for a in anomalies))
    counts = {k: 0 for k in SEVERITY_ORDER}
    by_type: dict[str, int] = {}
    for a in anomalies:
        counts[a.severity] = counts.get(a.severity, 0) + 1
        by_type[a.type] = by_type.get(a.type, 0) + 1
    return {
        "log_id": log.log_id,
        "filename": log.filename,
        "source": log.source,
        "vehicle": log.vehicle,
        "duration_s": round(log.duration_s, 2),
        "start_time_utc": log.start_time_utc,
        "sample_rate_hz": round(log.sample_rate_hz, 2),
        "health_score": round(health, 1),
        "severity_counts": counts,
        "anomaly_count": len(anomalies),
        "anomalies_by_type": by_type,
        "anomalies": [a.to_dict() for a in anomalies],
        "detectors": sorted(DETECTORS),
        "metadata": log.metadata,
    }