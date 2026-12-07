import json
import secrets
import time
import uuid

import redis

from app.core.config import settings
from app.core.security import hash_token


class RefreshReuseDetected(Exception):
    def __init__(self, user_id: str, family_id: str) -> None:
        super().__init__("refresh token reuse detected")
        self.user_id = user_id
        self.family_id = family_id


class RefreshTokenStore:
    """Redis Keys:
    rt:{sha256}       -> {"user_id","family_id"}   (मान्य, एकपटक प्रयोग)
    rt_used:{sha256}  -> उही JSON                  (प्रयोग भइसकेको, Reuse पत्ता लगाउन)
    rt_rev:{family}   -> "1"                       (Revoke भएको Family)
    bl:{jti}          -> "1"                       (Logout भएको Access Token)
    """

    def __init__(self, client: redis.Redis) -> None:
        self._r = client

    @staticmethod
    def _ttl() -> int:
        return settings.refresh_token_days * 86400

    def issue(self, user_id: str, family_id: str | None = None) -> str:
        token = secrets.token_urlsafe(48)
        family = family_id or uuid.uuid4().hex
        self._r.set(
            f"rt:{hash_token(token)}",
            json.dumps({"user_id": user_id, "family_id": family}),
            ex=self._ttl(),
        )
        return token

    def rotate(self, token: str) -> tuple[str, str, str] | None:
        """(नयाँ_token, user_id, family) फर्काउँछ। अमान्य भए None। Reuse भए Exception।"""
        digest = hash_token(token)
        raw = self._r.getdel(f"rt:{digest}")  # Atomic: एउटै Token दुईपटक सफल हुँदैन
        if raw is None:
            used = self._r.get(f"rt_used:{digest}")
            if used:
                data = json.loads(used)
                self.revoke_family(data["family_id"])
                raise RefreshReuseDetected(data["user_id"], data["family_id"])
            return None
        data = json.loads(raw)
        family = data["family_id"]
        if self._r.exists(f"rt_rev:{family}"):
            return None
        self._r.set(f"rt_used:{digest}", raw, ex=self._ttl())
        new_token = self.issue(data["user_id"], family)
        return new_token, data["user_id"], family

    def revoke_family(self, family_id: str) -> None:
        self._r.set(f"rt_rev:{family_id}", "1", ex=self._ttl())

    def revoke_by_token(self, token: str) -> tuple[str, str] | None:
        digest = hash_token(token)
        raw = self._r.getdel(f"rt:{digest}") or self._r.get(f"rt_used:{digest}")
        if not raw:
            return None
        data = json.loads(raw)
        self.revoke_family(data["family_id"])
        return data["user_id"], data["family_id"]

    def blacklist_access(self, jti: str, expires_at: int) -> None:
        ttl = max(1, expires_at - int(time.time()))
        self._r.set(f"bl:{jti}", "1", ex=ttl)

    def is_access_blacklisted(self, jti: str) -> bool:
        return bool(self._r.exists(f"bl:{jti}"))
