import OfflineQueue, { saveOffline } from "../components/OfflineQueue";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { Copy } from "lucide-react";
import { api, ApiError } from "../services/api";
import { useAsync } from "../hooks/useAsync";
import AiSuggestion from "../components/AiSuggestion";
import { Button, Card, ErrorBox, Spinner, inputCls } from "../components/ui";
import type { Classification, SubmitResult } from "../types";
import { ACCEPTED_PHOTO_TYPES, MAX_PHOTO_BYTES } from "../utils/incidents";
import { label } from "../utils/roles";

const EMPTY = { title: "", category: "", description: "", block_id: "", reported_village: "", latitude: "", longitude: "", incident_date: "", contact_info: "" };

export default function IncidentReport() {
  const options = useAsync(() => api.incidentOptions());
  const [f, setF] = useState(EMPTY);
  const [files, setFiles] = useState<File[]>([]);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<SubmitResult | null>(null);
  const [ai, setAi] = useState<Classification | null>(null);
  const [aiBusy, setAiBusy] = useState(false);
  const [geoMsg, setGeoMsg] = useState("");
  const set = (k: keyof typeof EMPTY) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });

  // Ask the local model for a suggestion once there is enough text. The reporter's choice is never overwritten.
  const text = `${f.title} ${f.description}`.trim();
  useEffect(() => {
    if (f.description.trim().length < 15) { setAi(null); return; }
    const t = setTimeout(() => {
      setAiBusy(true);
      api.classifyIncident(text).then(setAi).catch(() => setAi(null)).finally(() => setAiBusy(false));
    }, 600);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [f.description, f.title]);

  const maxDate = useMemo(() => new Date().toISOString().slice(0, 10), []);

  function pickFiles(list: FileList | null) {
    const picked = Array.from(list ?? []);
    const problems: string[] = [];
    const ok = picked.filter((p) => {
      if (!ACCEPTED_PHOTO_TYPES.includes(p.type)) { problems.push(`${p.name}: use JPEG, PNG or WebP`); return false; }
      if (p.size > MAX_PHOTO_BYTES) { problems.push(`${p.name}: larger than 5 MB`); return false; }
      return true;
    });
    if (picked.length + files.length > (options.data?.max_photos ?? 3)) problems.push(`Attach at most ${options.data?.max_photos ?? 3} photos`);
    setFiles([...files, ...ok].slice(0, options.data?.max_photos ?? 3));
    setFormError(problems.join(". "));
  }

  function useLocation() {
    setGeoMsg("");
    if (!navigator.geolocation) return setGeoMsg("Location is not available in this browser. Enter coordinates instead.");
    navigator.geolocation.getCurrentPosition(
      (pos) => { setF((x) => ({ ...x, latitude: pos.coords.latitude.toFixed(6), longitude: pos.coords.longitude.toFixed(6) })); setGeoMsg("Location filled in. Check it is correct."); },
      () => setGeoMsg("Location permission was refused or unavailable. Enter coordinates or leave them blank."),
      { enableHighAccuracy: true, timeout: 10000 },
    );
  }

  function validate(): Record<string, string> {
    const e: Record<string, string> = {};
    if (f.title.trim().length < 3) e.title = "Enter a short title (at least 3 characters).";
    if (!f.category) e.category = "Choose a category.";
    if (f.description.trim().length < 10) e.description = "Describe what you saw (at least 10 characters).";
    const hasLat = f.latitude !== "", hasLon = f.longitude !== "";
    if (hasLat !== hasLon) e.latitude = "Enter both latitude and longitude, or leave both blank.";
    if (hasLat && (Number(f.latitude) < 24 || Number(f.latitude) > 28 || Number(f.longitude) < 83 || Number(f.longitude) > 89))
      e.latitude = "This location is outside Bihar. Check the coordinates.";
    if (f.incident_date && f.incident_date > maxDate) e.incident_date = "The date cannot be in the future.";
    return e;
  }

  async function submit(ev: FormEvent) {
    ev.preventDefault();
    setFormError(""); setResult(null);
    const e = validate();
    setErrors(e);
    if (Object.keys(e).length) return;
    const form = new FormData();
    Object.entries(f).forEach(([k, v]) => { if (v.trim() !== "") form.append(k, v.trim()); });
    files.forEach((p) => form.append("photos", p, p.name));
    setBusy(true);
    try { setResult(await api.submitIncident(form)); setF(EMPTY); setFiles([]); setAi(null); }
    catch (x) {
      if ((!navigator.onLine || (x instanceof ApiError && x.status === 0)) && saveOffline(form)) {
        setF(EMPTY); setFiles([]); setAi(null);
        setFormError("No connection. Report saved on this device but NOT sent yet. Photos were not saved. For urgent danger, contact emergency services directly.");
      } else setFormError(x instanceof ApiError ? x.message : "Something went wrong. Please try again.");
    }
    finally { setBusy(false); }
  }

  if (result) {
    return (
      <div className="mx-auto max-w-xl space-y-4">
        <Card title="Report received">
          <p className="text-sm">{result.message}</p>
          <div className="mt-4 rounded-md bg-slate-50 p-4">
            <p className="text-xs text-slate-500">Your reference</p>
            <p className="font-mono text-2xl font-semibold tracking-wider" aria-label="Report reference">{result.reference}</p>
            <button type="button" className="mt-2 inline-flex items-center gap-1 text-sm text-blue-700 underline"
              onClick={() => navigator.clipboard?.writeText(result.reference)}><Copy size={14} /> Copy reference</button>
          </div>
          <p className="mt-4 text-sm text-slate-600">Status: pending review. Check it any time on the <Link className="text-blue-700 underline" to="/app/incidents">Incident Reports</Link> page using this reference.</p>
          <div className="mt-4 flex gap-2"><Button onClick={() => setResult(null)}>Submit another report</Button></div>
        </Card>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <div>
        <h1 className="text-xl font-semibold">Report an incident</h1>
        <p className="mt-1 text-sm text-slate-600">Reports are reviewed by a coordinator before they appear publicly. Your report may take time to review.</p>
        <p className="mt-2 rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-900">
          For a life-threatening emergency, call <strong>112</strong> first. This form is not an emergency service.
        </p>
      </div>
      {options.loading ? <Spinner /> : options.error ? <ErrorBox message={options.error} onRetry={options.reload} /> : (
        <Card>
          <OfflineQueue />
      <form onSubmit={submit} className="grid gap-4 sm:grid-cols-2" noValidate>
            <label className="text-sm sm:col-span-2">Title *
              <input className={inputCls} value={f.title} onChange={set("title")} maxLength={200} aria-invalid={!!errors.title} placeholder="e.g. Road under water near the primary school" />
              {errors.title && <span className="text-xs text-red-700">{errors.title}</span>}</label>

            <label className="text-sm">Category *
              <select className={inputCls} value={f.category} onChange={set("category")} aria-invalid={!!errors.category}>
                <option value="">Select…</option>
                {options.data!.categories.map((c) => <option key={c.value} value={c.value}>{c.label}</option>)}
              </select>
              {errors.category && <span className="text-xs text-red-700">{errors.category}</span>}</label>

            <label className="text-sm">Date of incident
              <input className={inputCls} type="date" max={maxDate} value={f.incident_date} onChange={set("incident_date")} />
              {errors.incident_date && <span className="text-xs text-red-700">{errors.incident_date}</span>}</label>

            <label className="text-sm sm:col-span-2">Description * <span className="text-xs text-slate-500">(Hindi or English)</span>
              <textarea className={inputCls} rows={4} maxLength={2000} value={f.description} onChange={set("description")} aria-invalid={!!errors.description}
                placeholder="What is happening, where, and is anyone in danger?" />
              <span className="text-xs text-slate-500">{f.description.length}/2000</span>
              {errors.description && <span className="block text-xs text-red-700">{errors.description}</span>}</label>

            {(aiBusy || ai) && (
              <div className="sm:col-span-2">
                {aiBusy && !ai ? <p className="text-xs text-slate-500">Checking the description…</p> : ai && (
                  <AiSuggestion category={ai.category} confidence={ai.confidence} severity={ai.suggested_severity}
                    keywords={ai.keywords}
                    action={ai.category !== f.category ? { label: `Use "${label(ai.category)}" as the category`, onClick: () => setF({ ...f, category: ai.category }) } : undefined} />
                )}
              </div>
            )}

            <label className="text-sm">Village or hamlet (free text)
              <input className={inputCls} value={f.reported_village} onChange={set("reported_village")} maxLength={200} /></label>

            <label className="text-sm">Block
              <select className={inputCls} value={f.block_id} onChange={set("block_id")}>
                <option value="">Not sure</option>
                {options.data!.blocks.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
              </select></label>

            <div className="sm:col-span-2">
              <p className="text-sm font-medium">Location <span className="font-normal text-slate-500">(optional, helps place the report on the map)</span></p>
              <div className="mt-2 grid gap-3 sm:grid-cols-3">
                <label className="text-sm">Latitude
                  <input className={inputCls} inputMode="decimal" value={f.latitude} onChange={set("latitude")} placeholder="26.12" aria-invalid={!!errors.latitude} /></label>
                <label className="text-sm">Longitude
                  <input className={inputCls} inputMode="decimal" value={f.longitude} onChange={set("longitude")} placeholder="86.62" /></label>
                <div className="flex items-end"><Button type="button" variant="ghost" onClick={useLocation}>Use my location</Button></div>
              </div>
              {errors.latitude && <span className="text-xs text-red-700">{errors.latitude}</span>}
              {geoMsg && <p className="mt-1 text-xs text-slate-600">{geoMsg}</p>}
              <p className="mt-1 text-xs text-slate-500">Only share a location you are comfortable publishing once verified.</p>
            </div>

            <div className="sm:col-span-2">
              <label className="text-sm font-medium">Photographs <span className="font-normal text-slate-500">(up to {options.data!.max_photos}, {options.data!.max_photo_mb} MB each)</span>
                <input className={inputCls + " mt-1"} type="file" multiple accept={ACCEPTED_PHOTO_TYPES.join(",")} onChange={(e) => { pickFiles(e.target.files); e.target.value = ""; }} /></label>
              {files.length > 0 && (
                <ul className="mt-2 space-y-1 text-xs text-slate-700">
                  {files.map((p, i) => (
                    <li key={i} className="flex items-center justify-between">
                      <span>{p.name} · {(p.size / 1024).toFixed(0)} KB</span>
                      <button type="button" className="underline" onClick={() => setFiles(files.filter((_, j) => j !== i))}>Remove</button>
                    </li>
                  ))}
                </ul>
              )}
              <p className="mt-1 text-xs text-slate-500">Location and camera metadata are removed from photos before they are stored.</p>
            </div>

            <label className="text-sm sm:col-span-2">Your contact (optional)
              <input className={inputCls} value={f.contact_info} onChange={set("contact_info")} maxLength={255} placeholder="Phone or email, shared only with coordinators" />
              <span className="text-xs text-slate-500">Never shown publicly.</span></label>

            {formError && <div className="sm:col-span-2"><ErrorBox message={formError} /></div>}
            <div className="sm:col-span-2 flex items-center justify-between gap-3">
              <p className="text-xs text-slate-500">* required</p>
              <Button type="submit" disabled={busy}>{busy ? "Submitting…" : "Submit report"}</Button>
            </div>
          </form>
        </Card>
      )}
    </div>
  );
}
