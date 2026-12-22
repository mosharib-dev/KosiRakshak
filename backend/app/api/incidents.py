import uuid
from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from geoalchemy2.shape import to_shape
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, optional_user, require_roles
from app.core.constants import (INCIDENT_CATEGORIES, INCIDENT_STATUSES, PHOTO_MAX_PER_INCIDENT,
                                ROLE_ADMIN, ROLE_COORDINATOR, SEVERITIES)
from app.core.config import settings
from app.database.session import get_db
from app.models import Block, Incident, IncidentPhoto, IncidentVerification
from app.models.user import User
from app.schemas.incidents import NoteIn, StatusIn, VerifyIn
from app.services import incidents as svc
from app.services import photos as photo_svc
from app.utils.ratelimit import rate_limit

router = APIRouter(prefix="/api/incidents", tags=["incidents"])
STAFF = require_roles(ROLE_COORDINATOR, ROLE_ADMIN)

STATUS_EXPLANATION = {
    "pending": "Received. Waiting for a coordinator to review it.",
    "under_review": "A coordinator is checking the report. You may be asked for more information.",
    "verified": "Verified by a coordinator. It is now shown publicly and used for relief planning.",
    "rejected": "Could not be verified. The coordinator's reason is recorded with the report.",
    "resolved": "The coordinator has recorded that this situation has been resolved.",
}


def _load(db: Session, incident_id: uuid.UUID) -> Incident:
    inc = db.get(Incident, incident_id)
    if inc is None:
        raise HTTPException(404, "Report not found")
    return inc


def _coords(inc: Incident) -> tuple[float | None, float | None]:
    if inc.location is None:
        return None, None
    p = to_shape(inc.location)
    return round(p.y, 6), round(p.x, 6)


def _public_view(inc: Incident, block_name: str | None, photo_count: int) -> dict:
    lat, lon = _coords(inc)
    return {
        "id": str(inc.id), "reference": inc.reference, "title": inc.title, "category": inc.category,
        "description": inc.description, "status": inc.status, "severity": inc.severity,
        "block": block_name, "reported_village": inc.reported_village, "latitude": lat, "longitude": lon,
        "incident_date": inc.incident_date.isoformat() if inc.incident_date else None,
        "created_at": inc.created_at.isoformat(), "updated_at": inc.updated_at.isoformat(),
        "is_demo": inc.is_demo, "photo_count": photo_count,
        "status_explanation": STATUS_EXPLANATION.get(inc.status, ""),
    }


def _staff_view(db: Session, inc: Incident, block_name: str | None, photos: list[IncidentPhoto]) -> dict:
    base = _public_view(inc, block_name, len(photos))
    verifications = db.execute(
        select(IncidentVerification, User.full_name).join(User, User.id == IncidentVerification.verifier_id)
        .where(IncidentVerification.incident_id == inc.id).order_by(IncidentVerification.created_at)).all()
    base.update({
        # PRIVATE: contact details are shown to coordinators and administrators only.
        "contact_info": inc.contact_info,
        "ai_suggestion": {
            "category": inc.ai_category, "confidence": inc.ai_confidence, "suggested_severity": inc.ai_severity,
            "keywords": inc.ai_keywords or [], "model_version": inc.ai_model_version,
            "note": "AI suggestion only. Not authoritative.",
        },
        "resolution_notes": inc.resolution_notes,
        "resolved_at": inc.resolved_at.isoformat() if inc.resolved_at else None,
        "photos": [{"id": str(p.id), "content_type": p.content_type, "size_bytes": p.size_bytes,
                    "url": f"/api/incidents/{inc.id}/photos/{p.id}"} for p in photos],
        "activity": [{"decision": v.decision, "notes": v.notes, "by": name,
                      "created_at": v.created_at.isoformat()} for v, name in verifications],
    })
    return base


