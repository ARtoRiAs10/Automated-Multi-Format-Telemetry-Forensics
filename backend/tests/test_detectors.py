import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.ingestion.base import align_channels
from app.ingestion.csv_log import parse_csv
from app.ingestion.synthetic import generate_synthetic_log
from app.processing import battery, ekf, gps, vibration
from app.processing.engine import analyze_log


@pytest.fixture(scope="module")
def log():
    return generate_synthetic_log(seed=7)


def test_synthetic_log_is_complete(log):
    assert log.duration_s == pytest.approx(60.0, abs=0.1)
    assert log.source == "synthetic"
    for channel in ("t", "lat", "lon", "alt", "battery_voltage", "battery_current", "accel_z", "ekf_innovation"):
        assert log.has(channel), channel


def test_all_detectors_fire_on_injected_faults(log):
    assert ekf.detect(log), "EKF divergence not detected"
    assert vibration.detect(log), "vibration/clipping not detected"
    assert gps.detect(log), "GPS spoof/drop not detected"
    assert battery.detect(log), "battery sag not detected"


def test_analysis_has_no_detector_errors(log):
    result = analyze_log(log)
    assert all(a["type"] != "detector_error" for a in result["anomalies"])
    assert result["health_score"] < 100
    assert result["severity_counts"]["critical"] >= 3
    assert result["anomalies_by_type"]


def test_align_channels_interpolates_and_caps():
    raw = {"a": (np.array([0.0, 1.0, 2.0]), np.array([0.0, 10.0, 20.0]))}
    t, channels = align_channels(raw, duration_s=2.0, rate_hz=10.0)
    assert t.size == 21
    assert channels["a"][5] == pytest.approx(5.0)


def test_empty_log_is_rejected():
    with pytest.raises(ValueError):
        align_channels({}, duration_s=1.0, rate_hz=10.0)


def test_sample_csv_dataset_is_ingestible():
    sample = Path(__file__).resolve().parents[2] / "samples" / "sample_flight.csv"
    log = parse_csv(sample)
    assert log.source == "csv"
    assert log.duration_s == pytest.approx(60.0, abs=0.2)
    result = analyze_log(log)
    assert result["anomaly_count"] >= 8
    assert result["severity_counts"]["critical"] >= 5