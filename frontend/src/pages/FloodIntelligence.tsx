import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../services/api";
import { useAsync } from "../hooks/useAsync";
import { Badge, Card, Empty, ErrorBox, Spinner } from "../components/ui";
import type { FloodAnalysis } from "../types";

export default function FloodIntelligence() {
  const status = useAsync(() => api.aiStatus());
  const list = useAsync(() => api.floodAnalyses());
  const [selected, setSelected] = useState<string | null>(null);
  const detail = useAsync(() => (selected ? api.floodAnalysis(selected) : Promise.resolve(null)), [selected]);

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-semibold">Flood Intelligence</h1>
        <p className="text-sm text-slate-600">Satellite-derived and AI-estimated flood extent. These estimates are kept separate from community reports and are not official observations or warnings.</p>
      </div>

      {status.data && (
        <div className="rounded-md border border-slate-200 bg-white p-3 text-sm">
          {status.data.methods.map((m) => (
            <p key={m.mode}>
              <strong>{m.mode === "threshold" ? "Threshold baseline" : "AI model (U-Net)"}:</strong>{" "}
              {m.available ? "available" : <span className="text-amber-800">{m.message}</span>}
              {m.mode === "threshold" && <span className="text-slate-500"> · classical method, not machine learning, not validated</span>}
            </p>))}
          <p className="mt-1 text-xs text-slate-500">No accuracy has been measured for any method shown here.</p>
        </div>
      )}

      {list.loading ? <Spinner /> : list.error ? <ErrorBox message={list.error} onRetry={list.reload} /> : !list.data?.items.length ? (
        <Card><Empty>No completed flood analyses are published yet. Coordinators run analyses from AI Analysis after uploading a GeoTIFF.</Empty></Card>
      ) : (
        <div className="grid gap-4 lg:grid-cols-3">
          <Card title="Completed analyses" className="lg:col-span-2">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[520px] text-sm">
                <thead className="text-left text-xs text-slate-500"><tr><th className="py-1">Scene</th><th>Observed</th><th>Method</th><th>Flooded area</th><th></th></tr></thead>
                <tbody>{list.data.items.map((a) => (
                  <tr key={a.id} className={`border-t border-slate-100 ${selected === a.id ? "bg-blue-50" : ""}`}>
                    <td className="py-2">{a.image?.filename ?? "Unknown scene"} {(a.is_demo) && <Badge tone="amber">DEMO</Badge>}</td>
                    <td className="text-xs">{a.image?.acquired_at ? new Date(a.image.acquired_at).toLocaleDateString() : "Date not recorded"}</td>
                    <td className="text-xs">{a.mode === "threshold" ? "Threshold (Otsu)" : a.mode}</td>
                    <td>{a.flooded_area_km2 != null ? `${a.flooded_area_km2.toFixed(2)} km²` : "—"}</td>
                    <td><button className="text-blue-700 underline" onClick={() => setSelected(a.id)}>Details</button></td>
                  </tr>))}</tbody>
              </table>
            </div>
          </Card>

          <Card title="Details">
            {!selected ? <p className="text-sm text-slate-500">Select an analysis to see how the estimate was made and what it does not show.</p>
              : detail.loading ? <Spinner /> : detail.error ? <ErrorBox message={detail.error} /> : detail.data && <Details a={detail.data} />}
          </Card>
        </div>
      )}
      <p className="text-xs text-slate-500">To see polygons on the map, open the <Link to="/app/map" className="text-blue-700 underline">Interactive Map</Link> and enable the flood extent layer. AI-derived polygons are labelled as unverified.</p>
    </div>
  );
}

function Details({ a }: { a: FloodAnalysis }) {
  const r = a.results;
  return (
    <div className="space-y-3 text-sm">
      <div className="flex flex-wrap gap-2">
        <Badge tone="blue">AI-estimated · unverified</Badge>
        {a.is_demo && <Badge tone="amber">DEMO DATA</Badge>}
      </div>
      {r ? <>
        <p><strong>{r.flooded_area_km2.toFixed(2)} km²</strong> flagged as flood in this scene.</p>
        <dl className="grid grid-cols-2 gap-2 text-xs">
          <div><dt className="text-slate-500">Flooded pixels</dt><dd>{r.flooded_pixels.toLocaleString()}</dd></div>
          <div><dt className="text-slate-500">Share of valid pixels</dt><dd>{(r.flooded_share_of_valid * 100).toFixed(1)}%</dd></div>
          <div><dt className="text-slate-500">Method</dt><dd>{r.method === "unet" ? "U-Net" : "Otsu threshold"}</dd></div>
          <div><dt className="text-slate-500">Threshold</dt><dd>{r.threshold != null ? `${r.threshold.toFixed(2)} ${r.threshold_units}` : "—"}</dd></div>
          <div><dt className="text-slate-500">Pixel size</dt><dd>{r.pixel_size_m_approx ? `≈ ${r.pixel_size_m_approx} m` : "—"}</dd></div>
          <div><dt className="text-slate-500">Polygons on map</dt><dd>{r.polygon_count}{r.polygons_dropped ? ` (${r.polygons_dropped} small or extra dropped)` : ""}</dd></div>
        </dl>
        {r.low_contrast && <p className="rounded bg-amber-50 p-2 text-xs text-amber-900">Low contrast: dark and bright areas are not clearly separated. The estimate may be unreliable.</p>}
        <div>
          <p className="text-xs font-medium text-slate-500">Limitations</p>
          <ul className="mt-1 list-disc space-y-1 pl-5 text-xs text-slate-700">{r.limitations.map((l) => <li key={l}>{l}</li>)}</ul>
        </div>
      </> : <p className="text-slate-600">{a.message ?? "No results recorded."}</p>}
    </div>
  );
}
