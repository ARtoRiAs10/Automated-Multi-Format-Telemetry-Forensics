import type { HTMLAttributes } from "react";
import { cn } from "@/lib/utils";

const variants = {
  default: "border-sky-500/40 bg-sky-500/15 text-sky-200",
  secondary: "border-line bg-slate-800/70 text-slate-300",
  outline: "border-line bg-transparent text-slate-400",
  success: "border-emerald-500/40 bg-emerald-500/15 text-emerald-300",
  warning: "border-amber-500/40 bg-amber-500/15 text-amber-300",
  destructive: "border-red-500/40 bg-red-500/15 text-red-300",
  critical: "border-red-500/50 bg-red-500/15 text-red-300",
  high: "border-orange-500/50 bg-orange-500/15 text-orange-300",
  medium: "border-yellow-500/50 bg-yellow-500/15 text-yellow-300",
  low: "border-blue-500/50 bg-blue-500/15 text-blue-300",
} as const;

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  variant?: keyof typeof variants;
}

export function Badge({ className, variant = "default", ...props }: BadgeProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide",
        variants[variant],
        className,
      )}
      {...props}
    />
  );
}