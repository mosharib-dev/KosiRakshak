import uuid

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.security import decode_access_token
from app.database.session import get_db
from app.models.user import User

bearer = HTTPBearer(auto_error=False)


def get_current_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer),
                     db: Session = Depends(get_db)) -> User:
    if creds is None:
        raise HTTPException(401, "Not authenticated", headers={"WWW-Authenticate": "Bearer"})
    payload = decode_access_token(creds.credentials)
    if not payload:
        raise HTTPException(401, "Invalid or expired token", headers={"WWW-Authenticate": "Bearer"})
    try:
        uid = uuid.UUID(payload["sub"])
    except (KeyError, ValueError):
        raise HTTPException(401, "Invalid token")
    user = db.scalar(select(User).options(joinedload(User.role)).where(User.id == uid))
    if user is None or not user.is_active:
        raise HTTPException(401, "User not found or inactive")
    return user


def require_roles(*allowed: str):
    """Authorization is enforced from the DB role, not from the token claim."""

    def dep(user: User = Depends(get_current_user)) -> User:
        if user.role.name not in allowed:
            raise HTTPException(403, "You do not have permission to perform this action")
        return user

    return dep


def optional_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer),
                  db: Session = Depends(get_db)) -> User | None:
    """Anonymous callers get None. A present but invalid token is still rejected with 401."""
    if creds is None:
        return None
    return get_current_user(creds, db)
