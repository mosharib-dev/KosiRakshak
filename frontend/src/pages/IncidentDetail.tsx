import { useEffect, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { api, ApiError } from "../services/api";
import { useAsync } from "../hooks/useAsync";
import { useAuth } from "../hooks/useAuth";
import AiSuggestion from "../components/AiSuggestion";
import { Badge, Button, Card, ErrorBox, Spinner, inputCls, severityTone, statusTone } from "../components/ui";
import { hasRole, label } from "../utils/roles";
import { NOTE_REQUIRED_FOR, STATUS_LABEL, TRANSITIONS } from "../utils/incidents";
import type { IncidentDetail as Detail, IncidentStatus } from "../types";

export default function IncidentDetail() {
  const { id = "" } = useParams();
  const { user } = useAuth();
  const staff = hasRole(user?.role, ["coordinator", "admin"]);
  const [version, setVersion] = useState(0);
  const inc = useAsync(() => api.incident(id), [id, version]);
  const reload = () => setVersion((v) => v + 1);

  if (inc.loading) return <Spinner />;
  if (inc.error) return (
    <div className="space-y-3">
      <Back />
      <ErrorBox message={inc.error === "Report not found" ? "This report does not exist or is not published." : inc.error} onRetry={inc.reload} />
    </div>
  );
  const d = inc.data!;

  return (
    <div className="space-y-4">
      <Back />
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="font-mono text-xs text-slate-500">{d.reference}{d.is_demo && <span className="ml-2"><Badge tone="amber">DEMO</Badge></span>}</p>
          <h1 className="text-xl font-semibold">{d.title}</h1>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <Badge tone={statusTone(d.status)}>{STATUS_LABEL[d.status]}</Badge>
            {d.severity && <Badge tone={severityTone(d.severity)}>{label(d.severity)} severity</Badge>}
            <span className="text-sm text-slate-600">{label(d.category)}</span>
          </div>
        </div>
        {d.is_demo && <Badge tone="amber">DEMO DATA</Badge>}
      </div>

      {d.your_report && <p className="rounded-md bg-blue-50 p-3 text-sm text-blue-900">This is your report. {d.status_explanation}</p>}
      {!staff && !d.your_report && <p className="rounded-md bg-slate-100 p-3 text-sm text-slate-700">{d.status_explanation}</p>}

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-2">
          <Card title="Report">
            <p className="whitespace-pre-line text-sm">{d.description}</p>
            <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-2">
              <Field k="Block" v={d.block ?? "Not given"} />
              <Field k="Village or hamlet" v={d.reported_village ?? "Not given"} />
              <Field k="Coordinates" v={d.latitude != null && d.longitude != null ? `${d.latitude}, ${d.longitude}` : "Not given"} />
              <Field k="Incident date" v={d.incident_date ?? "Not given"} />
              <Field k="Reported" v={new Date(d.created_at).toLocaleString()} />
              <Field k="Last updated" v={new Date(d.updated_at).toLocaleString()} />
              {d.resolved_at && <Field k="Resolved" v={new Date(d.resolved_at).toLocaleString()} />}
              {staff && d.contact_info && <Field k="Reporter contact (staff only)" v={d.contact_info} />}
            </dl>
            {d.resolution_notes && (
              <div className="mt-4"><p className="text-xs font-medium text-slate-500">Recorded notes</p>
                <pre className="mt-1 whitespace-pre-wrap rounded bg-slate-50 p-2 font-sans text-sm">{d.resolution_notes}</pre></div>)}
          </Card>

          {d.photos && d.photos.length > 0 && <PhotoGallery incidentId={d.id} photos={d.photos} />}
          {staff && d.activity && <Timeline items={d.activity} />}
        </div>

        <div className="space-y-4">
          {staff && d.ai_suggestion?.category && (
            <AiSuggestion category={d.ai_suggestion.category} confidence={d.ai_suggestion.confidence}
              severity={d.ai_suggestion.suggested_severity} keywords={d.ai_suggestion.keywords} />
          )}
          {staff && <>
            <VerifyPanel detail={d} onDone={reload} />
            <StatusPanel detail={d} onDone={reload} />
            <NotePanel id={d.id} onDone={reload} />
          </>}
          {!staff && <Card title="What happens next">
            <p className="text-sm text-slate-700">Coordinators review each report. Verified reports are shown publicly and may be used to plan assessments. Community reports are not official warnings.</p>
          </Card>}
        </div>
      </div>
    </div>
  );
}

function Back() {
  return <Link to="/app/incidents" className="inline-flex items-center gap-1 text-sm text-blue-700 hover:underline"><ArrowLeft size={14} /> All reports</Link>;
}

function Field({ k, v }: { k: string; v: string }) {
  return <div><dt className="text-xs text-slate-500">{k}</dt><dd className="break-words">{v}</dd></div>;
}

function PhotoGallery({ incidentId, photos }: { incidentId: string; photos: NonNullable<Detail["photos"]> }) {
  const [urls, setUrls] = useState<Record<string, string>>({});
  const [err, setErr] = useState("");
  useEffect(() => {
    let alive = true;
    const created: string[] = [];
    (async () => {
      for (const p of photos) {
        try { const u = await api.photoObjectUrl(p.url); if (alive) { created.push(u); setUrls((m) => ({ ...m, [p.id]: u })); } }
        catch { if (alive) setErr("Some photos could not be loaded."); }
      }
    })();
    return () => { alive = false; created.forEach((u) => URL.revokeObjectURL(u)); };
  }, [incidentId, photos]);
  return (
    <Card title={`Photographs (${photos.length})`}>
      <p className="mb-3 text-xs text-slate-500">Private: visible to the reporter and staff only. Location and camera data were removed when uploaded.</p>
      {err && <ErrorBox message={err} />}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        {photos.map((p) => urls[p.id]
          ? <img key={p.id} src={urls[p.id]} alt={`Incident photo ${p.id.slice(0, 6)}`} className="max-h-48 w-full rounded object-cover" />
          : <div key={p.id} className="flex h-32 items-center justify-center rounded bg-slate-100 text-xs text-slate-500">Loading…</div>)}
      </div>
    </Card>
  );
}

function Timeline({ items }: { items: NonNullable<Detail["activity"]> }) {
  return (
    <Card title="Review activity (staff only)">
      {items.length === 0 ? <p className="text-sm text-slate-500">No review activity yet.</p> : (
        <ol className="space-y-3 text-sm">
          {items.map((a, i) => (
            <li key={i} className="border-l-2 border-slate-200 pl-3">
              <span className="font-medium">{label(a.decision === "note" ? "internal note" : a.decision)}</span>
              <span className="text-xs text-slate-500"> · {a.by} · {new Date(a.created_at).toLocaleString()}</span>
              {a.notes && <p className="mt-0.5 whitespace-pre-line text-slate-700">{a.notes}</p>}
            </li>))}
        </ol>)}
    </Card>
  );
}

function VerifyPanel({ detail, onDone }: { detail: Detail; onDone: () => void }) {
  const [decision, setDecision] = useState<"verified" | "needs_info" | "rejected">("verified");
  const [severity, setSeverity] = useState<string>(detail.severity ?? detail.ai_suggestion?.suggested_severity ?? "");
  const [notes, setNotes] = useState(""); const [busy, setBusy] = useState(false); const [err, setErr] = useState("");
  const closed = detail.status === "verified" || detail.status === "resolved" || detail.status === "rejected";
  if (closed) return <Card title="Verification"><p className="text-sm text-slate-600">This report is {STATUS_LABEL[detail.status].toLowerCase()}. Use the status control to change it.</p></Card>;

  async function submit(e: FormEvent) {
    e.preventDefault(); setErr("");
    if (decision === "verified" && !severity) return setErr("Choose a severity before verifying.");
    if (decision !== "verified" && notes.trim().length < 2) return setErr("Add a note explaining this decision.");
    setBusy(true);
    try { await api.verifyIncident(detail.id, decision, decision === "verified" ? severity : null, notes); setNotes(""); onDone(); }
    catch (x) { setErr(x instanceof ApiError ? x.message : "Could not save the decision."); }
    finally { setBusy(false); }
  }
  return (
    <Card title="Verify this report">
      <form onSubmit={submit} className="space-y-3">
        <fieldset className="space-y-1 text-sm">
          <legend className="sr-only">Decision</legend>
          {([["verified", "Verify (publish)"], ["needs_info", "Request more information"], ["rejected", "Reject"]] as const).map(([v, t]) => (
            <label key={v} className="flex items-center gap-2"><input type="radio" name="decision" checked={decision === v} onChange={() => setDecision(v)} />{t}</label>))}
        </fieldset>
        {decision === "verified" && (
          <label className="block text-sm">Severity (human decision)
            <select className={inputCls} value={severity} onChange={(e) => setSeverity(e.target.value)}>
              <option value="">Choose…</option><option value="high">High</option><option value="medium">Medium</option><option value="low">Low</option>
            </select></label>)}
        <label className="block text-sm">Notes {decision === "verified" ? "(optional)" : "(required)"}
          <textarea className={inputCls} rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} maxLength={2000} /></label>
        {err && <ErrorBox message={err} />}
        <Button type="submit" disabled={busy}>{busy ? "Saving…" : "Save decision"}</Button>
      </form>
    </Card>
  );
}

