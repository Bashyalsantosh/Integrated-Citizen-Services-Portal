import time
from datetime import date, timedelta

import jwt
import pytest
from pydantic import ValidationError

from app.core.config import settings
from app.core.security import (
    TokenError,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.modules.auth.identifiers import normalize_email, normalize_phone
from app.modules.auth.schemas import RegisterRequest

SECRET = "t" * 48


@pytest.fixture(autouse=True)
def _secret(monkeypatch):
    monkeypatch.setattr(settings, "jwt_secret_key", SECRET)


def _valid_payload(**overrides):
    payload = {
        "full_name_ne": "  नमुना नागरिक ",
        "full_name_en": "Namuna Nagarik",
        "date_of_birth": "1995-06-15",
        "gender": "FEMALE",
        "email": "Namuna.User@Example.Test",
        "password": "Str0ng!Passw0rd",
    }
    payload.update(overrides)
    return payload


def test_password_hash_and_verify():
    hashed = hash_password("Str0ng!Passw0rd")
    assert hashed != "Str0ng!Passw0rd" and hashed.startswith("$argon2")
    assert verify_password(hashed, "Str0ng!Passw0rd") is True
    assert verify_password(hashed, "wrong") is False


def test_verify_rejects_malformed_hash():
    assert verify_password("not-a-hash", "anything") is False


def test_access_token_roundtrip():
    import uuid

    user_id = uuid.uuid4()
    token, expires_in = create_access_token(user_id, "citizen")
    claims = decode_access_token(token)
    assert claims.user_id == user_id and claims.role == "citizen"
    assert expires_in == settings.access_token_minutes * 60
    assert len(claims.jti) == 32


def test_tampered_token_rejected():
    import uuid

    token, _ = create_access_token(uuid.uuid4(), "citizen")
    tampered = token[:-3] + ("AAA" if not token.endswith("AAA") else "BBB")
    with pytest.raises(TokenError):
        decode_access_token(tampered)


def test_wrong_secret_rejected(monkeypatch):
    import uuid

    token, _ = create_access_token(uuid.uuid4(), "citizen")
    monkeypatch.setattr(settings, "jwt_secret_key", "z" * 48)
    with pytest.raises(TokenError):
        decode_access_token(token)


def test_expired_token_rejected(monkeypatch):
    import uuid

    monkeypatch.setattr(settings, "access_token_minutes", -1)
    token, _ = create_access_token(uuid.uuid4(), "citizen")
    with pytest.raises(TokenError):
        decode_access_token(token)


def test_alg_none_rejected():
    import uuid

    now = int(time.time())
    payload = {"iss": settings.jwt_issuer, "sub": str(uuid.uuid4()), "role": "system_admin",
               "typ": "access", "jti": "x" * 32, "iat": now, "exp": now + 600}
    forged = jwt.encode(payload, "", algorithm="none")
    with pytest.raises(TokenError):
        decode_access_token(forged)


def test_non_access_token_type_rejected():
    import uuid

    now = int(time.time())
    payload = {"iss": settings.jwt_issuer, "sub": str(uuid.uuid4()), "role": "citizen",
               "typ": "refresh", "jti": "y" * 32, "iat": now, "exp": now + 600}
    token = jwt.encode(payload, SECRET, algorithm="HS256")
    with pytest.raises(TokenError):
        decode_access_token(token)


def test_short_secret_refused(monkeypatch):
    import uuid

    monkeypatch.setattr(settings, "jwt_secret_key", "short")
    with pytest.raises(RuntimeError):
        create_access_token(uuid.uuid4(), "citizen")


def test_normalize_email():
    assert normalize_email("  A.B@Example.Test ") == "a.b@example.test"
    assert normalize_email("no-at-sign") is None
    assert normalize_email("a@b") is None
    assert normalize_email("a b@example.test") is None


def test_normalize_phone():
    assert normalize_phone("9801234567") == "9801234567"
    assert normalize_phone("+977 980-123-4567") == "9801234567"
    assert normalize_phone("9771234567") is None
    assert normalize_phone("12345") is None
    assert normalize_phone("9601234567") is None


def test_schema_accepts_valid_input():
    data = RegisterRequest(**_valid_payload())
    assert data.email == "namuna.user@example.test"
    assert data.full_name_ne == "नमुना नागरिक"
    phone_only = RegisterRequest(**_valid_payload(email="", phone="+977 9801234567"))
    assert phone_only.email is None and phone_only.phone == "9801234567"


def test_schema_rejects_weak_password():
    for weak in ["alllowercase123!", "ALLUPPERCASE123!", "NoDigitsHere!!!", "NoSymbolsHere123", "Sh0rt!"]:
        with pytest.raises(ValidationError):
            RegisterRequest(**_valid_payload(password=weak))


def test_schema_requires_contact():
    payload = _valid_payload()
    payload.pop("email")
    with pytest.raises(ValidationError):
        RegisterRequest(**payload)


def test_schema_rejects_bad_dob():
    future = (date.today() + timedelta(days=1)).isoformat()
    child = (date.today() - timedelta(days=365 * 5)).isoformat()
    for bad in (future, child, "1800-01-01"):
        with pytest.raises(ValidationError):
            RegisterRequest(**_valid_payload(date_of_birth=bad))
