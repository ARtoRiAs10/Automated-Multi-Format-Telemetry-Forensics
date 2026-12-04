"""Populate the in-memory store with a 20+ log synthetic demo fleet.

Run from the backend directory:
    python -m scripts.seed_demo
"""
from __future__ import annotations

from app.fleet import summarize
from app.ingestion.synthetic import generate_synthetic_log
from app.processing.engine import analyze_log
from app.store import store


def main(count: int = 24) -> None:
    analyses = []
    for seed in range(1, count + 1):
        log = generate_synthetic_log(seed=seed, duration=45 + seed % 20)
        analysis = analyze_log(log)
        store.add(log, analysis)
        analyses.append(analysis)
    summary = summarize(analyses)
    print(
        f"Seeded {summary['log_count']} logs | fleet health {summary['fleet_health_score']} | "
        f"{summary['total_anomalies']} anomalies | critical {summary['severity_counts']['critical']}"
    )
    for item in summary["maintenance_recommendations"][:5]:
        print(f"  - {item['action']} ({item['occurrences']}x)")


if __name__ == "__main__":
    main()