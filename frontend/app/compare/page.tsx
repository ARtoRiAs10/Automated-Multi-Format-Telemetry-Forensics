"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { motion } from "framer-motion";
import { api } from "@/lib/api";
import type { Analysis, LogSummary } from "@/lib/types";
import { HealthBadge, SeverityBadge } from "@/components/Badges";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { MotionItem, MotionSection, PageTransition } from "@/components/ui/motion";
import { Progress } from "@/components/ui/progress";

export default function ComparePage() {
  const [logs, setLogs] = useState<LogSummary[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [analyses, setAnalyses] = useState<Record<string, Analysis>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.logs().then(setLogs).catch((err) => setError(String(err))).finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    const missing = selected.filter((id) => !analyses[id]);
    if (!missing.length) return;
    Promise.all(missing.map((id) => api.log(id)))
      .then((items) => setAnalyses((prev) => ({ ...prev, ...Object.fromEntries(items.map((item) => [item.log_id, item])) })))
      .catch((err) => setError(String(err)));
  }, [selected, analyses]);

  const toggle = (id: string) => {
    setSelected((prev) => {
      if (prev.includes(id)) return prev.filter((item) => item !== id);
      if (prev.length >= 3) return [...prev.slice(1), id];
      return [...prev, id];
    });
  };

  const chosen = useMemo(() => selected.map((id) => analyses[id]).filter(Boolean), [selected, analyses]);

  return (
    <PageTransition className="mx-auto max-w-7xl space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-[0.25em] text-sky-400">Fleet Compare</div>
          <h1 className="mt-1 text-2xl font-semibold text-slate-100">Side-by-side flight comparison</h1>
          <p className="mt-1 text-sm text-slate-500">Select up to three retained logs to compare health, anomalies and maintenance evidence.</p>
        </div>
        <Link className="btn btn-primary" href="/">
          Back to fleet
        </Link>
      </header>

      {error ? <div className="rounded-xl border border-red-500/40 bg-red-500/10 p-4 text-sm text-red-200">{error}</div> : null}

      <Card className="p-4">
        <div className="mb-3 flex items-center justify-between">
          <CardTitle>Select logs</CardTitle>
          <Badge variant="secondary">{selected.length} / 3 selected</Badge>
        </div>
        {loading ? (
          <div className="text-sm text-slate-500">Loading retained logs…</div>
        ) : (
          <div className="grid gap-2 md:grid-cols-2 xl:grid-cols-3">
            {logs.map((log) => {
              const active = selected.includes(log.log_id);
              return (
                <button
                  key={log.log_id}
                  type="button"
                  onClick={() => toggle(log.log_id)}
                  className={`rounded-lg border p-3 text-left text-sm transition-colors ${
                    active ? "border-sky-500/50 bg-sky-500/10" : "border-line bg-slate-900/40 hover:bg-slate-800/50"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate font-medium text-slate-200">{log.filename}</span>
                    <HealthBadge score={log.health_score} />
                  </div>
                  <div className="mt-1 text-[11px] text-slate-500">
                    {log.vehicle} · {log.source} · {log.anomaly_count} anomalies
                  </div>
                </button>
              );
            })}
            {!logs.length ? <div className="text-sm text-slate-500">No retained logs.</div> : null}
          </div>
        )}
      </Card>

      <MotionSection className="grid gap-3 lg:grid-cols-3">
        {chosen.map((analysis, index) => (
          <MotionItem key={analysis.log_id}>
            <Card className="h-full p-4">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <CardTitle className="truncate">{analysis.filename}</CardTitle>
                  <div className="mt-1 text-[11px] text-slate-500">
                    {analysis.vehicle} · {analysis.duration_s.toFixed(0)}s · {analysis.source}
                  </div>
                </div>
                <Badge variant="secondary">#{index + 1}</Badge>
              </div>
              <div className="mt-4 flex items-center gap-3">
                <HealthBadge score={analysis.health_score} />
                <div className="flex-1">
                  <Progress
                    value={analysis.health_score}
                    className="h-1.5"
                    indicatorStyle={{ background: analysis.health_score >= 80 ? "#22c55e" : analysis.health_score >= 55 ? "#eab308" : "#ef4444" }}
                  />
                </div>
              </div>
              <div className="mt-3 grid grid-cols-2 gap-2 text-[11px]">
                <div className="rounded bg-slate-950/40 p-2">
                  <div className="text-slate-600">Anomalies</div>
                  <div className="font-mono text-slate-300">{analysis.anomaly_count}</div>
                </div>
                <div className="rounded bg-slate-950/40 p-2">
                  <div className="text-slate-600">Critical</div>
                  <div className="font-mono text-red-300">{analysis.severity_counts.critical}</div>
                </div>
              </div>
              <div className="mt-3 space-y-1">
                {analysis.anomalies.slice(0, 3).map((anomaly) => (
                  <div key={anomaly.id} className="flex items-center justify-between gap-2 text-[11px]">
                    <span className="truncate text-slate-400">{anomaly.title}</span>
                    <SeverityBadge severity={anomaly.severity} />
                  </div>
                ))}
                {!analysis.anomalies.length ? <div className="text-[11px] text-slate-600">No anomalies.</div> : null}
              </div>
              <Link className="mt-3 inline-block text-sky-400 hover:text-sky-300" href={`/replay/${analysis.log_id}`}>
                Open replay →
              </Link>
            </Card>
          </MotionItem>
        ))}
        {!chosen.length ? (
          <MotionItem className="lg:col-span-3">
            <Card className="p-10 text-center text-sm text-slate-500">Select logs above to compare them.</Card>
          </MotionItem>
        ) : null}
      </MotionSection>
    </PageTransition>
  );
}