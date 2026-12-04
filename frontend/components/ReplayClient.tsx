"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { api } from "@/lib/api";
import type { Analysis, Anomaly, SeriesResponse } from "@/lib/types";
import { AnomalySidebar } from "./AnomalySidebar";
import { HealthBadge } from "./Badges";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { PageTransition } from "@/components/ui/motion";
import { Progress } from "@/components/ui/progress";
import { TelemetryChart, type ChartPoint } from "./TelemetryChart";
import type { TrajectoryPoint } from "./Trajectory3D";

const Trajectory3D = dynamic(() => import("./Trajectory3D"), {
  ssr: false,
  loading: () => <div className="flex h-full items-center justify-center text-sm text-slate-600">Loading 3D renderer…</div>,
});

const CHANNELS = [
  "t",
  "lat",
  "lon",
  "alt",
  "battery_voltage",
  "battery_current",
  "ekf_innovation",
  "accel_x",
  "accel_y",
  "accel_z",
  "satellites",
  "hdop",
];

export default function ReplayClient({ logId }: { logId: string }) {
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [series, setSeries] = useState<SeriesResponse | null>(null);
  const [time, setTime] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [signed, setSigned] = useState(false);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [log, telemetry] = await Promise.all([api.log(logId), api.series(logId, CHANNELS, 4000)]);
        if (cancelled) return;
        setAnalysis(log);
        setSeries(telemetry);
        setSelectedId(log.anomalies[0]?.id ?? null);
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : String(err));
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [logId]);

  const duration = analysis?.duration_s ?? 0;

  useEffect(() => {
    if (!playing || duration <= 0) return;
    let frame = 0;
    let last = performance.now();
    const tick = (now: number) => {
      const delta = (now - last) / 1000;
      last = now;
      setTime((prev) => Math.min(duration, prev + delta * speed));
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [playing, speed, duration]);

  useEffect(() => {
    if (duration > 0 && time >= duration) setPlaying(false);
  }, [time, duration]);

  const trajectory = useMemo<TrajectoryPoint[]>(() => {
    if (!series) return [];
    const { lat, lon, alt, t } = series.data;
    if (!lat || !lon || !alt) return [];
    const lat0 = lat[0] || 0;
    const lon0 = lon[0] || 0;
    const alt0 = alt[0] || 0;
    const cos = Math.cos((lat0 * Math.PI) / 180);
    const stride = Math.max(1, Math.floor(t.length / 1500));
    const points: TrajectoryPoint[] = [];
    for (let i = 0; i < t.length; i += stride) {
      points.push({
        t: t[i],
        x: (lon[i] - lon0) * 111320 * cos,
        y: Math.max(0, alt[i] - alt0),
        z: -(lat[i] - lat0) * 110540,
      });
    }
    return points;
  }, [series]);

  const chart = useCallback((key: string): ChartPoint[] => {
    if (!series?.data.t) return [];
    const values = series.data[key];
    if (!values) return [];
    const t = series.data.t;
    const stride = Math.max(1, Math.floor(t.length / 1200));
    const out: ChartPoint[] = [];
    for (let i = 0; i < t.length; i += stride) {
      if (Number.isFinite(values[i])) out.push({ t: t[i], value: values[i] });
    }
    return out;
  }, [series]);

  const accel = useMemo<ChartPoint[]>(() => {
    if (!series?.data.t) return [];
    const { t, accel_x: ax, accel_y: ay, accel_z: az } = series.data;
    if (!ax || !ay || !az) return [];
    const stride = Math.max(1, Math.floor(t.length / 1200));
    const out: ChartPoint[] = [];
    for (let i = 0; i < t.length; i += stride) {
      out.push({ t: t[i], value: Math.sqrt(ax[i] ** 2 + ay[i] ** 2 + az[i] ** 2) });
    }
    return out;
  }, [series]);

  const selectAnomaly = (anomaly: Anomaly) => {
    setSelectedId(anomaly.id);
    setTime(anomaly.start_s);
    setPlaying(false);
  };

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const tag = (event.target as HTMLElement | null)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if (event.code === "Space") {
        event.preventDefault();
        setPlaying((value) => !value);
      } else if (event.key === "ArrowLeft") {
        event.preventDefault();
        setPlaying(false);
        setTime((value) => Math.max(0, value - 5));
      } else if (event.key === "ArrowRight") {
        event.preventDefault();
        setPlaying(false);
        setTime((value) => Math.min(duration, value + 5));
      } else if (event.key.toLowerCase() === "r") {
        setTime(0);
        setPlaying(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [duration]);

  const copyReportLink = async () => {
    if (!analysis) return;
    try {
      await navigator.clipboard.writeText(`${window.location.origin}${api.reportUrl(analysis.log_id)}?t=${time.toFixed(1)}`);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      setCopied(false);
    }
  };

  const downloadJson = () => {
    if (!analysis) return;
    const blob = new Blob([JSON.stringify(analysis, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `incident-${analysis.log_id}.json`;
    anchor.click();
    URL.revokeObjectURL(url);
  };

  const downloadCsv = () => {
    if (!analysis) return;
    const rows: Array<Array<string | number>> = [
      ["id", "type", "severity", "start_s", "end_s", "peak_s", "score", "title"],
      ...analysis.anomalies.map((anomaly) => [
        anomaly.id,
        anomaly.type,
        anomaly.severity,
        anomaly.start_s,
        anomaly.end_s,
        anomaly.peak_s,
        anomaly.score,
        anomaly.title,
      ]),
    ];
    const csv = rows
      .map((row) => row.map((value) => `"${String(value).replace(/"/g, '""')}"`).join(","))
      .join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `anomalies-${analysis.log_id}.csv`;
    anchor.click();
    URL.revokeObjectURL(url);
  };

  const signOff = async () => {
    if (!analysis) return;
    const note = window.prompt("Maintenance sign-off note", "Reviewed flight evidence and completed required checks.");
    if (note === null) return;
    try {
      await api.signoff(analysis.log_id, note);
      setSigned(true);
    } catch (error) {
      setError(error instanceof Error ? error.message : String(error));
    }
  };

  useEffect(() => {
    const requested = Number(new URLSearchParams(window.location.search).get("t"));
    if (Number.isFinite(requested) && requested > 0) {
      setTime(Math.min(duration, requested));
      setPlaying(false);
    }
  }, [duration]);

  if (error) {
    return (
      <Card className="p-8 text-center">
        <div className="text-lg text-red-300">Unable to load replay</div>
        <div className="mt-2 text-sm text-slate-500">{error}</div>
        <Link className="btn mt-4" href="/">
          Back to fleet
        </Link>
      </Card>
    );
  }

  if (!analysis || !series) {
    return <Card className="p-10 text-center text-sm text-slate-500">Loading flight telemetry…</Card>;
  }

  const progress = duration > 0 ? time / duration : 0;

  return (
    <PageTransition className="space-y-3">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.25em] text-sky-400">
            <Link href="/" className="hover:text-sky-300">
              Fleet
            </Link>
            <span>/</span>
            <span>Replay</span>
          </div>
          <h1 className="mt-1 text-xl font-semibold text-slate-100">{analysis.filename}</h1>
          <div className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-slate-500">
            <HealthBadge score={analysis.health_score} />
            <Badge variant="secondary">{analysis.source.toUpperCase()}</Badge>
            <span>·</span>
            <span>{analysis.vehicle}</span>
            <span>·</span>
            <span>{analysis.duration_s.toFixed(1)}s</span>
            <span>·</span>
            <span>{analysis.sample_rate_hz.toFixed(0)} Hz</span>
            <span>·</span>
            <span>{analysis.anomaly_count} anomalies</span>
          </div>
        </div>
        <div className="flex gap-2">
          <Button variant="secondary" onClick={() => setPlaying((p) => !p)}>
            {playing ? "❚❚ Pause" : "▶ Play"}
          </Button>
          <Button
            variant="ghost"
            onClick={() => {
              setTime(0);
              setPlaying(false);
            }}
          >
            ⟲ Reset
          </Button>
          <Button variant="secondary" onClick={() => void signOff()}>
            {signed ? "Signed ✓" : "Sign off"}
          </Button>
          <Button variant="ghost" onClick={() => void copyReportLink()}>
            {copied ? "✓ Copied" : "Copy link"}
          </Button>
          <Button variant="ghost" onClick={downloadJson}>
            JSON
          </Button>
          <Button variant="ghost" onClick={downloadCsv}>
            CSV
          </Button>
          <a className="btn btn-primary" href={api.reportUrl(analysis.log_id)}>
            Export incident PDF
          </a>
        </div>
      </header>

      <div className="grid gap-3 xl:grid-cols-[minmax(0,1fr)_360px]">
        <div className="min-w-0 space-y-3">
          <Card className="relative h-[460px] overflow-hidden">
            <div className="absolute left-3 top-3 z-10 rounded-md border border-line bg-slate-950/70 px-2 py-1 text-[10px] uppercase tracking-wider text-slate-400">
              3D trajectory spline · drag to orbit
            </div>
            <Trajectory3D points={trajectory} progress={progress} />
            <motion.div
              className="absolute bottom-3 left-3 rounded-md border border-line bg-slate-950/70 px-2 py-1 font-mono text-[11px] text-slate-300"
              animate={{ borderColor: playing ? "rgba(56,189,248,0.5)" : "rgba(30,43,66,1)" }}
            >
              T+{time.toFixed(1)}s / {duration.toFixed(1)}s
            </motion.div>
          </Card>

          <Card className="flex flex-wrap items-center gap-3 p-3">
            <Button size="icon" variant="secondary" onClick={() => setPlaying((p) => !p)}>
              {playing ? "❚❚" : "▶"}
            </Button>
            <input
              type="range"
              min={0}
              max={Math.max(duration, 0.1)}
              step={0.05}
              value={time}
              onChange={(event) => {
                setTime(Number(event.target.value));
                setPlaying(false);
              }}
              className="h-1 min-w-[160px] flex-1"
            />
            <div className="flex gap-1">
              {[0.5, 1, 2, 4].map((rate) => (
                <button
                  key={rate}
                  onClick={() => setSpeed(rate)}
                  className={`rounded px-2 py-1 text-[11px] transition-colors ${
                    speed === rate ? "bg-sky-500/20 text-sky-200" : "text-slate-500 hover:text-slate-300"
                  }`}
                >
                  {rate}×
                </button>
              ))}
            </div>
            <div className="hidden text-[10px] text-slate-600 xl:block">Space play/pause · ←/→ seek · R reset</div>
          </Card>

          <div className="grid gap-3 lg:grid-cols-2">
            <TelemetryChart title="Altitude" unit="m" data={chart("alt")} anomalies={analysis.anomalies} currentTime={time} onSeek={(t) => { setTime(t); setPlaying(false); }} />
            <TelemetryChart title="Battery voltage" unit="V" color="#22c55e" data={chart("battery_voltage")} anomalies={analysis.anomalies} currentTime={time} onSeek={(t) => { setTime(t); setPlaying(false); }} />
            <TelemetryChart title="EKF innovation" unit="normalised" color="#f97316" data={chart("ekf_innovation")} anomalies={analysis.anomalies} currentTime={time} onSeek={(t) => { setTime(t); setPlaying(false); }} />
            <TelemetryChart title="IMU acceleration magnitude" unit="m/s²" color="#a78bfa" data={accel} anomalies={analysis.anomalies} currentTime={time} onSeek={(t) => { setTime(t); setPlaying(false); }} />
          </div>
        </div>

        <AnomalySidebar
          anomalies={analysis.anomalies}
          selectedId={selectedId}
          onSelect={selectAnomaly}
          healthScore={analysis.health_score}
          filename={analysis.filename}
          reportUrl={api.reportUrl(analysis.log_id)}
        />
      </div>
    </PageTransition>
  );
}