import { useEffect, useMemo, useState } from "react";
import { GeoJSON, LayersControl, MapContainer, TileLayer } from "react-leaflet";
import type { Feature, FeatureCollection, Geometry } from "geojson";
import type { PathOptions } from "leaflet";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { Link } from "react-router-dom";
import { api } from "../services/api";
import { useAuth } from "../hooks/useAuth";
import DataStatusBadge from "../components/DataStatusBadge";
import { Badge, Card, ErrorBox, Spinner, severityTone, statusTone } from "../components/ui";
import { label } from "../utils/roles";
import type { DataStatus, VillageDetail } from "../types";

type Props = Record<string, any>; // GeoJSON feature properties vary by layer
type Sel = { props: Props; lat: number; lon: number } | null;
type Layers = { villages: FeatureCollection; infra: FeatureCollection; flood: FeatureCollection; incidents: FeatureCollection };

const SEV: Record<string, string> = { high: "#dc2626", medium: "#d97706", low: "#16a34a" };
const INFRA: Record<string, string> = { school: "#4f46e5", health: "#0d9488", shelter: "#9333ea", bridge: "#b45309", other: "#64748b" };

function center(g: Geometry): [number, number] {
  const b = L.geoJSON(g as never).getBounds().getCenter();
  return [b.lat, b.lng];
}
const isPoint = (f: Feature) => f.geometry.type === "Point";

