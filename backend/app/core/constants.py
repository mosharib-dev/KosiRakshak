ROLE_PUBLIC, ROLE_VOLUNTEER, ROLE_COORDINATOR, ROLE_ADMIN = "public", "volunteer", "coordinator", "admin"
ALL_ROLES = [ROLE_PUBLIC, ROLE_VOLUNTEER, ROLE_COORDINATOR, ROLE_ADMIN]

INCIDENT_CATEGORIES = [
    "flooding", "road_blocked", "bridge_damaged", "house_damage", "health_emergency",
    "drinking_water_issue", "electricity_disruption", "rescue_assistance_request", "other",
]
INCIDENT_STATUSES = ["pending", "under_review", "verified", "rejected", "resolved"]
SEVERITIES = ["low", "medium", "high"]
RELIEF_STATUSES = ["open", "in_progress", "fulfilled", "closed"]
INFRA_KINDS = ["road", "bridge", "school", "health", "shelter", "other"]
ANALYSIS_STATUSES = ["queued", "processing", "completed", "failed", "unavailable"]
ANALYSIS_MODES = ["demo", "threshold", "model"]


def sql_in(values):
    return ", ".join(f"'{v}'" for v in values)

# ---- Phase 4: incident workflow ----
VERIFICATION_DECISIONS = ["verified", "rejected", "needs_info", "note"]
# Statuses the public may see. Pending/under-review reports are unverified and never shown as verified.
PUBLIC_INCIDENT_STATUSES = ["verified", "resolved"]
# Allowed manual status changes. Enforced in the service layer, not only in the UI.
INCIDENT_TRANSITIONS = {
    "pending": {"under_review", "verified", "rejected"},
    "under_review": {"pending", "verified", "rejected"},
    "verified": {"under_review", "resolved"},
    "rejected": {"under_review"},
    "resolved": {"verified"},
}
# Bihar (lon/lat, WGS84), deliberately generous. Same bounds as the GeoJSON importer.
BIHAR_BOUNDS = (83.0, 24.0, 89.0, 28.0)
RESCUE_CATEGORIES = ["rescue_assistance_request", "health_emergency"]
PHOTO_MAX_PER_INCIDENT = 3

# ---- Phase 5: satellite / flood analysis ----
RASTER_MAX_PIXELS = 25_000_000  # about 5000 x 5000; larger scenes need tiled processing (future work)
FLOOD_POLYGON_MAX = 1000        # largest polygons kept when vectorising a mask
FLOOD_POLYGON_MIN_PIXELS = 4    # ignore specks smaller than this