def _detail(db: Session, inc: Incident, user: User | None) -> dict:
    block_name = db.scalar(select(Block.name).where(Block.id == inc.block_id)) if inc.block_id else None
    photos = db.scalars(select(IncidentPhoto).where(IncidentPhoto.incident_id == inc.id)
                        .order_by(IncidentPhoto.created_at)).all()
    if svc.is_privileged(user):
        return _staff_view(db, inc, block_name, photos)
    view = _public_view(inc, block_name, len(photos))
    if user is not None and inc.reporter_id == user.id:
        view["your_report"] = True
    return view


@router.post("", status_code=201, dependencies=[Depends(rate_limit(10, 3600))])
async def submit_incident(
    title: str = Form(..., min_length=3, max_length=200),
    category: str = Form(...),
    description: str = Form(..., min_length=10, max_length=2000),
    block_id: uuid.UUID | None = Form(None),
    reported_village: str | None = Form(None, max_length=200),
    latitude: float | None = Form(None),
    longitude: float | None = Form(None),
    incident_date: date | None = Form(None),
    contact_info: str | None = Form(None, max_length=255),
    photos: list[UploadFile] | None = File(None),
    user: User | None = Depends(optional_user),
    db: Session = Depends(get_db),
):
    """Public reporting. Anonymous submissions are allowed. Status starts as pending."""
    if category not in INCIDENT_CATEGORIES:
        raise HTTPException(422, f"Category must be one of: {', '.join(INCIDENT_CATEGORIES)}")
    blobs: list[bytes] = []
    limit = settings.photo_max_mb * 1024 * 1024
    for f in photos or []:
        if not f.filename:  # an empty file input in the browser
            continue
        raw = await f.read(limit + 1)
        if len(raw) > limit:
            raise HTTPException(413, f"Each photo must be at most {settings.photo_max_mb} MB")
        blobs.append(raw)
    if len(blobs) > PHOTO_MAX_PER_INCIDENT:
        raise HTTPException(422, f"Attach at most {PHOTO_MAX_PER_INCIDENT} photos")
    inc, suggestion = svc.create_incident(
        db, title=title, category=category, description=description, block_id=block_id,
        reported_village=reported_village, latitude=latitude, longitude=longitude,
        incident_date=incident_date, contact_info=contact_info, reporter=user, photo_blobs=blobs)
    return {
        "id": str(inc.id), "reference": inc.reference, "status": inc.status,
        "message": ("Your report was received and is pending review. It is shown publicly only after a "
                    "coordinator verifies it. Keep the reference to check its status."),
        "photos_saved": len(blobs),
        "ai_suggestion": {"category": suggestion["category"], "confidence": suggestion["confidence"],
                          "suggested_severity": suggestion["suggested_severity"],
                          "note": "The category you chose is kept. This is only a suggestion."},
    }


