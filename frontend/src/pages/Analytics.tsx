import { useState } from "react";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge, Button, Card, Empty, ErrorBox, Spinner, inputCls } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { tokenStore } from "../services/api";

type Report = { data_status: string; total: number; verification_rate: number | null; avg_resolution_hours: number | null;
  by_category: Record<string, number>; by_block: Record<string, number>; by_status: Record<string, number>; by_month: Record<string, number> };

async function get(path: string) {
  const res = await fetch(path, { headers: { Authorization: `Bearer ${tokenStore.get()}` } });
  if (!res.ok) throw new Error(res.status === 403 ? "Coordinator or admin access required." : `Request failed (${res.status})`);
  return res;
}

export default function Analytics() {
  const [demo, setDemo] = useState(false);
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [error, setError] = useState("");
  const q = new URLSearchParams({ demo: String(demo), ...(start && { start }), ...(end && { end }) }).toString();
  const { data, loading, error: loadError } = useAsync<Report>(() => get(`/api/reports/summary?${q}`).then((r) => r.json()), [q]);

  async function download(format: "csv" | "pdf") {
    setError("");
    try {
      const url = URL.createObjectURL(await (await get(`/api/reports/export?format=${format}&${q}`)).blob());
      const a = document.createElement("a");
      a.href = url; a.download = `kosirakshak-report.${format}`; a.click();
      URL.revokeObjectURL(url);
    } catch (e) { setError((e as Error).message); }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <input type="date" aria-label="Start date" className={`${inputCls} !w-auto`} value={start} onChange={(e) => setStart(e.target.value)} />
        <input type="date" aria-label="End date" className={`${inputCls} !w-auto`} value={end} onChange={(e) => setEnd(e.target.value)} />
        <label className="text-sm"><input type="checkbox" checked={demo} onChange={(e) => setDemo(e.target.checked)} /> Demo data</label>
        <Button onClick={() => download("csv")}>CSV (verified)</Button>
        <Button onClick={() => download("pdf")}>Situation report PDF</Button>
      </div>
      {error && <ErrorBox message={error} />}
      {loading ? <Spinner /> : loadError ? <ErrorBox message={String(loadError)} /> : data && (
        <>
          <p className="text-sm"><Badge tone="amber">{data.data_status}</Badge> {data.total} reports · verification rate {data.verification_rate === null ? "n/a" : `${Math.round(data.verification_rate * 100)}%`} · average resolution {data.avg_resolution_hours ?? "n/a"} h</p>
          <div className="grid gap-4 md:grid-cols-2">
            {([["Categories", data.by_category], ["Blocks", data.by_block], ["Status", data.by_status], ["Reports per month", data.by_month]] as const).map(([title, counts]) => (
              <Card key={title} title={title}>
                {Object.keys(counts).length === 0 ? <Empty>No reports in this period.</Empty> : (
                  <ResponsiveContainer width="100%" height={220}>
                    <BarChart data={Object.entries(counts).map(([name, count]) => ({ name, count }))}>
                      <XAxis dataKey="name" fontSize={11} /><YAxis allowDecimals={false} width={28} /><Tooltip /><Bar dataKey="count" fill="#2563eb" />
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </Card>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
