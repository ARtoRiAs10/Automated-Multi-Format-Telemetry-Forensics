"""Application configuration (environment-driven, air-gap friendly)."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path


@lru_cache
def settings() -> dict:
    return {
        "app_name": os.getenv("APP_NAME", "UAV Fleet Flight-Debrief & Fault Diagnostics Platform"),
        "version": os.getenv("APP_VERSION", "1.0.0"),
        "max_upload_mb": int(os.getenv("MAX_UPLOAD_MB", "256")),
        "max_logs": int(os.getenv("MAX_LOGS", "100")),
        "replay_rate_hz": float(os.getenv("REPLAY_RATE_HZ", "50")),
        "data_dir": Path(os.getenv("DATA_DIR", ".data")),
        "report_dir": Path(os.getenv("REPORT_DIR", ".data/reports")),
        "cors_origins": os.getenv("CORS_ORIGINS", "*"),
        "api_keys": os.getenv("API_KEYS", ""),
        "auth_required": os.getenv("AUTH_REQUIRED", "false").lower() == "true",
        "max_batch": int(os.getenv("MAX_BATCH", "100")),
        "rate_limit": int(os.getenv("RATE_LIMIT", "120")),
        "report_retention_days": int(os.getenv("REPORT_RETENTION_DAYS", "30")),
        "job_retention_days": int(os.getenv("JOB_RETENTION_DAYS", "7")),
        "max_reports": int(os.getenv("MAX_REPORTS", "1000")),
        "report_timeout_s": float(os.getenv("REPORT_TIMEOUT_S", "30")),
    }