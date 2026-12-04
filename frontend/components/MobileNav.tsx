"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { AnimatePresence, motion } from "framer-motion";
import { useState } from "react";
import { ThemeToggle } from "./ThemeToggle";

const links = [
  { href: "/", label: "Fleet Overview", icon: "▦" },
  { href: "/upload", label: "Ingest Logs", icon: "⇪" },
  { href: "/compare", label: "Compare", icon: "⇄" },
  { href: "/replay/synthetic-7", label: "3D Replay", icon: "◈" },
];

export function MobileNav() {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);

  return (
    <>
      <div className="fixed inset-x-0 top-0 z-40 flex items-center justify-between border-b border-line bg-[#080e1a]/90 px-4 py-3 backdrop-blur-xl lg:hidden">
        <Link href="/" className="text-sm font-semibold text-slate-100">
          UAV Fleet <span className="text-sky-400">Debrief</span>
        </Link>
        <div className="flex items-center gap-2">
          <ThemeToggle />
          <button
            type="button"
            aria-label="Open navigation"
            onClick={() => setOpen((value) => !value)}
            className="flex h-8 w-8 items-center justify-center rounded-lg border border-line bg-slate-900/60 text-slate-300"
          >
            ☰
          </button>
        </div>
      </div>
      <AnimatePresence>
        {open ? (
          <>
            <motion.div
              className="fixed inset-0 z-40 bg-black/60 lg:hidden"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={() => setOpen(false)}
            />
            <motion.nav
              className="fixed left-3 top-16 z-50 w-64 rounded-xl border border-line bg-[#080e1a]/95 p-2 shadow-2xl lg:hidden"
              initial={{ opacity: 0, y: -8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -8 }}
            >
              {links.map((link) => {
                const active = link.href === "/" ? pathname === "/" : pathname.startsWith(link.href.split("/").slice(0, 2).join("/"));
                return (
                  <Link
                    key={link.href}
                    href={link.href}
                    onClick={() => setOpen(false)}
                    className={`flex items-center gap-3 rounded-lg px-3 py-2 text-sm ${active ? "bg-sky-500/15 text-sky-100" : "text-slate-400"}`}
                  >
                    <span className="w-4 text-center">{link.icon}</span>
                    {link.label}
                  </Link>
                );
              })}
            </motion.nav>
          </>
        ) : null}
      </AnimatePresence>
    </>
  );
}