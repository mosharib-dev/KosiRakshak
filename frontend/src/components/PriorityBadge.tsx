import type { Priority } from "../types";
import { Badge } from "./ui";

export default function PriorityBadge({ priority, score }: { priority: Priority | undefined; score?: number | null }) {
  if (!priority) return <Badge tone="slate">Not scored</Badge>;
  if (priority === "insufficient_data") return <Badge tone="slate">Insufficient data</Badge>;
  const tone = priority === "high" ? "red" : priority === "medium" ? "amber" : "green";
  return <Badge tone={tone}>{priority[0].toUpperCase() + priority.slice(1)} priority{score != null ? ` · ${score.toFixed(2)}` : ""}</Badge>;
}
