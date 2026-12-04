"use client";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";

export default function ErrorPage({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <Card className="mx-auto mt-16 max-w-xl p-8 text-center">
      <div className="text-3xl text-red-400">⚠</div>
      <h1 className="mt-2 text-xl font-semibold text-slate-100">Unable to render this view</h1>
      <p className="mt-2 text-sm text-slate-500">{error.message || "An unexpected client error occurred."}</p>
      <div className="mt-4 flex justify-center gap-2">
        <Button onClick={reset}>Try again</Button>
        <a className="btn" href="/">
          Back to fleet
        </a>
      </div>
      {error.digest ? <div className="mt-3 font-mono text-[10px] text-slate-600">digest: {error.digest}</div> : null}
    </Card>
  );
}