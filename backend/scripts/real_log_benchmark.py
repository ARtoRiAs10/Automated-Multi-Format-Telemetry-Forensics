"""Golden real-log benchmark and regression runner.

Usage (from the backend directory):
    python -m scripts.real_log_benchmark --logs-dir ../logs --repeats 3 --output real-log-benchmark.json

The script ingests every supported log in the directory, runs the full detector
pipeline, and records detector counts, runtime, peak RSS and decode skips. It is
intentionally offline and never uploads data.
"""
from __future__ import annotations

import argparse
import json
import resource
import statistics
import sys
import time
from pathlib import Path

from app.ingestion import SUPPORTED_EXTENSIONS, ingest_path
from app.processing.engine import analyze_log


def _peak_rss_mb() -> float:
    usage = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # Linux reports KiB; macOS reports bytes.
    return float(usage / 1024.0) if sys.platform != "darwin" else float(usage / (1024.0 * 1024.0))


def discover(root: Path) -> list[Path]:
    return sorted(
        path
        for path in root.rglob("*")
        if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS
    )


def run_once(paths: list[Path], max_samples: int) -> dict:
    detector_counts: dict[str, int] = {}
    anomaly_counts: dict[str, int] = {}
    per_file: list[dict] = []
    errors: list[dict] = []
    started = time.perf_counter()
    for path in paths:
        file_started = time.perf_counter()
        try:
            log = ingest_path(path, max_samples=max_samples)
            analysis = analyze_log(log)
            elapsed_ms = (time.perf_counter() - file_started) * 1000.0
            for detector in analysis["detectors"]:
                detector_counts[detector] = detector_counts.get(detector, 0) + 1
            for anomaly_type, count in analysis["anomalies_by_type"].items():
                anomaly_counts[anomaly_type] = anomaly_counts.get(anomaly_type, 0) + count
            per_file.append(
                {
                    "filename": path.name,
                    "source": analysis["source"],
                    "duration_s": analysis["duration_s"],
                    "anomaly_count": analysis["anomaly_count"],
                    "health_score": analysis["health_score"],
                    "elapsed_ms": round(elapsed_ms, 2),
                    "streaming": bool(analysis["metadata"].get("streaming")),
                }
            )
        except Exception as exc:  # a bad real log must not abort the benchmark
            errors.append({"filename": path.name, "error": str(exc)})
    elapsed = time.perf_counter() - started
    return {
        "elapsed_s": round(elapsed, 4),
        "files": len(paths),
        "decoded": len(per_file),
        "errors": errors,
        "detector_counts": dict(sorted(detector_counts.items())),
        "anomaly_counts": dict(sorted(anomaly_counts.items())),
        "per_file": per_file,
        "peak_rss_mb": round(_peak_rss_mb(), 1),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--logs-dir", required=True, type=Path)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--max-samples", type=int, default=200_000)
    parser.add_argument("--output", type=Path, default=Path("real-log-benchmark.json"))
    parser.add_argument("--require-no-errors", action="store_true")
    args = parser.parse_args()

    paths = discover(args.logs_dir)
    if not paths:
        print(f"no supported logs found in {args.logs_dir}", file=sys.stderr)
        return 2
    # Warm up parser caches before measuring.
    if paths:
        try:
            analyze_log(ingest_path(paths[0], max_samples=args.max_samples))
        except Exception:
            pass

    runs = [run_once(paths, args.max_samples) for _ in range(max(1, args.repeats))]
    elapsed = [run["elapsed_s"] for run in runs]
    total_errors = sum(len(run["errors"]) for run in runs)
    report = {
        "logs_dir": str(args.logs_dir),
        "files": len(paths),
        "repeats": len(runs),
        "max_samples": args.max_samples,
        "elapsed_s": {
            "runs": elapsed,
            "median": round(statistics.median(elapsed), 4),
            "min": round(min(elapsed), 4),
            "max": round(max(elapsed), 4),
        },
        "throughput_logs_per_s": round(len(paths) / max(statistics.median(elapsed), 1e-9), 1),
        "total_errors": total_errors,
        "peak_rss_mb": max(run["peak_rss_mb"] for run in runs),
        "detector_counts": runs[-1]["detector_counts"],
        "anomaly_counts": runs[-1]["anomaly_counts"],
        "runs": runs,
    }
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(
        f"files={len(paths)} decoded={runs[-1]['decoded']} errors={total_errors} "
        f"median={report['elapsed_s']['median']:.3f}s "
        f"throughput={report['throughput_logs_per_s']:.1f} logs/s "
        f"peak_rss={report['peak_rss_mb']:.1f}MB"
    )
    print(f"wrote {args.output}")
    if args.require_no_errors and total_errors:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())