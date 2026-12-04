"use client";

import { motion } from "framer-motion";
import { CartesianGrid, Line, LineChart, ReferenceArea, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { severityColor } from "@/lib/api";
import type { Anomaly } from "@/lib/types";
import { Card } from "@/components/ui/card";

export interface ChartPoint {
  t: number;
  value: number;
}

export function TelemetryChart({
  title,
  unit,
  data,
  color = "#38bdf8",
  anomalies = [],
  currentTime,
  onSeek,
}: {
  title: string;
  unit?: string;
  data: ChartPoint[];
  color?: string;
  anomalies?: Anomaly[];
  currentTime: number;
  onSeek?: (time: number) => void;
}) {
  return (
    <motion.div whileHover={{ y: -2 }} transition={{ type: "spring", stiffness: 220, damping: 20 }}>
      <Card className="p-3">
        <div className="mb-1 flex items-center justify-between">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">{title}</div>
          {unit ? <div className="text-[10px] text-slate-600">{unit}</div> : null}
        </div>
        <div className="h-40">
          {data.length > 1 ? (
            <ResponsiveContainer width="100%" height="100%">
              <LineChart
                data={data}
                margin={{ left: -22, right: 6, top: 6, bottom: 0 }}
                onClick={(event) => {
                  const label = (event as unknown as { activeLabel?: number | string })?.activeLabel;
                  if (label !== undefined && onSeek) onSeek(Number(label));
                }}
              >
                <CartesianGrid stroke="#1e2b42" vertical={false} />
                <XAxis dataKey="t" type="number" domain={["dataMin", "dataMax"]} stroke="#64748b" fontSize={10} tickFormatter={(v) => `${Number(v).toFixed(0)}s`} />
                <YAxis stroke="#64748b" fontSize={10} width={44} />
                <Tooltip
                  contentStyle={{ background: "#0b1220", border: "1px solid #1e2b42", fontSize: 11 }}
                  labelFormatter={(v) => `T+${Number(v).toFixed(1)}s`}
                />
                {anomalies.map((anomaly) => (
                  <ReferenceArea
                    key={anomaly.id}
                    x1={anomaly.start_s}
                    x2={anomaly.end_s}
                    fill={severityColor(anomaly.severity)}
                    fillOpacity={0.12}
                    stroke={severityColor(anomaly.severity)}
                    strokeOpacity={0.35}
                  />
                ))}
                <ReferenceLine x={currentTime} stroke="#e2e8f0" strokeDasharray="3 3" strokeOpacity={0.55} />
                <Line type="monotone" dataKey="value" stroke={color} dot={false} strokeWidth={1.6} isAnimationActive={false} />
              </LineChart>
            </ResponsiveContainer>
          ) : (
            <div className="flex h-full items-center justify-center text-xs text-slate-600">No data</div>
          )}
        </div>
      </Card>
    </motion.div>
  );
}