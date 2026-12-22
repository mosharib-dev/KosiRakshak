export type Role = "public" | "volunteer" | "coordinator" | "admin";
export interface User { id: string; email: string; full_name: string; role: Role; is_active: boolean }
export type DataStatus = "LIVE" | "HISTORICAL" | "DEMO" | "DATA_UNAVAILABLE";
export interface Summary {
  data_status: DataStatus;
  metrics: {
    total_villages: number; villages_with_flood_observations: number; reported_incidents: number;
    verified_incidents: number; potentially_affected_infrastructure: number; open_relief_requests: number;
  };
  severity_distribution: Record<string, number>;
  category_distribution: Record<string, number>;
  status_distribution: Record<string, number>;
  block_summary: { block: string; incidents: number }[];
  recent_analyses: { id: string; status: string; mode: string; model_version: string | null;
    flooded_area_km2: number | null; created_at: string; is_demo: boolean; message: string | null }[];
  notes: string[];
}
export interface IncidentRow {
  id: string; reference: string; title: string; category: string; status: string; severity: string | null;
  block: string | null; incident_date: string | null; created_at: string; is_demo: boolean;
}
export interface Paged<T> { items: T[]; total: number; page: number; page_size: number }
export interface AuditRow { id: string; actor_id: string | null; action: string; entity: string;
  entity_id: string | null; detail: unknown; created_at: string }

export type Priority = "high" | "medium" | "low" | "insufficient_data" | null;
export interface VillageRow { id: string; name: string; block: string | null; is_demo: boolean; source: string | null;
  has_boundary: boolean; lat: number | null; lon: number | null; score: number | null; priority: Priority }
export interface Facility { id: string; name: string | null; kind: string; is_demo: boolean; dist_m: number; in_flood: boolean }
export interface VillageIncident { id: string; reference: string; title: string; category: string; status: string;
  severity: string | null; is_demo: boolean; incident_date: string | null }
export interface VillageDetail {
  id: string; name: string; block: string | null; district: string | null; is_demo: boolean; source: string | null;
  population: number | null; population_source: string | null; has_boundary: boolean; lat: number; lon: number;
  flood_status: string; flood_status_note: string; radius_m: number; facilities: Facility[];
  road_segments_nearby: number; nearest_road_m: number | null; incidents: VillageIncident[];
}
export interface Impact {
  score: number; priority: Priority; note: string; disclaimer: string; weights: Record<string, number>;
  factors: { key: string; label: string; value: number; weight: number; contribution: number }[];
  details: Record<string, number | string | boolean>;
}
export interface ImportResult { kind: string; imported: number; skipped: number; replaced: number;
  population_ignored_no_source: number; errors: string[] }

// ---- Phase 4: incidents, classification, relief ----
export type Severity = "low" | "medium" | "high";
export type IncidentStatus = "pending" | "under_review" | "verified" | "rejected" | "resolved";
export interface IncidentListItem {
  id: string; reference: string; title: string; category: string; status: IncidentStatus; severity: Severity | null;
  block: string | null; reported_village: string | null; latitude: number | null; longitude: number | null;
  incident_date: string | null; created_at: string; updated_at: string; is_demo: boolean; photo_count: number;
  status_explanation: string; ai_category?: string | null; ai_suggested_severity?: Severity | null;
}
export interface IncidentPhoto { id: string; content_type: string; size_bytes: number; url: string }
export interface IncidentActivity { decision: string; notes: string | null; by: string; created_at: string }
export interface IncidentDetail extends IncidentListItem {
  description: string; your_report?: boolean;
  // Staff-only fields (absent for public callers):
  contact_info?: string | null;
  ai_suggestion?: { category: string | null; confidence: number | null; suggested_severity: Severity | null;
    keywords: string[]; model_version: string | null; note: string };
  resolution_notes?: string | null; resolved_at?: string | null; photos?: IncidentPhoto[]; activity?: IncidentActivity[];
}
export interface IncidentOptions {
  blocks: { id: string; name: string }[]; categories: { value: string; label: string }[];
  max_photos: number; max_photo_mb: number;
}
export interface SubmitResult {
  id: string; reference: string; status: IncidentStatus; message: string; photos_saved: number;
  ai_suggestion: { category: string; confidence: number; suggested_severity: Severity; note: string };
}
export interface TrackResult { reference: string; title: string; category: string; status: IncidentStatus;
  status_explanation: string; created_at: string; updated_at: string }
export interface Classification {
  status: "suggestion"; category: string; confidence: number;
  top_categories: { category: string; confidence: number }[]; suggested_severity: Severity;
  keywords: string[]; model_version: string; confidence_note: string; limitations: string;
}
export interface ReliefQueueItem {
  id: string; title: string; status: string; priority: number; is_demo: boolean;
  block: string | null; village: string | null;
  incident: { id: string; reference: string; category: string; severity: Severity | null; status: IncidentStatus;
    reported_village: string | null } | null;
  assignments: { id: string; volunteer: string; status: string; notes: string | null }[];
  created_at: string;
}
export interface ReliefPriorities {
  summary: { pending_reports: number; verified_incidents: number; open_requests: number; high_priority_open: number };
  queue: ReliefQueueItem[];
  access_problems_by_block: { block: string; reports: number }[];
  recent_activity: { action: string; entity_id: string | null; detail: unknown; created_at: string }[];
  note: string;
}
export interface Volunteer { id: string; name: string }

// ---- Phase 5: satellite uploads and flood analysis ----
export interface SatelliteImage {
  id: string; filename: string; sensor: string | null; crs: string | null; width: number; height: number;
  band_count: number; acquired_at: string | null; bounds_4326: [number, number, number, number] | null;
  pixel_size_m_approx: number | null; dtype: string | null; is_demo: boolean;
  data_status: "DEMO" | "UNVERIFIED_UPLOAD"; created_at: string;
}
export interface FloodAnalysisResults {
  image_id: string; band: number; method: string; model_version: string; threshold: number | null;
  threshold_units: string; low_contrast: boolean; notes: string[]; flooded_pixels: number; valid_pixels: number;
  flooded_share_of_valid: number; flooded_area_km2: number; pixel_size_m_approx: number | null;
  polygon_count: number; polygons_dropped: number; observation_date: string | null;
  data_status: "DEMO" | "UNVERIFIED_ESTIMATE"; limitations: string[];
}
export interface FloodAnalysis {
  id: string; status: "queued" | "processing" | "completed" | "failed" | "unavailable"; mode: "threshold" | "model" | "demo";
  model_version: string | null; message: string | null; flooded_area_km2: number | null; is_demo: boolean;
  data_status: "DEMO" | "UNVERIFIED_ESTIMATE" | null; started_at: string | null; completed_at: string | null;
  image: { id: string; filename: string; acquired_at: string | null; is_demo: boolean } | null;
  has_preview: boolean; results?: FloodAnalysisResults; preview_url?: string | null;
}
export interface AiStatus {
  methods: { mode: "threshold" | "model"; available: boolean; is_machine_learning: boolean; description: string; message?: string | null }[];
  accuracy_reported: boolean; note: string;
}
