"""Tests for the Phase 1/2 feature additions."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.ingestion.base import build_log
from app.ingestion.csv_log import parse_csv_streaming
from app.ingestion.synthetic import generate_synthetic_log
from app.processing.actuator import detect as actuator_detect
from app.processing.engine import analyze_log
from app.store import store


def test_actuator_saturation_detector_fires():
    log = generate_synthetic_log(seed=5)
    t = log.channels["t"]
    n = t.size
    pinned = np.ones(n)
    log.channels["actuator_1"] = pinned
    log.channels["actuator_2"] = pinned
    log.channels["gyro_magnitude"] = np.where((t >= 10) & (t < 14), 2.5, 0.01)
    anomalies = actuator_detect(log)
    assert anomalies, "expected an actuator saturation anomaly"
    assert anomalies[0].type == "actuator_saturation"
    analysis = analyze_log(log)
    assert "actuator_saturation" in analysis["anomalies_by_type"]


def test_derived_channels_and_rc_fallback():
    t = np.linspace(0.0, 1.0, 20)
    raw = {
        "t": (t, t),
        "mag_x": (t, np.ones(20)),
        "mag_y": (t, np.ones(20)),
        "mag_z": (t, np.ones(20)),
        "actuator_1": (t, np.linspace(0.0, 1.0, 20)),
        "actuator_2": (t, np.linspace(1.0, 0.0, 20)),
        "rc_rssi": (t, np.linspace(100.0, 10.0, 20)),
    }
    log = build_log("derived.csv", "csv", "TEST", raw, rate_hz=20.0)
    assert log.has("mag_field")
    assert log.has("actuator_max")
    assert log.has("actuator_min")
    assert log.has("rc_los")
    assert log.series("rc_los")[-1] == 10.0


def test_streaming_csv_is_bounded():
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "large.csv"
        with path.open("w", encoding="utf-8") as handle:
            handle.write("t,accel_z\n")
            for index in range(5000):
                handle.write(f"{index * 0.01:.3f},{9.81 + (index % 5) * 0.01:.3f}\n")
        log = parse_csv_streaming(path, max_samples=100)
        assert log.metadata["streaming"] is True
        assert log.metadata["rows"] <= 100
        assert log.channels["t"].size <= 100


def test_airframe_profile_recompute_and_lookup():
    log = generate_synthetic_log(seed=77)
    log.vehicle = "PROFILE-TEST"
    store.add(log, analyze_log(log))
    profiles = store.recompute_airframe_profiles()
    profile = store.get_airframe_profile("PROFILE-TEST")
    assert profile is not None
    assert profile["sample_count"] >= 1
    assert 3.5 <= profile["vibration_z_threshold"] <= 5.5
    assert any(item["vehicle"] == "PROFILE-TEST" for item in profiles)