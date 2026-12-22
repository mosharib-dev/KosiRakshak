from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.constants import INFRA_KINDS
from app.database.session import get_db
from app.services import mapdata

router = APIRouter(prefix="/api/map", tags=["map"])


def _bbox(bbox: str | None):
    if not bbox:
        return None
    try:
        w, s, e, n = (float(x) for x in bbox.split(","))
    except ValueError:
        raise HTTPException(422, "bbox must be 'west,south,east,north'")
    if not (-180 <= w < e <= 180 and -90 <= s < n <= 90):
        raise HTTPException(422, "bbox out of range")
    return w, s, e, n


@router.get("/villages")
def villages(bbox: str | None = None, limit: int = Query(5000, ge=1, le=5000), db: Session = Depends(get_db)):
    return mapdata.villages(db, _bbox(bbox), limit)


@router.get("/infrastructure")
def infrastructure(kinds: str | None = None, bbox: str | None = None,
                   limit: int = Query(5000, ge=1, le=5000), db: Session = Depends(get_db)):
    ks = [k for k in (kinds or "").split(",") if k]
    bad = [k for k in ks if k not in INFRA_KINDS]
    if bad:
        raise HTTPException(422, f"unknown kinds {bad}; allowed {INFRA_KINDS}")
    return mapdata.infrastructure(db, ks or None, _bbox(bbox), limit)


@router.get("/flood-extent")
def flood_extent(bbox: str | None = None, db: Session = Depends(get_db)):
    return mapdata.flood_extent(db, _bbox(bbox))


@router.get("/incidents")
def incidents(bbox: str | None = None, limit: int = Query(5000, ge=1, le=5000), db: Session = Depends(get_db)):
    return mapdata.incidents(db, _bbox(bbox), limit)
