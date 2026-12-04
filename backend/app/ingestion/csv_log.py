"""CSV flight-log ingestion for sample datasets and quick engine demos."""
from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

from app.ingestion.base import build_log


def parse_csv(path: Path) -> "object":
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