"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api, healthColor } from "@/lib/api";
import type { FleetSummary, LogSummary } from "@/lib/types";
import { HealthBadge, SeverityBadge } from "@/components/Badges";
import { StatCard } from "@/components/StatCard";
import { AnimatedNumber } from "@/components/ui/animated-number";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { MotionItem, MotionSection, PageTransition } from "@/components/ui/motion";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";

const SEVERITIES = ["critical", "high", "medium", "low"] as const;
const SEV_COLORS: Record<string, string> = { critical: "#ef4444", high: "#f97316", medium: "#eab308", low: "#3b82f6" };
type SortKey = "filename" | "duration" | "health" | "anomalies";

export default function DashboardPage() {
  const [fleet, setFleet] = useState<FleetSummary | null>(null);
  const [logs, setLogs] = useState<LogSummary[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [query, setQuery] = useState("");
  const [source, setSource] = useState("all");
  const [sortKey, setSortKey] = useState<SortKey>("health");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("asc");

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [fleetData, logData] = await Promise.all([api.fleet(), api.logs()]);
      setFleet(fleetData);
      setLogs(logData);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const healthTrend = useMemo(
    () =>
      [...(fleet?.logs ?? [])]
        .sort((a, b) => (a.start_time_utc ?? "").localeCompare(b.start_time_utc ?? ""))
        .map((log, index) => ({ name: `#${index + 1}`, health: log.health_score, anomalies: log.anomaly_count })),
    [fleet],
  );
  const typeData = useMemo(
    () => Object.entries(fleet?.anomalies_by_type ?? {}).map(([name, value]) => ({ name: name.replace(/_/g, " "), value })),
    [fleet],
  );
  const severityData = useMemo(
    () => SEVERITIES.map((severity) => ({ name: severity, value: fleet?.severity_counts[severity] ?? 0 })).filter((d) => d.value > 0),
    [fleet],
  );
  const sources = useMemo(() => Array.from(new Set(logs.map((log) => log.source))), [logs]);
  const filteredLogs = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return logs.filter((log) => {
      const matchesSource = source === "all" || log.source === source;
      const matchesQuery =
        !needle ||
        log.filename.toLowerCase().includes(needle) ||
        log.vehicle.toLowerCase().includes(needle) ||
        log.log_id.toLowerCase().includes(needle);
      return matchesSource && matchesQuery;
    });
  }, [logs, query, source]);
  const sortedLogs = useMemo(() => {
    const direction = sortDir === "asc" ? 1 : -1;
    return [...filteredLogs].sort((a, b) => {
      if (sortKey === "filename") return a.filename.localeCompare(b.filename) * direction;
      if (sortKey === "duration") return (a.duration_s - b.duration_s) * direction;
      if (sortKey === "anomalies") return (a.anomaly_count - b.anomaly_count) * direction;
      return (a.health_score - b.health_score) * direction;
    });
  }, [filteredLogs, sortKey, sortDir]);
  const toggleSort = (key: SortKey) => {
    if (sortKey === key) {
      setSortDir((value) => (value === "asc" ? "desc" : "asc"));
    } else {
      setSortKey(key);
      setSortDir(key === "filename" ? "asc" : "desc");
    }
  };

  const health = fleet?.fleet_health_score ?? 0;

  const loadDemo = async () => {
    setLoading(true);
    setError(null);
    try {
      await api.synthetic(7);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setLoading(false);
    }
  };

  return (
    <PageTransition className="mx-auto max-w-7xl space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.25em] text-sky-400">
            <motion.span
              className="h-1.5 w-1.5 rounded-full bg-emerald-400"
              animate={{ opacity: [1, 0.3, 1] }}
              transition={{ duration: 2, repeat: Infinity }}
            />
            Fleet Command
          </div>
          <h1 className="mt-1 text-2xl font-semibold text-slate-100">Flight-Debrief &amp; Fault Diagnostics</h1>
          <p className="mt-1 max-w-2xl text-sm text-slate-500">
            Statistical EKF, IMU vibration, GNSS integrity and battery-sag analytics across PX4 and ArduPilot logs.
          </p>
        </div>
        <div className="flex gap-2">
          <Button variant="secondary" onClick={() => void load()} disabled={loading}>
            {loading ? "Refreshing…" : "Refresh"}
          </Button>
          <Link className="btn btn-primary" href="/upload">
            Ingest flight logs
          </Link>
          <Link className="btn" href="/compare">
            Compare
          </Link>
        </div>
      </header>

      <AnimatePresence>
        {error ? (
          <motion.div
            initial={{ opacity: 0, y: -8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            className="rounded-xl border border-red-500/40 bg-red-500/10 p-4 text-sm text-red-200"
          >
            Backend unavailable: {error}
          </motion.div>
        ) : null}
      </AnimatePresence>

      <MotionSection className="grid grid-cols-2 gap-3 xl:grid-cols-4">
        <MotionItem>
          <StatCard
            label="Fleet health"
            numeric={health}
            decimals={1}
            hint="Mean post-flight health score"
            accent={healthColor(health)}
            icon="♥"
          />
        </MotionItem>
        <MotionItem>
          <StatCard label="Logs analysed" numeric={fleet?.log_count ?? 0} hint="In-memory retention window" icon="▦" />
        </MotionItem>
        <MotionItem>
          <StatCard
            label="Total anomalies"
            numeric={fleet?.total_anomalies ?? 0}
            hint={fleet ? `${fleet.severity_counts.critical} critical · ${fleet.severity_counts.high} high` : "Awaiting ingestion"}
            accent="#f97316"
            icon="⚠"
          />
        </MotionItem>
        <MotionItem>
          <StatCard
            label="Worst airframe"
            numeric={fleet?.worst_logs[0]?.health_score ?? 0}
            hint={fleet?.worst_logs[0]?.filename ?? "No degraded logs"}
            accent="#ef4444"
            icon="✚"
          />
        </MotionItem>
      </MotionSection>

      <MotionSection className="grid gap-3 xl:grid-cols-3">
        <MotionItem className="xl:col-span-2">
          <Card className="h-full p-4">
            <div className="mb-3 flex items-center justify-between">
              <CardTitle>Fleet health trend</CardTitle>
              <Badge variant="secondary">per analysed flight</Badge>
            </div>
            <div className="h-56">
              {loading && !fleet ? (
                <Skeleton className="h-full w-full" />
              ) : healthTrend.length ? (
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={healthTrend} margin={{ left: -18, right: 8, top: 4 }}>
                    <defs>
                      <linearGradient id="healthFill" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor="#38bdf8" stopOpacity={0.5} />
                        <stop offset="100%" stopColor="#38bdf8" stopOpacity={0.02} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid stroke="#1e2b42" vertical={false} />
                    <XAxis dataKey="name" stroke="#64748b" fontSize={11} />
                    <YAxis domain={[0, 100]} stroke="#64748b" fontSize={11} />
                    <Tooltip contentStyle={{ background: "#0b1220", border: "1px solid #1e2b42" }} />
                    <Area type="monotone" dataKey="health" stroke="#38bdf8" fill="url(#healthFill)" strokeWidth={2} />
                  </AreaChart>
                </ResponsiveContainer>
              ) : (
                <EmptyChart label="No flights ingested yet" />
              )}
            </div>
          </Card>
        </MotionItem>

        <MotionItem>
          <Card className="h-full p-4">
            <div className="mb-2 flex items-center justify-between">
              <CardTitle>Fleet health</CardTitle>
              <Badge variant={health >= 80 ? "success" : health >= 55 ? "warning" : "critical"}>
                {health >= 80 ? "nominal" : health >= 55 ? "degraded" : "critical"}
              </Badge>
            </div>
            <div className="flex items-center gap-5">
              <HealthRing score={health} />
              <div className="min-w-0 flex-1 space-y-2">
                {SEVERITIES.map((severity) => {
                  const count = fleet?.severity_counts[severity] ?? 0;
                  const total = Math.max(1, fleet?.total_anomalies ?? 1);
                  return (
                    <div key={severity}>
                      <div className="mb-1 flex items-center justify-between text-[11px]">
                        <span className="capitalize text-slate-400">{severity}</span>
                        <span className="font-mono text-slate-500">{count}</span>
                      </div>
                      <Progress
                        value={(count / total) * 100}
                        className="h-1.5"
                        indicatorStyle={{ background: SEV_COLORS[severity] }}
                      />
                    </div>
                  );
                })}
              </div>
            </div>
            <div className="mt-4 rounded-lg border border-line bg-slate-950/40 p-3 text-[11px] text-slate-500">
              Health is the mean of per-airframe scores after severity-weighted fault penalties.
            </div>
          </Card>
        </MotionItem>
      </MotionSection>

      <MotionSection className="grid gap-3 xl:grid-cols-3">
        <MotionItem>
          <Card className="h-full p-4">
            <CardTitle className="mb-3">Severity mix</CardTitle>
            <div className="h-56">
              {severityData.length ? (
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie data={severityData} dataKey="value" nameKey="name" innerRadius={48} outerRadius={78} paddingAngle={3}>
                      {severityData.map((entry) => (
                        <Cell key={entry.name} fill={SEV_COLORS[entry.name]} />
                      ))}
                    </Pie>
                    <Tooltip contentStyle={{ background: "#0b1220", border: "1px solid #1e2b42" }} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                  </PieChart>
                </ResponsiveContainer>
              ) : (
                <EmptyChart label="No anomalies detected" />
              )}
            </div>
          </Card>
        </MotionItem>

        <MotionItem>
          <Card className="h-full p-4">
            <CardTitle className="mb-3">Anomaly classes</CardTitle>
            <div className="h-56">
              {typeData.length ? (
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={typeData} layout="vertical" margin={{ left: 8, right: 12 }}>
                    <CartesianGrid stroke="#1e2b42" horizontal={false} />
                    <XAxis type="number" stroke="#64748b" fontSize={11} allowDecimals={false} />
                    <YAxis type="category" dataKey="name" width={92} stroke="#64748b" fontSize={10} />
                    <Tooltip contentStyle={{ background: "#0b1220", border: "1px solid #1e2b42" }} />
                    <Bar dataKey="value" fill="#38bdf8" radius={[0, 4, 4, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              ) : (
                <EmptyChart label="No detector triggers" />
              )}
            </div>
          </Card>
        </MotionItem>

        <MotionItem>
          <Card className="h-full p-4">
            <CardTitle className="mb-3">Maintenance actions</CardTitle>
            {fleet?.maintenance_recommendations.length ? (
              <ul className="space-y-2">
                {fleet.maintenance_recommendations.map((rec, index) => (
                  <motion.li
                    key={rec.action}
                    initial={{ opacity: 0, x: -8 }}
                    animate={{ opacity: 1, x: 0 }}
                    transition={{ delay: index * 0.05 }}
                    className="flex items-center justify-between gap-3 rounded-lg border border-line bg-slate-900/40 px-3 py-2 text-sm"
                  >
                    <span className="text-slate-300">{rec.action}</span>
                    <Badge variant="warning">{rec.occurrences}×</Badge>
                  </motion.li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-slate-500">No maintenance actions. Ingest logs to build the fleet picture.</p>
            )}
          </Card>
        </MotionItem>
      </MotionSection>

      <MotionItem>
        <Card className="overflow-hidden">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-3">
            <div className="flex items-center gap-2">
              <CardTitle>Flight logs</CardTitle>
              <Badge variant="secondary">{sortedLogs.length} shown</Badge>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <input
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Search filename, vehicle, log ID…"
                className="h-8 w-56 rounded-lg border border-line bg-slate-950/50 px-3 text-xs text-slate-200 placeholder:text-slate-600 focus:border-sky-500/50 focus:outline-none"
              />
              <select
                value={source}
                onChange={(event) => setSource(event.target.value)}
                className="h-8 rounded-lg border border-line bg-slate-950/50 px-2 text-xs text-slate-300 focus:border-sky-500/50 focus:outline-none"
              >
                <option value="all">All sources</option>
                {sources.map((item) => (
                  <option key={item} value={item}>
                    {item}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-900/50 text-[11px] uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-4 py-2">
                    <button className="uppercase tracking-wider hover:text-slate-300" onClick={() => toggleSort("filename")}>
                      Log {sortKey === "filename" ? (sortDir === "asc" ? "↑" : "↓") : ""}
                    </button>
                  </th>
                  <th className="px-4 py-2">Source</th>
                  <th className="px-4 py-2">
                    <button className="uppercase tracking-wider hover:text-slate-300" onClick={() => toggleSort("duration")}>
                      Duration {sortKey === "duration" ? (sortDir === "asc" ? "↑" : "↓") : ""}
                    </button>
                  </th>
                  <th className="px-4 py-2">
                    <button className="uppercase tracking-wider hover:text-slate-300" onClick={() => toggleSort("health")}>
                      Health {sortKey === "health" ? (sortDir === "asc" ? "↑" : "↓") : ""}
                    </button>
                  </th>
                  <th className="px-4 py-2">
                    <button className="uppercase tracking-wider hover:text-slate-300" onClick={() => toggleSort("anomalies")}>
                      Anomalies {sortKey === "anomalies" ? (sortDir === "asc" ? "↑" : "↓") : ""}
                    </button>
                  </th>
                  <th className="px-4 py-2">Severity</th>
                  <th className="px-4 py-2" />
                </tr>
              </thead>
              <tbody>
                {sortedLogs.map((log, index) => (
                  <motion.tr
                    key={log.log_id}
                    initial={{ opacity: 0, y: 8 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: Math.min(index * 0.025, 0.3) }}
                    className="border-t border-line/70 transition-colors hover:bg-slate-900/30"
                  >
                    <td className="px-4 py-2">
                      <div className="font-medium text-slate-200">{log.filename}</div>
                      <div className="text-[11px] text-slate-500">{log.vehicle}</div>
                    </td>
                    <td className="px-4 py-2 text-slate-400">{log.source}</td>
                    <td className="px-4 py-2 text-slate-400">{log.duration_s.toFixed(0)}s</td>
                    <td className="px-4 py-2">
                      <HealthBadge score={log.health_score} />
                    </td>
                    <td className="px-4 py-2 text-slate-300">{log.anomaly_count}</td>
                    <td className="px-4 py-2">
                      <div className="flex gap-1">
                        {SEVERITIES.filter((s) => log.severity_counts[s] > 0).map((s) => (
                          <SeverityBadge key={s} severity={s} />
                        ))}
                      </div>
                    </td>
                    <td className="px-4 py-2 text-right">
                      <Link className="text-sky-400 hover:text-sky-300" href={`/replay/${log.log_id}`}>
                        Replay →
                      </Link>
                    </td>
                  </motion.tr>
                ))}
                {!sortedLogs.length && !loading ? (
                  <tr>
                    <td colSpan={7} className="px-4 py-10 text-center">
                      <div className="text-sm text-slate-400">No logs retained.</div>
                      <div className="mt-1 text-[11px] text-slate-600">Ingest a PX4 .ulg / ArduPilot .bin, or start with the offline demo.</div>
                      <Button className="mt-3" onClick={() => void loadDemo()}>
                        Load synthetic demo
                      </Button>
                    </td>
                  </tr>
                ) : null}
              </tbody>
            </table>
          </div>
        </Card>
      </MotionItem>
    </PageTransition>
  );
}

function HealthRing({ score }: { score: number }) {
  const size = 132;
  const stroke = 9;
  const radius = (size - stroke) / 2;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (Math.max(0, Math.min(100, score)) / 100) * circumference;
  const color = healthColor(score);
  const grade = score >= 90 ? "A" : score >= 80 ? "B" : score >= 70 ? "C" : score >= 55 ? "D" : "F";
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={radius} fill="none" stroke="#1e2b42" strokeWidth={stroke} />
        <motion.circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={color}
          strokeWidth={stroke}
          strokeLinecap="round"
          strokeDasharray={circumference}
          initial={{ strokeDashoffset: circumference }}
          animate={{ strokeDashoffset: offset }}
          transition={{ duration: 1.1, ease: "easeOut" }}
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <AnimatedNumber value={score} decimals={1} className="text-2xl font-semibold text-slate-100" />
        <span className="text-[10px] uppercase tracking-wider text-slate-500">health</span>
        <span className="mt-0.5 rounded border border-line px-1 text-[10px] font-semibold text-slate-400">grade {grade}</span>
      </div>
    </div>
  );
}

function EmptyChart({ label }: { label: string }) {
  return <div className="flex h-full items-center justify-center rounded-lg border border-dashed border-line text-sm text-slate-600">{label}</div>;
}