import base64
import os

import pytest
from cryptography.exceptions import InvalidTag

from app.core.crypto import FieldCrypto


def _key() -> str:
    return base64.b64encode(os.urandom(32)).decode()


def _crypto() -> FieldCrypto:
    return FieldCrypto(_key(), _key())


def test_encrypt_decrypt_roundtrip():
    crypto = _crypto()
    blob = crypto.encrypt("MOCK-NID-0001", aad=b"citizens.nid")
    assert b"MOCK-NID-0001" not in blob
    assert crypto.decrypt(blob, aad=b"citizens.nid") == "MOCK-NID-0001"


def test_tampered_data_or_wrong_aad_is_rejected():
    crypto = _crypto()
    blob = crypto.encrypt("secret", aad=b"a")
    with pytest.raises(InvalidTag):
        crypto.decrypt(blob, aad=b"b")
    tampered = bytearray(blob)
    tampered[-1] ^= 1
    with pytest.raises(InvalidTag):
        crypto.decrypt(bytes(tampered), aad=b"a")


def test_blind_index_is_deterministic_normalized_and_key_dependent():
    crypto = _crypto()
    assert crypto.blind_index(" mock-nid-0001 ") == crypto.blind_index("MOCK-NID-0001")
    assert len(crypto.blind_index("X")) == 64
    assert crypto.blind_index("X") != _crypto().blind_index("X")
