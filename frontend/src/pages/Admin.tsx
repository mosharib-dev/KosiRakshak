import { useState } from "react";
import { api } from "../services/api";
import { useAsync } from "../hooks/useAsync";
import { useAuth } from "../hooks/useAuth";
import { Badge, Card, Empty, ErrorBox, Spinner } from "../components/ui";
import { ROLES, ROLE_LABEL } from "../utils/roles";
import type { Role } from "../types";
import { GeoImport, WeightsEditor } from "./AdminGeo";

export default function Admin() {
  const { user: me } = useAuth();
  const users = useAsync(() => api.adminUsers());
  const logs = useAsync(() => api.auditLogs());
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  async function patch(id: string, body: { role?: string; is_active?: boolean }) {
    setMsg(null);
    try { await api.adminPatchUser(id, body); setMsg({ ok: true, text: "User updated." }); users.reload(); logs.reload(); }
    catch (e) { setMsg({ ok: false, text: (e as Error).message }); }
  }

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">Administration</h1>
      {msg && <div role="status" className={`rounded-md p-3 text-sm ${msg.ok ? "bg-green-50 text-green-800" : "bg-red-50 text-red-800"}`}>{msg.text}</div>}
      <Card title="User management">
        {users.loading ? <Spinner /> : users.error ? <ErrorBox message={users.error} onRetry={users.reload} /> : !users.data?.items.length ? <Empty>No users.</Empty> : (
          <div className="overflow-x-auto"><table className="w-full min-w-[560px] text-sm">
            <thead className="text-left text-xs text-slate-500"><tr><th className="py-1">Name</th><th>Email</th><th>Role</th><th>Status</th></tr></thead>
            <tbody>{users.data.items.map((u) => (
              <tr key={u.id} className="border-t border-slate-100">
                <td className="py-2">{u.full_name}</td><td>{u.email}</td>
                <td><select aria-label={`Role for ${u.email}`} className="rounded border border-slate-300 px-2 py-1" value={u.role} disabled={u.id === me?.id}
                  onChange={(e) => patch(u.id, { role: e.target.value as Role })}>{ROLES.map((r) => <option key={r} value={r}>{ROLE_LABEL[r]}</option>)}</select></td>
                <td><button disabled={u.id === me?.id} onClick={() => patch(u.id, { is_active: !u.is_active })} className="underline disabled:opacity-40 disabled:no-underline">
                  {u.is_active ? <Badge tone="green">Active</Badge> : <Badge tone="red">Deactivated</Badge>}</button></td>
              </tr>))}</tbody></table></div>)}
      </Card>
      <GeoImport />
      <WeightsEditor />
      <Card title="Audit log (latest 20)">
        {logs.loading ? <Spinner /> : logs.error ? <ErrorBox message={logs.error} onRetry={logs.reload} /> : !logs.data?.items.length ? <Empty>No audit entries.</Empty> : (
          <ul className="divide-y divide-slate-100 text-sm">{logs.data.items.map((l) => (
            <li key={l.id} className="py-2"><span className="font-medium">{l.action}</span> <span className="text-slate-500">on {l.entity} · {new Date(l.created_at).toLocaleString()}</span>
              {l.detail != null && <code className="mt-1 block overflow-x-auto text-xs text-slate-600">{JSON.stringify(l.detail)}</code>}</li>))}</ul>)}
      </Card>
    </div>
  );
}
