import { useCallback, useEffect, useState } from "react";
import { api } from "../services/api";
import { Button } from "./ui";

const KEY = "kr_offline_reports";
type Item = Record<string, string>;
const read = (): Item[] => { try { return JSON.parse(localStorage.getItem(KEY) || "[]"); } catch { return []; } };
const write = (items: Item[]) => localStorage.setItem(KEY, JSON.stringify(items));

export function saveOffline(form: FormData): boolean {
  const item: Item = {};
  form.forEach((v, k) => { if (typeof v === "string") item[k] = v; }); // photos are not stored
  try { write([...read(), item]); window.dispatchEvent(new Event("kr-queued")); return true; } catch { return false; }
}

let sending = false; // prevents two sends of the same report

export default function OfflineQueue() {
  const [count, setCount] = useState(read().length);
  const [note, setNote] = useState("");

  const send = useCallback(async () => {
    if (sending || !navigator.onLine) return;
    sending = true;
    const refs: string[] = [];
    try {
      for (let next = read()[0]; next; next = read()[0]) {
        const form = new FormData();
        Object.entries(next).forEach(([k, v]) => form.append(k, v));
        refs.push((await api.submitIncident(form)).reference);
        write(read().slice(1));
      }
      if (refs.length) setNote(`Sent. References: ${refs.join(", ")}`);
    } catch (e) {
      setNote(`${refs.length ? `Sent: ${refs.join(", ")}. ` : ""}Could not send the rest: ${(e as Error).message}`);
    } finally { sending = false; setCount(read().length); }
  }, []);

  useEffect(() => {
    const update = () => setCount(read().length);
    window.addEventListener("online", send);
    window.addEventListener("kr-queued", update);
    send();
    return () => { window.removeEventListener("online", send); window.removeEventListener("kr-queued", update); };
  }, [send]);

  if (!count && !note) return null;
  return (
    <div className="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm" role="status">
      {count > 0 && <p>{count} report(s) saved on this device and <b>not yet sent</b>. <Button type="button" onClick={send}>Send now</Button></p>}
      {note && <p>{note}</p>}
    </div>
  );
}
