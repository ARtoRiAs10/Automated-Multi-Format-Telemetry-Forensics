"""Lightweight Prometheus-compatible metrics (no external dependency)."""
from __future__ import annotations

import threading
from collections import defaultdict


class Metrics:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counters: dict[tuple[str, tuple[tuple[str, str], ...]], float] = defaultdict(float)
        self._histograms: dict[tuple[str, tuple[tuple[str, str], ...]], list[float]] = defaultdict(list)

    def increment(self, name: str, value: float = 1.0, **labels: str) -> None:
        key = (name, tuple(sorted(labels.items())))
        with self._lock:
            self._counters[key] += value

    def observe(self, name: str, value: float, **labels: str) -> None:
        key = (name, tuple(sorted(labels.items())))
        with self._lock:
            self._histograms[key].append(float(value))

    def render(self) -> str:
        lines: list[str] = []
        with self._lock:
            for (name, labels), value in sorted(self._counters.items()):
                lines.append(f"{name}{self._format(labels)} {value}")
            for (name, labels), values in sorted(self._histograms.items()):
                if not values:
                    continue
                ordered = sorted(values)
                count = len(ordered)
                total = sum(ordered)
                p50 = ordered[int(0.5 * (count - 1))]
                p95 = ordered[int(0.95 * (count - 1))]
                lines.append(f"{name}_count{self._format(labels)} {count}")
                lines.append(f"{name}_sum{self._format(labels)} {total}")
                lines.append(f"{name}_p50{self._format(labels)} {p50}")
                lines.append(f"{name}_p95{self._format(labels)} {p95}")
        return "\n".join(lines) + "\n"

    @staticmethod
    def _format(labels: tuple[tuple[str, str], ...]) -> str:
        if not labels:
            return ""
        return "{" + ",".join(f'{key}="{value}"' for key, value in labels) + "}"


metrics = Metrics()