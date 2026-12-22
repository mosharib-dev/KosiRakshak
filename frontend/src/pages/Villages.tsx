import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../services/api";
import { useAsync } from "../hooks/useAsync";
import { useAuth } from "../hooks/useAuth";
import PriorityBadge from "../components/PriorityBadge";
import { Badge, Button, Card, Empty, ErrorBox, Spinner, inputCls } from "../components/ui";
import { hasRole } from "../utils/roles";

export default function Villages() {
  const { user } = useAuth();
  const [q, setQ] = useState(""); const [term, setTerm] = useState(""); const [page, setPage] = useState(1);
  const [msg, setMsg] = useState(""); const [busy, setBusy] = useState(false);
  useEffect(() => { const t = setTimeout(() => { setTerm(q); setPage(1); }, 300); return () => clearTimeout(t); }, [q]);
  const list = useAsync(() => api.villages(page, term), [page, term]);
  const canScore = hasRole(user?.role, ["coordinator", "admin"]);

  async function recompute() {
    setBusy(true); setMsg("");
    try { const r = await api.recomputeScores(); setMsg(`Scored ${r.villages_scored} villages.`); list.reload(); }
    catch (e) { setMsg((e as Error).message); } finally { setBusy(false); }
  }
  const d = list.data;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-xl font-semibold">Village Intelligence</h1>
        {canScore && <Button onClick={recompute} disabled={busy}>{busy ? "Scoring…" : "Recompute priority scores"}</Button>}
      </div>
      {msg && <div role="status" className="rounded-md bg-blue-50 p-3 text-sm text-blue-900">{msg}</div>}
      <p className="text-xs text-slate-500">Priority is a preliminary score for deciding where to assess first. It is not a validated risk prediction, and "not scored" or "insufficient data" never means safe.</p>
      <input className={inputCls + " max-w-sm"} placeholder="Search villages" aria-label="Search villages" value={q} onChange={(e) => setQ(e.target.value)} />
      <Card>
        {list.loading ? <Spinner /> : list.error ? <ErrorBox message={list.error} onRetry={list.reload} /> : !d?.items.length ? (
          <Empty>{term ? "No villages match your search." : "No villages loaded. An administrator can import village data (GeoJSON or OpenStreetMap) in Administration."}</Empty>
        ) : (
          <div className="overflow-x-auto"><table className="w-full min-w-[520px] text-sm">
            <thead className="text-left text-xs text-slate-500"><tr><th className="py-1">Village</th><th>Block</th><th>Geometry</th><th>Priority</th></tr></thead>
            <tbody>{d.items.map((v) => (
              <tr key={v.id} className="border-t border-slate-100">
                <td className="py-2"><Link className="text-blue-700 underline" to={`/app/villages/${v.id}`}>{v.name}</Link>{v.is_demo && <span className="ml-2"><Badge tone="amber">DEMO</Badge></span>}</td>
                <td>{v.block ?? <span className="text-slate-400">Unassigned</span>}</td>
                <td>{v.has_boundary ? "Boundary" : "Point only"}</td>
                <td><PriorityBadge priority={v.priority} score={v.score} /></td>
              </tr>))}</tbody></table></div>)}
        {d && d.total > d.page_size && (
          <div className="mt-3 flex items-center justify-between text-sm">
            <Button variant="ghost" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>Previous</Button>
            <span>Page {d.page} of {Math.ceil(d.total / d.page_size)} · {d.total} villages</span>
            <Button variant="ghost" disabled={page * d.page_size >= d.total} onClick={() => setPage((p) => p + 1)}>Next</Button>
          </div>)}
      </Card>
    </div>
  );
}
