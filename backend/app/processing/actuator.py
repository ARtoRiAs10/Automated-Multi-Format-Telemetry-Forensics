"""Actuator saturation and control-loop mismatch detector.

Detects sustained motor/servo output pinning (high or low rail) that coincides
with high angular rate, RC degradation, or all-channel saturation. This catches
failing ESCs, bent propellers, control-loop wind-up and CG shifts before the
airframe departs controlled flight.
"""
from __future__ import annotations

import numpy as np

from app.models import FlightLog
from app.processing.common import Anomaly, downsample, severity_from_score
from app.util import contiguous_regions, percentile


def _actuator_channels(log: FlightLog) -> list[np.ndarray]:
    channels = []
    for index in range(1, 33):
        value = log.series(f"actuator_{index}")
        if value is not None and value.size > 1:
            channels.append(value)
    return channels


def detect(log: FlightLog, profile: dict | None = None) -> list[Anomaly]:
    profile = profile or {}
    t = log.series("t")
    actuators = _actuator_channels(log)
    if t is None or len(actuators) < 2 or t.size < 10:
        return []
    if any(value.size != t.size for value in actuators):
        return []

    saturated = np.zeros(t.size, dtype=bool)
    all_saturated = np.ones(t.size, dtype=bool)
    for values in actuators:
        finite = values[np.isfinite(values)]
        if finite.size == 0:
            all_saturated[:] = False
            continue
        scale = percentile(np.abs(finite), 99.0)
        if scale <= 1.5:
            normalised = np.clip(values, 0.0, 1.0)
        else:
            normalised = values / max(scale, 1e-6)
        channel_sat = (normalised >= 0.95) | (normalised <= 0.05)
        saturated |= channel_sat
        all_saturated &= channel_sat

    gyro = log.series("gyro_magnitude")
    high_rate = np.zeros(t.size, dtype=bool)
    if gyro is not None and gyro.size == t.size:
        rate_threshold = float(profile.get("actuator_rate_threshold", 1.0))
        high_rate = gyro > rate_threshold
    rc = log.series("rc_los")
    rc_bad = np.zeros(t.size, dtype=bool)
    if rc is not None and rc.size == t.size:
        rc_bad = rc < 50.0

    mask = saturated & (all_saturated | high_rate | rc_bad)
    min_duration = float(profile.get("actuator_saturation_s", 0.4))
    anomalies: list[Anomaly] = []
    for index, (start, end) in enumerate(contiguous_regions(mask)):
        duration = float(t[end] - t[start])
        if duration < min_duration:
            continue
        peak = int(start + int(np.argmax(saturated[start : end + 1])))
        all_fraction = float(np.mean(all_saturated[start : end + 1]))
        sat_fraction = float(np.mean(saturated[start : end + 1]))
        peak_rate = float(np.max(gyro[start : end + 1])) if gyro is not None else 0.0
        min_rc = float(np.min(rc[start : end + 1])) if rc is not None else 100.0
        score = float(6.0 + 4.0 * all_fraction + 2.0 * sat_fraction + (2.0 if high_rate[start : end + 1].any() else 0.0))
        et, ev = downsample(t[start : end + 1], saturated[start : end + 1].astype(float))
        anomalies.append(
            Anomaly(
                id=f"{log.log_id}:actuator:{index}",
                type="actuator_saturation",
                severity=severity_from_score(score, (4.0, 7.0, 10.0)),
                score=round(score, 2),
                start_s=round(float(t[start]), 2),
                end_s=round(float(t[end]), 2),
                peak_s=round(float(t[peak]), 2),
                title="Actuator saturation / control-loop mismatch",
                detail=(
                    "Motor or servo outputs remained pinned at a rail while angular rate, RC link quality "
                    "or all-channel output indicated a control-loop mismatch. This is consistent with a "
                    "failing ESC, bent propeller, loose motor mount, CG shift or a saturated controller."
                ),
                metrics={
                    "duration_s": round(duration, 2),
                    "saturation_fraction": round(sat_fraction, 3),
                    "all_channel_saturation_fraction": round(all_fraction, 3),
                    "peak_gyro_magnitude_rad_s": round(peak_rate, 2),
                    "min_rc_los": round(min_rc, 1),
                    "actuator_count": len(actuators),
                },
                evidence={"channel": "actuator_saturation", "t": et, "values": ev},
                recommendations=[
                    "Inspect motors, ESCs and propellers for damage, imbalance or loose mounts.",
                    "Check control-loop tuning and actuator limits; look for integrator wind-up.",
                    "Verify CG and payload placement, then repeat a hover/rate test before arming.",
                ],
            )
        )
    return anomalies