@router.get("")
def list_incidents(
    status: str | None = Query(None), category: str | None = Query(None), severity: str | None = Query(None),
    block_id: uuid.UUID | None = None, q: str | None = Query(None, max_length=100),
    page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100),
    user: User | None = Depends(optional_user), db: Session = Depends(get_db),
):
    if status and status not in INCIDENT_STATUSES:
        raise HTTPException(422, f"Unknown status '{status}'")
    if category and category not in INCIDENT_CATEGORIES:
        raise HTTPException(422, f"Unknown category '{category}'")
    if severity and severity not in SEVERITIES:
        raise HTTPException(422, f"Unknown severity '{severity}'")
    cond = []
    scope = svc.visibility_clause(user)
    if scope is not None:
        cond.append(scope)
    if status:
        cond.append(Incident.status == status)
    if category:
        cond.append(Incident.category == category)
    if severity:
        cond.append(Incident.severity == severity)
    if block_id:
        cond.append(Incident.block_id == block_id)
    if q and q.strip():
        cond.append(Incident.title.ilike(f"%{q.strip()}%"))
    total = db.scalar(select(func.count()).select_from(Incident).where(*cond)) or 0
    rows = db.execute(select(Incident, Block.name).outerjoin(Block, Block.id == Incident.block_id)
                      .where(*cond).order_by(Incident.created_at.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    ids = [inc.id for inc, _ in rows]
    counts = dict(db.execute(select(IncidentPhoto.incident_id, func.count()).where(
        IncidentPhoto.incident_id.in_(ids)).group_by(IncidentPhoto.incident_id)).all()) if ids else {}
    items = []
    for inc, block_name in rows:
        item = _public_view(inc, block_name, counts.get(inc.id, 0))
        item.pop("description", None)  # list view stays short; open the report for the text
        if svc.is_privileged(user):
            item["ai_category"] = inc.ai_category
            item["ai_suggested_severity"] = inc.ai_severity
        items.append(item)
    return {"items": items, "total": total, "page": page, "page_size": page_size,
            "scope": "all_reports" if svc.is_privileged(user) else "verified_public"}


@router.get("/options")
def incident_options(db: Session = Depends(get_db)):
    """Public form options: blocks (names only, from the database) and categories with labels."""
    blocks = db.execute(select(Block.id, Block.name).order_by(Block.name)).all()
    return {
        "blocks": [{"id": str(b_id), "name": name} for b_id, name in blocks],
        "categories": [{"value": c, "label": c.replace("_", " ").capitalize()} for c in INCIDENT_CATEGORIES],
        "max_photos": PHOTO_MAX_PER_INCIDENT,
        "max_photo_mb": settings.photo_max_mb,
    }


@router.get("/track/{reference}", dependencies=[Depends(rate_limit(30, 60))])
def track_incident(reference: str, db: Session = Depends(get_db)):
    """Lets a reporter (even an anonymous one) check the status of their own report using its reference."""
    inc = db.scalar(select(Incident).where(Incident.reference == reference.strip().upper()))
    if inc is None:
        raise HTTPException(404, "No report with that reference")
    return {"reference": inc.reference, "title": inc.title, "category": inc.category, "status": inc.status,
            "status_explanation": STATUS_EXPLANATION.get(inc.status, ""),
            "created_at": inc.created_at.isoformat(), "updated_at": inc.updated_at.isoformat()}


@router.get("/{incident_id}")
def get_incident(incident_id: uuid.UUID, user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    inc = _load(db, incident_id)
    if not svc.can_view(inc, user):
        raise HTTPException(404, "Report not found")  # 404, not 403: do not reveal unpublished reports
    return _detail(db, inc, user)


@router.get("/{incident_id}/photos/{photo_id}")
def get_photo(incident_id: uuid.UUID, photo_id: uuid.UUID, user: User = Depends(get_current_user),
              db: Session = Depends(get_db)):
    """Photos are private: reporter and staff only. Never public, because they can show people."""
    inc = _load(db, incident_id)
    if not (svc.is_privileged(user) or inc.reporter_id == user.id):
        raise HTTPException(404, "Photo not found")
    photo = db.get(IncidentPhoto, photo_id)
    if photo is None or photo.incident_id != inc.id:
        raise HTTPException(404, "Photo not found")
    try:
        path = photo_svc.resolve(photo.file_path)
    except photo_svc.PhotoError:
        raise HTTPException(404, "Photo not found")
    if not path.is_file():
        raise HTTPException(404, "Photo file missing")
    return FileResponse(path, media_type=photo.content_type,
                        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@router.patch("/{incident_id}/status")
def set_status(incident_id: uuid.UUID, body: StatusIn, user: User = Depends(STAFF), db: Session = Depends(get_db)):
    inc = _load(db, incident_id)
    svc.change_status(db, inc, body.status, user, body.notes)
    return _detail(db, inc, user)


@router.post("/{incident_id}/verify")
def verify_incident(incident_id: uuid.UUID, body: VerifyIn, user: User = Depends(STAFF), db: Session = Depends(get_db)):
    inc = _load(db, incident_id)
    svc.verify(db, inc, user, body.decision, body.severity, body.notes)
    return _detail(db, inc, user)


@router.post("/{incident_id}/notes", status_code=201)
def add_note(incident_id: uuid.UUID, body: NoteIn, user: User = Depends(STAFF), db: Session = Depends(get_db)):
    inc = _load(db, incident_id)
    note = svc.add_note(db, inc, user, body.text)
    return {"id": str(note.id), "decision": note.decision, "notes": note.notes, "by": user.full_name,
            "created_at": note.created_at.isoformat()}
