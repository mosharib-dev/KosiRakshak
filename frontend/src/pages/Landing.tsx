import { Link } from "react-router-dom";
import { Activity, Brain, Map, ShieldAlert, Users } from "lucide-react";
import { useAuth } from "../hooks/useAuth";

const FEATURES = [
  { icon: Map, t: "Interactive flood map", d: "OpenStreetMap-based layers for villages, roads, facilities and flood observations." },
  { icon: ShieldAlert, t: "Community reporting", d: "Geotagged incident reports with human verification before anything is treated as confirmed." },
  { icon: Brain, t: "Transparent AI assistance", d: "Satellite flood-mask analysis and report classification, always labelled as estimates or suggestions." },
  { icon: Users, t: "Relief prioritisation", d: "A configurable, explainable score to help coordinators decide where to assess first." },
];

export default function Landing() {
  const { user } = useAuth();
  return (
    <div className="min-h-screen bg-white">
      <header className="flex items-center justify-between bg-navy-900 px-6 py-4 text-white">
        <span className="flex items-center gap-2 text-lg font-semibold"><Activity size={20} /> KosiRakshak</span>
        <nav className="flex items-center gap-3 text-sm">
          <Link to="/app" className="hover:underline">Dashboard</Link>
          {user ? <Link to="/app/profile" className="rounded-md bg-blue-600 px-3 py-1.5">Account</Link>
            : <><Link to="/login" className="hover:underline">Sign in</Link><Link to="/register" className="rounded-md bg-blue-600 px-3 py-1.5">Register</Link></>}
        </nav>
      </header>
      <section className="mx-auto max-w-4xl px-6 py-16 text-center">
        <p className="text-sm font-semibold uppercase tracking-wide text-blue-700">Pilot region: Supaul district, Bihar</p>
        <h1 className="mt-3 text-3xl font-bold text-navy-900 sm:text-4xl">Flood impact assessment and relief intelligence for the Kosi region</h1>
        <p className="mx-auto mt-4 max-w-2xl text-slate-600">An open-source research platform that helps organisations see where flooding may have affected communities, collect and verify field reports, and decide where to send assessment teams first.</p>
        <div className="mt-8 flex flex-wrap justify-center gap-3">
          <Link to="/app" className="rounded-md bg-blue-700 px-5 py-2.5 font-medium text-white hover:bg-blue-800">Open dashboard</Link>
          <Link to="/app/incidents" className="rounded-md border border-slate-300 px-5 py-2.5 font-medium text-slate-700 hover:bg-slate-50">Report an incident</Link>
        </div>
      </section>
      <section className="mx-auto grid max-w-5xl gap-4 px-6 pb-12 sm:grid-cols-2">
        {FEATURES.map((f) => (
          <div key={f.t} className="rounded-lg border border-slate-200 p-5">
            <f.icon className="text-blue-700" size={22} /><h2 className="mt-2 font-semibold">{f.t}</h2><p className="mt-1 text-sm text-slate-600">{f.d}</p>
          </div>))}
      </section>
      <section className="border-t border-amber-200 bg-amber-50 px-6 py-6">
        <p className="mx-auto max-w-3xl text-sm text-amber-900"><strong>Important:</strong> KosiRakshak is not an official warning or emergency service and does not replace government flood forecasting. In an emergency contact local authorities or the national emergency number (112). Satellite-derived observations, AI estimates, community reports and verified information are always shown separately.</p>
      </section>
    </div>
  );
}
