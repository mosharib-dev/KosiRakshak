from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import optional_user
from app.database.session import get_db
from app.models.user import User
from app.services import dashboard as svc
from app.services import incidents as incident_svc

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/summary")
def summary(db: Session = Depends(get_db)):
    return svc.summary(db)


@router.get("/recent-incidents")
def recent_incidents(limit: int = Query(10, ge=1, le=50), user: User | None = Depends(optional_user),
                     db: Session = Depends(get_db)):
    return {"items": svc.recent_incidents(db, limit, include_unverified=incident_svc.is_privileged(user))}
