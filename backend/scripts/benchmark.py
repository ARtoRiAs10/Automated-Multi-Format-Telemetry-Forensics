"""Synthetic-fleet benchmark for the anomaly pipeline.

Run from the backend directory:
    python -m scripts.benchmark --logs 20 --repeats 3
    python -m scripts.benchmark --logs 20 --repeats 1 --profile
"""
from __future__ import annotations

import argparse
import cProfile
import io
import json
import pstats
import resource
import statistics
import sys
import time
from pathlib import Path

from app.ingestion.synthetic import generate_synthetic_log
from app.processing.engine import analyze_log


def build_logs(count: int, duration: float) -> list:
    return [generate_synthetic_log(seed=i, duration=duration) for i in range(1, count + 1)]


def run_once(logs: list) -> float:
    started = time.perf_counter()
    for log in logs:
        analyze_log(log)
    return time.perf_counter() - started


def _peak_rss_mb() -> float:
    usage = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return float(usage / 1024.0) if sys.platform != "darwin" else float(usage / (1024.0 * 1024.0))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--logs", type=int, default=20)
    parser.add_argument("--duration", type=float, default=60.0)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--profile", action="store_true")
    parser.add_argument("--json", type=Path, help="write a machine-readable benchmark report")
    parser.add_argument("--rss", action="store_true", help="include peak RSS in the report")
    args = parser.parse_args()

    logs = build_logs(args.logs, args.duration)
    analyze_log(logs[0])  # warm up imports/caches

    if args.profile:
        profiler = cProfile.Profile()
        profiler.enable()
        run_once(logs)
        profiler.disable()
        stream = io.StringIO()
        pstats.Stats(profiler, stream=stream).sort_stats("cumulative").print_stats(18)
        print(stream.getvalue())
        return 0

    times: list[float] = []
    for index in range(1, args.repeats + 1):
        elapsed = run_once(logs)
        times.append(elapsed)
        per_log_ms = elapsed / args.logs * 1000
        print(f"run {index}: {elapsed:.3f}s total | {per_log_ms:.1f} ms/log | {args.logs / elapsed:.1f} logs/s")

    print(
        f"median {statistics.median(times):.3f}s | "
        f"min {min(times):.3f}s | max {max(times):.3f}s | "
        f"mean {statistics.mean(times):.3f}s"
    )
    if args.json:
        report = {
            "logs": args.logs,
            "duration_s": args.duration,
            "repeats": args.repeats,
            "runs_s": [round(value, 4) for value in times],
            "median_s": round(statistics.median(times), 4),
            "min_s": round(min(times), 4),
            "max_s": round(max(times), 4),
            "throughput_logs_per_s": round(args.logs / max(statistics.median(times), 1e-9), 1),
            "detectors": 11,
        }
        if args.rss:
            report["peak_rss_mb"] = round(_peak_rss_mb(), 1)
        args.json.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"wrote {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
