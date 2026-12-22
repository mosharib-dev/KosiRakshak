import { Card } from "../components/ui";

export default function Placeholder({ title, phase, summary, planned }: { title: string; phase: number; summary: string; planned: string[] }) {
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">{title}</h1>
      <div className="rounded-md border border-slate-300 bg-slate-100 p-3 text-sm text-slate-700">Not implemented yet. This module is scheduled for <strong>Phase {phase}</strong>; nothing on this page is functional or simulated.</div>
      <Card title="What this module will do"><p className="text-sm text-slate-700">{summary}</p>
        <ul className="mt-3 list-disc pl-5 text-sm text-slate-600">{planned.map((p) => <li key={p}>{p}</li>)}</ul></Card>
    </div>
  );
}
