"""Fleet-wide analysis endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from app.auth import require_roles
from app.config import settings
from app.fleet import analyze_batch, scan_directory, summarize
from app.ingestion import ingest_bytes
from app.schemas import FleetSummary, ScanRequest
from app.store import store

router = APIRouter(prefix="/api/fleet", tags=["fleet"])


@router.get("/summary", response_model=FleetSummary)
def fleet_summary(actor: dict = Depends(require_roles("viewer"))):
    return FleetSummary(**summarize(store.analyses()))


@router.post("/analyze", response_model=FleetSummary)
async def analyze(
    files: list[UploadFile] = File(...),
    actor: dict = Depends(require_roles("analyst")),
):
    if not files:
        raise HTTPException(status_code=400, detail="no files supplied")
    if len(files) > 100:
        raise HTTPException(status_code=413, detail="batch limited to 100 logs")
    limit = settings()["max_upload_mb"] * 1024 * 1024
    logs = []
    for upload in files:
        payload = await upload.read(limit + 1)
        if len(payload) > limit:
            raise HTTPException(status_code=413, detail=f"upload exceeds {settings()['max_upload_mb']} MB")
        logs.append(ingest_bytes(upload.filename or "batch.bin", payload))
    summary = analyze_batch(logs)
    store.audit(actor, "fleet.analyze", "batch", {"files": len(logs)})
    return FleetSummary(**summary)


@router.post("/scan", response_model=FleetSummary)
def scan(request: ScanRequest, actor: dict = Depends(require_roles("analyst"))):
    try:
        summary = scan_directory(request.directory, limit=request.limit)
        store.audit(actor, "fleet.scan", request.directory, {"files": summary.get("scanned_files", 0)})
        return FleetSummary(**summary)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))