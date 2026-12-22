import { useState, type FormEvent } from "react";
import { api } from "../services/api";
import { useAsync } from "../hooks/useAsync";
import { Button, Card, ErrorBox, Spinner, inputCls } from "../components/ui";
import type { ImportResult } from "../types";

export function GeoImport() {
  const [file, setFile] = useState<File | null>(null);
  const [kind, setKind] = useState("villages"); const [source, setSource] = useState("");
  const [infra, setInfra] = useState("school"); const [demo, setDemo] = useState(false);
  const [busy, setBusy] = useState(false); const [err, setErr] = useState(""); const [res, setRes] = useState<ImportResult | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault(); setErr(""); setRes(null);
    if (!file) return setErr("Choose a .geojson file.");
    if (!source.trim()) return setErr("Enter the data source (provenance is required).");
    const f = new FormData();
    f.append("file", file); f.append("kind", kind); f.append("source", source.trim()); f.append("is_demo", String(demo));
    if (kind === "infrastructure") f.append("infra_kind", infra);
    setBusy(true);
    try { setRes(await api.importGeojson(f)); } catch (x) { setErr((x as Error).message); } finally { setBusy(false); }
  }
  return (
    <Card title="Import GeoJSON (WGS84)">
      <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2" noValidate>
        <label className="text-sm">Dataset type
          <select className={inputCls} value={kind} onChange={(e) => setKind(e.target.value)}>
            <option value="villages">Villages (points or polygons)</option><option value="infrastructure">Infrastructure</option>
            <option value="flood_polygons">Flood polygons</option><option value="blocks">Block boundaries</option><option value="districts">District boundaries</option></select></label>
        {kind === "infrastructure" && <label className="text-sm">Default kind (if features lack a "kind" property)
          <select className={inputCls} value={infra} onChange={(e) => setInfra(e.target.value)}>{["road", "bridge", "school", "health", "shelter", "other"].map((k) => <option key={k}>{k}</option>)}</select></label>}
        <label className="text-sm sm:col-span-2">Data source / licence (stored with every feature; re-importing the same source replaces it)
          <input className={inputCls} value={source} onChange={(e) => setSource(e.target.value)} placeholder="e.g. Survey of India village boundaries, obtained 2026-12-01, licence …" /></label>
        <label className="text-sm sm:col-span-2">File<input className={inputCls} type="file" accept=".geojson,.json,application/geo+json,application/json" onChange={(e) => setFile(e.target.files?.[0] ?? null)} /></label>
        <label className="flex items-center gap-2 text-sm sm:col-span-2"><input type="checkbox" checked={demo} onChange={(e) => setDemo(e.target.checked)} /> Mark as DEMO data</label>
        <div className="sm:col-span-2"><Button type="submit" disabled={busy}>{busy ? "Importing…" : "Import"}</Button></div>
      </form>
      {err && <div className="mt-3"><ErrorBox message={err} /></div>}
      {res && (
        <div role="status" className="mt-3 rounded-md bg-green-50 p-3 text-sm text-green-900">
          Imported {res.imported}, skipped {res.skipped}, replaced {res.replaced} earlier rows from this source.
          {res.population_ignored_no_source > 0 && <> Ignored {res.population_ignored_no_source} population values without a population_source.</>}
          {res.errors.length > 0 && <ul className="mt-2 list-disc pl-5 text-xs text-amber-900">{res.errors.map((x) => <li key={x}>{x}</li>)}</ul>}
        </div>)}
      <p className="mt-3 text-xs text-slate-500">Only WGS84 lon/lat coordinates inside Bihar are accepted. Check the dataset's licence before importing. OpenStreetMap data can be fetched with <code>python -m app.geospatial.osm</code>.</p>
    </Card>
  );
}

export function WeightsEditor() {
  const w = useAsync(() => api.getWeights());
  const [vals, setVals] = useState<Record<string, string> | null>(null);
  const [msg, setMsg] = useState<{ ok: boolean; t: string } | null>(null);
  if (w.loading) return <Card title="Priority score weights"><Spinner /></Card>;
  if (w.error || !w.data) return <Card title="Priority score weights"><ErrorBox message={w.error} onRetry={w.reload} /></Card>;
  const cur = vals ?? Object.fromEntries(Object.entries(w.data.weights).map(([k, v]) => [k, String(v)]));
  const sum = Object.values(cur).reduce((a, b) => a + (parseFloat(b) || 0), 0);
  async function save() {
    setMsg(null);
    try {
      await api.putWeights(Object.fromEntries(Object.entries(cur).map(([k, v]) => [k, parseFloat(v)])));
      setMsg({ ok: true, t: "Weights saved. Use \"Recompute priority scores\" on the Villages page to apply them." }); w.reload(); setVals(null);
    } catch (e) { setMsg({ ok: false, t: (e as Error).message }); }
  }
  return (
    <Card title="Priority score weights">
      <div className="grid gap-3 sm:grid-cols-2">{Object.keys(w.data.labels).map((k) => (
        <label key={k} className="text-sm">{w.data!.labels[k]}
          <input className={inputCls} type="number" min={0} max={1} step={0.05} value={cur[k]} onChange={(e) => setVals({ ...cur, [k]: e.target.value })} /></label>))}</div>
      <p className={`mt-2 text-sm ${Math.abs(sum - 1) > 0.001 ? "text-red-700" : "text-slate-600"}`}>Sum: {sum.toFixed(2)} (must equal 1.00)</p>
      <div className="mt-3 flex gap-2">
        <Button onClick={save} disabled={Math.abs(sum - 1) > 0.001}>Save weights</Button>
        <Button variant="ghost" onClick={() => setVals(Object.fromEntries(Object.entries(w.data!.defaults).map(([k, v]) => [k, String(v)])))}>Reset to defaults</Button>
      </div>
      {msg && <p role="status" className={`mt-2 text-sm ${msg.ok ? "text-green-700" : "text-red-700"}`}>{msg.t}</p>}
      <p className="mt-2 text-xs text-slate-500">Changes are audit-logged. This is a preliminary prioritisation score, not a validated risk model.</p>
    </Card>
  );
}
