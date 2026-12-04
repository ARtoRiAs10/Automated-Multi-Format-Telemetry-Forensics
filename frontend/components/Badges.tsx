import { severityColor } from "@/lib/api";
import type { Severity } from "@/lib/types";
import { Badge } from "@/components/ui/badge";

export function SeverityBadge({ severity }: { severity: Severity | string }) {
  const color = severityColor(severity);
  const variant =
    severity === "critical"
      ? "critical"
      : severity === "high"
        ? "high"
        : severity === "medium"
          ? "medium"
          : "low";
  return (
    <Badge variant={variant}>
      <span className="h-1.5 w-1.5 rounded-full" style={{ background: color }} />
      {severity}
    </Badge>
  );
}

export function HealthBadge({ score }: { score: number }) {
  const variant = score >= 80 ? "success" : score >= 55 ? "warning" : score >= 30 ? "high" : "critical";
  return <Badge variant={variant}>{score.toFixed(0)} / 100</Badge>;
}