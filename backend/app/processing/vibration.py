"""FFT vibration and IMU clipping detector."""
from __future__ import annotations

from functools import lru_cache

import numpy as np

from app.models import FlightLog
from app.processing.common import Anomaly, downsample, severity_from_score
from app.util import contiguous_regions, robust_z


@lru_cache(maxsize=16)
def _hann(win: int) -> np.ndarray:
    return np.hanning(win)


@lru_cache(maxsize=32)
def _freqs(win: int, fs: float) -> np.ndarray:
    return np.fft.rfftfreq(win, d=1.0 / fs)


def _band_energy_ratio(x: np.ndarray, fs: float, lo: float, hi: float) -> tuple[float, float]:
    if x.size < 16:
        return 0.0, 0.0
    window = _hann(x.size)
    spectrum = np.fft.rfft((x - np.mean(x)) * window)
    power = spectrum.real ** 2 + spectrum.imag ** 2
    freqs = _freqs(x.size, fs)
    total = float(np.sum(power)) + 1e-12
    band = (freqs >= lo) & (freqs <= min(hi, fs / 2 * 0.95))
    ratio = float(np.sum(power[band]) / total) if band.any() else 0.0
    dom = float(freqs[int(np.argmax(power))]) if freqs.size else 0.0
    return ratio, dom


def _frame_band_ratio(frames: np.ndarray, fs: float, lo: float, hi: float) -> np.ndarray:
    """Vectorised per-frame band-energy ratio (one FFT over all frames)."""
    if frames.size == 0:
        return np.zeros(frames.shape[0], dtype=float)
    win = frames.shape[1]
    window = _hann(win)
    spectrum = np.fft.rfft(frames * window, axis=1)
    power = spectrum.real ** 2 + spectrum.imag ** 2
    freqs = _freqs(win, fs)
    band = (freqs >= lo) & (freqs <= min(hi, fs / 2 * 0.95))
    total = np.sum(power, axis=1) + 1e-12
    if not band.any():
        return np.zeros(frames.shape[0], dtype=float)
    return np.sum(power[:, band], axis=1) / total


def detect(log: FlightLog, profile: dict | None = None) -> list[Anomaly]:
    profile = profile or {}
    t = log.series("t")
    if t is None or t.size < 32:
        return []
    axes = [log.series(k) for k in ("accel_x", "accel_y", "accel_z")]
    axes = [a for a in axes if a is not None and a.size == t.size]
    if not axes:
        return []
    accel = np.sqrt(sum(a**2 for a in axes))
    fs = float(1.0 / max(np.median(np.diff(t)), 1e-6))

    ratio, dom = _band_energy_ratio(accel, fs, 20.0, min(80.0, fs * 0.45))

    # Sliding frame RMS and high-frequency energy ratio.
    win = max(16, int(fs * 1.0))
    if accel.size >= win:
        frames = accel[: accel.size // win * win].reshape(-1, win)
        rms = np.sqrt(np.mean(frames**2, axis=1))
        rms_z = robust_z(rms)
        hf = _frame_band_ratio(frames, fs, 20.0, min(80.0, fs * 0.45))
        hf_z = robust_z(hf)
        local_score = np.maximum(rms_z, hf_z * (hf > 0.30))
        local_score_full = np.repeat(local_score, win)[: t.size]
    else:
        local_score = np.zeros_like(t)
        local_score_full = local_score

    # Clipping: samples pinned at the observed rail for at least 3 consecutive samples.
    clip_mask = np.zeros(t.size, dtype=bool)
    for a in axes:
        rail = max(abs(float(np.max(a))), abs(float(np.min(a))))
        if rail > 1e-6:
            clip_mask |= np.abs(a) >= rail * 0.985
    clip_regions = [r for r in contiguous_regions(clip_mask) if r[1] - r[0] + 1 >= 3]

    score_mask = local_score > float(profile.get("vibration_z_threshold", 4.0))
    regions = [(int(s) * win, min((int(e) + 1) * win - 1, t.size - 1)) for s, e in contiguous_regions(score_mask)]
    for s, e in clip_regions:
        if not any(s <= re and e >= rs for rs, re in regions):
            regions.append((s, e))
    if not regions and ratio > 0.45:
        regions = [(0, t.size - 1)]
    regions = [(s, e) for s, e in regions if e > s]

    anomalies: list[Anomaly] = []
    for i, (start, end) in enumerate(regions):
        start, end = max(0, start), min(t.size - 1, end)
        duration = float(t[end] - t[start])
        if duration < 0.2 and not clip_regions:
            continue
        peak = int(start + int(np.argmax(local_score_full[start : end + 1])))
        score = float(max(local_score_full[peak], float(profile.get("vibration_z_threshold", 4.0))))
        clip_fraction = float(np.mean(clip_mask[start : end + 1]))
        et, ev = downsample(t[start : end + 1], accel[start : end + 1])
        anomalies.append(
            Anomaly(
                id=f"{log.log_id}:vibration:{i}",
                type="imu_vibration_clipping",
                severity=severity_from_score(score, (4.0, 7.0, 10.0)),
                score=round(score, 2),
                start_s=round(float(t[start]), 2),
                end_s=round(float(t[end]), 2),
                peak_s=round(float(t[peak]), 2),
                title="IMU vibration / clipping event",
                detail=(
                    "Broadband IMU energy or rail-clipped accelerometer samples exceeded the nominal "
                    "envelope. This can corrupt attitude estimation and indicates frame/propeller imbalance, "
                    "loose mounting, or an under-damped airframe."
                ),
                metrics={
                    "dominant_freq_hz": round(dom, 2),
                    "high_band_ratio": round(ratio, 3),
                    "clip_fraction": round(clip_fraction, 4),
                    "max_frame_z": round(float(np.max(local_score_full)), 2),
                    "sample_rate_hz": round(fs, 1),
                },
                evidence={"channel": "accel_magnitude", "t": et, "values": ev},
                recommendations=[
                    "Inspect propellers and motors for damage or imbalance.",
                    "Check flight-controller soft-mount and frame fasteners.",
                    "Review gyro/accel PSD in Mission Planner or Flight Review before arming.",
                ],
            )
        )
    return anomalies