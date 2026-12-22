import { useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Activity } from "lucide-react";
import { useAuth } from "../hooks/useAuth";
import { Button, ErrorBox, inputCls } from "../components/ui";

function Shell({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 p-4">
      <div className="w-full max-w-sm rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
        <Link to="/" className="mb-4 flex items-center gap-2 font-semibold text-navy-900"><Activity size={18} /> KosiRakshak</Link>
        <h1 className="mb-4 text-xl font-semibold">{title}</h1>{children}
      </div>
    </div>
  );
}

export function LoginPage() {
  const { login } = useAuth(); const nav = useNavigate();
  const from = (useLocation().state as { from?: string } | null)?.from ?? "/app";
  const [email, setEmail] = useState(""); const [pw, setPw] = useState("");
  const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault(); setErr("");
    if (!email.includes("@")) return setErr("Enter a valid email address.");
    if (!pw) return setErr("Enter your password.");
    setBusy(true);
    try { await login(email.trim(), pw); nav(from, { replace: true }); }
    catch (x) { setErr((x as Error).message); } finally { setBusy(false); }
  }
  return (
    <Shell title="Sign in">
      <form onSubmit={submit} className="space-y-3" noValidate>
        {err && <ErrorBox message={err} />}
        <label className="block text-sm">Email<input className={inputCls} type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} /></label>
        <label className="block text-sm">Password<input className={inputCls} type="password" autoComplete="current-password" value={pw} onChange={(e) => setPw(e.target.value)} /></label>
        <Button type="submit" disabled={busy} className="w-full">{busy ? "Signing in…" : "Sign in"}</Button>
      </form>
      <p className="mt-4 text-sm text-slate-600">No account? <Link className="text-blue-700 underline" to="/register">Register</Link></p>
    </Shell>
  );
}

export function RegisterPage() {
  const { register } = useAuth(); const nav = useNavigate();
  const [name, setName] = useState(""); const [email, setEmail] = useState(""); const [pw, setPw] = useState("");
  const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault(); setErr("");
    if (name.trim().length < 2) return setErr("Enter your full name.");
    if (!email.includes("@")) return setErr("Enter a valid email address.");
    if (pw.length < 8) return setErr("Password must be at least 8 characters.");
    setBusy(true);
    try { await register(email.trim(), name.trim(), pw); nav("/app", { replace: true }); }
    catch (x) { setErr((x as Error).message); } finally { setBusy(false); }
  }
  return (
    <Shell title="Create an account">
      <form onSubmit={submit} className="space-y-3" noValidate>
        {err && <ErrorBox message={err} />}
        <label className="block text-sm">Full name<input className={inputCls} value={name} onChange={(e) => setName(e.target.value)} /></label>
        <label className="block text-sm">Email<input className={inputCls} type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} /></label>
        <label className="block text-sm">Password (8+ characters)<input className={inputCls} type="password" autoComplete="new-password" value={pw} onChange={(e) => setPw(e.target.value)} /></label>
        <Button type="submit" disabled={busy} className="w-full">{busy ? "Creating…" : "Register"}</Button>
      </form>
      <p className="mt-3 text-xs text-slate-500">New accounts start as Public users. Volunteer and coordinator roles are granted by an administrator.</p>
      <p className="mt-3 text-sm text-slate-600">Already registered? <Link className="text-blue-700 underline" to="/login">Sign in</Link></p>
    </Shell>
  );
}
