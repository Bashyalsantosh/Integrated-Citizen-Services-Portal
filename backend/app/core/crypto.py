import base64
import hashlib
import hmac
import os
from functools import lru_cache

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import settings

_VERSION = b"\x01"
_NONCE_LEN = 12


def _load_key(value_b64: str, name: str) -> bytes:
    if not value_b64:
        raise RuntimeError(f"{name} configure गरिएको छैन (.env जाँच्नुहोस्)")
    raw = base64.b64decode(value_b64)
    if len(raw) != 32:
        raise RuntimeError(f"{name} ठ्याक्कै 32 bytes (base64 encoded) हुनुपर्छ")
    return raw


class FieldCrypto:
    """Field-level encryption (AES-256-GCM) र Blind Index (HMAC-SHA256)।"""

    def __init__(self, enc_key_b64: str, index_key_b64: str) -> None:
        self._aes = AESGCM(_load_key(enc_key_b64, "DATA_ENCRYPTION_KEY"))
        self._index_key = _load_key(index_key_b64, "BLIND_INDEX_KEY")

    def encrypt(self, plaintext: str, aad: bytes = b"") -> bytes:
        nonce = os.urandom(_NONCE_LEN)
        ciphertext = self._aes.encrypt(nonce, plaintext.encode("utf-8"), aad)
        return _VERSION + nonce + ciphertext

    def decrypt(self, blob: bytes, aad: bytes = b"") -> str:
        data = bytes(blob)  # psycopg2 ले memoryview दिन सक्छ
        if data[:1] != _VERSION:
            raise ValueError("असमर्थित ciphertext version")
        nonce = data[1 : 1 + _NONCE_LEN]
        ciphertext = data[1 + _NONCE_LEN :]
        return self._aes.decrypt(nonce, ciphertext, aad).decode("utf-8")

    def blind_index(self, value: str) -> str:
        normalized = value.strip().upper()
        return hmac.new(
            self._index_key, normalized.encode("utf-8"), hashlib.sha256
        ).hexdigest()


@lru_cache
def get_crypto() -> FieldCrypto:
    return FieldCrypto(settings.data_encryption_key, settings.blind_index_key)
