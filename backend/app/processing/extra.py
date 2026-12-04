"""Additional signal-processing detectors for compass, baro, airspeed,
RC link, battery cell delta and per-axis EKF innovations."""
from __future__ import annotations

import numpy as np

from app.models import FlightLog
from app.processing.common import Anomaly, downsample, severity_from_score
from app.util import contiguous_regions, robust_z


def _channel_anomaly(
    log: FlightLog,
    channel: str,
    anomaly_type: str,
    title: str,
    detail: str,
    recommendations: list[str],
    unit: str,
    threshold: float = 4.0,
) -> list[Anomaly]:
    t = log.series("t")
    values = log.series(channel)
    if t is None or values is None or values.size < 10:
        return []
    z = robust_z(values)
    mask = z > threshold
    anomalies: list[Anomaly] = []
    for index, (start, end) in enumerate(contiguous_regions(mask)):
        if t[end] - t[start] < 0.4:
            continue
        peak = int(start + int(np.argmax(z[start : end + 1])))
        score = float(z[peak])
        et, ev = downsample(t[start : end + 1], values[start : end + 1])
        anomalies.append(
            Anomaly(
                id=f"{log.log_id}:{anomaly_type}:{index}",
                type=anomaly_type,
                severity=severity_from_score(score),
                score=round(score, 2),
                start_s=round(float(t[start]), 2),
                end_s=round(float(t[end]), 2),
                peak_s=round(float(t[peak]), 2),
                title=title,
                detail=detail,
                metrics={
                    "max_z": round(score, 2),
                    "baseline_median": round(float(np.median(values)), 4),
                    "duration_s": round(float(t[end] - t[start]), 2),
                    "unit": unit,
                },
                evidence={"channel": channel, "t": et, "values": ev},
                recommendations=recommendations,
            )
        )
    return anomalies


def compass_detect(log: FlightLog) -> list[Anomaly]:
    return _channel_anomaly(
        log,
        "mag_innovation",
        "compass_interference",
        "Compass / magnetometer interference",
        "Magnetometer innovation exceeded the robust envelope, indicating magnetic interference or a calibration problem.",
        [
            "Check compass calibration and nearby current-carrying wiring.",
            "Inspect the compass mount and keep it away from power cables.",
            "Review the compass consistency score in the flight review log.",
        ],
        "normalised",
    )


def baro_detect(log: FlightLog) -> list[Anomaly]:
    return _channel_anomaly(
        log,
        "baro_innovation",
        "baro_innovation_divergence",
        "Barometric innovation divergence",
        "Barometer innovation spiked, consistent with a blocked/contaminated sensor or rapid pressure disturbance.",
        [
            "Inspect the barometer vent and foam for blockage or water ingress.",
            "Check for airframe pressure changes and sensor heating.",
            "Review baro/terrain fusion settings before the next flight.",
        ],
        "m",
    )


def airspeed_detect(log: FlightLog) -> list[Anomaly]:
    return _channel_anomaly(
        log,
        "airspeed_innovation",
        "airspeed_innovation_divergence",
        "Airspeed innovation divergence",
        "Airspeed innovation exceeded the robust envelope, indicating pitot blockage, icing or a failed airspeed sensor.",
        [
            "Inspect the pitot tube and static ports for blockage or damage.",
            "Verify airspeed sensor calibration and heating.",
            "Review the EKF airspeed fusion and failsafe settings.",
        ],
        "m/s",
    )


def ekf_axis_detect(log: FlightLog) -> list[Anomaly]:
    anomalies: list[Anomaly] = []
    for axis in ("x", "y", "z"):
        anomalies.extend(
            _channel_anomaly(
                log,
                f"ekf_innovation_{axis}",
                f"ekf_axis_innovation_{axis}",
                f"EKF {axis.upper()}-axis innovation divergence",
                f"The EKF {axis.upper()} innovation axis exceeded the robust envelope.",
                [
                    "Inspect the corresponding GPS/velocity/position innovation in the log.",
                    "Check antenna placement, multipath and EKF source-set switching.",
                ],
                "normalised",
            )
        )
    return anomalies


def rc_detect(log: FlightLog) -> list[Anomaly]:
    t = log.series("t")
    rc = log.series("rc_los")
    if t is None or rc is None or rc.size < 10:
        return []
    mask = rc < 50.0
    anomalies: list[Anomaly] = []
    for index, (start, end) in enumerate(contiguous_regions(mask)):
        if t[end] - t[start] < 0.3:
            continue
        peak = int(start + int(np.argmin(rc[start : end + 1])))
        et, ev = downsample(t[start : end + 1], rc[start : end + 1])
        anomalies.append(
            Anomaly(
                id=f"{log.log_id}:rc:{index}",
                type="rc_link_loss",
                severity="critical" if t[end] - t[start] > 1.0 else "high",
                score=100.0 if t[end] - t[start] > 1.0 else 20.0,
                start_s=round(float(t[start]), 2),
                end_s=round(float(t[end]), 2),
                peak_s=round(float(t[peak]), 2),
                title="RC link loss / degradation",
                detail="RC link quality dropped below the usable envelope; the aircraft may have entered a failsafe.",
                metrics={"min_rc_los": float(np.min(rc[start : end + 1])), "duration_s": round(float(t[end] - t[start]), 2)},
                evidence={"channel": "rc_los", "t": et, "values": ev},
                recommendations=[
                    "Inspect RC antennas, cabling and receiver diversity.",
                    "Check for RF interference and range-test before flight.",
                    "Verify failsafe and RC loss handling in the flight controller.",
                ],
            )
        )
    return anomalies


def battery_cell_detect(log: FlightLog) -> list[Anomaly]:
    t = log.series("t")
    delta = log.series("battery_cell_delta")
    if t is None or delta is None or delta.size < 10:
        return []
    mask = delta > 0.1
    anomalies: list[Anomaly] = []
    for index, (start, end) in enumerate(contiguous_regions(mask)):
        if t[end] - t[start] < 0.5:
            continue
        peak = int(start + int(np.argmax(delta[start : end + 1])))
        et, ev = downsample(t[start : end + 1], delta[start : end + 1])
        anomalies.append(
            Anomaly(
                id=f"{log.log_id}:battery-cell:{index}",
                type="battery_cell_delta",
                severity="high" if delta[peak] > 0.2 else "medium",
                score=float(min(20.0, delta[peak] * 100.0)),
                start_s=round(float(t[start]), 2),
                end_s=round(float(t[end]), 2),
                peak_s=round(float(t[peak]), 2),
                title="Battery cell voltage delta",
                detail="Cell-to-cell voltage delta exceeded 0.1 V, indicating an imbalanced or failing pack.",
                metrics={"max_cell_delta_v": round(float(np.max(delta[start : end + 1])), 3)},
                evidence={"channel": "battery_cell_delta", "t": et, "values": ev},
                recommendations=[
                    "Measure per-cell resting and loaded voltage.",
                    "Retire packs with persistent delta above 0.1 V.",
                    "Inspect balance leads and charger balance function.",
                ],
            )
        )
    return anomalies