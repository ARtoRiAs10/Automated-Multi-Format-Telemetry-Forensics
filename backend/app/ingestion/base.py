"""Ingestion base utilities: timestamp alignment and canonicalisation."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from app.models import FlightLog


def new_log_id(filename: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
    return f"{stamp}-{uuid.uuid4().hex[:8]}"


def file_start_time(path: Path) -> str:
    try:
        return datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).isoformat()
    except OSError:
        return datetime.now(timezone.utc).isoformat()


def align_channels(
    raw: dict[str, tuple[np.ndarray, np.ndarray]],
    duration_s: float,
    rate_hz: float,
    max_samples: int = 200_000,
) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    """Interpolate every raw (t, values) series onto one uniform master timebase."""
    if not raw:
        raise ValueError("no telemetry channels to align")
    duration_s = max(float(duration_s), 1.0 / max(rate_hz, 1.0))
    n = int(min(max(duration_s * rate_hz + 1, 2), max_samples))
    t = np.linspace(0.0, duration_s, n)
    out: dict[str, np.ndarray] = {"t": t}
    for name, (ts, values) in raw.items():
        ts = np.asarray(ts, dtype=float)
        values = np.asarray(values, dtype=float).reshape(-1)
        if ts.size == 0 or values.size == 0:
            continue
        if values.size != ts.size:
            values = np.interp(np.linspace(0, ts.size - 1, ts.size), np.arange(ts.size), values)
        order = np.argsort(ts)
        ts, values = ts[order], values[order]
        keep = np.concatenate(([True], np.diff(ts) > 0))
        ts, values = ts[keep], values[keep]
        if ts.size == 1:
            out[name] = np.full(n, values[0])
        else:
            out[name] = np.interp(t, ts, values, left=values[0], right=values[-1])
    return t, out


def build_log(
    filename: str,
    source: str,
    vehicle: str,
    raw: dict[str, tuple[np.ndarray, np.ndarray]],
    rate_hz: float,
    metadata: dict | None = None,
    start_time_utc: str | None = None,
    log_id: str | None = None,
    max_samples: int = 200_000,
) -> FlightLog:
    if not raw:
        raise ValueError("no telemetry channels decoded")
    starts = [float(np.asarray(v[0]).min()) for v in raw.values() if np.asarray(v[0]).size]
    ends = [float(np.asarray(v[0]).max()) for v in raw.values() if np.asarray(v[0]).size]
    if not starts:
        raise ValueError("no telemetry timestamps decoded")
    t0 = min(starts)
    raw = {name: (np.asarray(ts, dtype=float) - t0, values) for name, (ts, values) in raw.items()}
    end = max(ends) - t0
    t, channels = align_channels(raw, end, rate_hz, max_samples=max_samples)
    _derive_channels(channels)
    return FlightLog(
        log_id=log_id or new_log_id(filename),
        filename=filename,
        source=source,
        vehicle=vehicle or "UNKNOWN",
        duration_s=float(t[-1]),
        start_time_utc=start_time_utc or datetime.now(timezone.utc).isoformat(),
        sample_rate_hz=float(rate_hz),
        channels=channels,
        metadata=metadata or {},
    )


def _derive_channels(channels: dict[str, np.ndarray]) -> None:
    """Add derived magnitude/actuator channels used by detectors."""
    t = channels.get("t")
    if t is None:
        return

    def series(name: str):
        value = channels.get(name)
        return None if value is None else np.asarray(value, dtype=float)

    mag = [series(f"mag_{axis}") for axis in ("x", "y", "z")]
    if all(value is not None and value.size == t.size for value in mag):
        channels["mag_field"] = np.sqrt(sum(value**2 for value in mag))
    accel = [series(f"accel_{axis}") for axis in ("x", "y", "z")]
    if all(value is not None and value.size == t.size for value in accel):
        channels["accel_magnitude"] = np.sqrt(sum(value**2 for value in accel))
    gyro = [series(f"gyro_{axis}") for axis in ("x", "y", "z")]
    if all(value is not None and value.size == t.size for value in gyro):
        channels["gyro_magnitude"] = np.sqrt(sum(value**2 for value in gyro))

    actuators = [series(f"actuator_{index}") for index in range(1, 33)]
    actuators = [value for value in actuators if value is not None and value.size == t.size]
    if actuators:
        stacked = np.vstack(actuators)
        channels["actuator_max"] = np.max(stacked, axis=0)
        channels["actuator_min"] = np.min(stacked, axis=0)

    if channels.get("rc_los") is None and channels.get("rc_rssi") is not None:
        channels["rc_los"] = np.clip(channels["rc_rssi"], 0.0, 100.0)