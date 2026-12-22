import { useAuth } from "../hooks/useAuth";
import { Badge, Card } from "../components/ui";
import { ROLE_LABEL } from "../utils/roles";

export default function Profile() {
  const { user } = useAuth();
  if (!user) return null;
  return (
    <div className="max-w-xl space-y-4">
      <h1 className="text-xl font-semibold">Profile</h1>
      <Card>
        <dl className="grid grid-cols-3 gap-y-3 text-sm">
          <dt className="text-slate-500">Name</dt><dd className="col-span-2">{user.full_name}</dd>
          <dt className="text-slate-500">Email</dt><dd className="col-span-2">{user.email}</dd>
          <dt className="text-slate-500">Role</dt><dd className="col-span-2"><Badge tone="blue">{ROLE_LABEL[user.role]}</Badge></dd>
          <dt className="text-slate-500">Status</dt><dd className="col-span-2">{user.is_active ? "Active" : "Deactivated"}</dd>
        </dl>
        <p className="mt-4 text-xs text-slate-500">To change your role, ask an administrator.</p>
      </Card>
    </div>
  );
}
