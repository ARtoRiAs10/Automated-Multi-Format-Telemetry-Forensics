import type { Metadata } from "next";
import "./globals.css";
import { AmbientBackground } from "@/components/AmbientBackground";
import { AppProviders } from "@/components/app-providers";
import { MobileNav } from "@/components/MobileNav";
import { Sidebar } from "@/components/Sidebar";
import { ThemeProvider } from "@/components/ThemeProvider";

export const metadata: Metadata = {
  title: "UAV Fleet Flight-Debrief & Fault Diagnostics",
  description: "Air-gapped multi-format UAV flight-log diagnostics, 3D replay and compliance reporting.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-ink font-sans text-slate-200 antialiased">
        <ThemeProvider>
          <AppProviders>
            <AmbientBackground />
            <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[60] focus:rounded-lg focus:bg-sky-500/20 focus:px-3 focus:py-2 focus:text-sm focus:text-sky-100">
              Skip to content
            </a>
            <MobileNav />
            <div className="relative flex min-h-screen">
              <Sidebar />
              <main id="main" className="min-w-0 flex-1 px-4 pb-8 pt-16 sm:px-6 lg:px-8 lg:pt-5">
                {children}
              </main>
            </div>
          </AppProviders>
        </ThemeProvider>
      </body>
    </html>
  );
}