import type { FeatureCollection } from "geojson";
import type { AiStatus, AuditRow, Classification, FloodAnalysis, SatelliteImage, Impact, ImportResult, IncidentDetail, IncidentListItem, IncidentOptions,
  IncidentRow, Paged, ReliefPriorities, SubmitResult, Summary, TrackResult, User, Volunteer, VillageDetail, VillageRow } from "../types";

const KEY = "kr_token";
export const tokenStore = {
  get: () => { try { return localStorage.getItem(KEY); } catch { return null; } },
  set: (t: string) => { try { localStorage.setItem(KEY, t); } catch { /* ignore */ } },
  clear: () => { try { localStorage.removeItem(KEY); } catch { /* ignore */ } },
};

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  const t = tokenStore.get();
  if (t) headers.Authorization = `Bearer ${t}`;
  let res: Response;
  try { res = await fetch(path, { ...init, headers: { ...headers, ...(init.headers as object) } }); }
  catch { throw new ApiError(0, "Cannot reach the server. Check that the backend is running."); }
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      msg = typeof body.detail === "string" ? body.detail : Array.isArray(body.detail) ? body.detail.map((d: { msg: string }) => d.msg).join("; ") : msg;
    } catch { /* non-JSON error */ }
    // FastAPI answers "Not Found" for a path it does not route: the server on port 8000 is an older build.
    if (res.status === 404 && msg === "Not Found") {
      msg = `No route for ${init.method ?? "GET"} ${path} on the backend the Vite proxy reaches. A stale server is probably still running. Stop every uvicorn process, start the latest backend from the folder that contains app/api/satellite.py, then open /openapi.json on that server and confirm "version": "0.5.0".`;
    }
    throw new ApiError(res.status, msg);
  }
  return res.json() as Promise<T>;
}

/** Multipart request (no JSON Content-Type, so the browser sets the boundary). */
async function upload<T>(path: string, form: FormData, method = "POST"): Promise<T> {
  const t = tokenStore.get();
  let res: Response;
  try { res = await fetch(path, { method, body: form, headers: t ? { Authorization: `Bearer ${t}` } : {} }); }
  catch { throw new ApiError(0, "Cannot reach the server. Check your connection and try again."); }
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(res.status, typeof body.detail === "string" ? body.detail : `Request failed (${res.status})`);
  return body as T;
}

/** Fetches a protected image with the session token and returns an object URL for <img>. */
async function protectedObjectUrl(path: string): Promise<string> {
  const t = tokenStore.get();
  const res = await fetch(path, { headers: t ? { Authorization: `Bearer ${t}` } : {} });
  if (!res.ok) throw new ApiError(res.status, "Photo could not be loaded");
  return URL.createObjectURL(await res.blob());
}


const qs = (params: Record<string, string | number | undefined | null>) => {
  const p = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== "") p.set(k, String(v)); });
  const s = p.toString();
  return s ? `?${s}` : "";
};

