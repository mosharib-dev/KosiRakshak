import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { Activity, BarChart3, Bell, Brain, HandHeart, LayoutDashboard, LogOut, Map, MapPinned, Menu, Settings, ShieldAlert, Droplets, User as UserIcon, X } from "lucide-react";
import { useAuth } from "../hooks/useAuth";
import { api } from "../services/api";
import { ROLE_LABEL, hasRole } from "../utils/roles";
import type { IncidentRow, Role } from "../types";
import { Badge, statusTone } from "../components/ui";

const NAV: { to: string; label: string; icon: typeof Map; roles?: Role[] }[] = [
  { to: "/app", label: "Overview", icon: LayoutDashboard },
  { to: "/app/flood-intelligence", label: "Flood Intelligence", icon: Droplets },
  { to: "/app/map", label: "Interactive Map", icon: Map },
  { to: "/app/villages", label: "Village Intelligence", icon: MapPinned },
  { to: "/app/incidents", label: "Incident Reports", icon: ShieldAlert },
  { to: "/app/relief", label: "Relief Coordination", icon: HandHeart, roles: ["coordinator", "admin"] },
  { to: "/app/ai", label: "AI Analysis", icon: Brain, roles: ["coordinator", "admin"] },
  { to: "/app/analytics", label: "Analytics & Reports", icon: BarChart3 },
  { to: "/app/admin", label: "Administration", icon: Settings, roles: ["admin"] },
];

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const { user } = useAuth();
  return (
    <nav aria-label="Main" className="flex h-full flex-col bg-navy-900 text-slate-200">
      <Link to="/" className="flex items-center gap-2 px-5 py-4 text-lg font-semibold text-white"><Activity size={20} /> KosiRakshak</Link>
      <ul className="flex-1 space-y-1 px-3">
        {NAV.filter((n) => hasRole(user?.role, n.roles)).map((n) => (
          <li key={n.to}>
            <NavLink to={n.to} end={n.to === "/app"} onClick={onNavigate}
              className={({ isActive }) => `flex items-center gap-3 rounded-md px-3 py-2 text-sm ${isActive ? "bg-blue-700 text-white" : "hover:bg-navy-800"}`}>
              <n.icon size={18} /> {n.label}
            </NavLink>
          </li>
        ))}
      </ul>
      <p className="px-5 py-4 text-xs text-slate-400">Complements official systems. Not an official warning service.</p>
    </nav>
  );
}

function Notifications() {
  const { user } = useAuth();
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<IncidentRow[] | null>(null);
  const canSee = hasRole(user?.role, ["coordinator", "admin"]);
  useEffect(() => {
    if (open && canSee && items === null) api.recentIncidents(20).then((r) => setItems(r.items.filter((i) => i.status === "pending"))).catch(() => setItems([]));
  }, [open, canSee, items]);
  return (
    <div className="relative">
      <button aria-label="Notifications" onClick={() => setOpen((o) => !o)} className="relative rounded-md p-2 text-slate-600 hover:bg-slate-100"><Bell size={20} />
        {canSee && items && items.length > 0 && <span className="absolute right-1 top-1 h-2 w-2 rounded-full bg-red-600" />}
      </button>
      {open && (
        <div className="absolute right-0 z-30 mt-2 w-80 rounded-lg border border-slate-200 bg-white p-3 shadow-lg">
          <h3 className="mb-2 text-sm font-semibold">Notifications</h3>
          {!canSee ? <p className="text-sm text-slate-500">Notifications for pending reports are shown to coordinators and administrators.</p>
            : items === null ? <p className="text-sm text-slate-500">Loading…</p>
            : items.length === 0 ? <p className="text-sm text-slate-500">No reports awaiting review.</p>
            : <ul className="space-y-2">{items.slice(0, 6).map((i) => (
                <li key={i.id} className="text-sm"><Badge tone={statusTone(i.status)}>pending</Badge> <span className="ml-1">{i.title}</span>
                  <span className="block text-xs text-slate-500">{i.reference}{i.is_demo ? " · DEMO" : ""}</span></li>))}</ul>}
        </div>
      )}
    </div>
  );
}

function ProfileMenu() {
  const { user, logout } = useAuth();
  const nav = useNavigate();
  const [open, setOpen] = useState(false);
  if (!user) return <Link to="/login" className="rounded-md bg-blue-700 px-3 py-2 text-sm font-medium text-white hover:bg-blue-800">Sign in</Link>;
  return (
    <div className="relative">
      <button onClick={() => setOpen((o) => !o)} aria-label="Profile menu" className="flex items-center gap-2 rounded-md p-1.5 hover:bg-slate-100">
        <span className="flex h-8 w-8 items-center justify-center rounded-full bg-blue-700 text-sm font-semibold text-white">{user.full_name[0]?.toUpperCase()}</span>
        <span className="hidden text-left text-sm sm:block"><span className="block font-medium leading-tight">{user.full_name}</span><span className="block text-xs text-slate-500">{ROLE_LABEL[user.role]}</span></span>
      </button>
      {open && (
        <div className="absolute right-0 z-30 mt-2 w-48 rounded-lg border border-slate-200 bg-white py-1 shadow-lg">
          <Link to="/app/profile" onClick={() => setOpen(false)} className="flex items-center gap-2 px-3 py-2 text-sm hover:bg-slate-50"><UserIcon size={16} /> Profile</Link>
          <button onClick={() => { logout(); setOpen(false); nav("/"); }} className="flex w-full items-center gap-2 px-3 py-2 text-sm hover:bg-slate-50"><LogOut size={16} /> Sign out</button>
        </div>
      )}
    </div>
  );
}

export default function AppLayout() {
  const [drawer, setDrawer] = useState(false);
  return (
    <div className="flex min-h-screen bg-slate-50">
      <aside className="hidden w-64 shrink-0 md:block"><div className="fixed inset-y-0 w-64"><Sidebar /></div></aside>
      {drawer && (
        <div className="fixed inset-0 z-40 md:hidden" role="dialog" aria-modal="true">
          <div className="absolute inset-0 bg-black/40" onClick={() => setDrawer(false)} />
          <div className="absolute inset-y-0 left-0 w-64"><Sidebar onNavigate={() => setDrawer(false)} />
            <button aria-label="Close menu" onClick={() => setDrawer(false)} className="absolute right-2 top-3 text-white"><X size={20} /></button></div>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex items-center justify-between border-b border-slate-200 bg-white px-4 py-2">
          <button aria-label="Open menu" className="rounded-md p-2 hover:bg-slate-100 md:hidden" onClick={() => setDrawer(true)}><Menu size={20} /></button>
          <span className="hidden text-sm text-slate-500 md:block">Pilot region: Supaul district, Bihar</span>
          <div className="flex items-center gap-2"><Notifications /><ProfileMenu /></div>
        </header>
        <main className="min-w-0 flex-1 p-4 md:p-6"><Outlet /></main>
      </div>
    </div>
  );
}
