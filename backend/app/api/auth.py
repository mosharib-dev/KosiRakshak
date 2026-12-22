from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user
from app.core.constants import ROLE_PUBLIC
from app.core.security import create_access_token, hash_password, verify_password
from app.database.session import get_db
from app.models.user import Role, User
from app.schemas.auth import LoginIn, RegisterIn, TokenOut, UserOut
from app.services.audit import log_action
from app.utils.ratelimit import rate_limit

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _user_out(u: User) -> UserOut:
    return UserOut(id=u.id, email=u.email, full_name=u.full_name, role=u.role.name, is_active=u.is_active)


@router.post("/register", response_model=UserOut, status_code=201,
             dependencies=[Depends(rate_limit(10, 60))])
def register(body: RegisterIn, db: Session = Depends(get_db)):
    email = body.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "An account with this email already exists")
    # Self-registration always yields the lowest-privilege role. Elevation is admin-only.
    role = db.scalar(select(Role).where(Role.name == ROLE_PUBLIC))
    if role is None:
        raise HTTPException(500, "System not initialised: run the seed command")
    user = User(email=email, full_name=body.full_name.strip(), hashed_password=hash_password(body.password),
                role_id=role.id)
    db.add(user)
    db.flush()
    log_action(db, user.id, "user.register", "user", str(user.id))
    db.commit()
    db.refresh(user)
    return _user_out(user)


@router.post("/login", response_model=TokenOut, dependencies=[Depends(rate_limit(15, 60))])
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).options(joinedload(User.role)).where(User.email == body.email.lower()))
    if user is None or not verify_password(body.password, user.hashed_password):
        raise HTTPException(401, "Incorrect email or password")
    if not user.is_active:
        raise HTTPException(403, "This account has been deactivated")
    return TokenOut(access_token=create_access_token(str(user.id), user.role.name), user=_user_out(user))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return _user_out(user)
