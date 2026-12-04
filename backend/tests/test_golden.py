"""Golden regression checks against the checked-in sample expectations."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.ingestion.csv_log import parse_csv
from app.processing.engine import analyze_log

ROOT = Path(__file__).resolve().parents[2]
EXPECTED = ROOT / "samples" / "expected"


def _sample_path(seed: int) -> Path:
    if seed == 7:
        return ROOT / "samples" / "sample_flight.csv"
    return ROOT / "samples" / "fleet" / f"seed-{seed}.csv"


def test_golden_sample_outputs_match_expected():
    for seed in (7, 11, 19):
        expected = json.loads((EXPECTED / f"seed-{seed}.json").read_text())
        actual = analyze_log(parse_csv(_sample_path(seed)))
        assert actual["health_score"] == expected["health_score"], seed
        assert actual["anomaly_count"] == expected["anomaly_count"], seed
        assert actual["severity_counts"] == expected["severity_counts"], seed
        assert actual["anomalies_by_type"] == expected["anomalies_by_type"], seed


def test_golden_summary_matches_expected():
    expected = json.loads((EXPECTED / "summary.json").read_text())
    actual = []
    for seed in (7, 11, 19):
        analysis = analyze_log(parse_csv(_sample_path(seed)))
        actual.append(
            {
                "seed": seed,
                "csv": str(_sample_path(seed).relative_to(ROOT)),
                "health_score": analysis["health_score"],
                "anomaly_count": analysis["anomaly_count"],
                "severity_counts": analysis["severity_counts"],
                "anomalies_by_type": analysis["anomalies_by_type"],
            }
        )
    assert actual == expected