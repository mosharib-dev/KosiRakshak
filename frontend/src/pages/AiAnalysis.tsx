import { useEffect, useState, type FormEvent } from "react";
import { api, ApiError } from "../services/api";
import { useAsync } from "../hooks/useAsync";
import { Badge, Button, Card, Empty, ErrorBox, Spinner, inputCls } from "../components/ui";
import type { FloodAnalysis, SatelliteImage } from "../types";

const MAX_MB = 100;

export default function AiAnalysis() {
  const status = useAsync(() => api.aiStatus());
  const images = useAsync(() => api.satelliteImages());
  const analyses = useAsync(() => api.floodAnalyses());
  const [selected, setSelected] = useState<FloodAnalysis | null>(null);
  const refresh = () => { images.reload(); analyses.reload(); };

  const modelAvailable = status.data?.methods.find((m) => m.mode === "model")?.available ?? false;
  const modelMessage = status.data?.methods.find((m) => m.mode === "model")?.message;

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-semibold">AI Analysis</h1>
        <p className="text-sm text-slate-600">Upload a GeoTIFF, run a flood estimate, and review the result. Outputs are estimates for expert review, not verified observations.</p>
      </div>

      <div className="grid gap-3 md:grid-cols-2">
        <Card title="Threshold baseline">
          <p className="text-sm">Available. Otsu threshold on one band. This is a classical method, not machine learning, and it has not been validated.</p>
        </Card>
        <Card title="AI model (U-Net)">
          {status.loading ? <Spinner /> : modelAvailable ? <p className="text-sm">Trained weights and PyTorch found.</p> : (
            <p className="text-sm font-medium text-amber-900">{modelMessage ?? "AI inference unavailable: no trained model weights configured."}</p>)}
          <p className="mt-2 text-xs text-slate-500">See ml/models/README.md for how to add trained weights. No accuracy is claimed.</p>
        </Card>
      </div>

      <UploadCard onDone={refresh} />

      <Card title={`Satellite images (${images.data?.items.length ?? 0})`}>
        {images.loading ? <Spinner /> : images.error ? <ErrorBox message={images.error} onRetry={images.reload} /> : !images.data?.items.length ? (
          <Empty>No GeoTIFF uploaded yet.</Empty>
        ) : (
          <div className="space-y-3">{images.data.items.map((img) => <ImageRow key={img.id} img={img} modelAvailable={modelAvailable} onDone={refresh} />)}</div>
        )}
      </Card>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Analysis jobs" className="lg:col-span-2">
          {analyses.loading ? <Spinner /> : analyses.error ? <ErrorBox message={analyses.error} onRetry={analyses.reload} /> : !analyses.data?.items.length ? (
            <Empty>No analyses run yet.</Empty>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[560px] text-sm">
                <thead className="text-left text-xs text-slate-500"><tr><th className="py-1">Scene</th><th>Method</th><th>Status</th><th>Area</th><th></th></tr></thead>
                <tbody>{analyses.data.items.map((a) => (
                  <tr key={a.id} className={`border-t border-slate-100 ${selected?.id === a.id ? "bg-blue-50" : ""}`}>
                    <td className="py-2">{a.image?.filename ?? "—"} {a.is_demo && <Badge tone="amber">DEMO</Badge>}</td>
                    <td className="text-xs">{a.mode === "threshold" ? "Threshold (Otsu)" : a.mode}</td>
                    <td><Badge tone={a.status === "completed" ? "green" : a.status === "failed" ? "red" : "amber"}>{a.status}</Badge></td>
                    <td>{a.flooded_area_km2 != null ? `${a.flooded_area_km2.toFixed(2)} km²` : "—"}</td>
                    <td><button className="text-blue-700 underline" onClick={async () => setSelected(await api.floodAnalysis(a.id))}>View</button></td>
                  </tr>))}</tbody>
              </table>
            </div>)}
        </Card>
        <Card title="Result">
          {!selected ? <p className="text-sm text-slate-500">Select a job to view its result and preview.</p> : <ResultView a={selected} />}
        </Card>
      </div>
    </div>
  );
}

