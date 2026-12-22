"""Incident workflow rules. The API layer only parses input and maps errors to HTTP codes.

Rules enforced here (and therefore for every caller, not only the UI):
- The public sees only verified/resolved incidents, without contact details or reporter identity.
- Reporters see their own reports. Coordinators and administrators see everything.
- Status changes must follow INCIDENT_TRANSITIONS.
- AI suggestions are stored separately from human decisions and never change status or severity.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

from fastapi import HTTPException
from geoalchemy2.shape import from_shape
from shapely.geometry import Point
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.ai.incident_classifier import get_classifier
from app.core.constants import (BIHAR_BOUNDS, INCIDENT_CATEGORIES, INCIDENT_TRANSITIONS, PHOTO_MAX_PER_INCIDENT,
                                PUBLIC_INCIDENT_STATUSES, RESCUE_CATEGORIES, ROLE_ADMIN, ROLE_COORDINATOR)
from app.models import Block, Incident, IncidentPhoto, IncidentVerification, ReliefRequest, VolunteerAssignment
from app.models.user import User
from app.services import photos as photo_svc
from app.services.audit import log_action

PRIVILEGED_ROLES = (ROLE_COORDINATOR, ROLE_ADMIN)
VERIFY_RULES = {  # decision -> (target status, statuses it may be applied from)
    "verified": ("verified", {"pending", "under_review"}),
    "rejected": ("rejected", {"pending", "under_review"}),
    "needs_info": ("under_review", {"pending", "under_review"}),
}


def is_privileged(user: User | None) -> bool:
    return user is not None and user.role.name in PRIVILEGED_ROLES


def visibility_clause(user: User | None):
    """SQL filter for what this caller may list. None means no restriction."""
    if is_privileged(user):
        return None
    clauses = [Incident.status.in_(PUBLIC_INCIDENT_STATUSES)]
    if user is not None:
        clauses.append(Incident.reporter_id == user.id)
    return or_(*clauses)


def can_view(incident: Incident, user: User | None) -> bool:
    if is_privileged(user):
        return True
    if incident.status in PUBLIC_INCIDENT_STATUSES:
        return True
    return user is not None and incident.reporter_id == user.id


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _point(lat: float | None, lon: float | None):
    if lat is None and lon is None:
        return None
    if lat is None or lon is None:
        raise ValueError("Provide both latitude and longitude, or neither")
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("Coordinates are out of range")
    bx0, by0, bx1, by1 = BIHAR_BOUNDS
    if not (bx0 <= lon <= bx1 and by0 <= lat <= by1):
        raise ValueError("Coordinates are outside Bihar. Check that latitude and longitude are correct")
    return from_shape(Point(lon, lat), srid=4326)


def create_incident(db: Session, *, title: str, category: str, description: str, block_id: uuid.UUID | None,
                    reported_village: str | None, latitude: float | None, longitude: float | None,
                    incident_date: date | None, contact_info: str | None, reporter: User | None,
                    photo_blobs: list[bytes]) -> tuple[Incident, dict]:
    if category not in INCIDENT_CATEGORIES:
        raise HTTPException(422, f"Category must be one of: {', '.join(INCIDENT_CATEGORIES)}")
    if block_id is not None and db.get(Block, block_id) is None:
        raise HTTPException(422, "Unknown block")
    if incident_date is not None and incident_date > date.today():
        raise HTTPException(422, "Incident date cannot be in the future")
    if len(photo_blobs) > PHOTO_MAX_PER_INCIDENT:
        raise HTTPException(422, f"Attach at most {PHOTO_MAX_PER_INCIDENT} photos")
    try:
        location = _point(latitude, longitude)
    except ValueError as e:
        raise HTTPException(422, str(e))

    # Validate every photo before anything is written, so a bad file leaves no partial report.
    try:
        cleaned = [photo_svc.sanitize(b) for b in photo_blobs]
    except photo_svc.PhotoError as e:
        raise HTTPException(e.status, str(e))

    suggestion = get_classifier().classify(f"{title}. {description}")
    incident = Incident(
        title=title.strip(), category=category, description=description.strip(), status="pending",
        block_id=block_id, reported_village=(reported_village or "").strip() or None, location=location,
        incident_date=incident_date, contact_info=(contact_info or "").strip() or None,
        reporter_id=reporter.id if reporter else None,
        ai_category=suggestion["category"], ai_confidence=suggestion["confidence"],
        ai_severity=suggestion["suggested_severity"], ai_keywords=suggestion["keywords"],
        ai_model_version=suggestion["model_version"], is_demo=False,
    )
    db.add(incident)
    db.flush()

    written: list[str] = []
    try:
        for raw_clean, content_type, ext in cleaned:
            stored = photo_svc.store_clean(raw_clean, content_type, ext, incident.id)
            written.append(stored.file_path)
            db.add(IncidentPhoto(incident_id=incident.id, file_path=stored.file_path,
                                 content_type=stored.content_type, size_bytes=stored.size_bytes))
        log_action(db, reporter.id if reporter else None, "incident.create", "incident", str(incident.id),
                   {"category": category, "photos": len(cleaned), "anonymous": reporter is None})
        db.commit()
    except Exception:
        db.rollback()
        photo_svc.remove_files(written)
        raise
    db.refresh(incident)
    return incident, suggestion


def _set_status(db: Session, incident: Incident, target: str, actor: User, notes: str | None = None) -> None:
    current = incident.status
    if target not in INCIDENT_TRANSITIONS.get(current, set()):
        raise HTTPException(409, f"A report cannot move from '{current}' to '{target}'")
    if target in ("rejected", "resolved") and not (notes and notes.strip()):
        raise HTTPException(422, f"A reason or resolution note is required to mark the report {target}")
    if target == "verified" and incident.severity is None:
        raise HTTPException(422, "Set a severity through the verify action before marking the report verified")
    incident.status = target
    if target == "resolved":
        incident.resolved_at = _now()
        incident.resolution_notes = _append(incident.resolution_notes, actor, "resolved", notes)
    elif target == "verified" and incident.resolved_at is not None:
        incident.resolved_at = None
    sync_relief(db, incident)
    log_action(db, actor.id, "incident.status", "incident", str(incident.id),
               {"from": current, "to": target, "notes": (notes or "")[:500]})


def _append(existing: str | None, actor: User, label: str, notes: str | None) -> str | None:
    if not notes or not notes.strip():
        return existing
    stamp = _now().strftime("%Y-%m-%d %H:%M UTC")
    line = f"[{stamp}] {label} by {actor.full_name}: {notes.strip()}"
    return f"{existing}\n{line}" if existing else line


def change_status(db: Session, incident: Incident, target: str, actor: User, notes: str | None) -> None:
    _set_status(db, incident, target, actor, notes)
    db.commit()
    db.refresh(incident)


def verify(db: Session, incident: Incident, actor: User, decision: str, severity: str | None,
           notes: str | None) -> None:
    target, allowed_from = VERIFY_RULES[decision]
    if incident.status not in allowed_from:
        raise HTTPException(409, f"A '{decision}' decision cannot be applied to a report that is '{incident.status}'")
    if decision in ("rejected", "needs_info") and not (notes and notes.strip()):
        raise HTTPException(422, "Notes are required for this decision")
    if decision == "verified":
        if severity is None:
            raise HTTPException(422, "Set a severity (low, medium or high) before verifying")
        incident.severity = severity
    db.add(IncidentVerification(incident_id=incident.id, verifier_id=actor.id, decision=decision,
                                notes=(notes or "").strip() or None))
    incident.status = target
    sync_relief(db, incident)
    log_action(db, actor.id, "incident.verify", "incident", str(incident.id),
               {"decision": decision, "severity": incident.severity, "status": target})
    db.commit()
    db.refresh(incident)


def add_note(db: Session, incident: Incident, actor: User, text: str) -> IncidentVerification:
    note = IncidentVerification(incident_id=incident.id, verifier_id=actor.id, decision="note",
                                notes=text.strip())
    db.add(note)
    log_action(db, actor.id, "incident.note", "incident", str(incident.id), {"chars": len(text)})
    db.commit()
    db.refresh(note)
    return note


def relief_priority(category: str, severity: str | None) -> int:
    """1 is most urgent. Rescue requests and high severity come first. Scores are a queue order, not a forecast."""
    if category == "rescue_assistance_request" or severity == "high":
        return 1
    return 2 if severity == "medium" else 3


def sync_relief(db: Session, incident: Incident) -> None:
    """Keep the relief queue in step with verification. Creates at most one request per incident."""
    existing = db.scalars(select(ReliefRequest).where(ReliefRequest.incident_id == incident.id)).all()
    needs_relief = incident.severity in ("high", "medium") or incident.category in RESCUE_CATEGORIES
    if incident.status == "verified" and needs_relief and not existing:
        db.add(ReliefRequest(
            incident_id=incident.id, block_id=incident.block_id, village_id=incident.village_id,
            title=f"Assess and assist: {incident.title}", status="open",
            priority=relief_priority(incident.category, incident.severity), is_demo=incident.is_demo))
    if incident.status == "resolved":
        for r in existing:
            if r.status in ("open", "in_progress"):
                r.status = "fulfilled"
    if incident.status == "rejected":
        for r in existing:
            if r.status in ("open", "in_progress"):
                r.status = "closed"


def record_relief_update(db: Session, rr: ReliefRequest, actor: User, status: str, notes: str | None) -> None:
    rr.status = status
    if status in ("fulfilled", "closed") and not (notes and notes.strip()):
        raise HTTPException(422, "A resolution note is required to close or fulfil a relief request")
    if rr.incident_id:
        incident = db.get(Incident, rr.incident_id)
        if incident and notes:
            incident.resolution_notes = _append(incident.resolution_notes, actor, f"relief {status}", notes)
    if status in ("fulfilled", "closed"):
        for a in db.scalars(select(VolunteerAssignment).where(VolunteerAssignment.relief_request_id == rr.id)).all():
            if a.status in ("assigned", "in_progress"):
                a.status = "completed"
    log_action(db, actor.id, "relief.update", "relief_request", str(rr.id), {"status": status})
    db.commit()


def assign_volunteer(db: Session, rr: ReliefRequest, volunteer: User, actor: User, notes: str | None) -> VolunteerAssignment:
    if rr.status in ("fulfilled", "closed"):
        raise HTTPException(409, "This relief request is already closed")
    active = db.scalar(select(VolunteerAssignment).where(
        VolunteerAssignment.relief_request_id == rr.id, VolunteerAssignment.volunteer_id == volunteer.id,
        VolunteerAssignment.status.in_(("assigned", "in_progress"))))
    if active:
        raise HTTPException(409, "This volunteer is already assigned to this request")
    a = VolunteerAssignment(relief_request_id=rr.id, incident_id=rr.incident_id, volunteer_id=volunteer.id,
                            assigned_by=actor.id, status="assigned", notes=(notes or "").strip() or None)
    db.add(a)
    if rr.status == "open":
        rr.status = "in_progress"
    log_action(db, actor.id, "relief.assign", "relief_request", str(rr.id), {"volunteer_id": str(volunteer.id)})
    db.commit()
    db.refresh(a)
    return a
