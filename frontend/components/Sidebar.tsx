"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { motion } from "framer-motion";
import { ThemeToggle } from "./ThemeToggle";

const links = [
  { href: "/", label: "Fleet Overview", icon: "▦" },
  { href: "/upload", label: "Ingest Logs", icon: "⇪" },
  { href: "/compare", label: "Compare", icon: "⇄" },
  { href: "/replay/synthetic-7", label: "3D Replay", icon: "◈" },
];

export function Sidebar() {
  const pathname = usePathname();

  return (
    <aside className="sticky top-0 hidden h-screen w-60 shrink-0 flex-col border-r border-line bg-[#080e1a]/80 px-3 py-5 backdrop-blur-xl lg:flex">
      <div className="px-2">
        <div className="flex items-center gap-2 text-[10px] font-semibold uppercase tracking-[0.25em] text-sky-400">
          <motion.span
            className="h-1.5 w-1.5 rounded-full bg-emerald-400"
            animate={{ opacity: [1, 0.35, 1] }}
            transition={{ duration: 2.2, repeat: Infinity }}
          />
          Air-Gapped
        </div>
        <div className="mt-1 text-sm font-semibold leading-tight text-slate-100">
          UAV Fleet
          <br />
          Flight-Debrief
        </div>
        <div className="mt-1 text-[11px] text-slate-500">Fault Diagnostics Platform v1.0</div>
      </div>

      <nav className="mt-7 space-y-1">
        {links.map((link) => {
          const active = link.href === "/" ? pathname === "/" : pathname.startsWith(link.href.split("/").slice(0, 2).join("/"));
          return (
            <Link
              key={link.href}
              href={link.href}
              className={`relative flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors ${
                active ? "text-sky-100" : "text-slate-400 hover:text-slate-200"
              }`}
            >
              {active ? (
                <motion.span
                  layoutId="sidebar-active"
                  className="absolute inset-0 rounded-lg border border-sky-500/20 bg-sky-500/10"
                  transition={{ type: "spring", stiffness: 260, damping: 26 }}
                />
              ) : null}
              <span className="relative w-4 text-center text-base">{link.icon}</span>
              <span className="relative">{link.label}</span>
            </Link>
          );
        })}
      </nav>

      <div className="mt-auto rounded-lg border border-line bg-slate-900/50 p-3 text-[11px] leading-relaxed text-slate-500">
        <div className="mb-1 flex items-center gap-2 font-semibold text-emerald-400">
          <motion.span
            className="h-1.5 w-1.5 rounded-full bg-emerald-400"
            animate={{ scale: [1, 1.35, 1], opacity: [1, 0.6, 1] }}
            transition={{ duration: 2.4, repeat: Infinity }}
          />
          Offline ready
        </div>
        No CDN, telemetry or external API calls. PX4 ULog + ArduPilot DataFlash.
        <div className="mt-2 flex items-center justify-between">
          <span>Appearance</span>
          <ThemeToggle />
        </div>
      </div>
    </aside>
  );
}