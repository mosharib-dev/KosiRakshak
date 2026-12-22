import { useState } from "react";
import { tokenStore } from "../services/api";
import { useAsync } from "../hooks/useAsync";
import { Card, ErrorBox, Spinner } from "./ui";

type Data = { silent_villages: string[]; cut_off_villages: string[]; has_flood_data: boolean; has_road_data: boolean;
  report_checks: { reference: string; title: string; possible_duplicates: string[]; inside_mapped_flood: boolean | null }[] };

export default function Insights() {
  const [demo, setDemo] = useState(false);
  const { data, loading, error } = useAsync<Data>(async () => {
    const res = await fetch(`/api/relief/insights?demo=${demo}`, { headers: { Authorization: `Bearer ${tokenStore.get()}` } });
    if (!res.ok) throw new Error(`Request failed (${res.status})`);
    return res.json();
  }, [demo]);
  const names = (list: string[], ok: boolean) => !ok ? "Not enough map data to check." : list.length ? list.join(", ") : "None found. This does not mean safe.";

  return (
    <Card title="Smart insights (leads to verify)">
      <label className="text-sm"><input type="checkbox" checked={demo} onChange={(e) => setDemo(e.target.checked)} /> Demo data</label>
      {loading ? <Spinner /> : error ? <ErrorBox message={String(error)} /> : data && (
        <div className="mt-2 space-y-2 text-sm">
          <p><b>Silent villages</b> (in mapped flood, no report in 7 days): {names(data.silent_villages, data.has_flood_data)}</p>
          <p><b>Possibly cut off</b>: {names(data.cut_off_villages, data.has_road_data)}</p>
          <b>Report checks</b>
          {data.report_checks.map((r) => (
            <p key={r.reference}>{r.reference}: {r.title}
              {r.inside_mapped_flood !== null && (r.inside_mapped_flood ? " · inside mapped flood" : " · outside mapped flood")}
              {r.possible_duplicates.length > 0 && ` · similar to ${r.possible_duplicates.join(", ")}`}</p>
          ))}
        </div>
      )}
    </Card>
  );
}
