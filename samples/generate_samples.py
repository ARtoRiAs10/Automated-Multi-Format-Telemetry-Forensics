#!/usr/bin/env python3
"""Generate the sample CSV fleet and expected engine output.

Run from the repository root:
    python samples/generate_samples.py
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.ingestion.synthetic import generate_synthetic_log  # noqa: E402
from app.processing.engine import analyze_log  # noqa: E402

OUT = ROOT / "samples"
FLEET = OUT / "fleet"
EXPECTED = OUT / "expected"


def write_csv(log, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    names = [name for name in log.channels if name != "t"]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["t", *names])
        for index in range(log.channels["t"].size):
            writer.writerow(
                [f"{log.channels['t'][index]:.3f}", *[f"{log.channels[name][index]:.6f}" for name in names]]
            )


def main() -> int:
    FLEET.mkdir(parents=True, exist_ok=True)
    EXPECTED.mkdir(parents=True, exist_ok=True)
    summaries = []
    for seed in (7, 11, 19):
        log = generate_synthetic_log(seed=seed, duration=60.0)
        csv_path = (OUT / "sample_flight.csv") if seed == 7 else (FLEET / f"seed-{seed}.csv")
        write_csv(log, csv_path)
        analysis = analyze_log(log)
        expected_path = (EXPECTED / f"seed-{seed}.json") if seed == 7 else (EXPECTED / f"seed-{seed}.json")
        expected_path.write_text(json.dumps(analysis, indent=2), encoding="utf-8")
        summaries.append(
            {
                "seed": seed,
                "csv": str(csv_path.relative_to(ROOT)),
                "health_score": analysis["health_score"],
                "anomaly_count": analysis["anomaly_count"],
                "severity_counts": analysis["severity_counts"],
                "anomalies_by_type": analysis["anomalies_by_type"],
            }
        )
    (EXPECTED / "summary.json").write_text(json.dumps(summaries, indent=2), encoding="utf-8")
    print(json.dumps(summaries, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())