function UploadCard({ onDone }: { onDone: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [sensor, setSensor] = useState(""); const [acquired, setAcquired] = useState("");
  const [busy, setBusy] = useState(false); const [err, setErr] = useState(""); const [ok, setOk] = useState("");

  async function submit(e: FormEvent) {
    e.preventDefault(); setErr(""); setOk("");
    if (!file) return setErr("Choose a GeoTIFF file (.tif or .tiff).");
    if (!/\.tiff?$/i.test(file.name)) return setErr("Only .tif or .tiff files are accepted.");
    if (file.size > MAX_MB * 1024 * 1024) return setErr(`File is larger than ${MAX_MB} MB.`);
    const form = new FormData();
    form.append("file", file, file.name);
    if (sensor.trim()) form.append("sensor", sensor.trim());
    if (acquired) form.append("acquired_at", acquired);
    setBusy(true);
    try { const img = await api.uploadSatellite(form); setOk(`Uploaded ${img.filename} (${img.width}×${img.height}, ${img.crs}).`); setFile(null); setSensor(""); setAcquired(""); onDone(); }
    catch (x) { setErr(x instanceof ApiError ? x.message : "Upload failed."); }
    finally { setBusy(false); }
  }

  return (
    <Card title="Upload GeoTIFF">
      <form onSubmit={submit} className="grid gap-3 sm:grid-cols-3">
        <label className="text-sm sm:col-span-3">GeoTIFF file (.tif, .tiff, up to {MAX_MB} MB)
          <input className={inputCls + " mt-1"} type="file" accept=".tif,.tiff,image/tiff" onChange={(e) => setFile(e.target.files?.[0] ?? null)} /></label>
        <label className="text-sm">Sensor (optional)
          <input className={inputCls} value={sensor} onChange={(e) => setSensor(e.target.value)} maxLength={100} placeholder="e.g. Sentinel-1 GRD" /></label>
        <label className="text-sm">Acquisition date (optional)
          <input className={inputCls} type="date" value={acquired} onChange={(e) => setAcquired(e.target.value)} /></label>
        <div className="flex items-end"><Button type="submit" disabled={busy}>{busy ? "Uploading…" : "Upload"}</Button></div>
        {err && <div className="sm:col-span-3"><ErrorBox message={err} /></div>}
        {ok && <p className="text-sm text-green-800 sm:col-span-3">{ok}</p>}
      </form>
      <p className="mt-3 text-xs text-slate-500">The file's own metadata is checked. Only files tagged as demo by the demo generator are labelled DEMO. Uploads are otherwise unverified.</p>
    </Card>
  );
}

function ImageRow({ img, modelAvailable, onDone }: { img: SatelliteImage; modelAvailable: boolean; onDone: () => void }) {
  const [mode, setMode] = useState<"threshold" | "model">("threshold");
  const [band, setBand] = useState(1); const [thr, setThr] = useState("");
  const [busy, setBusy] = useState(false); const [err, setErr] = useState(""); const [msg, setMsg] = useState("");

  async function run() {
    setErr(""); setMsg(""); setBusy(true);
    try {
      const a = await api.runFloodAnalysis({ satellite_image_id: img.id, mode, band, threshold: thr.trim() ? Number(thr) : null });
      setMsg(a.status === "completed" ? `Completed: ${a.flooded_area_km2?.toFixed(2)} km² flagged.` : a.message ?? `Status: ${a.status}`);
      onDone();
    } catch (x) { setErr(x instanceof ApiError ? x.message : "Analysis failed."); }
    finally { setBusy(false); }
  }

  return (
    <div className="rounded-md border border-slate-200 p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="font-medium">{img.filename} {img.is_demo && <Badge tone="amber">DEMO DATA</Badge>}</p>
          <p className="text-xs text-slate-500">{img.width}×{img.height} px · {img.crs} · {img.pixel_size_m_approx ? `≈${img.pixel_size_m_approx} m pixels` : "pixel size unknown"} · {img.band_count} band(s) · {img.acquired_at ? `acquired ${new Date(img.acquired_at).toLocaleDateString()}` : "acquisition date not recorded"}</p>
        </div>
      </div>
      <div className="mt-2 flex flex-wrap items-end gap-2">
        <label className="text-xs">Method
          <select className={inputCls + " w-44"} value={mode} onChange={(e) => setMode(e.target.value as "threshold" | "model")}>
            <option value="threshold">Threshold (Otsu)</option>
            <option value="model" disabled={!modelAvailable}>AI model{modelAvailable ? "" : " (unavailable)"}</option>
          </select></label>
        <label className="text-xs">Band
          <input className={inputCls + " w-20"} type="number" min={1} max={img.band_count} value={band} onChange={(e) => setBand(Number(e.target.value))} /></label>
        {mode === "threshold" && <label className="text-xs">Manual threshold (optional)
          <input className={inputCls + " w-44"} inputMode="decimal" value={thr} onChange={(e) => setThr(e.target.value)} placeholder="Otsu if blank" /></label>}
        <Button type="button" variant="ghost" disabled={busy} onClick={run}>{busy ? "Running…" : "Run analysis"}</Button>
      </div>
      {msg && <p className="mt-2 text-xs text-slate-700">{msg}</p>}
      {err && <div className="mt-2"><ErrorBox message={err} /></div>}
    </div>
  );
}

function ResultView({ a }: { a: FloodAnalysis }) {
  const [src, setSrc] = useState<string | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    let url: string | null = null; let alive = true;
    setSrc(null); setErr("");
    if (a.has_preview) api.analysisPreviewObjectUrl(a.id).then((u) => { url = u; if (alive) setSrc(u); }).catch(() => alive && setErr("Preview could not be loaded."));
    return () => { alive = false; if (url) URL.revokeObjectURL(url); };
  }, [a.id, a.has_preview]);
  const r = a.results;
  return (
    <div className="space-y-3 text-sm">
      <div className="flex flex-wrap gap-2">
        <Badge tone="blue">AI-estimated · unverified</Badge>
        {a.is_demo && <Badge tone="amber">DEMO DATA</Badge>}
      </div>
      {a.message && <p className="rounded bg-slate-50 p-2 text-xs text-slate-700">{a.message}</p>}
      {r ? <>
        <p><strong>{r.flooded_area_km2.toFixed(3)} km²</strong> · {r.flooded_pixels.toLocaleString()} px · {(r.flooded_share_of_valid * 100).toFixed(1)}% of valid pixels</p>
        <p className="text-xs text-slate-600">Method: {r.method} · threshold {r.threshold?.toFixed(2) ?? "—"} {r.threshold_units} · band {r.band}</p>
        {r.notes.map((n) => <p key={n} className="text-xs text-amber-900">{n}</p>)}
        {src ? <img src={src} alt="Flood mask overlay: red pixels are flagged as flood" className="w-full rounded border border-slate-200" />
          : err ? <ErrorBox message={err} /> : <Spinner label="Loading preview…" />}
        <p className="text-xs text-slate-500">Red = flagged as flood. Grey = other valid pixels. Black = nodata.</p>
      </> : <p className="text-slate-600">No results recorded for this job.</p>}
    </div>
  );
}
