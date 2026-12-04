"""GPS spoofing / drop / position-jump detector."""
from __future__ import annotations

import numpy as np

from app.models import FlightLog
from app.processing.common import Anomaly, downsample, severity_from_score
from app.util import contiguous_regions, haversine_m, percentile, robust_z


def detect(log: FlightLog, profile: dict | None = None) -> list[Anomaly]:
    profile = profile or {}
    t = log.series("t")
    if t is None or t.size < 10:
        return []
    lat, lon = log.series("lat"), log.series("lon")
    sats, hdop = log.series("satellites"), log.series("hdop")
    if lat is None or lon is None or (sats is None and hdop is None):
        return []

    dt = np.diff(t)
    dt[dt <= 0] = 1e-3
    ground_speed = haversine_m(lat[:-1], lon[:-1], lat[1:], lon[1:]) / dt
    reported = log.series("gspeed")
    limit = float(profile.get("gps_speed_mps", 0.0)) or 30.0
    if reported is not None:
        finite_reported = reported[np.isfinite(reported)]
        if finite_reported.size:
            p95 = percentile(finite_reported, 95.0)
            limit = max(30.0, p95 * 2.5)
    jump = np.zeros(t.size, dtype=bool)
    jump[1:] = ground_speed > limit

    sats_drop = np.zeros(t.size, dtype=bool)
    if sats is not None:
        base = percentile(sats, 50.0)
        sats_drop = sats < max(4.0, base * 0.55)
    hdop_bad = np.zeros(t.size, dtype=bool)
    hdop_z = np.zeros(t.size)
    if hdop is not None:
        hdop_z = robust_z(hdop)
        hdop_bad = (hdop_z > float(profile.get("gps_hdop_z", 4.0))) | (hdop > 4.0)
    fix_bad = np.zeros(t.size, dtype=bool)
    fix = log.series("fix_type")
    if fix is not None:
        fix_bad = fix < 2

    mask = jump | sats_drop | hdop_bad | fix_bad
    anomalies: list[Anomaly] = []
    for i, (start, end) in enumerate(contiguous_regions(mask)):
        if t[end] - t[start] < 0.3:
            continue
        idx = np.clip(np.arange(start, end + 1) - 1, 0, max(ground_speed.size - 1, 0))
        seg_speed = ground_speed[idx] if ground_speed.size else np.zeros(idx.size)
        peak = int(start + int(np.argmax(np.where(jump[start : end + 1], seg_speed, 0))))
        score = float(
            max(
                np.max(seg_speed) / limit if seg_speed.size else 0.0,
                np.max(hdop_z[start : end + 1]) if hdop is not None else 0.0,
                6.0 if sats_drop[start : end + 1].any() else 0.0,
            )
        )
        et, ev = downsample(t[start : end + 1], seg_speed)
        anomalies.append(
            Anomaly(
                id=f"{log.log_id}:gps:{i}",
                type="gps_spoof_or_drop",
                severity=severity_from_score(score, (4.0, 7.0, 10.0)),
                score=round(score, 2),
                start_s=round(float(t[start]), 2),
                end_s=round(float(t[end]), 2),
                peak_s=round(float(t[peak]), 2),
                title="GPS spoofing / signal drop",
                detail=(
                    "Satellite count collapsed, HDOP spiked, fix quality degraded, or the reported position "
                    "jumped faster than the vehicle can physically travel. Treat as a navigation-integrity "
                    "event: possible jamming/spoofing, antenna fault, or multipath in the operating area."
                ),
                metrics={
                    "min_satellites": float(np.min(sats[start : end + 1])) if sats is not None else None,
                    "max_hdop": float(np.max(hdop[start : end + 1])) if hdop is not None else None,
                    "max_hdop_z": round(float(np.max(hdop_z[start : end + 1])), 2) if hdop is not None else None,
                    "max_ground_speed_mps": round(float(np.max(seg_speed)), 1) if seg_speed.size else None,
                    "position_jump": bool(jump[start : end + 1].any()),
                    "fix_degraded": bool(fix_bad[start : end + 1].any()),
                },
                evidence={"channel": "ground_speed", "t": et, "values": ev},
                recommendations=[
                    "Quarantine the log and do not use it for precision-landing validation.",
                    "Inspect GPS antenna, cabling, and shielding; check for nearby transmitters.",
                    "Enable GPS glitch protection and verify EKF source-set switching in the next flight.",
                ],
            )
        )
    return anomalies