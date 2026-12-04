"""Background job queue for fleet scans and large batch analyses."""
from __future__ import annotations

import json
import shutil
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from app.auth import require_roles
from app.config import settings
from app.fleet import analyze_batch, scan_directory
from app.ingestion import ingest_path
from app.schemas import ScanRequest
from app.store import store

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


class JobManager:
    def __init__(self, workers: int = 2):
        self.executor = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="uav-job")

    def submit_scan(self, directory: str, limit: int, actor: dict) -> str:
        job_id = store.create_job("scan", actor, total=limit)
        self.executor.submit(self._run_scan, job_id, directory, limit)
        return job_id

    def submit_batch(self, paths: list[Path], actor: dict, root: Path) -> str:
        job_id = store.create_job("batch", actor, total=len(paths))
        self.executor.submit(self._run_batch, job_id, paths, root)
        return job_id

    def _run_scan(self, job_id: str, directory: str, limit: int) -> None:
        store.update_job(job_id, status="running", progress=0)
        try:
            summary = scan_directory(directory, limit=limit)
            store.update_job(
                job_id,
                status="done",
                progress=100,
                result_json=json.dumps(summary),
            )
            store.audit({"name": "job", "role": "system"}, "job.done", job_id, {"kind": "scan"})
        except Exception as exc:
            store.update_job(job_id, status="error", error=str(exc))
            store.audit({"name": "job", "role": "system"}, "job.error", job_id, {"error": str(exc)})

    def _run_batch(self, job_id: str, paths: list[Path], root: Path) -> None:
        store.update_job(job_id, status="running", progress=0)
        logs = []
        try:
            for index, path in enumerate(paths, 1):
                logs.append(ingest_path(path))
                store.update_job(job_id, progress=(index / max(1, len(paths))) * 100)
            summary = analyze_batch(logs)
            store.update_job(job_id, status="done", progress=100, result_json=json.dumps(summary))
            store.audit({"name": "job", "role": "system"}, "job.done", job_id, {"kind": "batch"})
        except Exception as exc:
            store.update_job(job_id, status="error", error=str(exc))
            store.audit({"name": "job", "role": "system"}, "job.error", job_id, {"error": str(exc)})
        finally:
            for path in paths:
                path.unlink(missing_ok=True)
            shutil.rmtree(root, ignore_errors=True)

    def cleanup_temp_dirs(self) -> dict:
        """Remove abandoned batch upload directories older than retention."""
        root = Path(settings()["data_dir"]) / "jobs"
        if not root.is_dir():
            return {"removed": 0}
        cutoff = datetime.now(timezone.utc) - timedelta(days=max(0, settings()["job_retention_days"]))
        removed = 0
        for path in root.iterdir():
            if not path.is_dir():
                continue
            try:
                mtime = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
            except OSError:
                continue
            if mtime < cutoff:
                shutil.rmtree(path, ignore_errors=True)
                removed += 1
        return {"removed": removed}


manager = JobManager()


@router.post("/scan")
def create_scan(request: ScanRequest, actor: dict = Depends(require_roles("analyst"))):
    job_id = manager.submit_scan(request.directory, request.limit, actor)
    store.audit(actor, "job.create", job_id, {"kind": "scan", "directory": request.directory})
    return {"job_id": job_id, "status": "queued"}


@router.post("/batch")
async def create_batch(
    files: list[UploadFile] = File(...),
    actor: dict = Depends(require_roles("analyst")),
):
    if not files:
        raise HTTPException(status_code=400, detail="no files supplied")
    if len(files) > settings()["max_batch"]:
        raise HTTPException(status_code=413, detail=f"batch limited to {settings()['max_batch']} logs")
    limit = settings()["max_upload_mb"] * 1024 * 1024
    root = Path(settings()["data_dir"]) / "jobs" / uuid.uuid4().hex
    root.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    try:
        for upload in files:
            payload = await upload.read(limit + 1)
            if len(payload) > limit:
                raise HTTPException(status_code=413, detail=f"upload exceeds {settings()['max_upload_mb']} MB")
            suffix = Path(upload.filename or "batch.bin").suffix.lower()
            path = root / f"{len(paths)}{suffix}"
            path.write_bytes(payload)
            paths.append(path)
    except Exception:
        shutil.rmtree(root, ignore_errors=True)
        raise
    job_id = manager.submit_batch(paths, actor, root)
    store.audit(actor, "job.create", job_id, {"kind": "batch", "files": len(paths)})
    return {"job_id": job_id, "status": "queued"}


@router.get("")
def list_jobs(actor: dict = Depends(require_roles("viewer"))):
    return store.list_jobs()


@router.get("/{job_id}")
def get_job(job_id: str, actor: dict = Depends(require_roles("viewer"))):
    job = store.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    return job