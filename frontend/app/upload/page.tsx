"use client";

import Link from "next/link";
import { useCallback, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { api } from "@/lib/api";
import type { Analysis, FleetSummary } from "@/lib/types";
import { HealthBadge, SeverityBadge } from "@/components/Badges";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { MotionItem, MotionSection, PageTransition } from "@/components/ui/motion";
import { Progress } from "@/components/ui/progress";

type Result = { filename: string; analysis?: Analysis; error?: string };

export default function UploadPage() {
  const [files, setFiles] = useState<File[]>([]);
  const [fallback, setFallback] = useState(false);
  const [batch, setBatch] = useState(false);
  const [busy, setBusy] = useState(false);
  const [results, setResults] = useState<Result[]>([]);
  const [dragging, setDragging] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const [scanPath, setScanPath] = useState("/data/logs");
  const [scanLimit, setScanLimit] = useState(100);
  const [scanBusy, setScanBusy] = useState(false);
  const [scanResult, setScanResult] = useState<FleetSummary | null>(null);
  const [scanError, setScanError] = useState<string | null>(null);

  const addFiles = useCallback((incoming: FileList | File[]) => {
    const next = Array.from(incoming).filter((f) => /\.(ulg|bin|dat|log)$/i.test(f.name));
    setFiles((prev) => [...prev, ...next].slice(0, 100));
  }, []);

  const run = async () => {
    if (!files.length) return;
    setBusy(true);
    setResults([]);
    try {
      if (batch) {
        const fleet = await api.ingestBatch(files);
        setResults(
          fleet.logs.map((log) => ({
            filename: log.filename,
            analysis: {
              log_id: log.log_id,
              filename: log.filename,
              source: log.source,
              vehicle: log.vehicle,
              duration_s: log.duration_s,
              start_time_utc: log.start_time_utc,
              sample_rate_hz: 0,
              health_score: log.health_score,
              severity_counts: log.severity_counts,
              anomaly_count: log.anomaly_count,
              anomalies_by_type: {},
              anomalies: [],
              detectors: [],
              metadata: {},
            },
          })),
        );
      } else {
        const settled = await Promise.all(
          files.map(async (file) => {
            try {
              const response = await api.ingest(file, fallback);
              return { filename: file.name, analysis: response.analysis };
            } catch (error) {
              return { filename: file.name, error: error instanceof Error ? error.message : String(error) };
            }
          }),
        );
        setResults(settled);
      }
    } catch (error) {
      setResults([{ filename: "batch analysis", error: error instanceof Error ? error.message : String(error) }]);
    } finally {
      setBusy(false);
    }
  };

  const loadSynthetic = async () => {
    setBusy(true);
    try {
      const response = await api.synthetic(7);
      setResults([{ filename: "synthetic demo", analysis: response.analysis }]);
    } catch (error) {
      setResults([{ filename: "synthetic demo", error: error instanceof Error ? error.message : String(error) }]);
    } finally {
      setBusy(false);
    }
  };

  const runScan = async () => {
    setScanBusy(true);
    setScanError(null);
    try {
      setScanResult(await api.scanDirectory(scanPath, scanLimit));
    } catch (error) {
      setScanResult(null);
      setScanError(error instanceof Error ? error.message : String(error));
    } finally {
      setScanBusy(false);
    }
  };

  return (
    <PageTransition className="mx-auto max-w-5xl space-y-5">
      <header>
        <div className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.25em] text-sky-400">
          <motion.span
            className="h-1.5 w-1.5 rounded-full bg-sky-400"
            animate={{ scale: [1, 1.4, 1], opacity: [1, 0.5, 1] }}
            transition={{ duration: 2, repeat: Infinity }}
          />
          Ingestion
        </div>
        <h1 className="mt-1 text-2xl font-semibold text-slate-100">Ingest flight logs</h1>
        <p className="mt-1 text-sm text-slate-500">
          PX4 ULog and ArduPilot DataFlash are decoded locally. Nothing leaves this workstation.
        </p>
      </header>

      <MotionSection className="grid gap-3 lg:grid-cols-[1.4fr_1fr]">
        <MotionItem>
          <motion.div
            whileHover={{ scale: 1.003 }}
            transition={{ type: "spring", stiffness: 200, damping: 20 }}
          >
            <Card
              className={`flex min-h-[280px] flex-col items-center justify-center gap-3 border-dashed p-10 text-center transition-colors ${
                dragging ? "border-sky-400 bg-sky-500/10" : ""
              }`}
              onDragOver={(event) => {
                event.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={(event) => {
                event.preventDefault();
                setDragging(false);
                addFiles(event.dataTransfer.files);
              }}
            >
              <motion.div
                className="text-4xl text-sky-400"
                animate={dragging ? { y: [0, -8, 0], scale: [1, 1.08, 1] } : { y: 0, scale: 1 }}
                transition={{ duration: 0.6 }}
              >
                ⇪
              </motion.div>
              <div className="text-sm text-slate-300">Drop .ulg / .bin / .dat / .log files here</div>
              <div className="text-[11px] text-slate-500">Up to 100 files per batch · 256 MB per log</div>
              <div className="mt-2 flex flex-wrap justify-center gap-2">
                <Button onClick={() => inputRef.current?.click()}>Choose files</Button>
                <Button variant="secondary" onClick={() => void loadSynthetic()} disabled={busy}>
                  Load synthetic fault demo
                </Button>
                <input
                  ref={inputRef}
                  type="file"
                  multiple
                  accept=".ulg,.bin,.dat,.log"
                  className="hidden"
                  onChange={(event) => event.target.files && addFiles(event.target.files)}
                />
              </div>
            </Card>
          </motion.div>
        </MotionItem>

        <MotionItem>
          <Card className="h-full p-4">
            <CardTitle className="mb-3">Analysis mode</CardTitle>
            <div className="space-y-3 text-sm">
              <label className="flex cursor-pointer items-center justify-between rounded-lg border border-line bg-slate-900/40 px-3 py-2">
                <span className="text-slate-300">Fleet batch mode</span>
                <input type="checkbox" checked={batch} onChange={(e) => setBatch(e.target.checked)} className="h-4 w-4 accent-sky-500" />
              </label>
              <label className="flex cursor-pointer items-center justify-between rounded-lg border border-line bg-slate-900/40 px-3 py-2">
                <span className="text-slate-300">Synthetic fallback on decode error</span>
                <input type="checkbox" checked={fallback} onChange={(e) => setFallback(e.target.checked)} className="h-4 w-4 accent-sky-500" />
              </label>
            </div>
            <div className="mt-4 flex items-center justify-between gap-2">
              <Badge variant={files.length ? "default" : "secondary"}>{files.length} file(s) queued</Badge>
              <Button onClick={() => void run()} disabled={!files.length || busy}>
                {busy ? "Analysing…" : "Analyse"}
              </Button>
            </div>
          </Card>
        </MotionItem>
      </MotionSection>

      <MotionItem>
        <Card className="p-4">
          <div className="mb-3 flex items-center justify-between">
            <CardTitle>Scan mounted directory</CardTitle>
            <Badge variant="secondary">server-side</Badge>
          </div>
          <div className="flex flex-wrap items-end gap-2">
            <label className="min-w-[220px] flex-1 text-[11px] text-slate-500">
              Trusted local path
              <input
                value={scanPath}
                onChange={(event) => setScanPath(event.target.value)}
                placeholder="/data/logs"
                className="mt-1 h-9 w-full rounded-lg border border-line bg-slate-950/50 px-3 text-sm text-slate-200 placeholder:text-slate-600 focus:border-sky-500/50 focus:outline-none"
              />
            </label>
            <label className="w-24 text-[11px] text-slate-500">
              Limit
              <input
                type="number"
                min={1}
                max={500}
                value={scanLimit}
                onChange={(event) => setScanLimit(Number(event.target.value))}
                className="mt-1 h-9 w-full rounded-lg border border-line bg-slate-950/50 px-3 text-sm text-slate-200 focus:border-sky-500/50 focus:outline-none"
              />
            </label>
            <Button onClick={() => void runScan()} disabled={scanBusy || !scanPath.trim()}>
              {scanBusy ? "Scanning…" : "Scan fleet"}
            </Button>
          </div>
          {scanError ? <div className="mt-3 text-[11px] text-red-400">{scanError}</div> : null}
          {scanResult ? (
            <div className="mt-3 flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
              <Badge variant="success">{scanResult.log_count} logs</Badge>
              <Badge variant="warning">{scanResult.total_anomalies} anomalies</Badge>
              <span>health {scanResult.fleet_health_score.toFixed(1)}</span>
              {scanResult.errors?.length ? <span className="text-red-400">{scanResult.errors.length} decode errors</span> : null}
            </div>
          ) : null}
        </Card>
      </MotionItem>

      {files.length ? (
        <Card className="overflow-hidden">
          <div className="border-b border-line px-4 py-3">
            <CardTitle>Queue</CardTitle>
          </div>
          <ul className="divide-y divide-line">
            {files.map((file, index) => (
              <motion.li
                key={`${file.name}-${index}`}
                initial={{ opacity: 0, x: -8 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ delay: index * 0.02 }}
                className="flex items-center justify-between gap-3 px-4 py-2 text-sm"
              >
                <span className="min-w-0 truncate text-slate-300">{file.name}</span>
                <span className="text-[11px] text-slate-500">{(file.size / 1024 / 1024).toFixed(2)} MB</span>
                <button
                  className="text-red-400 hover:text-red-300"
                  onClick={() => setFiles((prev) => prev.filter((_, i) => i !== index))}
                >
                  Remove
                </button>
              </motion.li>
            ))}
          </ul>
        </Card>
      ) : null}

      <AnimatePresence>
        {results.length ? (
          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 8 }}
          >
            <Card className="overflow-hidden">
              <div className="flex items-center justify-between border-b border-line px-4 py-3">
                <CardTitle>Analysis results</CardTitle>
                <Badge variant="secondary">{results.length} result(s)</Badge>
              </div>
              <ul className="divide-y divide-line">
                {results.map((result, index) => (
                  <motion.li
                    key={`${result.filename}-${index}`}
                    initial={{ opacity: 0, y: 8 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: index * 0.04 }}
                    className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-sm"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="truncate font-medium text-slate-200">{result.filename}</div>
                      {result.error ? <div className="text-[11px] text-red-400">{result.error}</div> : null}
                      {result.analysis ? (
                        <div className="mt-2 max-w-xs">
                          <Progress
                            value={result.analysis.health_score}
                            className="h-1.5"
                            indicatorStyle={{ background: result.analysis.health_score >= 80 ? "#22c55e" : result.analysis.health_score >= 55 ? "#eab308" : "#ef4444" }}
                          />
                        </div>
                      ) : null}
                    </div>
                    {result.analysis ? (
                      <div className="flex flex-wrap items-center gap-2">
                        <HealthBadge score={result.analysis.health_score} />
                        <span className="text-[11px] text-slate-500">{result.analysis.anomaly_count} anomalies</span>
                        {result.analysis.anomalies.slice(0, 2).map((anomaly) => (
                          <SeverityBadge key={anomaly.id} severity={anomaly.severity} />
                        ))}
                        <Link className="text-sky-400 hover:text-sky-300" href={`/replay/${result.analysis.log_id}`}>
                          Replay →
                        </Link>
                        <a className="text-emerald-400 hover:text-emerald-300" href={api.reportUrl(result.analysis.log_id)}>
                          PDF
                        </a>
                      </div>
                    ) : null}
                  </motion.li>
                ))}
              </ul>
            </Card>
          </motion.div>
        ) : null}
      </AnimatePresence>
    </PageTransition>
  );
}