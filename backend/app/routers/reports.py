"""PDF report, JSON bundle and maintenance sign-off endpoints."""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, Body, Depends, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from starlette.concurrency import run_in_threadpool

from app.auth import require_roles
from app.config import settings
from app.reports import generate_report
from app.schemas import SignoffRequest
from app.store import store

router = APIRouter(prefix="/api/logs", tags=["reports"])


def _build(log_id: str) -> tuple[str, dict]:
    entry = store.get(log_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="log not found")
    log, analysis = entry
    settings()["report_dir"].mkdir(parents=True, exist_ok=True)
    out = settings()["report_dir"] / f"incident-{log_id}.pdf"
    generate_report(analysis, log, out, signoff=store.get_signoff(log_id))
    return str(out), analysis


@router.get("/{log_id}/report.pdf")
async def report_get(log_id: str, actor: dict = Depends(require_roles("viewer"))):
    try:
        path, analysis = await asyncio.wait_for(
            run_in_threadpool(_build, log_id),
            timeout=settings()["report_timeout_s"],
        )
    except asyncio.TimeoutError:
        raise HTTPException(status_code=504, detail="report generation timed out")
    return FileResponse(path, media_type="application/pdf", filename=f"incident-{analysis['filename']}.pdf")


@router.post("/{log_id}/report.pdf")
async def report_post(log_id: str, actor: dict = Depends(require_roles("analyst"))):
    return await report_get(log_id, actor)


@router.post("/{log_id}/signoff")
def signoff(
    log_id: str,
    request: SignoffRequest = Body(...),
    actor: dict = Depends(require_roles("maintainer")),
):
    if store.get(log_id) is None:
        raise HTTPException(status_code=404, detail="log not found")
    record = store.signoff(log_id, actor, request.note)
    store.audit(actor, "report.signoff", log_id, {"note": request.note})
    return record


@router.get("/{log_id}/bundle.json")
def bundle(log_id: str, actor: dict = Depends(require_roles("viewer"))):
    entry = store.get(log_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="log not found")
    log, analysis = entry
    return JSONResponse(
        {
            "analysis": analysis,
            "metadata": log.metadata,
            "signoff": store.get_signoff(log_id),
            "generated_at": log.start_time_utc,
        }
    )