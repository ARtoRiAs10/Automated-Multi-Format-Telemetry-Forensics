"use client";

import { AnimatePresence, motion } from "framer-motion";
import { useMemo, useState } from "react";
import { severityColor } from "@/lib/api";
import type { Anomaly } from "@/lib/types";
import { SeverityBadge } from "./Badges";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";

type Filter = "all" | "critical" | "high" | "medium" | "low";

export function AnomalySidebar({
  anomalies,
  selectedId,
  onSelect,
  healthScore,
  filename,
  reportUrl,
}: {
  anomalies: Anomaly[];
  selectedId: string | null;
  onSelect: (anomaly: Anomaly) => void;
  healthScore: number;
  filename: string;
  reportUrl: string;
}) {
  const color = healthScore >= 80 ? "#22c55e" : healthScore >= 55 ? "#eab308" : healthScore >= 30 ? "#f97316" : "#ef4444";
  const [filter, setFilter] = useState<Filter>("all");
  const counts = useMemo(() => {
    const result: Record<Filter, number> = { all: anomalies.length, critical: 0, high: 0, medium: 0, low: 0 };
    for (const anomaly of anomalies) result[anomaly.severity] += 1;
    return result;
  }, [anomalies]);
  const filtered = useMemo(
    () => (filter === "all" ? anomalies : anomalies.filter((anomaly) => anomaly.severity === filter)),
    [anomalies, filter],
  );
  return (
    <Card className="flex max-h-[calc(100vh-2rem)] flex-col overflow-hidden">
      <div className="border-b border-line p-3">
        <div className="flex items-center justify-between">
          <div>
            <div className="text-[10px] uppercase tracking-wider text-slate-500">Incident timeline</div>
            <div className="mt-1 text-xl font-semibold" style={{ color }}>
              {healthScore.toFixed(0)}
              <span className="text-xs text-slate-500"> / 100</span>
            </div>
          </div>
          <a className="btn btn-primary text-xs" href={reportUrl}>
            Export PDF
          </a>
        </div>
        <div className="mt-2">
          <Progress value={healthScore} className="h-1.5" indicatorStyle={{ background: color }} />
        </div>
        <div className="mt-2 flex items-center justify-between gap-2">
          <div className="truncate text-[11px] text-slate-500" title={filename}>
            {filename}
          </div>
          <Badge variant="secondary">{anomalies.length}</Badge>
        </div>
      </div>

      <div className="flex flex-wrap gap-1 border-b border-line p-2">
        {(["all", "critical", "high", "medium", "low"] as Filter[]).map((item) => (
          <Button
            key={item}
            size="sm"
            variant={filter === item ? "default" : "ghost"}
            onClick={() => setFilter(item)}
            className="h-7 px-2 text-[10px] uppercase"
          >
            {item} <span className="font-mono text-slate-500">{counts[item]}</span>
          </Button>
        ))}
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto p-2">
        {filtered.length ? (
          <ul className="space-y-2">
            {filtered.map((anomaly, index) => {
              const selected = anomaly.id === selectedId;
              const accent = severityColor(anomaly.severity);
              return (
                <motion.li
                  key={anomaly.id}
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: Math.min(index * 0.025, 0.25) }}
                >
                  <button
                    onClick={() => onSelect(anomaly)}
                    className={`w-full rounded-lg border p-3 text-left transition-colors ${
                      selected ? "border-sky-500/50 bg-sky-500/10" : "border-line bg-slate-900/40 hover:bg-slate-800/50"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-medium text-slate-200">{anomaly.title}</span>
                      <motion.span
                        className="h-2 w-2 shrink-0 rounded-full"
                        style={{ background: accent }}
                        animate={selected ? { scale: [1, 1.5, 1] } : { scale: 1 }}
                        transition={{ duration: 1.6, repeat: selected ? Infinity : 0 }}
                      />
                    </div>
                    <div className="mt-1 flex items-center gap-2 text-[11px] text-slate-500">
                      <span className="font-mono">
                        T+{anomaly.start_s.toFixed(1)}s → {anomaly.end_s.toFixed(1)}s
                      </span>
                      <SeverityBadge severity={anomaly.severity} />
                    </div>
                    <AnimatePresence initial={false}>
                      {selected ? (
                        <motion.div
                          initial={{ height: 0, opacity: 0 }}
                          animate={{ height: "auto", opacity: 1 }}
                          exit={{ height: 0, opacity: 0 }}
                          transition={{ duration: 0.25 }}
                          className="overflow-hidden"
                        >
                          <div className="mt-2 space-y-2">
                            <p className="text-[11px] leading-relaxed text-slate-400">{anomaly.detail}</p>
                            <div className="grid grid-cols-2 gap-1">
                              {Object.entries(anomaly.metrics)
                                .slice(0, 6)
                                .map(([key, value]) => (
                                  <div key={key} className="rounded bg-slate-950/50 px-2 py-1">
                                    <div className="truncate text-[9px] uppercase text-slate-600">{key.replace(/_/g, " ")}</div>
                                    <div className="font-mono text-[11px] text-slate-300">{String(value)}</div>
                                  </div>
                                ))}
                            </div>
                            <div>
                              <div className="text-[9px] uppercase tracking-wider text-slate-600">Recommended checks</div>
                              <ul className="mt-1 list-disc space-y-0.5 pl-3 text-[10px] text-slate-400">
                                {anomaly.recommendations.map((rec) => (
                                  <li key={rec}>{rec}</li>
                                ))}
                              </ul>
                            </div>
                          </div>
                        </motion.div>
                      ) : null}
                    </AnimatePresence>
                  </button>
                </motion.li>
              );
            })}
          </ul>
        ) : (
          <div className="p-6 text-center text-sm text-slate-500">No anomalies match this filter.</div>
        )}
      </div>
    </Card>
  );
}