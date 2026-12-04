"""Statistical EKF innovation divergence detector (robust z-score)."""
from __future__ import annotations

import numpy as np

from app.models import FlightLog
from app.processing.common import Anomaly, downsample, severity_from_score
from app.util import contiguous_regions, percentile, robust_z


def detect(log: FlightLog, profile: dict | None = None) -> list[Anomaly]:
    profile = profile or {}
    t = log.series("t")
    innovation = log.series("ekf_innovation")
    if innovation is None:
        innovation = log.series("ekf_innovation_norm")
    if t is None or innovation is None or innovation.size < 10:
        return []
    z = robust_z(innovation)
    mask = z > float(profile.get("ekf_z_threshold", 4.0))
    anomalies: list[Anomaly] = []
    for i, (start, end) in enumerate(contiguous_regions(mask)):
        duration = float(t[min(end, t.size - 1)] - t[start])
        if duration < 0.4:
            continue
        peak = int(start + np.argmax(z[start : end + 1]))
        score = float(z[peak])
        et, ev = downsample(t[start : end + 1], innovation[start : end + 1])
        anomalies.append(
            Anomaly(
                id=f"{log.log_id}:ekf:{i}",
                type="ekf_innovation_divergence",
                severity=severity_from_score(score),
                score=round(score, 2),
                start_s=round(float(t[start]), 2),
                end_s=round(float(t[min(end, t.size - 1)]), 2),
                peak_s=round(float(t[peak]), 2),
                title="EKF innovation divergence",
                detail=(
                    "Estimator innovation exceeded the robust 4-sigma envelope, indicating the EKF is "
                    "rejecting or overweighting sensor updates. Common causes: magnetometer interference, "
                    "GPS multipath, baro noise, or a mis-tuned process/measurement covariance."
                ),
                metrics={
                    "max_z": round(score, 2),
                    "mean_z": round(float(np.mean(z[start : end + 1])), 2),
                    "baseline_median": round(percentile(innovation, 50.0), 4),
                    "duration_s": round(duration, 2),
                },
                evidence={"channel": "ekf_innovation", "t": et, "values": ev, "z": z[start : end + 1].tolist()[:400]},
                recommendations=[
                    "Inspect EKF2/EKF3 innovation test ratios in the flight review log.",
                    "Check compass calibration and nearby current-carrying wiring.",
                    "Review GPS/RTK fix quality and antenna placement before the next flight.",
                ],
            )
        )
    return anomalies