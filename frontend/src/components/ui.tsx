import type { ButtonHTMLAttributes, ReactNode } from "react";

export function Card({ title, action, children, className = "" }: { title?: string; action?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`rounded-lg border border-slate-200 bg-white shadow-sm ${className}`}>
      {title && (
        <header className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
          <h2 className="text-sm font-semibold text-slate-800">{title}</h2>{action}
        </header>
      )}
      <div className="p-4">{children}</div>
    </section>
  );
}

const tones = {
  red: "bg-red-100 text-red-800", amber: "bg-amber-100 text-amber-800", green: "bg-green-100 text-green-800",
  blue: "bg-blue-100 text-blue-800", slate: "bg-slate-100 text-slate-700",
};
export function Badge({ tone = "slate", children }: { tone?: keyof typeof tones; children: ReactNode }) {
  return <span className={`inline-block rounded px-2 py-0.5 text-xs font-medium ${tones[tone]}`}>{children}</span>;
}

export function Button({ variant = "primary", className = "", ...p }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "ghost" | "danger" }) {
  const v = { primary: "bg-blue-700 text-white hover:bg-blue-800", ghost: "border border-slate-300 text-slate-700 hover:bg-slate-50", danger: "bg-red-600 text-white hover:bg-red-700" }[variant];
  return <button {...p} className={`inline-flex items-center justify-center gap-2 rounded-md px-3 py-2 text-sm font-medium disabled:opacity-50 ${v} ${className}`} />;
}

export function Spinner({ label = "Loading…" }: { label?: string }) {
  return <p role="status" className="py-6 text-center text-sm text-slate-500">{label}</p>;
}
export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-800">
      {message} {onRetry && <button onClick={onRetry} className="ml-2 underline">Retry</button>}
    </div>
  );
}
export function Empty({ children }: { children: ReactNode }) {
  return <p className="py-6 text-center text-sm text-slate-500">{children}</p>;
}
export const inputCls = "w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600";

export const severityTone = (s: string | null) => (s === "high" ? "red" : s === "medium" ? "amber" : s === "low" ? "green" : "slate") as keyof typeof tones;
export const statusTone = (s: string) => (s === "verified" || s === "resolved" ? "green" : s === "rejected" ? "red" : s === "under_review" ? "blue" : "amber") as keyof typeof tones;
