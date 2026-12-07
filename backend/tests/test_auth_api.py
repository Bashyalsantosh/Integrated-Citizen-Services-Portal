import os
import random
import uuid

import pytest

from app.core.config import settings

pytestmark = pytest.mark.skipif(
    not (os.environ.get("DATABASE_URL") and os.environ.get("JWT_SECRET_KEY")),
    reason="DATABASE_URL/JWT_SECRET_KEY set छैन",
)

WRONG = "Wrong!Pass123"


def login(client, identifier, password):
    return client.post("/api/v1/auth/login", json={"identifier": identifier, "password": password})


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def refresh_with(client, token):
    # Cookie Jar भन्दा स्पष्ट Header अगाडि हुन्छ, त्यसैले पुरानो Token दोहोर्‍याउन सकिन्छ।
    return client.post("/api/v1/auth/refresh", headers={"Cookie": f"refresh_token={token}"})


def test_register_login_me_flow(client, register):
    assert client.get("/api/v1/auth/me").status_code == 401

    resp, payload = register()
    assert resp.status_code == 201
    body = resp.json()
    assert body["role"] == "citizen" and body["email"] == payload["email"]
    assert "password" not in body and "password_hash" not in body

    login_resp = login(client, payload["email"], payload["password"])
    assert login_resp.status_code == 200
    token = login_resp.json()
    assert token["token_type"] == "bearer"
    assert token["expires_in"] == settings.access_token_minutes * 60
    assert "refresh_token" not in token
    assert "no-store" in login_resp.headers["cache-control"]
    cookie = login_resp.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "path=/api/v1/auth" in cookie

    me = client.get("/api/v1/auth/me", headers=bearer(token["access_token"]))
    assert me.status_code == 200
    me_body = me.json()
    assert me_body["role"] == "citizen"
    assert "application:create" in me_body["permissions"]
    assert "audit:read" not in me_body["permissions"]


def test_login_with_phone_number(client, register):
    phone = "98" + f"{random.randint(0, 99999999):08d}"
    resp, payload = register(phone=phone)
    assert resp.status_code == 201
    ok = login(client, f"+977 {phone}", payload["password"])
    assert ok.status_code == 200


def test_register_duplicate_conflict(client, register):
    resp, payload = register()
    assert resp.status_code == 201
    again, _ = register(email=payload["email"].upper())
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "identifier_taken"


def test_register_validation_does_not_leak_password(register):
    resp, _ = register(password="weakpass")
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "validation_error"
    assert "weakpass" not in resp.text


def test_login_failures_are_indistinguishable(client, register):
    _, payload = register()
    known = login(client, payload["email"], WRONG)
    unknown = login(client, f"nobody-{uuid.uuid4().hex[:8]}@example.test", WRONG)
    assert known.status_code == unknown.status_code == 401
    assert known.json()["error"]["code"] == unknown.json()["error"]["code"] == "invalid_credentials"
    assert known.json()["error"]["message_en"] == unknown.json()["error"]["message_en"]


def test_account_lockout(client, register, sql):
    _, payload = register()
    for _ in range(settings.login_max_failures):
        assert login(client, payload["email"], WRONG).status_code == 401
    # सही पासवर्ड भए पनि Lock अवधिभर अस्वीकार
    assert login(client, payload["email"], payload["password"]).status_code == 401
    sql("UPDATE users SET locked_until = now() - interval '1 minute' WHERE lower(email) = %s",
        (payload["email"],))
    assert login(client, payload["email"], payload["password"]).status_code == 200


def test_refresh_rotation_and_reuse_detection(client, register):
    _, payload = register()
    first = login(client, payload["email"], payload["password"])
    token1 = first.cookies["refresh_token"]

    second = refresh_with(client, token1)
    assert second.status_code == 200
    token2 = second.cookies["refresh_token"]
    assert token2 != token1
    assert client.get("/api/v1/auth/me", headers=bearer(second.json()["access_token"])).status_code == 200

    reuse = refresh_with(client, token1)  # पुरानो Token दोहोर्‍याउँदा
    assert reuse.status_code == 401
    assert refresh_with(client, token2).status_code == 401  # सम्पूर्ण Family Revoke भयो


def test_logout_revokes_tokens(client, register):
    _, payload = register()
    first = login(client, payload["email"], payload["password"])
    access = first.json()["access_token"]
    refresh_token = first.cookies["refresh_token"]

    out = client.post("/api/v1/auth/logout", headers=bearer(access))
    assert out.status_code == 200
    assert client.get("/api/v1/auth/me", headers=bearer(access)).status_code == 401
    assert refresh_with(client, refresh_token).status_code == 401


def test_inactive_user_is_rejected(client, register, sql):
    _, payload = register()
    access = login(client, payload["email"], payload["password"]).json()["access_token"]
    assert client.get("/api/v1/auth/me", headers=bearer(access)).status_code == 200
    sql("UPDATE users SET is_active = FALSE WHERE lower(email) = %s", (payload["email"],))
    assert client.get("/api/v1/auth/me", headers=bearer(access)).status_code == 401


def test_unknown_route_uses_error_format(client):
    resp = client.get("/api/v1/does-not-exist")
    assert resp.status_code == 404
    error = resp.json()["error"]
    assert error["code"] == "not_found" and error["request_id"]
    assert resp.headers["x-request-id"] == error["request_id"]


def test_failed_login_is_audited_without_sensitive_data(client, register, sql):
    _, payload = register()
    before = sql("SELECT count(*) FROM audit_logs WHERE action = 'auth.login_failed'")[0][0]
    login(client, payload["email"], WRONG)
    after = sql("SELECT count(*) FROM audit_logs WHERE action = 'auth.login_failed'")[0][0]
    assert after == before + 1
    details = sql("SELECT details::text FROM audit_logs WHERE action = 'auth.login_failed' "
                  "ORDER BY id DESC LIMIT 1")[0][0]
    assert WRONG not in details and payload["email"] not in details
