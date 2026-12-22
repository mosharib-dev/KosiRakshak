import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.config import settings
from app.core.constants import ROLE_ADMIN
from app.database.session import get_db
from app.models.settings import AppSetting
from app.models.user import User
from app.services import scoring
from app.services.audit import log_action
from app.services.geojson_import import GeoImportError, import_geojson

router = APIRouter(prefix="/api/admin", tags=["admin-geo"])


@router.post("/import/geojson")
async def import_geojson_file(
    file: UploadFile = File(...), kind: str = Form(...), source: str = Form(...),
    is_demo: bool = Form(False), infra_kind: str | None = Form(None), district: str = Form("Supaul"),
    admin: User = Depends(require_roles(ROLE_ADMIN)), db: Session = Depends(get_db),
):
    if not (file.filename or "").lower().endswith((".geojson", ".json")):
        raise HTTPException(422, "Upload a .geojson or .json file")
    limit = settings.max_upload_mb * 1024 * 1024
    raw = await file.read(limit + 1)
    if len(raw) > limit:
        raise HTTPException(413, f"File exceeds {settings.max_upload_mb} MB")
    try:
        data = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise HTTPException(422, "File is not valid UTF-8 JSON")
    try:
        result = import_geojson(db, kind, data, is_demo=is_demo, source=source, infra_kind=infra_kind,
                                district_name=district)
        log_action(db, admin.id, "geo.import", kind, None,
                   {k: result[k] for k in ("imported", "skipped", "replaced")} | {"source": source, "demo": is_demo})
        db.commit()
    except GeoImportError as e:
        db.rollback()
        raise HTTPException(422, str(e))
    return result


@router.get("/settings/scoring-weights")
def get_weights(_: User = Depends(require_roles(ROLE_ADMIN)), db: Session = Depends(get_db)):
    return {"weights": scoring.get_weights(db), "defaults": scoring.DEFAULT_WEIGHTS, "labels": scoring.FACTOR_LABELS}


@router.put("/settings/scoring-weights")
def put_weights(body: dict, admin: User = Depends(require_roles(ROLE_ADMIN)), db: Session = Depends(get_db)):
    try:
        w = scoring.validate_weights(body.get("weights", {}))
    except ValueError as e:
        raise HTTPException(422, str(e))
    row = db.get(AppSetting, "scoring_weights")
    old = row.value if row else scoring.DEFAULT_WEIGHTS
    if row:
        row.value = w
    else:
        db.add(AppSetting(key="scoring_weights", value=w))
    log_action(db, admin.id, "settings.scoring_weights", "app_settings", "scoring_weights", {"from": old, "to": w})
    db.commit()
    return {"weights": w}
