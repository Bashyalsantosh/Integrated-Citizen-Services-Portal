import os
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.core.database import SessionLocal
from app.modules.audit.service import compute_row_hash, verify_chain, write_audit

needs_db = pytest.mark.skipif(
    not (os.environ.get("DATABASE_URL") and os.environ.get("JWT_SECRET_KEY")),
    reason="DATABASE_URL/JWT_SECRET_KEY set छैन",
)


def test_row_hash_is_deterministic_and_sensitive():
    record = {"action": "x", "details": {"a": 1}}
    first = compute_row_hash(None, record)
    assert len(first) == 64
    assert first == compute_row_hash(None, dict(record))
    assert first != compute_row_hash("0" * 64, record)
    assert first != compute_row_hash(None, {"action": "y", "details": {"a": 1}})


@needs_db
def test_chain_is_valid_after_writes():
    db = SessionLocal()
    try:
        for i in range(3):
            write_audit(db, action="test.chain", entity_type="test", entity_id=str(i),
                        ip_address="203.0.113.7", user_agent="pytest", details={"i": i, "ok": True})
        db.flush()
        ok, bad_id = verify_chain(db)
        assert ok, f"Chain बिग्रिएको: row id={bad_id}"
        db.rollback()  # यो Test ले केही Commit गर्दैन
    finally:
        db.close()


@needs_db
def test_concurrent_writers_keep_chain_valid():
    def worker(n: int) -> None:
        for i in range(3):
            db = SessionLocal()
            try:
                write_audit(db, action="test.concurrent", entity_type="test",
                            entity_id=f"{n}-{i}", details={"n": n, "i": i})
                db.commit()
            finally:
                db.close()

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(worker, range(8)))

    db = SessionLocal()
    try:
        ok, bad_id = verify_chain(db)
        assert ok, f"समानान्तर लेखनपछि Chain बिग्रियो: row id={bad_id}"
    finally:
        db.close()
