"""SQLite-backed persistent log store with bounded retention.

Flight logs are stored as compressed NumPy archives on disk; metadata, analyses,
audit records, sign-offs and background jobs live in SQLite. This keeps the
platform air-gapped while surviving restarts.
"""
from __future__ import annotations

import json
import shutil
import sqlite3
import threading
import uuid
from contextlib import closing
from datetime import datetime, timedelta, timezone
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
                    CREATE TABLE IF NOT EXISTS airframe_profiles (
                        vehicle TEXT PRIMARY KEY,
                        sample_count INTEGER NOT NULL,
                        median_health REAL NOT NULL,
                        mad_health REAL NOT NULL,
                        vibration_z_threshold REAL NOT NULL,
                        battery_sag_v REAL NOT NULL,
                        gps_hdop_z REAL NOT NULL,
                        gps_speed_mps REAL NOT NULL,
                        updated_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_logs_created ON logs(created_at);
                    CREATE INDEX IF NOT EXISTS idx_jobs_created ON jobs(created_at);
                    """
                )

    def _channels_path(self, log_id: str) -> Path:
        return self.log_dir / f"{log_id}.npz"

    def _report_path(self, log_id: str) -> Path:
        return Path(settings()["report_dir"]) / f"incident-{log_id}.pdf"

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
            self._report_path(row["log_id"]).unlink(missing_ok=True)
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
            self._report_path(log_id).unlink(missing_ok=True)
        return row is not None

    def clear(self) -> None:
        with self._lock, closing(self.connect()) as connection:
            with connection:
                connection.execute("DELETE FROM logs")
        for path in self.log_dir.glob("*.npz"):
            path.unlink(missing_ok=True)
        report_dir = Path(settings()["report_dir"])
        for path in report_dir.glob("incident-*.pdf"):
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

    def get_airframe_profile(self, vehicle: str) -> dict | None:
        with self._lock, closing(self.connect()) as connection:
            row = connection.execute(
                "SELECT * FROM airframe_profiles WHERE vehicle = ?", (vehicle,)
            ).fetchone()
        return dict(row) if row is not None else None

    def save_airframe_profile(self, profile: dict) -> dict:
        record = {
            "vehicle": str(profile["vehicle"]),
            "sample_count": int(profile.get("sample_count", 0)),
            "median_health": float(profile.get("median_health", 100.0)),
            "mad_health": float(profile.get("mad_health", 0.0)),
            "vibration_z_threshold": float(profile.get("vibration_z_threshold", 4.0)),
            "battery_sag_v": float(profile.get("battery_sag_v", 0.6)),
            "gps_hdop_z": float(profile.get("gps_hdop_z", 4.0)),
            "gps_speed_mps": float(profile.get("gps_speed_mps", 30.0)),
            "updated_at": _now(),
        }
        with self._lock, closing(self.connect()) as connection:
            with connection:
                connection.execute(
                    "INSERT OR REPLACE INTO airframe_profiles(vehicle, sample_count, median_health, mad_health, vibration_z_threshold, battery_sag_v, gps_hdop_z, gps_speed_mps, updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
                    (
                        record["vehicle"],
                        record["sample_count"],
                        record["median_health"],
                        record["mad_health"],
                        record["vibration_z_threshold"],
                        record["battery_sag_v"],
                        record["gps_hdop_z"],
                        record["gps_speed_mps"],
                        record["updated_at"],
                    ),
                )
        return record

    def list_airframe_profiles(self) -> list[dict]:
        with self._lock, closing(self.connect()) as connection:
            rows = connection.execute(
                "SELECT * FROM airframe_profiles ORDER BY vehicle"
            ).fetchall()
        return [dict(row) for row in rows]

    def recompute_airframe_profiles(self) -> list[dict]:
        grouped: dict[str, list[dict]] = {}
        for analysis in self.analyses():
            grouped.setdefault(analysis.get("vehicle", "UNKNOWN"), []).append(analysis)
        profiles: list[dict] = []
        for vehicle, items in sorted(grouped.items()):
            health = np.asarray([item["health_score"] for item in items], dtype=float)
            healthy = health[health >= 70.0]
            baseline = healthy if healthy.size else health
            median_health = float(np.median(baseline))
            mad_health = float(np.median(np.abs(baseline - median_health)))
            profiles.append(
                self.save_airframe_profile(
                    {
                        "vehicle": vehicle,
                        "sample_count": int(baseline.size),
                        "median_health": median_health,
                        "mad_health": mad_health,
                        "vibration_z_threshold": float(np.clip(4.0 + (80.0 - median_health) / 100.0, 3.5, 5.5)),
                        "battery_sag_v": 0.6,
                        "gps_hdop_z": 4.0,
                        "gps_speed_mps": 30.0,
                    }
                )
            )
        return profiles

    def cleanup_reports(self) -> dict:
        """Delete expired, excess and orphaned report PDFs."""
        report_dir = Path(settings()["report_dir"])
        report_dir.mkdir(parents=True, exist_ok=True)
        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(days=max(0, settings()["report_retention_days"]))
        removed = 0
        reports = sorted(report_dir.glob("incident-*.pdf"), key=lambda p: p.stat().st_mtime, reverse=True)
        for path in reports:
            try:
                mtime = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
            except OSError:
                continue
            if mtime < cutoff:
                path.unlink(missing_ok=True)
                removed += 1
        reports = sorted(report_dir.glob("incident-*.pdf"), key=lambda p: p.stat().st_mtime, reverse=True)
        for path in reports[max(1, settings()["max_reports"]) :]:
            path.unlink(missing_ok=True)
            removed += 1
        with self._lock, closing(self.connect()) as connection:
            known = {row["log_id"] for row in connection.execute("SELECT log_id FROM logs").fetchall()}
        for path in report_dir.glob("incident-*.pdf"):
            log_id = path.name.removeprefix("incident-").removesuffix(".pdf")
            if log_id not in known:
                path.unlink(missing_ok=True)
                removed += 1
        return {"removed": removed, "remaining": len(list(report_dir.glob("incident-*.pdf")))}

    def cleanup_jobs(self) -> dict:
        """Delete job records older than the configured retention window."""
        cutoff = (
            datetime.now(timezone.utc) - timedelta(days=max(0, settings()["job_retention_days"]))
        ).isoformat()
        with self._lock, closing(self.connect()) as connection:
            with connection:
                cursor = connection.execute("DELETE FROM jobs WHERE created_at < ?", (cutoff,))
                removed = cursor.rowcount
        return {"removed": removed}

    def cleanup(self) -> dict:
        return {"reports": self.cleanup_reports(), "jobs": self.cleanup_jobs()}

    def disk_usage(self) -> dict:
        usage = shutil.disk_usage(self.data_dir)
        data_bytes = sum(path.stat().st_size for path in self.data_dir.rglob("*") if path.is_file())
        return {
            "data_dir": str(self.data_dir),
            "total_bytes": usage.total,
            "used_bytes": usage.used,
            "free_bytes": usage.free,
            "data_dir_bytes": data_bytes,
        }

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