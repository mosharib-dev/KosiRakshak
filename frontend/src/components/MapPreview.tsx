import { MapContainer, TileLayer } from "react-leaflet";
import "leaflet/dist/leaflet.css";

// Centre of Supaul district (approximate). Layers/markers arrive in Phase 3.
export default function MapPreview() {
  return (
    <div>
      <MapContainer center={[26.12, 86.6]} zoom={9} scrollWheelZoom={false} className="h-64 w-full rounded-md" attributionControl>
        <TileLayer attribution="&copy; OpenStreetMap contributors" url="https://tile.openstreetmap.org/{z}/{x}/{y}.png" />
      </MapContainer>
      <p className="mt-2 text-xs text-slate-500">Base map only. Village, flood and incident layers are added in Phase 3; none are drawn here to avoid showing unverified locations.</p>
    </div>
  );
}