export default function MapPage() {
  const { user } = useAuth();
  const [layers, setLayers] = useState<Layers | null>(null);
  const [error, setError] = useState("");
  const [status, setStatus] = useState<DataStatus>("DATA_UNAVAILABLE");
  const [sel, setSel] = useState<Sel>(null);
  const [detail, setDetail] = useState<VillageDetail | null>(null);

  function load() {
    setError(""); setLayers(null);
    Promise.all([api.mapLayer("villages"), api.mapLayer("infrastructure"), api.mapLayer("flood-extent"), api.mapLayer("incidents")])
      .then(([villages, infra, flood, incidents]) => setLayers({ villages, infra, flood, incidents }))
      .catch((e: Error) => setError(e.message));
    api.summary().then((s) => setStatus(s.data_status)).catch(() => undefined);
  }
  useEffect(load, []);

  useEffect(() => {
    setDetail(null);
    if (sel?.props.layer === "village") api.village(sel.props.id).then(setDetail).catch(() => undefined);
  }, [sel]);

  const split = useMemo(() => {
    const f = layers?.infra.features ?? [];
    const by = (p: (x: Feature) => boolean): FeatureCollection => ({ type: "FeatureCollection", features: f.filter(p) });
    return { roads: by((x) => x.properties?.kind === "road"), health: by((x) => x.properties?.kind === "health"),
      schools: by((x) => x.properties?.kind === "school"), other: by((x) => !["road", "health", "school"].includes(x.properties?.kind)) };
  }, [layers]);

  if (error) return <ErrorBox message={error} onRetry={load} />;
  if (!layers) return <Spinner label="Loading map layers…" />;

  const pick = (f: Feature) => setSel({ props: f.properties ?? {}, ...(([lat, lon]) => ({ lat, lon }))(center(f.geometry)) });
  const onEach = (f: Feature, l: L.Layer) => l.on("click", (e) => { L.DomEvent.stopPropagation(e); pick(f); });
  const marker = (color: (f: Feature) => string, r = 7, opacity: (f: Feature) => number = () => 0.9) =>
    (f: Feature, ll: L.LatLng) => L.circleMarker(ll, { radius: r, color: "#fff", weight: 1.5, fillColor: color(f), fillOpacity: opacity(f) });
  const line = (c: string, w = 2): PathOptions => ({ color: c, weight: w });
  const count = (fc: FeatureCollection) => `${fc.features.length}`;
  const total = layers.villages.features.length + layers.infra.features.length + layers.flood.features.length + layers.incidents.features.length;

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-3"><h1 className="text-xl font-semibold">Interactive Map</h1><DataStatusBadge status={status} /></div>
      {status === "DEMO" && <div className="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">Layers marked DEMO are synthetic placeholders for testing. They are not real villages, facilities or an observed flood.</div>}
      {total === 0 && <div className="rounded-md border border-slate-300 bg-slate-100 p-3 text-sm text-slate-700">No geographic data is loaded. {user?.role === "admin" ? <Link className="underline" to="/app/admin">Import GeoJSON or OpenStreetMap data in Administration.</Link> : "An administrator needs to import datasets."}</div>}
      <div className="grid gap-3 lg:grid-cols-[1fr_320px]">
        <div className="relative">
          <MapContainer center={[26.12, 86.6]} zoom={10} className="h-[60vh] w-full rounded-lg border border-slate-200 lg:h-[72vh]" preferCanvas>
            <LayersControl position="topright">
              <LayersControl.BaseLayer checked name="OpenStreetMap">
                <TileLayer attribution="&copy; OpenStreetMap contributors" url="https://tile.openstreetmap.org/{z}/{x}/{y}.png" />
              </LayersControl.BaseLayer>
              <LayersControl.Overlay checked name={`Flood extent (${count(layers.flood)})`}>
                <GeoJSON key={`f${layers.flood.features.length}`} data={layers.flood} style={() => ({ color: "#0369a1", weight: 1.5, fillColor: "#38bdf8", fillOpacity: 0.35 })} onEachFeature={onEach} />
              </LayersControl.Overlay>
              <LayersControl.Overlay checked name={`Villages (${count(layers.villages)})`}>
                <GeoJSON key={`v${layers.villages.features.length}`} data={layers.villages} onEachFeature={onEach}
                  style={() => ({ color: "#1d4ed8", weight: 2, fillColor: "#3b82f6", fillOpacity: 0.15 })}
                  pointToLayer={marker((f) => (f.properties?.priority === "high" ? SEV.high : f.properties?.priority === "medium" ? SEV.medium : "#1d4ed8"), 8)} />
              </LayersControl.Overlay>
              <LayersControl.Overlay checked name={`Roads (${count(split.roads)})`}>
                <GeoJSON key={`r${split.roads.features.length}`} data={split.roads} style={() => line("#475569", 2.5)} onEachFeature={onEach} />
              </LayersControl.Overlay>
              <LayersControl.Overlay checked name={`Health facilities (${count(split.health)})`}>
                <GeoJSON key={`h${split.health.features.length}`} data={split.health} onEachFeature={onEach} pointToLayer={marker(() => INFRA.health, 6)} />
              </LayersControl.Overlay>
              <LayersControl.Overlay checked name={`Schools (${count(split.schools)})`}>
                <GeoJSON key={`s${split.schools.features.length}`} data={split.schools} onEachFeature={onEach} pointToLayer={marker(() => INFRA.school, 6)} />
              </LayersControl.Overlay>
              <LayersControl.Overlay checked name={`Community reports (${count(layers.incidents)})`}>
                <GeoJSON key={`i${layers.incidents.features.length}`} data={layers.incidents} onEachFeature={onEach}
                  pointToLayer={marker((f) => SEV[f.properties?.severity] ?? "#64748b", 8, (f) => (f.properties?.verification === "verified" ? 0.95 : 0.35))} />
              </LayersControl.Overlay>
            </LayersControl>
          </MapContainer>
          <div className="mt-2 rounded-lg border border-slate-200 bg-white p-3 text-xs" aria-label="Legend">
            <p className="mb-1 font-semibold text-slate-700">Legend</p>
            <div className="flex flex-wrap gap-x-4 gap-y-1">
              {Object.entries(SEV).map(([k, c]) => <span key={k} className="flex items-center gap-1"><i className="inline-block h-3 w-3 rounded-full" style={{ background: c }} />{label(k)} severity</span>)}
              <span className="flex items-center gap-1"><i className="inline-block h-3 w-3 rounded-full bg-slate-500 opacity-40" />Faded = unverified report</span>
              <span className="flex items-center gap-1"><i className="inline-block h-3 w-3 rounded-sm" style={{ background: "#38bdf8" }} />Flood extent</span>
              <span className="flex items-center gap-1"><i className="inline-block h-3 w-3 rounded-full" style={{ background: INFRA.school }} />School</span>
              <span className="flex items-center gap-1"><i className="inline-block h-3 w-3 rounded-full" style={{ background: INFRA.health }} />Health facility</span>
              <span className="flex items-center gap-1"><i className="inline-block h-3 w-3 rounded-full bg-blue-700" />Village (red/amber ring = scored priority)</span>
            </div>
          </div>
        </div>
        <Details sel={sel} detail={detail} onClose={() => setSel(null)} />
      </div>
    </div>
  );
}

