import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import AppError, conflict, unauthorized
from app.core.security import (
    TokenError,
    create_access_token,
    decode_access_token,
    hash_password,
    needs_rehash,
    verify_dummy,
    verify_password,
)
from app.modules.audit.service import write_audit
from app.modules.auth.identifiers import mask_identifier, normalize_email, normalize_phone
from app.modules.auth.models import Role, User
from app.modules.auth.schemas import RegisterRequest
from app.modules.auth.token_store import RefreshReuseDetected, RefreshTokenStore
from app.modules.citizens.service import create_citizen


@dataclass(frozen=True)
class SessionTokens:
    access_token: str
    expires_in: int
    refresh_token: str


def _invalid_credentials() -> AppError:
    return unauthorized("invalid_credentials", "लगइन विवरण मिलेन।", "Invalid credentials.")


def _invalid_refresh() -> AppError:
    return unauthorized("invalid_refresh_token", "सत्र अमान्य छ, फेरि लगइन गर्नुहोस्।",
                        "Session is invalid, please log in again.")


def _identifier_conflict() -> AppError:
    return conflict("identifier_taken", "यो email वा मोबाइल नम्बर पहिले नै प्रयोगमा छ।",
                    "This email or phone number is already in use.")


def _identifier_taken(db: Session, email: str | None, phone: str | None) -> bool:
    if email and db.execute(select(User.id).where(func.lower(User.email) == email)).first():
        return True
    if phone and db.execute(select(User.id).where(User.phone == phone)).first():
        return True
    return False


def register_citizen(
    db: Session, data: RegisterRequest, ip: str | None, ua: str | None
) -> tuple[User, str]:
    role = db.execute(select(Role).where(Role.code == "citizen")).scalar_one_or_none()
    if role is None:
        raise AppError(500, "configuration_error", "प्रणाली सेटअप अधुरो छ।",
                       "System setup incomplete (roles not seeded).")
    if _identifier_taken(db, data.email, data.phone):
        raise _identifier_conflict()
    try:
        citizen = create_citizen(
            db,
            full_name_ne=data.full_name_ne,
            full_name_en=data.full_name_en,
            date_of_birth=data.date_of_birth,
            gender=data.gender,
        )
        user = User(
            id=uuid.uuid4(),
            citizen_id=citizen.id,
            role_id=role.id,
            email=data.email,
            phone=data.phone,
            password_hash=hash_password(data.password),
            is_active=True,
            is_email_verified=False,
            is_phone_verified=False,
            is_mfa_enabled=False,
            failed_login_count=0,
        )
        db.add(user)
        db.flush()
        write_audit(
            db, action="auth.register", entity_type="user", entity_id=str(user.id),
            actor_user_id=user.id, actor_role=role.code, ip_address=ip, user_agent=ua,
            details={"has_email": data.email is not None, "has_phone": data.phone is not None},
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _identifier_conflict() from None
    return user, role.code


def _audit_login_failure(db: Session, user: User | None, reason: str, masked: str,
                         ip: str | None, ua: str | None, locked: bool = False) -> None:
    write_audit(
        db,
        action="auth.login_failed",
        entity_type="user",
        entity_id=str(user.id) if user else None,
        actor_user_id=user.id if user else None,
        ip_address=ip,
        user_agent=ua,
        details={"reason": reason, "identifier": masked, "locked": locked},
    )


def login(db: Session, store: RefreshTokenStore, identifier: str, password: str,
          ip: str | None, ua: str | None) -> SessionTokens:
    masked = mask_identifier(identifier)
    user: User | None = None
    if "@" in identifier:
        email = normalize_email(identifier)
        if email:
            user = db.execute(
                select(User).where(func.lower(User.email) == email).with_for_update()
            ).scalar_one_or_none()
    else:
        phone = normalize_phone(identifier)
        if phone:
            user = db.execute(
                select(User).where(User.phone == phone).with_for_update()
            ).scalar_one_or_none()

    now = datetime.now(timezone.utc)

    if user is None:
        verify_dummy(password)
        _audit_login_failure(db, None, "unknown_identifier", masked, ip, ua)
        db.commit()
        raise _invalid_credentials()

    if user.locked_until is not None and user.locked_until > now:
        verify_dummy(password)
        _audit_login_failure(db, user, "account_locked", masked, ip, ua, locked=True)
        db.commit()
        raise _invalid_credentials()

    if not user.is_active:
        verify_dummy(password)
        _audit_login_failure(db, user, "account_inactive", masked, ip, ua)
        db.commit()
        raise _invalid_credentials()

    if not verify_password(user.password_hash, password):
        user.failed_login_count += 1
        locked = False
        if user.failed_login_count >= settings.login_max_failures:
            user.locked_until = now + timedelta(minutes=settings.lockout_minutes)
            user.failed_login_count = 0
            locked = True
        _audit_login_failure(db, user, "bad_password", masked, ip, ua, locked=locked)
        db.commit()
        raise _invalid_credentials()

    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)

    role_code = db.execute(select(Role.code).where(Role.id == user.role_id)).scalar_one()
    access_token, expires_in = create_access_token(user.id, role_code)
    refresh_token = store.issue(str(user.id))
    write_audit(db, action="auth.login", entity_type="user", entity_id=str(user.id),
                actor_user_id=user.id, actor_role=role_code, ip_address=ip, user_agent=ua)
    db.commit()
    return SessionTokens(access_token, expires_in, refresh_token)


def refresh_session(db: Session, store: RefreshTokenStore, token: str,
                    ip: str | None, ua: str | None) -> SessionTokens:
    try:
        rotated = store.rotate(token)
    except RefreshReuseDetected as exc:
        write_audit(db, action="auth.refresh_reuse_detected", entity_type="user",
                    entity_id=exc.user_id, actor_user_id=uuid.UUID(exc.user_id),
                    ip_address=ip, user_agent=ua, details={"family_id": exc.family_id})
        db.commit()
        raise _invalid_refresh() from None
    if rotated is None:
        raise _invalid_refresh()

    new_refresh, user_id, family = rotated
    row = db.execute(
        select(User.id, User.is_active, Role.code)
        .join(Role, Role.id == User.role_id)
        .where(User.id == uuid.UUID(user_id))
    ).first()
    if row is None or not row.is_active:
        store.revoke_family(family)
        raise _invalid_refresh()

    access_token, expires_in = create_access_token(row.id, row.code)
    return SessionTokens(access_token, expires_in, new_refresh)


def logout(db: Session, store: RefreshTokenStore, refresh_token: str | None,
           access_token: str | None, ip: str | None, ua: str | None) -> None:
    user_id: str | None = None
    if refresh_token:
        revoked = store.revoke_by_token(refresh_token)
        if revoked:
            user_id = revoked[0]
    if access_token:
        try:
            claims = decode_access_token(access_token)
        except TokenError:
            claims = None
        if claims:
            store.blacklist_access(claims.jti, claims.expires_at)
            user_id = user_id or str(claims.user_id)
    if user_id:
        write_audit(db, action="auth.logout", entity_type="user", entity_id=user_id,
                    actor_user_id=uuid.UUID(user_id), ip_address=ip, user_agent=ua)
        db.commit()
