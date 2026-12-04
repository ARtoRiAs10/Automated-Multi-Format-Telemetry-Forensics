"""Platform metadata and health endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Response

from app.auth import auth_enabled, require_roles
from app.config import settings
from app.metrics import metrics
from app.processing.engine import DETECTORS
from app.store import store

router = APIRouter(tags=["meta"])


@router.get("/api/health")
def health():
    return {"status": "ok", "version": settings()["version"], "air_gapped": True, "auth_enabled": auth_enabled()}


@router.get("/metrics")
def prometheus_metrics(actor: dict = Depends(require_roles("viewer"))):
    return Response(content=metrics.render(), media_type="text/plain; version=0.0.4")


@router.get("/api/disk")
def disk_usage(actor: dict = Depends(require_roles("viewer"))):
    return store.disk_usage()


@router.get("/api/capabilities")
def capabilities():
    return {
        "name": settings()["app_name"],
        "version": settings()["version"],
        "formats": [".ulg", ".bin", ".dat", ".log"],
        "detectors": [
            {"id": key, "description": value.__doc__.strip().splitlines()[0] if value.__doc__ else key}
            for key, value in DETECTORS.items()
        ],
        "offline": True,
        "external_dependencies": [],
    }


@router.get("/api/detectors")
def detectors():
    return {
        "detectors": [
            {
                "id": key,
                "name": key.replace("_", " ").title(),
                "method": (value.__doc__ or "").strip().splitlines()[0] if value.__doc__ else "",
            }
            for key, value in DETECTORS.items()
        ]
    }