function StatusPanel({ detail, onDone }: { detail: Detail; onDone: () => void }) {
  const next = TRANSITIONS[detail.status];
  const [target, setTarget] = useState<IncidentStatus | "">(""); const [notes, setNotes] = useState("");
  const [busy, setBusy] = useState(false); const [err, setErr] = useState("");
  if (next.length === 0) return null;

  async function submit(e: FormEvent) {
    e.preventDefault(); setErr("");
    if (!target) return setErr("Choose a new status.");
    if (NOTE_REQUIRED_FOR.has(target) && notes.trim().length < 3) return setErr(`A note is required to mark the report ${STATUS_LABEL[target].toLowerCase()}.`);
    setBusy(true);
    try { await api.changeIncidentStatus(detail.id, target, notes); setTarget(""); setNotes(""); onDone(); }
    catch (x) { setErr(x instanceof ApiError ? x.message : "Could not change the status."); }
    finally { setBusy(false); }
  }
  return (
    <Card title="Change status">
      <form onSubmit={submit} className="space-y-3">
        <label className="block text-sm">New status
          <select className={inputCls} value={target} onChange={(e) => setTarget(e.target.value as IncidentStatus)}>
            <option value="">Choose…</option>{next.map((s) => <option key={s} value={s}>{STATUS_LABEL[s]}</option>)}
          </select></label>
        {target && NOTE_REQUIRED_FOR.has(target) && (
          <label className="block text-sm">{target === "resolved" ? "Resolution (required)" : "Reason (required)"}
            <textarea className={inputCls} rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} maxLength={2000} /></label>)}
        {err && <ErrorBox message={err} />}
        <Button type="submit" variant="ghost" disabled={busy}>{busy ? "Saving…" : "Update status"}</Button>
      </form>
    </Card>
  );
}

function NotePanel({ id, onDone }: { id: string; onDone: () => void }) {
  const [text, setText] = useState(""); const [busy, setBusy] = useState(false); const [err, setErr] = useState("");
  async function submit(e: FormEvent) {
    e.preventDefault(); setErr("");
    if (text.trim().length < 2) return setErr("Write a note first.");
    setBusy(true);
    try { await api.addIncidentNote(id, text.trim()); setText(""); onDone(); }
    catch (x) { setErr(x instanceof ApiError ? x.message : "Could not save the note."); }
    finally { setBusy(false); }
  }
  return (
    <Card title="Internal note">
      <form onSubmit={submit} className="space-y-2">
        <textarea className={inputCls} rows={2} value={text} onChange={(e) => setText(e.target.value)} maxLength={2000} placeholder="Visible to coordinators and administrators only" />
        {err && <ErrorBox message={err} />}
        <Button type="submit" variant="ghost" disabled={busy}>{busy ? "Saving…" : "Add note"}</Button>
      </form>
    </Card>
  );
}
