"""Domain models and canonical telemetry schema."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class FlightLog:
    log_id: str
    filename: str
    source: str  # px4 | ardupilot | synthetic
    vehicle: str
    duration_s: float
    start_time_utc: str
    sample_rate_hz: float
    channels: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)

    def has(self, name: str) -> bool:
        import numpy as np

        value = self.channels.get(name)
        return value is not None and np.asarray(value).size > 1

    def series(self, name: str):
        import numpy as np

        value = self.channels.get(name)
        if value is None:
            return None
        if isinstance(value, np.ndarray):
            return value if value.dtype == np.float64 else value.astype(np.float64, copy=False)
        return np.asarray(value, dtype=float)


CANONICAL_CHANNELS = {
    "t",
    "lat",
    "lon",
    "alt",
    "roll",
    "pitch",
    "yaw",
    "vx",
    "vy",
    "vz",
    "gspeed",
    "battery_voltage",
    "battery_current",
    "battery_remaining",
    "satellites",
    "hdop",
    "fix_type",
    "accel_x",
    "accel_y",
    "accel_z",
    "gyro_x",
    "gyro_y",
    "gyro_z",
    "ekf_innovation",
    "ekf_innovation_norm",
    "gps_vel_innovation",
    "mag_innovation",
    "baro_innovation",
    "airspeed_innovation",
    "rc_los",
    "mag_x",
    "mag_y",
    "mag_z",
    "mag_field",
    "baro_alt",
    "baro_pressure",
    "baro_temp",
    "airspeed",
    "rc_rssi",
    "actuator_max",
    "actuator_min",
}