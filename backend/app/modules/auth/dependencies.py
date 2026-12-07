import uuid
from dataclasses import dataclass

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import forbidden, unauthorized
from app.core.redis_client import get_redis
from app.core.security import TokenError, decode_access_token
from app.modules.auth.models import Permission, Role, RolePermission, User
from app.modules.auth.token_store import RefreshTokenStore

_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthContext:
    user_id: uuid.UUID
    role_id: uuid.UUID
    role: str
    citizen_id: uuid.UUID | None


def get_token_store() -> RefreshTokenStore:
    return RefreshTokenStore(get_redis())


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
    store: RefreshTokenStore = Depends(get_token_store),
) -> AuthContext:
    if credentials is None:
        raise unauthorized()
    try:
        claims = decode_access_token(credentials.credentials)
    except TokenError:
        raise unauthorized() from None
    if store.is_access_blacklisted(claims.jti):
        raise unauthorized()

    # प्रत्येक Request मा DB बाट जाँच: निष्क्रिय/हटाइएको खाताले तुरुन्त पहुँच गुमाउँछ।
    row = db.execute(
        select(User.id, User.role_id, User.citizen_id, User.is_active, Role.code)
        .join(Role, Role.id == User.role_id)
        .where(User.id == claims.user_id)
    ).first()
    if row is None or not row.is_active:
        raise unauthorized()
    return AuthContext(user_id=row.id, role_id=row.role_id, role=row.code, citizen_id=row.citizen_id)


def load_permissions(db: Session, role_id: uuid.UUID) -> list[str]:
    rows = db.execute(
        select(Permission.code)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .where(RolePermission.role_id == role_id)
    ).scalars()
    return sorted(rows)


def require_permission(*codes: str):
    """Route Dependency: सबै listed Permission चाहिन्छ।"""

    def checker(
        ctx: AuthContext = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> AuthContext:
        granted = set(load_permissions(db, ctx.role_id))
        if not set(codes) <= granted:
            raise forbidden()
        return ctx

    return checker
