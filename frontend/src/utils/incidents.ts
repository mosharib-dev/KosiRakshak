import type { IncidentStatus } from "../types";

// Mirrors the server's INCIDENT_TRANSITIONS. The API enforces the rules; this only limits what the UI offers.
export const TRANSITIONS: Record<IncidentStatus, IncidentStatus[]> = {
  pending: ["under_review", "verified", "rejected"],
  under_review: ["pending", "verified", "rejected"],
  verified: ["under_review", "resolved"],
  rejected: ["under_review"],
  resolved: ["verified"],
};

export const STATUS_LABEL: Record<IncidentStatus, string> = {
  pending: "Pending", under_review: "Under review", verified: "Verified", rejected: "Rejected", resolved: "Resolved",
};

// Notes are mandatory for these targets (the server checks too).
export const NOTE_REQUIRED_FOR = new Set<IncidentStatus>(["rejected", "resolved"]);

export const MAX_PHOTO_BYTES = 5 * 1024 * 1024;
export const ACCEPTED_PHOTO_TYPES = ["image/jpeg", "image/png", "image/webp"];
