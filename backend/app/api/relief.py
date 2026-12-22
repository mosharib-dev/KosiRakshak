import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.constants import INCIDENT_CATEGORIES, ROLE_ADMIN, ROLE_COORDINATOR, ROLE_VOLUNTEER
from app.database.session import get_db
from app.models import (AuditLog, Block, Incident, ReliefRequest, Village, VolunteerAssignment)
from app.models.user import Role, User
from app.schemas.incidents import AssignIn, ReliefPatchIn
from app.services import incidents as svc
from app.services.insights import insights

router = APIRouter(prefix="/api/relief", tags=["relief"])
STAFF = require_roles(ROLE_COORDINATOR, ROLE_ADMIN)


@router.get("/priorities")
def priorities(_: User = Depends(STAFF), db: Session = Depends(get_db)):
    """Relief queue ordered by priority (1 = most urgent), then age. An ordering aid, not a dispatch system."""
    rows = db.execute(
        select(ReliefRequest, Incident, Block.name, Village.name)
        .outerjoin(Incident, Incident.id == ReliefRequest.incident_id)
        .outerjoin(Block, Block.id == ReliefRequest.block_id)
        .outerjoin(Village, Village.id == ReliefRequest.village_id)
        .where(ReliefRequest.status.in_(("open", "in_progress")))
        .order_by(ReliefRequest.priority, ReliefRequest.created_at)).all()
    ids = [r.id for r, *_ in rows]
    assignments: dict = {}
    if ids:
        for a, name in db.execute(select(VolunteerAssignment, User.full_name).join(
                User, User.id == VolunteerAssignment.volunteer_id)
                .where(VolunteerAssignment.relief_request_id.in_(ids))).all():
            assignments.setdefault(a.relief_request_id, []).append(
                {"id": str(a.id), "volunteer": name, "status": a.status, "notes": a.notes})
    queue = []
    for rr, inc, block, village in rows:
        queue.append({
            "id": str(rr.id), "title": rr.title, "status": rr.status, "priority": rr.priority,
            "is_demo": rr.is_demo, "block": block, "village": village,
            "incident": None if inc is None else {
                "id": str(inc.id), "reference": inc.reference, "category": inc.category,
                "severity": inc.severity, "status": inc.status, "reported_village": inc.reported_village,
            },
            "assignments": assignments.get(rr.id, []),
            "created_at": rr.created_at.isoformat(),
        })

    def count(*where) -> int:
        return db.scalar(select(func.count()).select_from(Incident).where(*where)) or 0

    access_rows = db.execute(
        select(Block.name, func.count(Incident.id)).select_from(Incident)
        .outerjoin(Block, Block.id == Incident.block_id)
        .where(Incident.status.in_(("pending", "under_review", "verified")),
               Incident.category.in_(("road_blocked", "bridge_damaged")))
        .group_by(Block.name).order_by(func.count(Incident.id).desc())).all()
    recent = db.execute(select(AuditLog).where(AuditLog.entity == "incident")
                        .order_by(AuditLog.created_at.desc()).limit(10)).scalars().all()
    return {
        "summary": {
            "pending_reports": count(Incident.status == "pending"),
            "verified_incidents": count(Incident.status == "verified"),
            "open_requests": len(queue),
            "high_priority_open": sum(1 for q in queue if q["priority"] <= 1),
        },
        "queue": queue,
        "access_problems_by_block": [{"block": b or "Unassigned", "reports": n} for b, n in access_rows],
        "recent_activity": [{"action": a.action, "entity_id": a.entity_id, "detail": a.detail,
                             "created_at": a.created_at.isoformat()} for a in recent],
        "categories_known": INCIDENT_CATEGORIES,
        "note": "Queue order is a preliminary aid for coordinators. Verify reports before acting on them.",
    }


@router.get("/volunteers")
def volunteers(_: User = Depends(STAFF), db: Session = Depends(get_db)):
    rows = db.scalars(select(User).join(Role, Role.id == User.role_id)
                      .where(Role.name == ROLE_VOLUNTEER, User.is_active.is_(True)).order_by(User.full_name)).all()
    return {"items": [{"id": str(u.id), "name": u.full_name} for u in rows]}


@router.post("/assignments", status_code=201)
def assign(body: AssignIn, user: User = Depends(STAFF), db: Session = Depends(get_db)):
    rr = db.get(ReliefRequest, body.relief_request_id)
    if rr is None:
        raise HTTPException(404, "Relief request not found")
    volunteer = db.get(User, body.volunteer_id)
    if volunteer is None or not volunteer.is_active or volunteer.role.name != ROLE_VOLUNTEER:
        raise HTTPException(422, "Assignments must go to an active volunteer")
    a = svc.assign_volunteer(db, rr, volunteer, user, body.notes)
    return {"id": str(a.id), "relief_request_id": str(rr.id), "volunteer": volunteer.full_name,
            "status": a.status, "request_status": rr.status}


@router.patch("/requests/{request_id}")
def update_request(request_id: uuid.UUID, body: ReliefPatchIn, user: User = Depends(STAFF),
                   db: Session = Depends(get_db)):
    rr = db.get(ReliefRequest, request_id)
    if rr is None:
        raise HTTPException(404, "Relief request not found")
    svc.record_relief_update(db, rr, user, body.status, body.resolution_notes)
    db.refresh(rr)
    return {"id": str(rr.id), "status": rr.status, "priority": rr.priority}


@router.get("/insights")
def relief_insights(demo: bool = False, _: User = Depends(STAFF), db: Session = Depends(get_db)):
    return insights(db, demo)
