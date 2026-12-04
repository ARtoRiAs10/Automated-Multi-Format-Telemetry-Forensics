"""Log ingestion, replay-series and lifecycle endpoints."""
from __future__ import annotations

import numpy as np
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile

from app.auth import require_roles
from app.config import settings
from app.fleet import summarize
from app.ingestion import ingest_bytes, synthetic_fallback
from app.processing.engine import analyze_log
from app.schemas import AnalysisResponse, IngestResponse, LogSummary, SeriesResponse
from app.store import store

router = APIRouter(prefix="/api/logs", tags=["logs"])


@router.post("/ingest", response_model=IngestResponse)
async def ingest(
    file: UploadFile = File(...),
    fallback_synthetic: bool = Query(False, description="Use the offline fault generator if decoding fails"),
    streaming: bool = Query(False, description="Use bounded-memory chunked ingestion"),
    max_samples: int = Query(200_000, ge=10, le=200_000),
    actor: dict = Depends(require_roles("analyst")),
):
    limit = settings()["max_upload_mb"] * 1024 * 1024
    payload = await file.read(limit + 1)
    if len(payload) > limit:
        raise HTTPException(status_code=413, detail=f"upload exceeds {settings()['max_upload_mb']} MB")
    if not payload:
        raise HTTPException(status_code=400, detail="empty upload")
    try:
        log = ingest_bytes(
            file.filename or "upload.bin",
            payload,
            streaming=streaming,
            max_samples=max_samples if streaming else None,
        )
        analysis = analyze_log(log, store.get_airframe_profile(log.vehicle))
    except Exception as exc:
        if not fallback_synthetic:
            raise HTTPException(status_code=422, detail=f"unable to decode log: {exc}")
        log = synthetic_fallback()
        analysis = analyze_log(log, store.get_airframe_profile(log.vehicle))
        analysis["metadata"]["fallback_reason"] = str(exc)
    store.add(log, analysis)
    store.audit(actor, "log.ingest", log.log_id, {"filename": log.filename, "source": log.source})
    return IngestResponse(
        analysis=AnalysisResponse(**analysis),
        replay_url=f"/replay/{log.log_id}",
        report_url=f"/api/logs/{log.log_id}/report.pdf",
    )


@router.post("/synthetic", response_model=IngestResponse)
def ingest_synthetic(
    seed: int = Query(7, ge=0, le=100000),
    actor: dict = Depends(require_roles("analyst")),
):
    log = synthetic_fallback(seed=seed)
    analysis = analyze_log(log, store.get_airframe_profile(log.vehicle))
    store.add(log, analysis)
    store.audit(actor, "log.synthetic", log.log_id, {"seed": seed})
    return IngestResponse(
        analysis=AnalysisResponse(**analysis),
        replay_url=f"/replay/{log.log_id}",
        report_url=f"/api/logs/{log.log_id}/report.pdf",
    )


@router.get("", response_model=list[LogSummary])
def list_logs(actor: dict = Depends(require_roles("viewer"))):
    return [LogSummary(**item) for item in store.list()]


@router.get("/{log_id}", response_model=AnalysisResponse)
def get_log(log_id: str, actor: dict = Depends(require_roles("viewer"))):
    entry = store.get(log_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="log not found")
    return AnalysisResponse(**entry[1])


@router.get("/{log_id}/series", response_model=SeriesResponse)
def get_series(
    log_id: str,
    channels: str = Query("t,lat,lon,alt,battery_voltage"),
    start_s: float | None = Query(None, ge=0),
    end_s: float | None = Query(None, ge=0),
    max_points: int = Query(2000, ge=10, le=20000),
    actor: dict = Depends(require_roles("viewer")),
):
    entry = store.get(log_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="log not found")
    log = entry[0]
    names = [c.strip() for c in channels.split(",") if c.strip()]
    if not names:
        raise HTTPException(status_code=400, detail="channels must not be empty")
    t = log.series("t")
    start = 0.0 if start_s is None else max(0.0, start_s)
    end = log.duration_s if end_s is None else min(log.duration_s, end_s)
    mask = (t >= start) & (t <= end)
    idx = np.flatnonzero(mask)
    if idx.size > max_points:
        idx = idx[np.linspace(0, idx.size - 1, max_points).astype(int)]
    data: dict[str, list[float]] = {"t": t[idx].tolist()}
    for name in names:
        values = log.series(name)
        if values is None:
            raise HTTPException(status_code=400, detail=f"channel not available: {name}")
        data[name] = values[idx].tolist()
    start_out = float(t[idx][0]) if idx.size else start
    end_out = float(t[idx][-1]) if idx.size else end
    return SeriesResponse(log_id=log_id, channels=names, start_s=start_out, end_s=end_out, data=data)


@router.delete("/{log_id}")
def delete_log(log_id: str, actor: dict = Depends(require_roles("maintainer"))):
    entry = store.get(log_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="log not found")
    store.delete(log_id)
    store.audit(actor, "log.delete", log_id, {})
    return {"deleted": log_id}


@router.get("/{log_id}/fleet-context")
def fleet_context(log_id: str, actor: dict = Depends(require_roles("viewer"))):
    entry = store.get(log_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="log not found")
    return summarize(store.analyses())