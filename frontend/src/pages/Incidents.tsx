import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { api, ApiError } from "../services/api";
import { useAsync } from "../hooks/useAsync";
import { useAuth } from "../hooks/useAuth";
import DataStatusBadge from "../components/DataStatusBadge";
import { Badge, Button, Card, Empty, ErrorBox, Spinner, inputCls, severityTone, statusTone } from "../components/ui";
import { hasRole, label } from "../utils/roles";
import { STATUS_LABEL } from "../utils/incidents";
import type { IncidentStatus, TrackResult } from "../types";

export default function Incidents() {
  const { user } = useAuth();
  const staff = hasRole(user?.role, ["coordinator", "admin"]);
  const [status, setStatus] = useState(""); const [category, setCategory] = useState(""); const [severity, setSeverity] = useState("");
  const [q, setQ] = useState(""); const [term, setTerm] = useState(""); const [page, setPage] = useState(1);
  const [ref, setRef] = useState(""); const [tracked, setTracked] = useState<TrackResult | null>(null); const [trackErr, setTrackErr] = useState("");
  const options = useAsync(() => api.incidentOptions());

  useEffect(() => { const t = setTimeout(() => { setTerm(q); setPage(1); }, 300); return () => clearTimeout(t); }, [q]);
  useEffect(() => setPage(1), [status, category, severity]);
  const list = useAsync(() => api.incidents({ status: staff ? status : undefined, category, severity: staff ? severity : undefined, q: term, page }),
    [status, category, severity, term, page, staff]);

  async function track(e: FormEvent) {
    e.preventDefault(); setTrackErr(""); setTracked(null);
    if (!ref.trim()) return setTrackErr("Enter the reference you were given, for example INC-1A2B3C4D.");
    try { setTracked(await api.trackIncident(ref)); }
    catch (x) { setTrackErr(x instanceof ApiError ? x.message : "Could not check the reference."); }
  }

  const d = list.data;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">Incident Reports</h1>
          <p className="text-sm text-slate-600">{staff ? "All reports, including unverified ones. Unverified reports are not public." : "Verified community reports. Unverified reports are not shown here."}</p>
        </div>
        <div className="flex items-center gap-2">{list.data?.items.some((i) => i.is_demo) && <DataStatusBadge status="DEMO" />}<Link to="/app/incidents/new"><Button>Report an incident</Button></Link></div>
      </div>

      <Card title="Check a report by reference">
        <form onSubmit={track} className="flex flex-wrap items-end gap-2">
          <label className="text-sm">Reference
            <input className={inputCls + " w-56 font-mono uppercase"} value={ref} onChange={(e) => setRef(e.target.value)} placeholder="INC-XXXXXXXX" maxLength={20} /></label>
          <Button type="submit" variant="ghost">Check status</Button>
        </form>
        {trackErr && <div className="mt-3"><ErrorBox message={trackErr} /></div>}
        {tracked && (
          <div role="status" className="mt-3 rounded-md bg-slate-50 p-3 text-sm">
            <p><strong>{tracked.title}</strong> · <span className="font-mono">{tracked.reference}</span></p>
            <p className="mt-1"><Badge tone={statusTone(tracked.status)}>{STATUS_LABEL[tracked.status]}</Badge> <span className="ml-2">{tracked.status_explanation}</span></p>
            <p className="mt-1 text-xs text-slate-500">Last updated {new Date(tracked.updated_at).toLocaleString()}</p>
          </div>
        )}
      </Card>

      <div className="flex flex-wrap gap-2">
        <input className={inputCls + " max-w-xs"} placeholder="Search titles" aria-label="Search titles" value={q} onChange={(e) => setQ(e.target.value)} />
        <select className={inputCls + " max-w-[180px]"} aria-label="Category" value={category} onChange={(e) => setCategory(e.target.value)}>
          <option value="">All categories</option>
          {options.data?.categories.map((c) => <option key={c.value} value={c.value}>{c.label}</option>)}
        </select>
        {staff && <>
          <select className={inputCls + " max-w-[170px]"} aria-label="Status" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">All statuses</option>
            {(Object.keys(STATUS_LABEL) as IncidentStatus[]).map((s) => <option key={s} value={s}>{STATUS_LABEL[s]}</option>)}
          </select>
          <select className={inputCls + " max-w-[150px]"} aria-label="Severity" value={severity} onChange={(e) => setSeverity(e.target.value)}>
            <option value="">Any severity</option><option value="high">High</option><option value="medium">Medium</option><option value="low">Low</option>
          </select>
        </>}
      </div>

      <Card>
        {list.loading ? <Spinner /> : list.error ? <ErrorBox message={list.error} onRetry={list.reload} /> : !d?.items.length ? (
          <Empty>{term || category || status || severity ? "No reports match these filters." : staff ? "No reports yet." : "No verified reports are published yet."}</Empty>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] text-sm">
              <thead className="text-left text-xs text-slate-500"><tr><th className="py-1">Reference</th><th>Title</th><th>Category</th><th>Block</th><th>Status</th><th>Severity</th><th>Reported</th></tr></thead>
              <tbody>{d.items.map((i) => (
                <tr key={i.id} className="border-t border-slate-100 align-top">
                  <td className="py-2 font-mono text-xs"><Link className="text-blue-700 underline" to={`/app/incidents/${i.id}`}>{i.reference}</Link>{i.is_demo && <span className="ml-1"><Badge tone="amber">DEMO</Badge></span>}</td>
                  <td>{i.title}{i.photo_count > 0 && <span className="ml-1 text-xs text-slate-500">· {i.photo_count} photo{i.photo_count > 1 ? "s" : ""}</span>}</td>
                  <td>{label(i.category)}{staff && i.ai_category && i.ai_category !== i.category && <span className="block text-xs text-indigo-700">AI suggested: {label(i.ai_category)}</span>}</td>
                  <td>{i.block ?? <span className="text-slate-400">Not given</span>}</td>
                  <td><Badge tone={statusTone(i.status)}>{STATUS_LABEL[i.status]}</Badge></td>
                  <td>{i.severity ? <Badge tone={severityTone(i.severity)}>{label(i.severity)}</Badge> : <span className="text-slate-400">Not set</span>}</td>
                  <td className="whitespace-nowrap text-xs">{new Date(i.created_at).toLocaleDateString()}</td>
                </tr>))}</tbody>
            </table>
          </div>
        )}
        {d && d.total > d.page_size && (
          <div className="mt-3 flex items-center justify-between text-sm">
            <Button variant="ghost" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>Previous</Button>
            <span>Page {d.page} of {Math.ceil(d.total / d.page_size)} · {d.total} reports</span>
            <Button variant="ghost" disabled={page * d.page_size >= d.total} onClick={() => setPage((p) => p + 1)}>Next</Button>
          </div>)}
      </Card>
      <p className="text-xs text-slate-500">Reports are community information. They are not official warnings and are not verified until a coordinator marks them so.</p>
    </div>
  );
}
