import { Link, useParams } from "react-router-dom";
import { api } from "../services/api";
import { useAsync } from "../hooks/useAsync";
import PriorityBadge from "../components/PriorityBadge";
import { Badge, Card, Empty, ErrorBox, Spinner, severityTone, statusTone } from "../components/ui";
import { label } from "../utils/roles";

const FLOOD_TEXT: Record<string, [string, "red" | "blue" | "slate"]> = {
  overlaps_observed_flood_extent: ["Overlaps an observed/loaded flood polygon", "red"],
  no_overlap_with_loaded_observations: ["No overlap with loaded flood observations", "blue"],
  no_observation_available: ["No flood observation available", "slate"],
};

export default function VillageDetail() {
  const { id = "" } = useParams();
  const v = useAsync(() => api.village(id), [id]);
  const imp = useAsync(() => api.villageImpact(id), [id]);
  if (v.loading) return <Spinner />;
  if (v.error || !v.data) return <div className="space-y-3"><ErrorBox message={v.error || "Village not found"} onRetry={v.reload} /><Link to="/app/villages" className="text-sm text-blue-700 underline">Back to villages</Link></div>;
  const d = v.data;
  const [ft, tone] = FLOOD_TEXT[d.flood_status] ?? FLOOD_TEXT.no_observation_available;
  return (
    <div className="space-y-4">
      <Link to="/app/villages" className="text-sm text-blue-700 underline">← All villages</Link>
      <div className="flex flex-wrap items-center gap-2"><h1 className="text-xl font-semibold">{d.name}</h1>{d.is_demo && <Badge tone="amber">DEMO</Badge>}{imp.data && <PriorityBadge priority={imp.data.priority} score={imp.data.score} />}</div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Overview">
          <dl className="grid grid-cols-[130px_1fr] gap-y-2 text-sm">
            <dt className="text-slate-500">Block / District</dt><dd>{d.block ?? "Unassigned"} / {d.district ?? "—"}</dd>
            <dt className="text-slate-500">Coordinates</dt><dd>{d.lat.toFixed(5)}, {d.lon.toFixed(5)}{d.has_boundary ? " (boundary available)" : " (point only)"}</dd>
            <dt className="text-slate-500">Population</dt><dd>{d.population != null ? `${d.population.toLocaleString()} (${d.population_source})` : "Not available (no credible source loaded)"}</dd>
            <dt className="text-slate-500">Flood observation</dt><dd><Badge tone={tone}>{ft}</Badge><p className="mt-1 text-xs text-slate-500">{d.flood_status_note}</p></dd>
            <dt className="text-slate-500">Data source</dt><dd>{d.source ?? "—"}</dd>
            <dt className="text-slate-500">Roads nearby</dt><dd>{d.road_segments_nearby} segments within {d.radius_m / 1000} km{d.nearest_road_m != null ? `; nearest ${d.nearest_road_m} m` : ""}</dd>
          </dl>
          <Link to="/app/map" className="mt-3 inline-block text-sm text-blue-700 underline">View on map</Link>
        </Card>
        <Card title="Why this priority? (preliminary)">
          {imp.loading ? <Spinner /> : imp.error || !imp.data ? <ErrorBox message={imp.error} onRetry={imp.reload} /> : (
            <div className="space-y-3">
              <p className="text-sm text-slate-700">{imp.data.note}</p>
              <div className="space-y-2">{imp.data.factors.map((f) => (
                <div key={f.key} className="text-sm">
                  <div className="flex justify-between"><span>{f.label}</span><span className="text-slate-500">{f.value.toFixed(2)} × {f.weight.toFixed(2)} = <strong>{f.contribution.toFixed(3)}</strong></span></div>
                  <div className="mt-1 h-2 rounded bg-slate-100"><div className="h-2 rounded bg-blue-600" style={{ width: `${Math.min(100, f.value * 100)}%` }} /></div>
                </div>))}</div>
              <p className="text-sm font-medium">Total score: {imp.data.score.toFixed(3)}</p>
              <p className="text-xs text-slate-500">{imp.data.disclaimer}</p>
            </div>)}
        </Card>
        <Card title={`Facilities within ${d.radius_m / 1000} km`}>
          {d.facilities.length === 0 ? <Empty>No facilities loaded within this radius. That does not mean none exist.</Empty> : (
            <ul className="divide-y divide-slate-100 text-sm">{d.facilities.map((f) => (
              <li key={f.id} className="flex items-center justify-between py-2"><span>{f.name ?? "Unnamed"} <span className="text-slate-500">· {label(f.kind)} · {Math.round(f.dist_m)} m</span></span>
                {f.in_flood ? <Badge tone="red">In flood extent</Badge> : <Badge tone="slate">No overlap</Badge>}</li>))}</ul>)}
        </Card>
        <Card title="Related community reports">
          {d.incidents.length === 0 ? <Empty>No reports linked to this village.</Empty> : (
            <ul className="divide-y divide-slate-100 text-sm">{d.incidents.map((i) => (
              <li key={i.id} className="flex items-start justify-between gap-2 py-2"><div><p className="font-medium">{i.title}</p><p className="text-xs text-slate-500">{i.reference} · {label(i.category)}{i.is_demo ? " · DEMO" : ""}</p></div>
                <div className="flex flex-col items-end gap-1"><Badge tone={statusTone(i.status)}>{label(i.status)}</Badge>{i.severity && <Badge tone={severityTone(i.severity)}>{i.severity}</Badge>}</div></li>))}</ul>)}
        </Card>
      </div>
    </div>
  );
}
