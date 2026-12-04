"use client";

export default function GlobalError({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <html lang="en">
      <body style={{ margin: 0, background: "#070c16", color: "#e5e7eb", fontFamily: "system-ui, sans-serif" }}>
        <div style={{ maxWidth: 640, margin: "15vh auto", padding: 24, textAlign: "center" }}>
          <h1 style={{ fontSize: 22 }}>UAV Fleet Debrief</h1>
          <p style={{ color: "#94a3b8", fontSize: 14 }}>{error.message || "A fatal client error occurred."}</p>
          <button
            type="button"
            onClick={reset}
            style={{ marginTop: 12, padding: "8px 14px", borderRadius: 8, border: "1px solid #1e2b42", background: "#0b1220", color: "#e5e7eb" }}
          >
            Restart
          </button>
        </div>
      </body>
    </html>
  );
}