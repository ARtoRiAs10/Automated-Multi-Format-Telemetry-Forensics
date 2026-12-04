"""Anomaly data model and shared severity helpers."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

SEVERITY_ORDER = {"low": 1, "medium": 2, "high": 3, "critical": 4}
SEVERITY_PENALTY = {"low": 3, "medium": 8, "high": 16, "critical": 28}


@dataclass
class Anomaly:
    id: str
    type: str
    severity: str
    score: float
    start_s: float
    end_s: float
    peak_s: float
    title: str
    detail: str
    metrics: dict[str, Any] = field(default_factory=dict)
    evidence: dict[str, Any] = field(default_factory=dict)
    recommendations: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "type": self.type,
            "severity": self.severity,
            "score": self.score,
            "start_s": self.start_s,
            "end_s": self.end_s,
            "peak_s": self.peak_s,
            "title": self.title,
            "detail": self.detail,
            "metrics": self.metrics,
            "evidence": self.evidence,
            "recommendations": self.recommendations,
        }


def severity_from_score(score: float, thresholds: tuple[float, float, float] = (4.0, 8.0, 12.0)) -> str:
    if score >= thresholds[2]:
        return "critical"
    if score >= thresholds[1]:
        return "high"
    if score >= thresholds[0]:
        return "medium"
    return "low"


def downsample(t, values, max_points: int = 400):
    import numpy as np

    if not isinstance(t, np.ndarray) or t.dtype != np.float64:
        t = np.asarray(t, dtype=float)
    if not isinstance(values, np.ndarray) or values.dtype != np.float64:
        values = np.asarray(values, dtype=float)
    if t.size <= max_points:
        return t.tolist(), values.tolist()
    idx = np.arange(0, t.size, max(1, int(np.ceil(t.size / max_points))))[:max_points]
    return t[idx].tolist(), values[idx].tolist()