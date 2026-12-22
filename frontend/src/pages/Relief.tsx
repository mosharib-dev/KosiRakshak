import { useState, type FormEvent } from "react";
import Insights from "../components/Insights";
import { Link } from "react-router-dom";
import { api, ApiError } from "../services/api";
import { useAsync } from "../hooks/useAsync";
import { Badge, Button, Card, Empty, ErrorBox, Spinner, inputCls, severityTone, statusTone } from "../components/ui";
import { label } from "../utils/roles";
import { STATUS_LABEL } from "../utils/incidents";
import type { ReliefQueueItem } from "../types";

const PRIORITY_TONE = (p: number) => (p <= 1 ? "red" : p === 2 ? "amber" : "slate") as "red" | "amber" | "slate";
const PRIORITY_TEXT = (p: number) => (p <= 1 ? "Urgent" : p === 2 ? "High" : "Routine");

export default function Relief() {
  const data = useAsync(() => api.reliefPriorities());
  const vols = useAsync(() => api.volunteers());
  const d = data.data;

  return (
    <div className="space-y-4">
      <Insights />
      <div>
        <h1 className="text-xl font-semibold">Relief Coordination</h1>
        <p className="text-sm text-slate-600">Queue order is a preliminary aid. It does not dispatch rescue teams. Check each report before acting on it.</p>
      </div>

      {data.loading ? <Spinner /> : data.error ? <ErrorBox message={data.error} onRetry={data.reload} /> : d && (
        <>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Stat label="Pending reports" value={d.summary.pending_reports} hint="Waiting for review" />
            <Stat label="Verified incidents" value={d.summary.verified_incidents} hint="Published and verified" />
            <Stat label="Open requests" value={d.summary.open_requests} hint="Open or in progress" />
            <Stat label="Urgent open" value={d.summary.high_priority_open} hint="Priority 1" tone="red" />
          </div>

          <Card title={`Priority queue (${d.queue.length})`}>
            {d.queue.length === 0 ? <Empty>No open relief requests. Verified high or medium severity reports and rescue requests appear here.</Empty> : (
              <div className="space-y-3">
                {d.queue.map((q) => <QueueRow key={q.id} item={q} volunteers={vols.data?.items ?? []} onDone={data.reload} />)}
              </div>)}
          </Card>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card title="Access problems by block">
              <p className="mb-2 text-xs text-slate-500">Road and bridge reports that are pending or verified. Unverified reports can be wrong.</p>
              {d.access_problems_by_block.length === 0 ? <Empty>No road or bridge reports.</Empty> : (
                <ul className="space-y-1 text-sm">{d.access_problems_by_block.map((b) => (
                  <li key={b.block} className="flex justify-between border-b border-slate-100 py-1"><span>{b.block}</span><span>{b.reports}</span></li>))}</ul>)}
            </Card>
            <Card title="Recent activity">
              {d.recent_activity.length === 0 ? <Empty>No recent incident activity.</Empty> : (
                <ul className="space-y-2 text-sm">{d.recent_activity.map((a, i) => (
                  <li key={i}><span className="font-medium">{label(a.action.replace(/\./g, " "))}</span>
                    <span className="text-xs text-slate-500"> · {new Date(a.created_at).toLocaleString()}</span></li>))}</ul>)}
            </Card>
          </div>
          <p className="text-xs text-slate-500">{d.note}</p>
        </>
      )}
    </div>
  );
}

function Stat({ label: l, value, hint, tone }: { label: string; value: number; hint: string; tone?: "red" }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
      <p className="text-xs text-slate-500">{l}</p>
      <p className={`mt-1 text-2xl font-semibold ${tone === "red" && value > 0 ? "text-red-700" : "text-slate-900"}`}>{value}</p>
      <p className="text-xs text-slate-500">{hint}</p>
    </div>
  );
}

