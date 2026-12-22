from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.session import get_db

router = APIRouter(prefix="/api/health", tags=["health"])


@router.get("")
def health():
    return {"status": "ok", "data_mode": settings.data_mode}


@router.get("/db")
def health_db(db: Session = Depends(get_db)):
    version = db.execute(text("select postgis_version()")).scalar()
    return {"status": "ok", "postgis": version}
