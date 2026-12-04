#!/usr/bin/env python3
"""Fetch real public flight logs for offline diagnostics testing.

Examples
--------
# Download one or more logs (PX4 .ulg or ArduPilot .bin)
python fetch_public_logs.py --url https://example.org/flight.ulg --url https://example.org/flight.bin

# Use a file containing one URL per line
python fetch_public_logs.py --from-file urls.txt --output ./logs

# Offline CI / no network: generate a deterministic synthetic fault log
python fetch_public_logs.py --synthetic --output ./logs

Where to obtain real public logs
--------------------------------
* PX4 Flight Review: open https://review.px4.io/, load any public log, then use
  the "Download" / "Export" action to save the original .ulg file.
* PX4 discussion forums and the PX4/flight-review GitHub issue tracker frequently
  attach .ulg files to bug reports.
* ArduPilot: Mission Planner / MAVProxy "Download DataFlash Log" produces .bin
  files; the ArduPilot issue tracker and community forums publish .bin attachments.
* Your own aircraft: copy the SD-card logs out of the flight controller.

This script never uploads data. It only downloads files you explicitly name.
"""
from __future__ import annotations

import argparse
import sys
import urllib.parse
import urllib.request
from pathlib import Path

SUPPORTED = {".ulg", ".bin", ".dat", ".log"}
DEFAULT_UA = "UAV-Fleet-Diagnostics/1.0 (offline log fetcher)"


def download(url: str, output: Path, timeout: float) -> Path:
    name = Path(urllib.parse.urlparse(url).path).name or "flight.log"
    if output.suffix.lower() not in SUPPORTED:
        output = output.with_suffix(".ulg")
    request = urllib.request.Request(url, headers={"User-Agent": DEFAULT_UA})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = response.read()
    if not payload:
        raise ValueError(f"empty download: {url}")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(payload)
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", action="append", default=[], help="direct .ulg/.bin URL (repeatable)")
    parser.add_argument("--from-file", help="text file with one URL per line")
    parser.add_argument("--output", default="./logs", help="destination directory (default: ./logs)")
    parser.add_argument("--timeout", type=float, default=60.0)
    parser.add_argument("--synthetic", action="store_true", help="generate an offline synthetic fault log instead")
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()

    output = Path(args.output)
    if args.synthetic:
        sys.path.insert(0, str(Path(__file__).resolve().parent / "backend"))
        from app.ingestion.synthetic import generate_synthetic_log

        log = generate_synthetic_log(seed=args.seed)
        target = output / log.filename
        target.parent.mkdir(parents=True, exist_ok=True)
        # Synthetic logs are generated in memory; persist a small JSON manifest for CI.
        import json

        target.with_suffix(".json").write_text(
            json.dumps(
                {
                    "source": "synthetic",
                    "seed": args.seed,
                    "duration_s": log.duration_s,
                    "channels": sorted(log.channels),
                    "injected_faults": log.metadata.get("injected_faults"),
                },
                indent=2,
            )
        )
        print(target.with_suffix(".json"))
        return 0

    urls = list(args.url)
    if args.from_file:
        urls.extend(line.strip() for line in Path(args.from_file).read_text().splitlines() if line.strip() and not line.startswith("#"))
    if not urls:
        print(__doc__)
        return 2

    failures = 0
    for index, url in enumerate(urls, 1):
        name = Path(urllib.parse.urlparse(url).path).name or f"flight-{index}.ulg"
        target = output / name
        try:
            path = download(url, target, args.timeout)
            print(f"[{index}/{len(urls)}] saved {path} ({path.stat().st_size} bytes)")
        except Exception as exc:
            failures += 1
            print(f"[{index}/{len(urls)}] FAILED {url}: {exc}", file=sys.stderr)
    print(f"\nNext: docker compose exec backend python -m scripts.seed_demo  # optional demo fleet")
    print(f"Then: place logs in {output.resolve()} and POST /api/fleet/scan with that directory.")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())