function Row({ k, v }: { k: string; v: React.ReactNode }) {
  return <><dt className="text-slate-500">{k}</dt><dd className="break-words">{v ?? "—"}</dd></>;
}

function Details({ sel, detail, onClose }: { sel: Sel; detail: VillageDetail | null; onClose: () => void }) {
  if (!sel) return <Card title="Details"><p className="text-sm text-slate-500">Click a village, facility, flood polygon or report on the map to see its details.</p></Card>;
  const p = sel.props;
  const coords = `${sel.lat.toFixed(5)}, ${sel.lon.toFixed(5)}`;
  const kind = p.layer === "village" ? "Village" : p.layer === "incident" ? "Community report" : p.layer === "flood" ? "Flood extent polygon" : label(p.kind ?? "Infrastructure");
  return (
    <Card title={kind} action={<button onClick={onClose} className="text-xs text-slate-500 underline">Close</button>}>
      <dl className="grid grid-cols-[110px_1fr] gap-y-2 text-sm">
        <Row k="Location" v={p.name ?? p.title ?? (p.layer === "flood" ? "Observed/estimated extent" : "Unnamed")} />
        <Row k="Coordinates" v={`${coords} (centre)`} />
        <Row k="Observation date" v={p.observed_at ?? p.incident_date ?? "Not recorded"} />
        <Row k="Data source" v={p.source ?? (p.layer === "incident" ? "Community report" : "Not recorded")} />
        <Row k="Severity" v={p.severity ? <Badge tone={severityTone(p.severity)}>{p.severity}</Badge> : p.layer === "incident" ? "Not yet assessed" : p.priority ? <Badge tone={p.priority === "high" ? "red" : p.priority === "medium" ? "amber" : "green"}>{p.priority} priority (preliminary)</Badge> : "—"} />
        <Row k="Verification" v={p.layer === "incident" ? <Badge tone={statusTone(p.status)}>{label(p.status)}</Badge> : p.layer === "flood" ? (p.is_demo ? "Demo sample, not an observation" : "Source-attributed polygon; not officially verified") : "Not applicable"} />
        {p.layer === "infrastructure" && <Row k="In flood extent" v={p.in_observed_flood_extent ? "Overlaps a loaded flood polygon" : "No overlap with loaded polygons (not evidence of safety)"} />}
        {p.layer === "incident" && <Row k="Reference" v={`${p.reference}${p.block ? ` · ${p.block}` : ""}`} />}
        {p.is_demo && <Row k="Label" v={<Badge tone="amber">DEMO</Badge>} />}
      </dl>
      {p.layer === "village" && (
        <div className="mt-3 border-t border-slate-100 pt-3 text-sm">
          <p className="mb-1 font-medium">Related incidents</p>
          {!detail ? <p className="text-slate-500">Loading…</p> : detail.incidents.length === 0 ? <p className="text-slate-500">None linked.</p> :
            <ul className="space-y-1">{detail.incidents.map((i) => <li key={i.id}>{i.title} <Badge tone={statusTone(i.status)}>{label(i.status)}</Badge></li>)}</ul>}
          <Link to={`/app/villages/${p.id}`} className="mt-3 inline-block text-blue-700 underline">Open village page</Link>
        </div>)}
    </Card>
  );
}
