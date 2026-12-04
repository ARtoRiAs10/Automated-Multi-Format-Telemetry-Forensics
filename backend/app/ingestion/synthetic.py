"""Deterministic synthetic fault generator for offline CI and demos."""
from __future__ import annotations

import numpy as np

from app.ingestion.base import build_log


def generate_synthetic_log(seed: int = 7, duration: float = 60.0, rate: float = 100.0) -> "object":
    rng = np.random.default_rng(seed)
    t = np.arange(0.0, duration, 1.0 / rate)
    n = t.size

    def event(start: float, end: float) -> np.ndarray:
        return ((t >= start) & (t < end)).astype(float)

    vib = event(24, 28)
    gps_bad = event(12, 16)
    sag = event(34, 42)
    ekf_bad = event(46, 52)
    compass_bad = event(52, 56)
    rc_bad = event(56, 58)

    accel_z = 9.81 + rng.normal(0, 0.04, n) + vib * 5.2 * np.sin(2 * np.pi * 35 * t)
    accel_z = np.clip(accel_z, -16.0, 16.0)
    accel_x = rng.normal(0, 0.03, n) + vib * 1.5 * np.sin(2 * np.pi * 31 * t)
    accel_y = rng.normal(0, 0.03, n)

    current = 18 + 3 * np.sin(2 * np.pi * 0.08 * t) + rng.normal(0, 0.4, n) + sag * 27
    voltage = 12.6 - 0.0006 * t - np.maximum(current - 20, 0) * 0.055 + rng.normal(0, 0.02, n)

    sats = 18 + rng.integers(-1, 2, n) - gps_bad * 12
    hdop = 0.7 + rng.normal(0, 0.05, n) + gps_bad * 4.2
    lat = 47.3977 + 0.00002 * t + gps_bad * 0.00028
    lon = 8.5456 + 0.00003 * t + gps_bad * 0.00021

    ekf = np.abs(rng.normal(0.12, 0.05, n)) + ekf_bad * np.linspace(0.5, 7.5, n) * (t >= 46)
    ekf = np.where(ekf_bad > 0, 0.12 + (t - 46) * 1.25 + rng.normal(0, 0.08, n), ekf)

    raw = {
        "t": (t, t),
        "lat": (t, lat),
        "lon": (t, lon),
        "alt": (t, 120 + 6 * np.sin(2 * np.pi * 0.05 * t) + rng.normal(0, 0.15, n)),
        "roll": (t, np.radians(4 * np.sin(2 * np.pi * 0.1 * t))),
        "pitch": (t, np.radians(2 * np.sin(2 * np.pi * 0.07 * t))),
        "yaw": (t, np.radians(90 + 8 * np.sin(2 * np.pi * 0.03 * t))),
        "vx": (t, 12 + rng.normal(0, 0.2, n)),
        "vy": (t, 2 + rng.normal(0, 0.2, n)),
        "vz": (t, rng.normal(0, 0.1, n)),
        "gspeed": (t, 18 + rng.normal(0, 0.3, n)),
        "battery_voltage": (t, voltage),
        "battery_current": (t, current),
        "battery_remaining": (t, np.clip(100 - t * 0.9, 0, 100)),
        "satellites": (t, sats),
        "hdop": (t, hdop),
        "fix_type": (t, np.where(gps_bad > 0, 2, 3)),
        "accel_x": (t, accel_x),
        "accel_y": (t, accel_y),
        "accel_z": (t, accel_z),
        "gyro_x": (t, rng.normal(0, 0.01, n)),
        "gyro_y": (t, rng.normal(0, 0.01, n)),
        "gyro_z": (t, rng.normal(0, 0.01, n)),
        "ekf_innovation": (t, ekf),
        "ekf_innovation_norm": (t, ekf / 2.0),
        "ekf_innovation_x": (t, ekf / 3.0),
        "ekf_innovation_y": (t, ekf / 3.0),
        "ekf_innovation_z": (t, ekf / 3.0),
        "gps_vel_innovation": (t, np.abs(rng.normal(0.1, 0.04, n)) + gps_bad * 1.8),
        "mag_innovation": (t, np.abs(rng.normal(0.08, 0.03, n)) + compass_bad * 4.0),
        "baro_innovation": (t, rng.normal(0, 0.05, n)),
        "airspeed_innovation": (t, np.abs(rng.normal(0.1, 0.05, n))),
        "rc_los": (t, np.where(rc_bad > 0, 0.0, 100.0)),
        "battery_cell_delta": (t, 0.02 + np.abs(rng.normal(0, 0.005, n)) + sag * 0.18),
    }
    return build_log(
        filename=f"synthetic-faults-seed{seed}.bin",
        source="synthetic",
        vehicle="SYNT-01",
        raw=raw,
        rate_hz=rate,
        metadata={"seed": seed, "injected_faults": ["vibration_clipping", "gps_spoof_drop", "battery_sag", "ekf_divergence", "compass_interference", "rc_link_loss"]},
        start_time_utc="2025-01-01T00:00:00+00:00",
        log_id=f"synthetic-{seed}",
    )