"""Small numeric helpers shared by ingestion and detectors."""
from __future__ import annotations

import numpy as np


def to_float_array(values, length: int | None = None) -> np.ndarray:
    arr = np.asarray(values, dtype=float).reshape(-1)
    if length is not None:
        if arr.size == length:
            return arr
        if arr.size == 0:
            return np.full(length, np.nan)
        if arr.size == 1:
            return np.full(length, arr[0])
        idx = np.linspace(0, arr.size - 1, length)
        return np.interp(idx, np.arange(arr.size), arr)
    return arr


def percentile(values: np.ndarray, q: float) -> float:
    n = values.size
    if n == 0:
        return 0.0
    idx = int(np.clip(round((q / 100.0) * (n - 1)), 0, n - 1))
    return float(np.partition(values, idx)[idx])


def _median(values: np.ndarray) -> float:
    n = values.size
    if n == 0:
        return 0.0
    if n % 2:
        return float(np.partition(values, n // 2)[n // 2])
    mid = n // 2
    part = np.partition(values, (mid - 1, mid))
    return float(0.5 * (part[mid - 1] + part[mid]))


def robust_z(values: np.ndarray) -> np.ndarray:
    values = np.asarray(values, dtype=float)
    finite = values[np.isfinite(values)]
    if finite.size == 0:
        return np.zeros_like(values)
    med = _median(finite)
    mad = _median(np.abs(finite - med))
    scale = 1.4826 * mad
    if scale < 1e-9:
        scale = max(float(np.std(finite)), 1e-9)
    return (values - med) / scale


def contiguous_regions(mask: np.ndarray) -> list[tuple[int, int]]:
    """Return inclusive (start, end) index pairs for True runs."""
    mask = np.asarray(mask, dtype=bool)
    if mask.size == 0:
        return []
    indices = np.flatnonzero(mask)
    if indices.size == 0:
        return []
    breaks = np.flatnonzero(np.diff(indices) > 1)
    starts = np.concatenate((indices[:1], indices[breaks + 1]))
    ends = np.concatenate((indices[breaks], indices[-1:]))
    return list(zip(starts.tolist(), ends.tolist()))


def safe_corr(a: np.ndarray, b: np.ndarray) -> float:
    mask = np.isfinite(a) & np.isfinite(b)
    if mask.sum() < 3:
        return 0.0
    x, y = a[mask], b[mask]
    x = x - x.mean()
    y = y - y.mean()
    denominator = float(np.sqrt(np.sum(x * x) * np.sum(y * y)))
    if denominator < 1e-12:
        return 0.0
    return float(np.sum(x * y) / denominator)


def quaternion_to_euler(qw: np.ndarray, qx: np.ndarray, qy: np.ndarray, qz: np.ndarray):
    """ZYX yaw-pitch-roll in radians, with gimbal-safe clamping."""
    roll = np.arctan2(2 * (qw * qx + qy * qz), 1 - 2 * (qx * qx + qy * qy))
    sinp = np.clip(2 * (qw * qy - qz * qx), -1.0, 1.0)
    pitch = np.arcsin(sinp)
    yaw = np.arctan2(2 * (qw * qz + qx * qy), 1 - 2 * (qy * qy + qz * qz))
    return roll, pitch, yaw


def haversine_m(lat1, lon1, lat2, lon2):
    """Equirectangular ground distance (accurate for short UAV position jumps)."""
    r = 6371000.0
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dlat = p2 - p1
    dlon = np.radians(lon2 - lon1)
    x = dlon * np.cos((p1 + p2) * 0.5)
    return r * np.sqrt(dlat * dlat + x * x)
