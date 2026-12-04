"""Format dispatch, magic-byte validation and safe directory scanning."""
from __future__ import annotations

import tempfile
from pathlib import Path

from app.ingestion.ardupilot_bin import parse_ardupilot
from app.ingestion.csv_log import parse_csv
from app.ingestion.px4_ulg import parse_px4
from app.ingestion.synthetic import generate_synthetic_log

SUPPORTED_EXTENSIONS = {".ulg", ".bin", ".dat", ".log", ".tlog", ".csv"}
SYNTHETIC_NAMES = {"synthetic", "demo", "sample-synthetic"}
MAX_SCAN_FILE_MB = 512


def sniff_format(filename: str, payload: bytes) -> str:
    """Validate the binary signature before handing data to a parser."""
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"unsupported log format: {suffix or '(none)'}; expected {sorted(SUPPORTED_EXTENSIONS)}")
    if len(payload) < 4:
        raise ValueError("file too short to contain a supported log header")
    magic = payload[:4]
    if suffix == ".csv":
        if not payload.lstrip().lower().startswith(b"t,"):
            raise ValueError("invalid CSV header; expected a 't' column")
        return "csv"
    if suffix == ".ulg":
        # ULog files start with the ASCII magic "ULog" (0x55 0x4c 0x6f 0x67).
        if magic != b"ULog":
            raise ValueError("invalid PX4 ULog magic header")
        return "px4"
    if suffix in (".bin", ".dat"):
        if magic[:2] != b"\xa3\x95":
            raise ValueError("invalid ArduPilot DataFlash magic header")
        return "ardupilot"
    if suffix in (".log", ".tlog"):
        if magic[0] not in (0xFE, 0xFD):
            raise ValueError("invalid MAVLink TLOG magic header")
        return "ardupilot"
    raise ValueError(f"unsupported log format: {suffix}")


def ingest_path(
    path: Path,
    log_id: str | None = None,
    streaming: bool = False,
    max_samples: int | None = None,
) -> "object":
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"unsupported log format: {suffix or '(none)'}")
    with path.open("rb") as handle:
        sniff_format(path.name, handle.read(4))
    if suffix == ".ulg":
        log = parse_px4(path, max_samples=max_samples or 200_000)
    elif suffix == ".csv":
        log = parse_csv(path, max_samples=max_samples if streaming else None)
    elif suffix in (".bin", ".dat", ".log", ".tlog"):
        log = parse_ardupilot(path, max_samples=max_samples or 200_000)
    else:
        raise ValueError(f"unsupported log format: {suffix}")
    if log_id:
        log.log_id = log_id
    return log


def ingest_bytes(
    filename: str,
    payload: bytes,
    log_id: str | None = None,
    streaming: bool = False,
    max_samples: int | None = None,
) -> "object":
    sniff_format(filename, payload)
    suffix = Path(filename).suffix.lower()
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(payload)
        tmp_path = Path(tmp.name)
    try:
        return ingest_path(tmp_path, log_id=log_id, streaming=streaming, max_samples=max_samples)
    finally:
        tmp_path.unlink(missing_ok=True)


def synthetic_fallback(seed: int = 7) -> "object":
    return generate_synthetic_log(seed=seed)