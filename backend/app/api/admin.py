import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import require_roles
from app.core.constants import ALL_ROLES, ROLE_ADMIN
from app.database.session import get_db
from app.models.ops import AuditLog
from app.models.user import Role, User
from app.schemas.auth import AdminUserPatch, UserOut
from app.services.audit import log_action

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/users")
def list_users(page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100),
               _: User = Depends(require_roles(ROLE_ADMIN)), db: Session = Depends(get_db)):
    total = db.scalar(select(func.count()).select_from(User))
    rows = db.scalars(select(User).options(joinedload(User.role)).order_by(User.created_at)
                      .offset((page - 1) * page_size).limit(page_size)).all()
    items = [UserOut(id=u.id, email=u.email, full_name=u.full_name, role=u.role.name, is_active=u.is_active)
             for u in rows]
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(user_id: uuid.UUID, body: AdminUserPatch,
                admin: User = Depends(require_roles(ROLE_ADMIN)), db: Session = Depends(get_db)):
    user = db.scalar(select(User).options(joinedload(User.role)).where(User.id == user_id))
    if user is None:
        raise HTTPException(404, "User not found")
    detail: dict = {}
    if body.role is not None:
        if body.role not in ALL_ROLES:
            raise HTTPException(422, f"Role must be one of {ALL_ROLES}")
        if user.id == admin.id and body.role != ROLE_ADMIN:
            raise HTTPException(400, "You cannot remove your own admin role")
        role = db.scalar(select(Role).where(Role.name == body.role))
        detail["role"] = {"from": user.role.name, "to": body.role}
        user.role = role
    if body.is_active is not None:
        if user.id == admin.id and body.is_active is False:
            raise HTTPException(400, "You cannot deactivate your own account")
        detail["is_active"] = {"from": user.is_active, "to": body.is_active}
        user.is_active = body.is_active
    if detail:
        log_action(db, admin.id, "user.update", "user", str(user.id), detail)
    db.commit()
    db.refresh(user)
    return UserOut(id=user.id, email=user.email, full_name=user.full_name, role=user.role.name,
                   is_active=user.is_active)


@router.get("/audit-logs")
def audit_logs(page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100),
               _: User = Depends(require_roles(ROLE_ADMIN)), db: Session = Depends(get_db)):
    total = db.scalar(select(func.count()).select_from(AuditLog))
    rows = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    items = [{"id": str(r.id), "actor_id": str(r.actor_id) if r.actor_id else None, "action": r.action,
              "entity": r.entity, "entity_id": r.entity_id, "detail": r.detail,
              "created_at": r.created_at.isoformat()} for r in rows]
    return {"items": items, "total": total, "page": page, "page_size": page_size}
