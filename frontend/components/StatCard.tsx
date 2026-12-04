"use client";

import { motion } from "framer-motion";
import type { ReactNode } from "react";
import { Card } from "@/components/ui/card";
import { AnimatedNumber } from "@/components/ui/animated-number";
import { cn } from "@/lib/utils";

export function StatCard({
  label,
  value,
  hint,
  accent = "#38bdf8",
  icon,
  numeric,
  decimals = 0,
  className,
}: {
  label: string;
  value?: ReactNode;
  hint?: string;
  accent?: string;
  icon?: ReactNode;
  numeric?: number;
  decimals?: number;
  className?: string;
}) {
  return (
    <motion.div whileHover={{ y: -3 }} transition={{ type: "spring", stiffness: 220, damping: 20 }}>
      <Card className={cn("group relative overflow-hidden p-4", className)}>
        <motion.div
          className="absolute inset-x-0 top-0 h-0.5 origin-left"
          style={{ background: accent }}
          initial={{ scaleX: 0 }}
          animate={{ scaleX: 1 }}
          transition={{ duration: 0.6, ease: "easeOut" }}
        />
        <div
          className="pointer-events-none absolute -right-10 -top-10 h-24 w-24 rounded-full opacity-0 blur-2xl transition-opacity duration-300 group-hover:opacity-30"
          style={{ background: accent }}
        />
        <div className="flex items-start justify-between">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">{label}</div>
          {icon ? (
            <div className="text-lg" style={{ color: accent }}>
              {icon}
            </div>
          ) : null}
        </div>
        <div className="mt-2 text-2xl font-semibold text-slate-100">
          {numeric !== undefined ? <AnimatedNumber value={numeric} decimals={decimals} /> : value}
        </div>
        {hint ? <div className="mt-1 text-[11px] text-slate-500">{hint}</div> : null}
      </Card>
    </motion.div>
  );
}