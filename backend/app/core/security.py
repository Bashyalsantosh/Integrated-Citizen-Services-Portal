import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import settings

ALGORITHM = "HS256"

_hasher = PasswordHasher()
# अज्ञात खातामा पनि उत्तिकै समय लगाउन (Timing भिन्नताबाट खाता पत्ता लाग्न नदिन)
_DUMMY_HASH = _hasher.hash("dummy-password-for-timing-equalization")


class TokenError(Exception):
    """Access Token अमान्य, म्याद सकिएको वा छेडछाड भएको।"""


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(stored_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(stored_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def needs_rehash(stored_hash: str) -> bool:
    return _hasher.check_needs_rehash(stored_hash)


def verify_dummy(password: str) -> None:
    verify_password(_DUMMY_HASH, password)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_opaque_token() -> str:
    return secrets.token_urlsafe(48)


def _secret() -> str:
    key = settings.jwt_secret_key
    if len(key) < 32:
        raise RuntimeError("JWT_SECRET_KEY कम्तीमा 32 अक्षरको हुनुपर्छ (.env जाँच्नुहोस्)")
    return key


def validate_configuration() -> None:
    """App सुरु हुँदा (fail-fast) कल गरिन्छ।"""
    _secret()
    if not settings.is_development and not settings.cookie_secure:
        raise RuntimeError("Production मा COOKIE_SECURE=true अनिवार्य छ")


@dataclass(frozen=True)
class AccessTokenClaims:
    user_id: uuid.UUID
    role: str
    jti: str
    expires_at: int


def create_access_token(user_id: uuid.UUID, role: str) -> tuple[str, int]:
    """(token, expires_in_seconds) फर्काउँछ।"""
    now = datetime.now(timezone.utc)
    payload = {
        "iss": settings.jwt_issuer,
        "sub": str(user_id),
        "role": role,
        "typ": "access",
        "jti": uuid.uuid4().hex,
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_minutes),
    }
    token = jwt.encode(payload, _secret(), algorithm=ALGORITHM)
    return token, settings.access_token_minutes * 60


def decode_access_token(token: str) -> AccessTokenClaims:
    try:
        payload = jwt.decode(
            token,
            _secret(),
            algorithms=[ALGORITHM],  # जानाजान एउटै Algorithm (alg=none आक्रमण रोक्न)
            issuer=settings.jwt_issuer,
            options={"require": ["exp", "iat", "sub", "jti", "iss"]},
        )
        if payload.get("typ") != "access":
            raise TokenError("token प्रकार मिलेन")
        return AccessTokenClaims(
            user_id=uuid.UUID(payload["sub"]),
            role=str(payload.get("role", "")),
            jti=str(payload["jti"]),
            expires_at=int(payload["exp"]),
        )
    except (jwt.PyJWTError, ValueError, KeyError) as exc:
        raise TokenError(str(exc)) from exc
