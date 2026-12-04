import type { Analysis, FleetSummary, IngestResponse, LogSummary, SeriesResponse } from "./types";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, {
    ...init,
    headers: { ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }), ...init?.headers },
  });
  if (!response.ok) {
    let detail = `request failed (${response.status})`;
    try {
      const body = await response.json();
      detail = typeof body?.detail === "string" ? body.detail : JSON.stringify(body?.detail ?? body);
    } catch {
      /* keep default */
    }
    throw new Error(detail);
  }
  return response.json() as Promise<T>;
}

export const api = {
  health: () => request<{ status: string; version: string; air_gapped: boolean }>("/health"),
  logs: () => request<LogSummary[]>("/logs"),
  log: (id: string) => request<Analysis>(`/logs/${encodeURIComponent(id)}`),
  fleet: () => request<FleetSummary>("/fleet/summary"),
  series: (id: string, channels: string[], maxPoints = 3000) =>
    request<SeriesResponse>(
      `/logs/${encodeURIComponent(id)}/series?channels=${encodeURIComponent(channels.join(","))}&max_points=${maxPoints}`,
    ),
  synthetic: (seed = 7) => request<IngestResponse>(`/logs/synthetic?seed=${seed}`, { method: "POST" }),
  ingest: (file: File, fallbackSynthetic = false) => {
    const form = new FormData();
    form.append("file", file);
    return request<IngestResponse>(`/logs/ingest?fallback_synthetic=${fallbackSynthetic}`, { method: "POST", body: form });
  },
  ingestBatch: (files: File[]) => {
    const form = new FormData();
    files.forEach((file) => form.append("files", file));
    return request<FleetSummary>("/fleet/analyze", { method: "POST", body: form });
  },
  scanDirectory: (directory: string, limit = 100) =>
    request<FleetSummary>("/fleet/scan", {
      method: "POST",
      body: JSON.stringify({ directory, limit }),
    }),
  signoff: (id: string, note: string) =>
    request<{ actor: string; role: string; note: string; signed_at: string }>(`/logs/${encodeURIComponent(id)}/signoff`, {
      method: "POST",
      body: JSON.stringify({ note }),
    }),
  reportUrl: (id: string) => `/api/logs/${encodeURIComponent(id)}/report.pdf`,
};

export function severityColor(severity: string): string {
  switch (severity) {
    case "critical":
      return "#ef4444";
    case "high":
      return "#f97316";
    case "medium":
      return "#eab308";
    default:
      return "#3b82f6";
  }
}

export function healthColor(score: number): string {
  if (score >= 80) return "#22c55e";
  if (score >= 55) return "#eab308";
  if (score >= 30) return "#f97316";
  return "#ef4444";
}