export const api = {
  health: () => request<{ status: string; data_mode: string }>("/api/health"),
  login: (email: string, password: string) =>
    request<{ access_token: string; user: User }>("/api/auth/login", { method: "POST", body: JSON.stringify({ email, password }) }),
  register: (email: string, full_name: string, password: string) =>
    request<User>("/api/auth/register", { method: "POST", body: JSON.stringify({ email, full_name, password }) }),
  me: () => request<User>("/api/auth/me"),
  summary: () => request<Summary>("/api/dashboard/summary"),
  recentIncidents: (limit = 8) => request<{ items: IncidentRow[] }>(`/api/dashboard/recent-incidents?limit=${limit}`),
  adminUsers: (page = 1) => request<Paged<User>>(`/api/admin/users?page=${page}&page_size=50`),
  adminPatchUser: (id: string, body: { role?: string; is_active?: boolean }) =>
    request<User>(`/api/admin/users/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  mapLayer: (name: "villages" | "infrastructure" | "flood-extent" | "incidents") => request<FeatureCollection>(`/api/map/${name}`),
  villages: (page: number, q: string) => request<Paged<VillageRow>>(`/api/villages?page=${page}&page_size=25&q=${encodeURIComponent(q)}`),
  village: (id: string) => request<VillageDetail>(`/api/villages/${id}`),
  villageImpact: (id: string) => request<Impact>(`/api/villages/${id}/impact`),
  recomputeScores: () => request<{ villages_scored: number }>("/api/villages/recompute-scores", { method: "POST" }),
  getWeights: () => request<{ weights: Record<string, number>; defaults: Record<string, number>; labels: Record<string, string> }>("/api/admin/settings/scoring-weights"),
  putWeights: (weights: Record<string, number>) => request<{ weights: Record<string, number> }>("/api/admin/settings/scoring-weights", { method: "PUT", body: JSON.stringify({ weights }) }),
  importGeojson: async (form: FormData): Promise<ImportResult> => {
    const t = tokenStore.get();
    let res: Response;
    try { res = await fetch("/api/admin/import/geojson", { method: "POST", body: form, headers: t ? { Authorization: `Bearer ${t}` } : {} }); }
    catch { throw new ApiError(0, "Cannot reach the server."); }
    const body = await res.json().catch(() => ({}));
    if (!res.ok) throw new ApiError(res.status, typeof body.detail === "string" ? body.detail : `Import failed (${res.status})`);
    return body as ImportResult;
  },
  auditLogs: () => request<Paged<AuditRow>>("/api/admin/audit-logs?page_size=20"),

  // Phase 4
  incidentOptions: () => request<IncidentOptions>("/api/incidents/options"),
  submitIncident: (form: FormData) => upload<SubmitResult>("/api/incidents", form),
  incidents: (params: { status?: string; category?: string; severity?: string; q?: string; page?: number }) =>
    request<Paged<IncidentListItem> & { scope: string }>(`/api/incidents${qs({ page_size: 25, ...params })}`),
  incident: (id: string) => request<IncidentDetail>(`/api/incidents/${id}`),
  trackIncident: (reference: string) => request<TrackResult>(`/api/incidents/track/${encodeURIComponent(reference.trim())}`),
  changeIncidentStatus: (id: string, status: string, notes?: string) =>
    request<IncidentDetail>(`/api/incidents/${id}/status`, { method: "PATCH", body: JSON.stringify({ status, notes: notes || null }) }),
  verifyIncident: (id: string, decision: string, severity: string | null, notes: string) =>
    request<IncidentDetail>(`/api/incidents/${id}/verify`, { method: "POST", body: JSON.stringify({ decision, severity, notes: notes || null }) }),
  addIncidentNote: (id: string, text: string) =>
    request<{ id: string }>(`/api/incidents/${id}/notes`, { method: "POST", body: JSON.stringify({ text }) }),
  photoObjectUrl: (url: string) => protectedObjectUrl(url),
  satelliteImages: () => request<{ items: SatelliteImage[] }>("/api/satellite/images"),
  uploadSatellite: (form: FormData) => upload<SatelliteImage>("/api/satellite/images", form),
  aiStatus: () => request<AiStatus>("/api/ai/status"),
  floodAnalyses: () => request<{ items: FloodAnalysis[]; scope: string }>("/api/ai/analyses?limit=50"),
  floodAnalysis: (id: string) => request<FloodAnalysis>(`/api/ai/analyses/${id}`),
  runFloodAnalysis: (body: { satellite_image_id: string; mode: "threshold" | "model"; band: number; threshold?: number | null }) =>
    request<FloodAnalysis>("/api/ai/flood-analysis", { method: "POST", body: JSON.stringify(body) }),
  analysisPreviewObjectUrl: (id: string) => protectedObjectUrl(`/api/ai/analyses/${id}/preview`),
  classifyIncident: (text: string) => request<Classification>("/api/ai/classify-incident", { method: "POST", body: JSON.stringify({ text }) }),
  reliefPriorities: () => request<ReliefPriorities>("/api/relief/priorities"),
  volunteers: () => request<{ items: Volunteer[] }>("/api/relief/volunteers"),
  assignVolunteer: (relief_request_id: string, volunteer_id: string, notes?: string) =>
    request<{ id: string }>("/api/relief/assignments", { method: "POST", body: JSON.stringify({ relief_request_id, volunteer_id, notes: notes || null }) }),
  updateReliefRequest: (id: string, status: string, resolution_notes?: string) =>
    request<{ id: string; status: string }>(`/api/relief/requests/${id}`, { method: "PATCH", body: JSON.stringify({ status, resolution_notes: resolution_notes || null }) }),
};
