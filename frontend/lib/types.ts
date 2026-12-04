export type Severity = "low" | "medium" | "high" | "critical";

export interface SeverityCounts {
  low: number;
  medium: number;
  high: number;
  critical: number;
}

export interface Anomaly {
  id: string;
  type: string;
  severity: Severity;
  score: number;
  start_s: number;
  end_s: number;
  peak_s: number;
  title: string;
  detail: string;
  metrics: Record<string, string | number | boolean | null>;
  evidence: Record<string, unknown>;
  recommendations: string[];
}

export interface Analysis {
  log_id: string;
  filename: string;
  source: string;
  vehicle: string;
  duration_s: number;
  start_time_utc: string;
  sample_rate_hz: number;
  health_score: number;
  severity_counts: SeverityCounts;
  anomaly_count: number;
  anomalies_by_type: Record<string, number>;
  anomalies: Anomaly[];
  detectors: string[];
  metadata: Record<string, unknown>;
}

export interface LogSummary {
  log_id: string;
  filename: string;
  source: string;
  vehicle: string;
  duration_s: number;
  start_time_utc: string;
  health_score: number;
  anomaly_count: number;
  severity_counts: SeverityCounts;
}

export interface FleetSummary {
  log_count: number;
  fleet_health_score: number;
  total_anomalies: number;
  severity_counts: SeverityCounts;
  anomalies_by_type: Record<string, number>;
  worst_logs: Array<{
    log_id: string;
    filename: string;
    vehicle: string;
    health_score: number;
    anomaly_count: number;
    severity_counts: SeverityCounts;
  }>;
  maintenance_recommendations: Array<{ action: string; occurrences: number }>;
  logs: LogSummary[];
  scanned_files?: number | null;
  errors?: Array<{ filename: string; error: string }> | null;
}

export interface IngestResponse {
  analysis: Analysis;
  replay_url: string;
  report_url: string;
}

export interface SeriesResponse {
  log_id: string;
  channels: string[];
  start_s: number;
  end_s: number;
  data: Record<string, number[]>;
}