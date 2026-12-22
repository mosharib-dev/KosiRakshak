import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.flood_model import model_status
from app.ai.incident_classifier import get_classifier
from app.api.deps import optional_user, require_roles
from app.core.constants import ROLE_ADMIN, ROLE_COORDINATOR
from app.database.session import get_db
from app.models import FloodAnalysis, SatelliteImage
from app.models.user import User
from app.schemas.flood import FloodAnalysisIn
from app.schemas.incidents import ClassifyIn
from app.services import flood as flood_svc
from app.services import photos as photo_svc
from app.services.incidents import is_privileged
from app.utils.ratelimit import rate_limit

router = APIRouter(prefix="/api/ai", tags=["ai"])
STAFF = require_roles(ROLE_COORDINATOR, ROLE_ADMIN)


# ---------- incident classification (Phase 4) ----------
@router.post("/classify-incident", dependencies=[Depends(rate_limit(60, 60))])
def classify_incident(body: ClassifyIn):
    """Suggests a category and severity for a written report. Output is a suggestion; nothing is stored."""
    try:
        return get_classifier().classify(body.text)
    except ValueError as e:
        raise HTTPException(422, str(e))


@router.get("/classifier")
def classifier_status():
    clf = get_classifier()
    return {"model": "TF-IDF (character + word) + logistic regression", "version": clf.version,
            "categories": clf.classes, "languages": ["Hindi (Devanagari)", "English"],
            "evaluated": False,
            "status_note": ("Bootstrapped on a small hand-written set. No accuracy is reported because no "
                            "held-out labelled set of real reports exists yet.")}


# ---------- flood analysis (Phase 5) ----------
def analysis_view(db: Session, a: FloodAnalysis, detailed: bool = True) -> dict:
    img = db.get(SatelliteImage, a.satellite_image_id) if a.satellite_image_id else None
    out = {
        "id": str(a.id), "status": a.status, "mode": a.mode, "model_version": a.model_version,
        "message": a.message, "flooded_area_km2": a.flooded_area_km2, "is_demo": a.is_demo,
        "data_status": (a.results or {}).get("data_status") if a.results else ("DEMO" if a.is_demo else None),
        "started_at": a.started_at.isoformat() if a.started_at else None,
        "completed_at": a.completed_at.isoformat() if a.completed_at else None,
        "image": None if img is None else {"id": str(img.id), "filename": img.filename,
                                           "acquired_at": img.acquired_at.isoformat() if img.acquired_at else None,
                                           "is_demo": img.is_demo},
        "has_preview": bool(a.result_path),
    }
    if detailed:
        out["results"] = a.results
        out["preview_url"] = f"/api/ai/analyses/{a.id}/preview" if a.result_path else None
    return out


@router.get("/status")
def ai_status():
    """Honest status of each method. The model is reported unavailable until trained weights exist."""
    mm = model_status()
    return {
        "methods": [
            {"mode": "threshold", "available": True, "is_machine_learning": False,
             "description": "Otsu threshold on one band. Classical baseline, not validated."},
            {"mode": "model", "available": mm["available"], "is_machine_learning": True,
             "description": "PyTorch U-Net. Requires trained weights.", "message": mm["message"] if not mm["available"] else None},
        ],
        "accuracy_reported": False,
        "note": "No accuracy is claimed for any method.",
    }


@router.post("/flood-analysis", status_code=201)
def create_analysis(body: FloodAnalysisIn, user: User = Depends(STAFF), db: Session = Depends(get_db)):
    img = db.get(SatelliteImage, body.satellite_image_id)
    if img is None:
        raise HTTPException(404, "Satellite image not found")
    if body.band > (img.band_count or 1):
        raise HTTPException(422, f"Band {body.band} does not exist. The image has {img.band_count} band(s).")
    a = flood_svc.run_analysis(db, img, user, body.mode, band=body.band, threshold=body.threshold)
    return analysis_view(db, a)


@router.get("/analyses")
def list_analyses(limit: int = Query(25, ge=1, le=100), user: User | None = Depends(optional_user),
                  db: Session = Depends(get_db)):
    q = select(FloodAnalysis).order_by(FloodAnalysis.created_at.desc()).limit(limit)
    if not is_privileged(user):
        q = q.where(FloodAnalysis.status == "completed")
    rows = db.scalars(q).all()
    return {"items": [analysis_view(db, a, detailed=False) for a in rows],
            "scope": "all" if is_privileged(user) else "completed_public"}


@router.get("/analyses/{analysis_id}")
def get_analysis(analysis_id: uuid.UUID, user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    a = db.get(FloodAnalysis, analysis_id)
    if a is None or (not is_privileged(user) and a.status != "completed"):
        raise HTTPException(404, "Analysis not found")
    return analysis_view(db, a)


@router.get("/analyses/{analysis_id}/preview")
def analysis_preview(analysis_id: uuid.UUID, _: User = Depends(STAFF), db: Session = Depends(get_db)):
    a = db.get(FloodAnalysis, analysis_id)
    if a is None or not a.result_path:
        raise HTTPException(404, "Preview not found")
    path = photo_svc.resolve(a.result_path)
    if not path.is_file():
        raise HTTPException(404, "Preview file missing")
    return FileResponse(path, media_type="image/png", headers={"Cache-Control": "private, no-store"})
