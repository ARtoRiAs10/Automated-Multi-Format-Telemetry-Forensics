"""ArduPilot DataFlash .bin ingestion via pymavlink."""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path

import numpy as np

from app.ingestion.base import build_log, file_start_time


def _num(msg, *names):
    for name in names:
        if hasattr(msg, name):
            try:
                value = getattr(msg, name)
                if value is not None:
                    return float(value)
            except (TypeError, ValueError):
                continue
    return None


def parse_ardupilot(path: Path, max_samples: int = 200_000) -> "object":
    from pymavlink import mavutil

    mlog = mavutil.mavlink_connection(str(path), robust_parsing=True)
    rows: dict[str, list[dict]] = defaultdict(list)
    message_counts: dict[str, int] = defaultdict(int)
    wanted = {"ATT", "GPS", "GPS2", "IMU", "BAT", "MAG", "BARO", "ARSP", "RCIN", "RCOU"}
    start_time = None
    # pymavlink >= 2.4 removed mavfile.__iter__; drain with recv_match() instead.
    while True:
        msg = mlog.recv_match(blocking=False)
        if msg is None:
            break
        mtype = msg.get_type()
        if mtype == "BAD_DATA":
            continue
        message_counts[mtype] += 1
        # Only retain message classes the detectors need; a 2 GB DataFlash log
        # must not be expanded into millions of Python dicts.
        if mtype not in wanted and not any(tag in mtype.upper() for tag in ("EKF", "XKF", "NKF", "EK3")):
            continue
        ts = getattr(msg, "_timestamp", None)
        if ts is None:
            continue
        if start_time is None:
            start_time = ts
        rows[mtype].append({"_t": float(ts), **{f: getattr(msg, f) for f in msg.get_fieldnames()}})

    raw: dict[str, tuple[np.ndarray, np.ndarray]] = {}

    def put(name: str, series: list[tuple[float, float]]):
        if not series:
            return
        arr = np.asarray(series, dtype=float)
        raw[name] = (arr[:, 0], arr[:, 1])

    att = [(r["_t"], r["Roll"]) for r in rows.get("ATT", []) if "Roll" in r]
    put("roll", [(t, np.radians(v)) for t, v in att])
    put("pitch", [(r["_t"], np.radians(r["Pitch"])) for r in rows.get("ATT", []) if "Pitch" in r])
    put("yaw", [(r["_t"], np.radians(r["Yaw"])) for r in rows.get("ATT", []) if "Yaw" in r])

    gps = rows.get("GPS", []) or rows.get("GPS2", [])
    put("lat", [(r["_t"], r["Lat"]) for r in gps if "Lat" in r])
    put("lon", [(r["_t"], r["Lng"]) for r in gps if "Lng" in r])
    put("alt", [(r["_t"], r["Alt"]) for r in gps if "Alt" in r])
    put("hdop", [(r["_t"], r["HDop"]) for r in gps if "HDop" in r])
    put("satellites", [(r["_t"], r["NSats"]) for r in gps if "NSats" in r])
    put("fix_type", [(r["_t"], r.get("Status", 0)) for r in gps])

    imu = rows.get("IMU", [])
    put("accel_x", [(r["_t"], r["AccX"]) for r in imu if "AccX" in r])
    put("accel_y", [(r["_t"], r["AccY"]) for r in imu if "AccY" in r])
    put("accel_z", [(r["_t"], r["AccZ"]) for r in imu if "AccZ" in r])
    put("gyro_x", [(r["_t"], r["GyrX"]) for r in imu if "GyrX" in r])
    put("gyro_y", [(r["_t"], r["GyrY"]) for r in imu if "GyrY" in r])
    put("gyro_z", [(r["_t"], r["GyrZ"]) for r in imu if "GyrZ" in r])

    bat = rows.get("BAT", [])
    put("battery_voltage", [(r["_t"], r["Volt"]) for r in bat if "Volt" in r])
    put("battery_current", [(r["_t"], r["Curr"]) for r in bat if "Curr" in r])
    put("battery_remaining", [(r["_t"], r.get("Remain", 100.0)) for r in bat])

    mag = rows.get("MAG", [])
    put("mag_x", [(r["_t"], r["MagX"]) for r in mag if "MagX" in r])
    put("mag_y", [(r["_t"], r["MagY"]) for r in mag if "MagY" in r])
    put("mag_z", [(r["_t"], r["MagZ"]) for r in mag if "MagZ" in r])

    baro = rows.get("BARO", [])
    put("baro_alt", [(r["_t"], r["Alt"]) for r in baro if "Alt" in r])
    put("baro_pressure", [(r["_t"], r["Press"]) for r in baro if "Press" in r])
    put("baro_temp", [(r["_t"], r["Temp"]) for r in baro if "Temp" in r])

    arsp = rows.get("ARSP", [])
    put("airspeed", [(r["_t"], r["Airspeed"]) for r in arsp if "Airspeed" in r])
    put("airspeed_health", [(r["_t"], r["Health"]) for r in arsp if "Health" in r])
    put("airspeed_use", [(r["_t"], r["Use"]) for r in arsp if "Use" in r])

    rcin = rows.get("RCIN", [])
    put("rc_rssi", [(r["_t"], r["RSSI"]) for r in rcin if "RSSI" in r])
    put("rc_los", [(r["_t"], 100.0 - r["Loss"]) for r in rcin if "Loss" in r])

    rcout = rows.get("RCOU", [])
    for index in range(1, 17):
        field = f"C{index}"
        put(f"actuator_{index}", [(r["_t"], r[field]) for r in rcout if field in r])

    # EKF innovation fields vary by firmware (NKF2/NKF3/XKF2/XKF3/EKF2/EK3).
    innovation_series: list[tuple[float, float]] = []
    norm_series: list[tuple[float, float]] = []
    for mtype, items in rows.items():
        if not any(tag in mtype.upper() for tag in ("EKF", "XKF", "NKF", "EK3")):
            continue
        for r in items:
            vals = [float(v) for k, v in r.items() if "innov" in k.lower() and isinstance(v, (int, float))]
            if vals:
                innovation_series.append((r["_t"], float(np.linalg.norm(vals))))
                norm_series.append((r["_t"], float(np.sqrt(np.sum(np.square(vals))))))
    put("ekf_innovation", innovation_series)
    put("ekf_innovation_norm", norm_series)

    if not raw:
        raise ValueError("ArduPilot DataFlash log contained no supported messages")
    from datetime import datetime, timezone

    start_iso = datetime.fromtimestamp(start_time, tz=timezone.utc).isoformat() if start_time else file_start_time(path)
    return build_log(
        filename=path.name,
        source="ardupilot",
        vehicle="ArduPilot",
        raw=raw,
        rate_hz=50.0,
        metadata={"message_counts": dict(sorted(message_counts.items(), key=lambda kv: -kv[1])[:40])},
        start_time_utc=start_iso,
        max_samples=max_samples,
    )