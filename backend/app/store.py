"""SQLite-backed persistent log store with bounded retention.

Flight logs are stored as compressed NumPy archives on disk; metadata, analyses,
audit records, sign-offs and background jobs live in SQLite. This keeps the
platform air-gapped while surviving restarts.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from app.config import settings
from app.models import FlightLog


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class LogStore:
    def __init__(self, max_logs: int | None = None):
        self.max_logs = max_logs or settings()["max_logs"]
        self.data_dir = Path(settings()["data_dir"])
        self.log_dir = self.data_dir / "logs"
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.data_dir / "fleet.db"
        self._lock = threading.RLock()
        self._init()

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA synchronous=NORMAL")
        return connection

    def _init(self) -> None:
        with closing(self.connect()) as connection:
            with connection:
                connection.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS logs (
                        log_id TEXT PRIMARY KEY,
                        filename TEXT NOT NULL,
                        source TEXT NOT NULL,
                        vehicle TEXT NOT NULL,
                        duration_s REAL NOT NULL,
                        start_time_utc TEXT NOT NULL,
                        sample_rate_hz REAL NOT NULL,
                        channels_path TEXT NOT NULL,
                        metadata_json TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS analyses (
                        log_id TEXT PRIMARY KEY REFERENCES logs(log_id) ON DELETE CASCADE,
                        analysis_json TEXT NOT NULL,
                        health_score REAL NOT NULL,
                        anomaly_count INTEGER NOT NULL,
                        severity_json TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS audit (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        ts TEXT NOT NULL,
                        actor TEXT NOT NULL,
                        role TEXT NOT NULL,
                        action TEXT NOT NULL,
                        target TEXT NOT NULL,
                        detail_json TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS jobs (
                        id TEXT PRIMARY KEY,
                        kind TEXT NOT NULL,
                        status TEXT NOT NULL,
                        progress REAL NOT NULL DEFAULT 0,
                        total REAL NOT NULL DEFAULT 0,
                        result_json TEXT,
                        error TEXT,
                        actor TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS signoffs (
                        log_id TEXT PRIMARY KEY REFERENCES logs(log_id) ON DELETE CASCADE,
                        actor TEXT NOT NULL,
                        role TEXT NOT NULL,
                        note TEXT NOT NULL,
                        signed_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_logs_created ON logs(created_at);
                    CREATE INDEX IF NOT EXISTS idx_jobs_created ON jobs(created_at);
                    """
                )

    def _channels_path(self, log_id: str) -> Path:
        return self.log_dir / f"{log_id}.npz"

    def add(self, log: FlightLog, analysis: dict) -> None:
        path = self._channels_path(log.log_id)
        np.savez_compressed(path, **log.channels)
        now = _now()
        with self._lock, closing(self.connect()) as connection:
            with connection:
                connection.execute(
                    "INSERT OR REPLACE INTO logs(log_id, filename, source, vehicle, duration_s, start_time_utc, sample_rate_hz, channels_path, metadata_json, created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (
                        log.log_id,
                        log.filename,
                        log.source,
                        log.vehicle,
                        float(log.duration_s),
                        log.start_time_utc,
                        float(log.sample_rate_hz),
                        str(path),
                        json.dumps(log.metadata),
                        now,
                    ),
                )
                connection.execute(
                    "INSERT OR REPLACE INTO analyses(log_id, analysis_json, health_score, anomaly_count, severity_json, created_at) VALUES(?,?,?,?,?,?)",
                    (
                        log.log_id,
                        json.dumps(analysis),
                        float(analysis["health_score"]),
                        int(analysis["anomaly_count"]),
                        json.dumps(analysis["severity_counts"]),
                        now,
                    ),
                )
            self._prune(connection)

    def _prune(self, connection: sqlite3.Connection) -> None:
        rows = connection.execute(
            "SELECT log_id, channels_path FROM logs ORDER BY created_at DESC, rowid DESC LIMIT ? OFFSET ?",
            (self.max_logs, self.max_logs),
        ).fetchall()
        for row in rows:
            connection.execute("DELETE FROM logs WHERE log_id = ?", (row["log_id"],))
            Path(row["channels_path"]).unlink(missing_ok=True)
        connection.commit()

    def _load_log(self, row: sqlite3.Row, analysis: dict) -> FlightLog | None:
        path = Path(row["channels_path"])
        if not path.exists():
            return None
        with np.load(path, allow_pickle=False) as archive:
            channels = {name: archive[name] for name in archive.files}
        return FlightLog(
            log_id=row["log_id"],
            filename=row["filename"],
            source=row["source"],
            vehicle=row["vehicle"],
            duration_s=float(row["duration_s"]),
            start_time_utc=row["start_time_utc"],
            sample_rate_hz=float(row["sample_rate_hz"]),
            channels=channels,
            metadata=json.loads(row["metadata_json"]),
        )

    def get(self, log_id: str):
        with self._lock, closing(self.connect()) as connection:
            row = connection.execute(
                "SELECT l.*, a.analysis_json FROM logs l JOIN analyses a ON a.log_id = l.log_id WHERE l.log_id = ?",
                (log_id,),
            ).fetchone()
            if row is None:
                return None
            analysis = json.loads(row["analysis_json"])
            log = self._load_log(row, analysis)
            return None if log is None else (log, analysis)

    def list(self) -> list[dict]:
        with self._lock, closing(self.connect()) as connection:
            rows = connection.execute(
                "SELECT l.log_id, l.filename, l.source, l.vehicle, l.duration_s, l.start_time_utc, a.health_score, a.anomaly_count, a.severity_json FROM logs l JOIN analyses a ON a.log_id = l.log_id ORDER BY l.created_at DESC, l.rowid DESC"
            ).fetchall()
        return [
            {
                "log_id": row["log_id"],
                "filename": row["filename"],
                "source": row["source"],
                "vehicle": row["vehicle"],
                "duration_s": round(float(row["duration_s"]), 2),
                "start_time_utc": row["start_time_utc"],
                "health_score": float(row["health_score"]),
                "anomaly_count": int(row["anomaly_count"]),
                "severity_counts": json.loads(row["severity_json"]),
            }
            for row in rows
        ]

    def all(self) -> list[tuple[Any, dict]]:
        result = []
        for item in self.list():
            entry = self.get(item["log_id"])
            if entry is not None:
                result.append(entry)
        return result

    def analyses(self) -> list[dict]:
        with self._lock, closing(self.connect()) as connection:
            rows = connection.execute("SELECT analysis_json FROM analyses ORDER BY created_at DESC, rowid DESC").fetchall()
        return [json.loads(row["analysis_json"]) for row in rows]

    def delete(self, log_id: str) -> bool:
        with self._lock, closing(self.connect()) as connection:
            with connection:
                row = connection.execute("SELECT channels_path FROM logs WHERE log_id = ?", (log_id,)).fetchone()
                connection.execute("DELETE FROM logs WHERE log_id = ?", (log_id,))
        if row is not None:
            Path(row["channels_path"]).unlink(missing_ok=True)
        return row is not None

    def clear(self) -> None:
        with self._lock, closing(self.connect()) as connection:
            with connection:
                connection.execute("DELETE FROM logs")
        for path in self.log_dir.glob("*.npz"):
            path.unlink(missing_ok=True)

    def audit(self, actor: dict, action: str, target: str, detail: dict | None = None) -> None:
        with self._lock, closing(self.connect()) as connection:
            with connection:
                connection.execute(
                    "INSERT INTO audit(ts, actor, role, action, target, detail_json) VALUES(?,?,?,?,?,?)",
                    (_now(), actor.get("name", "unknown"), actor.get("role", "viewer"), action, target, json.dumps(detail or {})),
                )

    def signoff(self, log_id: str, actor: dict, note: str) -> dict:
        record = {
            "log_id": log_id,
            "actor": actor.get("name", "unknown"),
            "role": actor.get("role", "maintainer"),
            "note": note,
            "signed_at": _now(),
        }
        with self._lock, closing(self.connect()) as connection:
            with connection:
                connection.execute(
                    "INSERT OR REPLACE INTO signoffs(log_id, actor, role, note, signed_at) VALUES(?,?,?,?,?)",
                    (log_id, record["actor"], record["role"], note, record["signed_at"]),
                )
        return record

    def get_signoff(self, log_id: str) -> dict | None:
        with self._lock, closing(self.connect()) as connection:
            row = connection.execute("SELECT * FROM signoffs WHERE log_id = ?", (log_id,)).fetchone()
        return dict(row) if row is not None else None

    def create_job(self, kind: str, actor: dict, total: float = 0) -> str:
        job_id = uuid.uuid4().hex
        now = _now()
        with self._lock, closing(self.connect()) as connection:
            with connection:
                connection.execute(
                    "INSERT INTO jobs(id, kind, status, progress, total, actor, created_at, updated_at) VALUES(?,?,?,?,?,?,?,?)",
                    (job_id, kind, "queued", 0.0, total, actor.get("name", "unknown"), now, now),
                )
        return job_id

    def update_job(self, job_id: str, **fields: Any) -> None:
        allowed = {"status", "progress", "total", "result_json", "error"}
        assignments = ", ".join(f"{key} = ?" for key in fields if key in allowed)
        if not assignments:
            return
        values = [fields[key] for key in fields if key in allowed]
        values.extend([_now(), job_id])
        with self._lock, closing(self.connect()) as connection:
            with connection:
                connection.execute(f"UPDATE jobs SET {assignments}, updated_at = ? WHERE id = ?", values)

    def get_job(self, job_id: str) -> dict | None:
        with self._lock, closing(self.connect()) as connection:
            row = connection.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if row is None:
            return None
        job = dict(row)
        job["result"] = json.loads(job.pop("result_json")) if job["result_json"] else None
        return job

    def list_jobs(self, limit: int = 50) -> list[dict]:
        with self._lock, closing(self.connect()) as connection:
            rows = connection.execute(
                "SELECT * FROM jobs ORDER BY created_at DESC, rowid DESC LIMIT ?", (limit,)
            ).fetchall()
        jobs = []
        for row in rows:
            job = dict(row)
            job["result"] = json.loads(job.pop("result_json")) if job["result_json"] else None
            jobs.append(job)
        return jobs


store = LogStore()