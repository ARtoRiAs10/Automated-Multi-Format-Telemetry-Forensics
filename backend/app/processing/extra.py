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


def compass_detect(log: FlightLog, profile: dict | None = None) -> list[Anomaly]:
    profile = profile or {}
    channel = "mag_innovation"
    threshold = float(profile.get("compass_z_threshold", 4.0))
    detail = (
        "Magnetometer innovation exceeded the robust envelope, indicating magnetic interference "
        "or a calibration problem."
    )
    if log.series(channel) is None and log.series("mag_field") is not None:
        channel = "mag_field"
        threshold = float(profile.get("compass_field_z_threshold", 6.0))
        detail = (
            "Magnetometer field magnitude shifted outside the robust envelope, indicating magnetic "
            "interference, a calibration problem or a sensor-axis fault."
        )
    return _channel_anomaly(
        log,
        channel,
        "compass_interference",
        "Compass / magnetometer interference",
        detail,
        [
            "Check compass calibration and nearby current-carrying wiring.",
            "Inspect the compass mount and keep it away from power cables.",
            "Review the compass consistency score in the flight review log.",
        ],
        "normalised" if channel == "mag_innovation" else "gauss",
        threshold=threshold,
    )


def baro_detect(log: FlightLog, profile: dict | None = None) -> list[Anomaly]:
    profile = profile or {}
    channel = "baro_innovation"
    threshold = float(profile.get("baro_z_threshold", 4.0))
    detail = (
        "Barometer innovation spiked, consistent with a blocked/contaminated sensor or rapid "
        "pressure disturbance."
    )
    if log.series(channel) is None and log.series("baro_alt") is not None:
        channel = "baro_alt"
        threshold = float(profile.get("baro_alt_z_threshold", 8.0))
        detail = (
            "Barometric altitude jumped outside the robust envelope, consistent with a blocked vent, "
            "water ingress or a rapid pressure disturbance."
        )
    return _channel_anomaly(
        log,
        channel,
        "baro_innovation_divergence",
        "Barometric innovation divergence",
        detail,
        [
            "Inspect the barometer vent and foam for blockage or water ingress.",
            "Check for airframe pressure changes and sensor heating.",
            "Review baro/terrain fusion settings before the next flight.",
        ],
        "m",
        threshold=threshold,
    )


def airspeed_detect(log: FlightLog, profile: dict | None = None) -> list[Anomaly]:
    profile = profile or {}
    channel = "airspeed_innovation"
    threshold = float(profile.get("airspeed_z_threshold", 4.0))
    detail = (
        "Airspeed innovation exceeded the robust envelope, indicating pitot blockage, icing or a "
        "failed airspeed sensor."
    )
    if log.series(channel) is None and log.series("airspeed") is not None:
        channel = "airspeed"
        threshold = float(profile.get("airspeed_value_z_threshold", 6.0))
        detail = (
            "Airspeed moved outside the robust envelope, indicating pitot blockage, icing or a "
            "failed airspeed sensor."
        )
    return _channel_anomaly(
        log,
        channel,
        "airspeed_innovation_divergence",
        "Airspeed innovation divergence",
        detail,
        [
            "Inspect the pitot tube and static ports for blockage or damage.",
            "Verify airspeed sensor calibration and heating.",
            "Review the EKF airspeed fusion and failsafe settings.",
        ],
        "m/s",
        threshold=threshold,
    )


def ekf_axis_detect(log: FlightLog, profile: dict | None = None) -> list[Anomaly]:
    profile = profile or {}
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
                threshold=float(profile.get("ekf_axis_z_threshold", 4.0)),
            )
        )
    return anomalies


def rc_detect(log: FlightLog, profile: dict | None = None) -> list[Anomaly]:
    profile = profile or {}
    t = log.series("t")
    rc = log.series("rc_los")
    if t is None or rc is None or rc.size < 10:
        return []
    threshold = float(profile.get("rc_los_min", 50.0))
    mask = rc < threshold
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


def battery_cell_detect(log: FlightLog, profile: dict | None = None) -> list[Anomaly]:
    profile = profile or {}
    t = log.series("t")
    delta = log.series("battery_cell_delta")
    if t is None or delta is None or delta.size < 10:
        return []
    threshold = float(profile.get("battery_cell_delta_v", 0.1))
    mask = delta > threshold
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
                severity="high" if delta[peak] > threshold * 2.0 else "medium",
                score=float(min(20.0, delta[peak] * 100.0)),
                start_s=round(float(t[start]), 2),
                end_s=round(float(t[end]), 2),
                peak_s=round(float(t[peak]), 2),
                title="Battery cell voltage delta",
                detail=f"Cell-to-cell voltage delta exceeded {threshold:.2f} V, indicating an imbalanced or failing pack.",
                metrics={"max_cell_delta_v": round(float(np.max(delta[start : end + 1])), 3)},
                evidence={"channel": "battery_cell_delta", "t": et, "values": ev},
                recommendations=[
                    "Measure per-cell resting and loaded voltage.",
                    "Retire packs with persistent delta above " f"{threshold:.2f} V.",
                    "Inspect balance leads and charger balance function.",
                ],
            )
        )
    return anomalies