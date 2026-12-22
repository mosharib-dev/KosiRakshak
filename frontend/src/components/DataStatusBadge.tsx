import type { DataStatus } from "../types";

const MAP: Record<DataStatus, [string, string]> = {
  LIVE: ["LIVE DATA", "bg-green-100 text-green-800 border-green-300"],
  HISTORICAL: ["HISTORICAL DATA", "bg-blue-100 text-blue-800 border-blue-300"],
  DEMO: ["DEMO DATA", "bg-amber-100 text-amber-900 border-amber-300"],
  DATA_UNAVAILABLE: ["DATA UNAVAILABLE", "bg-slate-100 text-slate-700 border-slate-300"],
};
export default function DataStatusBadge({ status }: { status: DataStatus }) {
  const [text, cls] = MAP[status] ?? MAP.DATA_UNAVAILABLE;
  return <span title="Origin of the data shown on this page" className={`inline-block rounded border px-2 py-0.5 text-xs font-semibold tracking-wide ${cls}`}>{text}</span>;
}
