import { label } from "../utils/roles";
import { Badge } from "./ui";

/** Every AI output is shown as a suggestion, never as a decision. */
export default function AiSuggestion({ category, confidence, severity, keywords, action }: {
  category: string | null | undefined; confidence: number | null | undefined; severity?: string | null;
  keywords?: string[]; action?: { label: string; onClick: () => void };
}) {
  if (!category) return null;
  return (
    <div className="rounded-md border border-indigo-200 bg-indigo-50 p-3 text-sm text-indigo-950" aria-label="AI suggestion">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone="blue">AI suggestion</Badge>
        <span className="font-medium">{label(category)}</span>
        {confidence != null && <span className="text-xs text-indigo-800">model probability {Math.round(confidence * 100)}%</span>}
      </div>
      {severity && <p className="mt-1 text-xs">Suggested severity (rule-based, not validated): {label(severity)}</p>}
      {keywords && keywords.length > 0 && <p className="mt-1 text-xs">Words that influenced it: {keywords.join(", ")}</p>}
      <p className="mt-1 text-xs text-indigo-800">Not authoritative. A coordinator makes the final decision.</p>
      {action && <button type="button" onClick={action.onClick} className="mt-2 text-xs font-medium underline">{action.label}</button>}
    </div>
  );
}
