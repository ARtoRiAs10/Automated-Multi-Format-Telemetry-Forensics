"""CSV flight-log ingestion for sample datasets and quick engine demos."""
from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

from app.ingestion.base import build_log


def parse_csv(path: Path, max_samples: int | None = None) -> "object":
    if max_samples is not None:
        return parse_csv_streaming(path, max_samples=max_samples)
    with path.open("r", newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None or "t" not in reader.fieldnames:
            raise ValueError("CSV must contain a 't' column (seconds)")
        rows = list(reader)
    if len(rows) < 2:
        raise ValueError("CSV must contain at least two samples")
    t = np.asarray([float(row["t"]) for row in rows], dtype=float)
    raw: dict[str, tuple[np.ndarray, np.ndarray]] = {"t": (t, t)}
    for column in reader.fieldnames:
        if column == "t":
            continue
        values = np.asarray(
            [float(row[column]) if row[column] not in ("", "nan", "NaN") else np.nan for row in rows],
            dtype=float,
        )
        raw[column] = (t, np.nan_to_num(values, nan=0.0))
    diffs = np.diff(t)
    diffs = diffs[diffs > 0]
    rate = float(1.0 / np.median(diffs)) if diffs.size else 50.0
    return build_log(
        filename=path.name,
        source="csv",
        vehicle="CSV-SAMPLE",
        raw=raw,
        rate_hz=rate,
        metadata={"rows": len(rows), "columns": list(reader.fieldnames)},
    )


def parse_csv_streaming(path: Path, max_samples: int = 200_000, stride: int | None = None) -> "object":
    """Read a large CSV in bounded memory, keeping a strided subset of rows.

    The reader never materialises the full file. ``stride`` defaults to a value
    that keeps roughly ``max_samples`` rows for the configured target.
    """
    if max_samples < 2:
        raise ValueError("max_samples must be at least 2")
    if stride is None:
        stride = max(1, 100_000 // max_samples)
    stride = max(1, int(stride))
    kept: list[dict[str, str]] = []
    rows_read = 0
    with path.open("r", newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None or "t" not in reader.fieldnames:
            raise ValueError("CSV must contain a 't' column (seconds)")
        columns = list(reader.fieldnames)
        for index, row in enumerate(reader):
            rows_read += 1
            if index < 2 or index % stride == 0:
                kept.append(row)
                if len(kept) >= max_samples:
                    break
    if len(kept) < 2:
        raise ValueError("CSV must contain at least two samples")
    t = np.asarray([float(row["t"]) for row in kept], dtype=float)
    raw: dict[str, tuple[np.ndarray, np.ndarray]] = {"t": (t, t)}
    for column in columns:
        if column == "t":
            continue
        values = np.asarray(
            [float(row[column]) if row[column] not in ("", "nan", "NaN") else np.nan for row in kept],
            dtype=float,
        )
        raw[column] = (t, np.nan_to_num(values, nan=0.0))
    diffs = np.diff(t)
    diffs = diffs[diffs > 0]
    rate = float(1.0 / np.median(diffs)) if diffs.size else 50.0
    return build_log(
        filename=path.name,
        source="csv",
        vehicle="CSV-SAMPLE",
        raw=raw,
        rate_hz=rate,
        metadata={
            "rows": len(kept),
            "rows_read": rows_read,
            "columns": columns,
            "streaming": True,
            "stride": stride,
            "max_samples": max_samples,
        },
        max_samples=max_samples,
    )