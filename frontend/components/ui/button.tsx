import { forwardRef, type ButtonHTMLAttributes } from "react";
import { cn } from "@/lib/utils";

const base =
  "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-lg text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-400/70 focus-visible:ring-offset-2 focus-visible:ring-offset-[#070c16] disabled:pointer-events-none disabled:opacity-50";

const variants = {
  default: "border border-sky-500/40 bg-sky-500/15 text-sky-100 hover:bg-sky-500/25",
  secondary: "border border-line bg-slate-800/70 text-slate-100 hover:bg-slate-700/70",
  outline: "border border-line bg-transparent text-slate-200 hover:bg-slate-800/60",
  ghost: "border border-transparent text-slate-300 hover:bg-slate-800/60 hover:text-slate-100",
  destructive: "border border-red-500/40 bg-red-500/15 text-red-200 hover:bg-red-500/25",
} as const;

const sizes = {
  sm: "h-8 px-3 text-xs",
  md: "h-9 px-3.5",
  lg: "h-11 px-5 text-base",
  icon: "h-9 w-9",
} as const;

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: keyof typeof variants;
  size?: keyof typeof sizes;
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant = "default", size = "md", type = "button", ...props }, ref) => (
    <button ref={ref} type={type} className={cn(base, variants[variant], sizes[size], className)} {...props} />
  ),
);
Button.displayName = "Button";