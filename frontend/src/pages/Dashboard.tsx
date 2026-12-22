import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../services/api";
import { useAsync } from "../hooks/useAsync";
import DataStatusBadge from "../components/DataStatusBadge";
import MapPreview from "../components/MapPreview";
import { Badge, Card, Empty, ErrorBox, Spinner, severityTone, statusTone } from "../components/ui";
import { label } from "../utils/roles";

const METRICS: [keyof import("../types").Summary["metrics"], string][] = [
  ["total_villages", "Villages in pilot region"], ["villages_with_flood_observations", "Villages with flood observations"],
  ["reported_incidents", "Reported incidents"], ["verified_incidents", "Verified incidents"],
  ["potentially_affected_infrastructure", "Potentially affected infrastructure"], ["open_relief_requests", "Open relief requests"],
];
const SEV_COLOR: Record<string, string> = { high: "#dc2626", medium: "#d97706", low: "#16a34a", unassessed: "#94a3b8" };

function toRows(o: Record<string, number>) { return Object.entries(o).map(([k, v]) => ({ name: label(k), key: k, value: v })); }

export default function Dashboard() {
  const s = useAsync(() => api.summary());
  const r = useAsync(() => api.recentIncidents(8));
  if (s.loading) return <Spinner label="Loading dashboard…" />;
  if (s.error || !s.data) return <ErrorBox message={s.error || "Dashboard unavailable"} onRetry={s.reload} />;
  const d = s.data;
  const sev = toRows(d.severity_distribution), cat = toRows(d.category_distribution);
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-xl font-semibold">Overview</h1><DataStatusBadge status={d.data_status} />
      </div>
      {d.data_status === "DEMO" && <div className="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">Sample records are loaded for demonstration. These are <strong>not</strong> current flood statistics.</div>}
      {d.data_status === "DATA_UNAVAILABLE" && <div className="rounded-md border border-slate-300 bg-slate-100 p-3 text-sm text-slate-700">No data has been loaded yet. Run the seed command or import datasets.</div>}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-3">
        {METRICS.map(([k, t]) => (
          <div key={k} className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
            <p className="text-2xl font-semibold text-navy-900">{d.metrics[k]}</p><p className="mt-1 text-xs text-slate-600">{t}</p>
          </div>))}
      </div>
      {d.metrics.total_villages === 0 && <p className="text-xs text-slate-500">Village count is 0 because no authentic village dataset has been imported yet; none are fabricated.</p>}

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Severity distribution (reported incidents)">
          {sev.length === 0 ? <Empty>No incidents yet.</Empty> : (
            <div className="h-56"><ResponsiveContainer><BarChart data={sev}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="name" fontSize={12} /><YAxis allowDecimals={false} fontSize={12} /><Tooltip />
              <Bar dataKey="value">{sev.map((x) => <Cell key={x.key} fill={SEV_COLOR[x.key] ?? "#2563eb"} />)}</Bar></BarChart></ResponsiveContainer></div>)}
          <p className="mt-2 text-xs text-slate-500">"Unassessed" means severity has not been set by a reviewer.</p>
        </Card>
        <Card title="Incidents by category">
          {cat.length === 0 ? <Empty>No incidents yet.</Empty> : (
            <div className="h-56"><ResponsiveContainer><BarChart data={cat} layout="vertical" margin={{ left: 40 }}><CartesianGrid strokeDasharray="3 3" /><XAxis type="number" allowDecimals={false} fontSize={12} /><YAxis type="category" dataKey="name" fontSize={11} width={130} /><Tooltip /><Bar dataKey="value" fill="#1d4ed8" /></BarChart></ResponsiveContainer></div>)}
        </Card>
        <Card title="Recent incident reports" action={<Link to="/app/incidents" className="text-xs text-blue-700 underline">All reports</Link>}>
          {r.loading ? <Spinner /> : r.error ? <ErrorBox message={r.error} onRetry={r.reload} /> : !r.data?.items.length ? <Empty>No reports yet.</Empty> : (
            <ul className="divide-y divide-slate-100">{r.data.items.map((i) => (
              <li key={i.id} className="flex items-start justify-between gap-3 py-2 text-sm">
                <div><p className="font-medium">{i.title}</p><p className="text-xs text-slate-500">{i.reference} · {label(i.category)}{i.block ? ` · ${i.block}` : ""}{i.is_demo ? " · DEMO" : ""}</p></div>
                <div className="flex shrink-0 flex-col items-end gap-1"><Badge tone={statusTone(i.status)}>{label(i.status)}</Badge>{i.severity && <Badge tone={severityTone(i.severity)}>{i.severity}</Badge>}</div>
              </li>))}</ul>)}
        </Card>
        <Card title="District summary: incidents by block (Supaul)">
          {d.block_summary.length === 0 ? <Empty>No blocks loaded.</Empty> : (
            <div className="max-h-64 overflow-auto"><table className="w-full text-sm"><thead className="text-left text-xs text-slate-500"><tr><th className="py-1">Block</th><th className="py-1 text-right">Incidents</th></tr></thead>
              <tbody>{d.block_summary.map((b) => <tr key={b.block} className="border-t border-slate-100"><td className="py-1">{b.block}</td><td className="py-1 text-right">{b.incidents}</td></tr>)}</tbody></table></div>)}
        </Card>
        <Card title="Recent AI analysis jobs">
          {d.recent_analyses.length === 0 ? <Empty>No analysis jobs yet. Satellite upload and inference arrive in Phase 5; no trained flood model is configured.</Empty> : (
            <ul className="divide-y divide-slate-100 text-sm">{d.recent_analyses.map((a) => (
              <li key={a.id} className="flex items-center justify-between py-2"><span>{label(a.mode)} · {new Date(a.created_at).toLocaleString()}{a.is_demo ? " · DEMO" : ""}</span><Badge tone={a.status === "completed" ? "green" : a.status === "failed" ? "red" : "slate"}>{a.status}</Badge></li>))}</ul>)}
        </Card>
        <Card title="Map preview" action={<Link to="/app/map" className="text-xs text-blue-700 underline">Open map</Link>}><MapPreview /></Card>
      </div>
      <ul className="list-disc pl-5 text-xs text-slate-500">{d.notes.map((n) => <li key={n}>{n}</li>)}</ul>
    </div>
  );
}
