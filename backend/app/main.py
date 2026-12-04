"""FastAPI application entrypoint."""
from __future__ import annotations

import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

from app import jobs
from app.config import settings
from app.logging import configure_logging
from app.metrics import metrics
from app.ratelimit import limiter
from app.routers import fleet, logs, meta, reports
from app.store import store

configure_logging()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Apply retention policies and remove abandoned job uploads on boot."""
    store_cleanup = store.cleanup()
    jobs_cleanup = jobs.manager.cleanup_temp_dirs()
    logging.getLogger("app").info(
        "startup cleanup: reports=%s jobs=%s temp_dirs=%s",
        store_cleanup["reports"],
        store_cleanup["jobs"],
        jobs_cleanup,
    )
    yield


app = FastAPI(
    title=settings()["app_name"],
    version=settings()["version"],
    description="Air-gapped multi-format UAV flight-log diagnostics and fleet debrief platform.",
    docs_url="/api/docs",
    redoc_url=None,
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)
app.add_middleware(GZipMiddleware, minimum_size=1024)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings()["cors_origins"].split(","),
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def rate_limit(request: Request, call_next):
    if request.url.path.startswith("/api/"):
        client = request.client.host if request.client else "unknown"
        if not limiter.allow(client):
            return JSONResponse(status_code=429, content={"detail": "rate limit exceeded"})
    return await call_next(request)


@app.middleware("http")
async def observability(request: Request, call_next):
    started = time.perf_counter()
    response = await call_next(request)
    elapsed = time.perf_counter() - started
    metrics.observe(
        "uav_http_request_duration_seconds",
        elapsed,
        method=request.method,
        route=request.url.path,
    )
    metrics.increment(
        "uav_http_requests_total",
        method=request.method,
        route=request.url.path,
        status=str(response.status_code),
    )
    return response


@app.middleware("http")
async def security_and_request_id(request: Request, call_next):
    request_id = uuid.uuid4().hex
    started = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - started) * 1000
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Response-Time-ms"] = f"{elapsed_ms:.1f}"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'"
    return response


@app.exception_handler(Exception)
async def unhandled_exception(request: Request, exc: Exception):
    logging.getLogger("app").exception("unhandled error on %s", request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "internal diagnostics error", "path": str(request.url.path)},
    )


@app.get("/", tags=["meta"])
def root():
    return {
        "platform": settings()["app_name"],
        "version": settings()["version"],
        "docs": "/api/docs",
        "health": "/api/health",
        "air_gapped": True,
    }


app.include_router(meta.router)
app.include_router(logs.router)
app.include_router(fleet.router)
app.include_router(jobs.router)
app.include_router(reports.router)


def run():
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, log_level="info")


if __name__ == "__main__":
    run()