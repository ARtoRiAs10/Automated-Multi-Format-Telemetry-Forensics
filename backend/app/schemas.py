"""API schemas."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class SeverityCounts(BaseModel):
    low: int = 0
    medium: int = 0
    high: int = 0
    critical: int = 0


class LogSummary(BaseModel):
    log_id: str
    filename: str
    source: str
    vehicle: str
    duration_s: float
    start_time_utc: str
    health_score: float
    anomaly_count: int
    severity_counts: SeverityCounts


class AnalysisResponse(BaseModel):
    log_id: str
    filename: str
    source: str
    vehicle: str
    duration_s: float
    start_time_utc: str
    sample_rate_hz: float
    health_score: float
    severity_counts: SeverityCounts
    anomaly_count: int
    anomalies_by_type: dict[str, int]
    anomalies: list[dict[str, Any]]
    detectors: list[str]
    metadata: dict[str, Any]


class IngestResponse(BaseModel):
    analysis: AnalysisResponse
    replay_url: str
    report_url: str


class SeriesResponse(BaseModel):
    log_id: str
    channels: list[str]
    start_s: float
    end_s: float
    data: dict[str, list[float]]


class FleetSummary(BaseModel):
    log_count: int
    fleet_health_score: float
    total_anomalies: int
    severity_counts: SeverityCounts
    anomalies_by_type: dict[str, int]
    worst_logs: list[dict[str, Any]]
    maintenance_recommendations: list[dict[str, Any]]
    logs: list[dict[str, Any]]
    scanned_files: int | None = None
    errors: list[dict[str, Any]] | None = None
    fleet_baselines: list[dict[str, Any]] | None = None
    maintenance_trend: dict[str, Any] | None = None


class ScanRequest(BaseModel):
    directory: str = Field(..., description="Trusted, locally mounted directory to scan")
    limit: int = Field(100, ge=1, le=500)


class SignoffRequest(BaseModel):
    note: str = Field("", max_length=2000)


class JobStatus(BaseModel):
    job_id: str
    status: str
