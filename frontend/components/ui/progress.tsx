"use client";

import { motion, type MotionStyle } from "framer-motion";
import { cn } from "@/lib/utils";

export function Progress({
  value,
  className,
  indicatorClassName,
  indicatorStyle,
}: {
  value: number;
  className?: string;
  indicatorClassName?: string;
  indicatorStyle?: MotionStyle;
}) {
  const clamped = Math.max(0, Math.min(100, Number.isFinite(value) ? value : 0));
  return (
    <div className={cn("h-2 w-full overflow-hidden rounded-full bg-slate-800/90", className)}>
      <motion.div
        className={cn("h-full rounded-full bg-sky-500", indicatorClassName)}
        style={indicatorStyle}
        initial={{ width: 0 }}
        animate={{ width: `${clamped}%` }}
        transition={{ type: "spring", stiffness: 120, damping: 20 }}
      />
    </div>
  );
}