function QueueRow({ item, volunteers, onDone }: { item: ReliefQueueItem; volunteers: { id: string; name: string }[]; onDone: () => void }) {
  const [volunteer, setVolunteer] = useState(""); const [assignNotes, setAssignNotes] = useState("");
  const [status, setStatus] = useState<"" | "fulfilled" | "closed">(""); const [resolution, setResolution] = useState("");
  const [busy, setBusy] = useState(false); const [err, setErr] = useState("");

  async function assign(e: FormEvent) {
    e.preventDefault(); setErr("");
    if (!volunteer) return setErr("Choose a volunteer.");
    setBusy(true);
    try { await api.assignVolunteer(item.id, volunteer, assignNotes); setVolunteer(""); setAssignNotes(""); onDone(); }
    catch (x) { setErr(x instanceof ApiError ? x.message : "Could not assign."); }
    finally { setBusy(false); }
  }
  async function close(e: FormEvent) {
    e.preventDefault(); setErr("");
    if (!status) return setErr("Choose an outcome.");
    if (resolution.trim().length < 3) return setErr("Record what was done before closing.");
    setBusy(true);
    try { await api.updateReliefRequest(item.id, status, resolution); setStatus(""); setResolution(""); onDone(); }
    catch (x) { setErr(x instanceof ApiError ? x.message : "Could not update."); }
    finally { setBusy(false); }
  }

  return (
    <article className="rounded-md border border-slate-200 p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="font-medium">{item.title}{item.is_demo && <span className="ml-2"><Badge tone="amber">DEMO</Badge></span>}</p>
          <p className="text-xs text-slate-500">
            {item.incident && <>Report <Link className="text-blue-700 underline" to={`/app/incidents/${item.incident.id}`}>{item.incident.reference}</Link> · {label(item.incident.category)}</>}
            {item.block && <> · {item.block}</>}{item.village && <> · {item.village}</>}
            {item.incident?.reported_village && <> · {item.incident.reported_village}</>}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Badge tone={PRIORITY_TONE(item.priority)}>{PRIORITY_TEXT(item.priority)}</Badge>
          {item.incident?.severity && <Badge tone={severityTone(item.incident.severity)}>{label(item.incident.severity)}</Badge>}
          {item.incident && <Badge tone={statusTone(item.incident.status)}>{STATUS_LABEL[item.incident.status]}</Badge>}
          <Badge>{label(item.status)}</Badge>
        </div>
      </div>

      {item.assignments.length > 0 && (
        <ul className="mt-2 space-y-1 text-xs text-slate-700">{item.assignments.map((a) => (
          <li key={a.id}>Assigned to {a.volunteer} · {label(a.status)}{a.notes && <> · {a.notes}</>}</li>))}</ul>)}

      <div className="mt-3 grid gap-4 md:grid-cols-2">
        <form onSubmit={assign} className="space-y-2" aria-label={`Assign volunteer to ${item.title}`}>
          <p className="text-xs font-medium text-slate-600">Assign a volunteer</p>
          <select className={inputCls} value={volunteer} onChange={(e) => setVolunteer(e.target.value)} aria-label="Volunteer">
            <option value="">{volunteers.length ? "Choose volunteer…" : "No active volunteers"}</option>
            {volunteers.map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}
          </select>
          <input className={inputCls} value={assignNotes} onChange={(e) => setAssignNotes(e.target.value)} placeholder="Instructions (optional)" maxLength={1000} />
          <Button type="submit" variant="ghost" disabled={busy}>Assign</Button>
        </form>

        {(item.status === "open" || item.status === "in_progress") && (
          <form onSubmit={close} className="space-y-2" aria-label={`Close ${item.title}`}>
            <p className="text-xs font-medium text-slate-600">Record outcome</p>
            <select className={inputCls} value={status} onChange={(e) => setStatus(e.target.value as "" | "fulfilled" | "closed")} aria-label="Outcome">
              <option value="">Choose…</option>
              <option value="fulfilled">Fulfilled</option>
              <option value="closed">Closed without action</option>
            </select>
            <input className={inputCls} value={resolution} onChange={(e) => setResolution(e.target.value)} placeholder="What was done (required)" maxLength={2000} />
            <Button type="submit" variant="ghost" disabled={busy}>Save outcome</Button>
          </form>)}
      </div>
      {err && <div className="mt-2"><ErrorBox message={err} /></div>}
    </article>
  );
}
