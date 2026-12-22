import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.config import settings
from app.core.constants import ROLE_ADMIN, ROLE_COORDINATOR
from app.database.session import get_db
from app.models import SatelliteImage
from app.models.user import User
from app.services import flood as flood_svc
from app.services import photos as photo_svc

router = APIRouter(prefix="/api/satellite", tags=["satellite"])
STAFF = require_roles(ROLE_COORDINATOR, ROLE_ADMIN)
CHUNK = 1024 * 1024


def image_view(img: SatelliteImage) -> dict:
    return {"id": str(img.id), "filename": img.filename, "sensor": img.sensor, "crs": img.crs,
            "width": img.width, "height": img.height, "band_count": img.band_count,
            "acquired_at": img.acquired_at.isoformat() if img.acquired_at else None,
            "bounds_4326": img.raster_meta.get("bounds_4326") if img.raster_meta else None,
            "pixel_size_m_approx": img.raster_meta.get("pixel_size_m_approx") if img.raster_meta else None,
            "dtype": img.raster_meta.get("dtype") if img.raster_meta else None,
            "is_demo": img.is_demo, "data_status": "DEMO" if img.is_demo else "UNVERIFIED_UPLOAD",
            "created_at": img.created_at.isoformat()}


@router.post("/images", status_code=201)
async def upload_image(file: UploadFile = File(...), sensor: str | None = Form(None, max_length=100),
                       acquired_at: str | None = Form(None, max_length=40),
                       user: User = Depends(STAFF), db: Session = Depends(get_db)):
    """Upload a GeoTIFF (.tif/.tiff). Size and format are checked before anything is stored."""
    name = (file.filename or "").lower()
    if not name.endswith((".tif", ".tiff")):
        raise HTTPException(422, "Only .tif or .tiff GeoTIFF files are accepted")
    limit = settings.geotiff_max_mb * 1024 * 1024
    tmp_dir = photo_svc.upload_root() / "tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp = tmp_dir / f"{uuid.uuid4().hex}.part"
    written = 0
    try:
        with tmp.open("wb") as out:
            while chunk := await file.read(CHUNK):
                written += len(chunk)
                if written > limit:
                    raise HTTPException(413, f"GeoTIFF must be at most {settings.geotiff_max_mb} MB")
                out.write(chunk)
        if written == 0:
            raise HTTPException(422, "The uploaded file is empty")
        img = flood_svc.store_upload(db, tmp, file.filename or "scene.tif", user, sensor, acquired_at)
    except flood_svc.IntakeError as e:
        raise HTTPException(e.status, str(e))
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
    return image_view(img)


@router.get("/images")
def list_images(_: User = Depends(STAFF), db: Session = Depends(get_db)):
    rows = db.scalars(select(SatelliteImage).order_by(SatelliteImage.created_at.desc()).limit(100)).all()
    return {"items": [image_view(i) for i in rows]}


@router.get("/images/{image_id}")
def get_image(image_id: uuid.UUID, _: User = Depends(STAFF), db: Session = Depends(get_db)):
    img = db.get(SatelliteImage, image_id)
    if img is None:
        raise HTTPException(404, "Image not found")
    return image_view(img)
