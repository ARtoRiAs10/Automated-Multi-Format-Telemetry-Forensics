"""Battery sag under load detector (voltage/current correlation)."""
from __future__ import annotations

import numpy as np

from app.models import FlightLog
from app.processing.common import Anomaly, downsample, severity_from_score
from app.util import contiguous_regions, percentile, safe_corr


def _two_percentiles(values: np.ndarray, low_q: float, high_q: float) -> tuple[float, float]:
    n = values.size
    if n == 0:
        return 0.0, 0.0
    lo = int(np.clip(round((low_q / 100.0) * (n - 1)), 0, n - 1))
    hi = int(np.clip(round((high_q / 100.0) * (n - 1)), 0, n - 1))
    if lo > hi:
        lo, hi = hi, lo
    part = np.partition(values, (lo, hi))
    return float(part[lo]), float(part[hi])


def _moving_average(values: np.ndarray, win: int) -> np.ndarray:
    if values.size < win or win <= 1:
        return values
    left = win // 2
    right = win - 1 - left
    padded = np.pad(values, (left, right), mode="edge")
    cumulative = np.cumsum(padded)
    return (cumulative[win - 1 :] - np.concatenate(([0.0], cumulative[:-win]))) / win


def detect(log: FlightLog, profile: dict | None = None) -> list[Anomaly]:
    profile = profile or {}
    t = log.series("t")
    voltage = log.series("battery_voltage")
    current = log.series("battery_current")
    if t is None or voltage is None or current is None or t.size < 10:
        return []
    corr = safe_corr(current, voltage)
    dt = float(np.median(np.diff(t))) or 0.02
    win = max(3, int(2.0 / dt))
    if current.size >= win:
        cur_ma = _moving_average(current, win)
        vol_ma = _moving_average(voltage, win)
    else:
        cur_ma, vol_ma = current, voltage
    low_cut, high_cut = _two_percentiles(cur_ma, 40.0, 75.0)
    low = cur_ma < low_cut
    baseline = percentile(vol_ma[low], 50.0) if low.any() else percentile(vol_ma, 50.0)
    sag = baseline - vol_ma
    sag_pct = sag / max(abs(baseline), 1e-6)
    high_current = cur_ma > high_cut
    sag_threshold = float(profile.get("battery_sag_v", 0.6))
    mask = (sag > sag_threshold) & high_current
    if not mask.any() and corr < -0.55 and np.max(sag) > max(0.4, sag_threshold * 0.67):
        mask = sag > max(0.4, sag_threshold * 0.67)
    anomalies: list[Anomaly] = []
    for i, (start, end) in enumerate(contiguous_regions(mask)):
        if t[end] - t[start] < 0.5:
            continue
        peak = int(start + int(np.argmax(sag[start : end + 1])))
        score = float(max(abs(corr) * 10.0, sag_pct[peak] * 100.0, 4.0))
        et, ev = downsample(t[start : end + 1], voltage[start : end + 1])
        _, evc = downsample(t[start : end + 1], current[start : end + 1])
        anomalies.append(
            Anomaly(
                id=f"{log.log_id}:battery:{i}",
                type="battery_sag_under_load",
                severity=severity_from_score(score, (4.0, 7.0, 10.0)),
                score=round(score, 2),
                start_s=round(float(t[start]), 2),
                end_s=round(float(t[end]), 2),
                peak_s=round(float(t[peak]), 2),
                title="Battery voltage sag under load",
                detail=(
                    "Pack voltage dropped sharply while current draw increased (negative voltage/current "
                    "correlation). This is consistent with high internal resistance, a weak cell, cold pack, "
                    "or an overloaded power system, and can trigger brown-outs or failsafes."
                ),
                metrics={
                    "voltage_current_correlation": round(corr, 3),
                    "max_sag_v": round(float(np.max(sag[start : end + 1])), 2),
                    "max_sag_pct": round(float(np.max(sag_pct[start : end + 1])) * 100, 1),
                    "peak_current_a": round(float(np.max(current[start : end + 1])), 1),
                    "baseline_voltage_v": round(baseline, 2),
                    "min_voltage_v": round(float(np.min(voltage[start : end + 1])), 2),
                },
                evidence={"channel": "battery_voltage", "t": et, "values": ev, "current_t": et, "current": evc},
                recommendations=[
                    "Measure per-cell resting and loaded voltage; retire packs with >0.1 V delta.",
                    "Inspect XT60/XT90 connectors and power wiring for heat or high resistance.",
                    "Verify battery capacity and C-rating against the measured current draw.",
                ],
            )
        )
    return anomalies