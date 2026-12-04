"""PX4 ULog ingestion via pyulog."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from app.ingestion.base import build_log, file_start_time
from app.util import quaternion_to_euler


def _prefix(data: dict, prefix: str) -> np.ndarray | None:
    # pyulog names array fields like "q[0]" / "accelerometer_m_s2[0]".
    keys = [k for k in data if k == prefix or k.startswith(prefix + "_") or k.startswith(prefix + "[")]
    if not keys:
        return None
    keys = sorted(keys, key=lambda k: (len(k), k))
    cols = [np.asarray(data[k], dtype=float).reshape(-1) for k in keys]
    n = min(c.size for c in cols)
    if n == 0:
        return None
    return np.column_stack([c[:n] for c in cols])


def _first(data: dict, *names):
    for name in names:
        if name in data:
            return np.asarray(data[name], dtype=float).reshape(-1)
    return None


def parse_px4(path: Path) -> "object":
    from pyulog import ULog

    ulog = ULog(str(path))
    raw: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    metadata: dict = {"ulog_version": getattr(ulog, "ulog_version", None), "messages": []}

    def put(name: str, ts: np.ndarray, values: np.ndarray | None):
        if values is None or ts is None or ts.size == 0 or values.size == 0:
            return
        n = min(ts.size, values.size)
        # ULog timestamps are microseconds since boot; the pipeline works in seconds.
        raw[name] = (np.asarray(ts[:n], dtype=float) / 1_000_000.0, np.asarray(values[:n], dtype=float))

    for item in ulog.data_list:
        name = item.name
        data = item.data
        ts = _first(data, "timestamp")
        if ts is None:
            continue
        if name == "vehicle_attitude":
            q = _prefix(data, "q")
            if q is not None and q.shape[1] >= 4:
                roll, pitch, yaw = quaternion_to_euler(q[:, 0], q[:, 1], q[:, 2], q[:, 3])
                put("roll", ts, roll)
                put("pitch", ts, pitch)
                put("yaw", ts, yaw)
        elif name in ("vehicle_local_position", "vehicle_global_position"):
            put("lat", ts, _first(data, "lat"))
            put("lon", ts, _first(data, "lon"))
            put("alt", ts, _first(data, "alt"))
            put("vx", ts, _first(data, "vx"))
            put("vy", ts, _first(data, "vy"))
            put("vz", ts, _first(data, "vz"))
            if name == "vehicle_local_position":
                put("x", ts, _first(data, "x"))
                put("y", ts, _first(data, "y"))
                put("z", ts, _first(data, "z"))
                put("heading", ts, _first(data, "heading"))
        elif name in ("vehicle_gps_position", "sensor_gps"):
            put("satellites", ts, _first(data, "satellites"))
            put("hdop", ts, _first(data, "hdop"))
            put("fix_type", ts, _first(data, "fix_type"))
            if "lat" not in raw:
                put("lat", ts, _first(data, "lat"))
                put("lon", ts, _first(data, "lon"))
                put("alt", ts, _first(data, "alt"))
        elif name == "battery_status":
            put("battery_voltage", ts, _first(data, "voltage_v", "voltage"))
            put("battery_current", ts, _first(data, "current_a", "current"))
            put("battery_remaining", ts, _first(data, "remaining"))
        elif name == "sensor_combined":
            accel = _prefix(data, "accelerometer_m_s2")
            if accel is None:
                accel = _prefix(data, "accel")
            gyro = _prefix(data, "gyro_rad")
            if gyro is None:
                gyro = _prefix(data, "gyro")
            if accel is not None and accel.shape[1] >= 3:
                put("accel_x", ts, accel[:, 0])
                put("accel_y", ts, accel[:, 1])
                put("accel_z", ts, accel[:, 2])
            if gyro is not None and gyro.shape[1] >= 3:
                put("gyro_x", ts, gyro[:, 0])
                put("gyro_y", ts, gyro[:, 1])
                put("gyro_z", ts, gyro[:, 2])
        elif name in ("estimator_innovation_test_values", "ekf2_innovations", "estimator_status"):
            gps_vel = _prefix(data, "gps_vel_innovation")
            gps_pos = _prefix(data, "gps_pos_innovation")
            mag = _prefix(data, "mag_innovation")
            baro = _first(data, "baro_innovation", "height_innovation")
            airspeed = _first(data, "airspeed_innovation", "tas_innovation")
            if gps_vel is not None:
                put("gps_vel_innovation", ts, np.linalg.norm(gps_vel, axis=1))
            if gps_pos is not None:
                put("gps_pos_innovation", ts, np.linalg.norm(gps_pos, axis=1))
            if mag is not None:
                put("mag_innovation", ts, np.linalg.norm(mag, axis=1))
            if baro is not None:
                put("baro_innovation", ts, baro)
            if airspeed is not None:
                put("airspeed_innovation", ts, airspeed)
            ratios = [_first(data, k) for k in ("vel_test_ratio", "pos_test_ratio", "hgt_test_ratio", "mag_test_ratio", "airspeed_test_ratio")]
            ratios = [r for r in ratios if r is not None]
            if ratios:
                n = min(r.size for r in ratios)
                put("ekf_innovation_norm", ts, np.sqrt(sum(r[:n] ** 2 for r in ratios)))
            if "ekf_innovation" not in raw and gps_vel is not None:
                put("ekf_innovation", ts, np.linalg.norm(gps_vel, axis=1))
        elif name in ("vehicle_status", "vehicle_command_ack"):
            metadata["messages"].append(name)

    if not raw:
        raise ValueError("PX4 ULog contained no supported telemetry topics")
    vehicle = metadata.get("vehicle", "PX4")
    return build_log(
        filename=path.name,
        source="px4",
        vehicle=vehicle,
        raw=raw,
        rate_hz=50.0,
        metadata=metadata,
        start_time_utc=file_start_time(path),
    )