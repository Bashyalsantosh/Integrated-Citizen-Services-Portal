import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.http import normalize_ip
from app.modules.audit.models import AuditLog

_AUDIT_LOCK_KEY = 7_201_001  # Audit Chain क्रमबद्ध राख्ने Advisory Lock


def compute_row_hash(prev_hash: str | None, record: dict[str, Any]) -> str:
    payload = json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(((prev_hash or "") + payload).encode("utf-8")).hexdigest()


def _record(
    occurred_at: datetime,
    actor_user_id: uuid.UUID | None,
    actor_role: str | None,
    action: str,
    entity_type: str,
    entity_id: str | None,
    ip_address: str | None,
    user_agent: str | None,
    details: dict[str, Any],
) -> dict[str, Any]:
    return {
        "occurred_at": occurred_at.astimezone(timezone.utc).isoformat(),
        "actor_user_id": str(actor_user_id) if actor_user_id else None,
        "actor_role": actor_role,
        "action": action,
        "entity_type": entity_type,
        "entity_id": entity_id,
        "ip_address": ip_address,
        "user_agent": user_agent,
        "details": details,
    }


def write_audit(
    db: Session,
    *,
    action: str,
    entity_type: str,
    entity_id: str | None = None,
    actor_user_id: uuid.UUID | None = None,
    actor_role: str | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    """Audit Row लेख्छ। Caller को Transaction भित्रै लेखिन्छ; commit Caller ले गर्छ।

    Advisory Lock Transaction अन्त्यसम्म रहन्छ, त्यसैले Chain क्रमबद्ध हुन्छ।
    यसैले write_audit लाई Transaction को अन्तिम चरणमा कल गर्नुहोस्।
    कहिल्यै पासवर्ड/Token/पूरा पहिचान details मा नराख्नुहोस्।
    """
    db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _AUDIT_LOCK_KEY})
    prev_hash = db.execute(
        select(AuditLog.row_hash).order_by(AuditLog.id.desc()).limit(1)
    ).scalar_one_or_none()

    occurred_at = datetime.now(timezone.utc)
    ip = normalize_ip(ip_address)
    clean_details = details or {}
    record = _record(occurred_at, actor_user_id, actor_role, action, entity_type,
                     entity_id, ip, user_agent, clean_details)

    row = AuditLog(
        occurred_at=occurred_at,
        actor_user_id=actor_user_id,
        actor_role=actor_role,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        ip_address=ip,
        user_agent=user_agent,
        details=clean_details,
        prev_hash=prev_hash,
        row_hash=compute_row_hash(prev_hash, record),
    )
    db.add(row)
    db.flush()
    return row


def verify_chain(db: Session) -> tuple[bool, int | None]:
    """सम्पूर्ण Chain जाँच्छ। (ठीक छ?, पहिलो बिग्रिएको Row को id) फर्काउँछ।"""
    expected_prev: str | None = None
    stmt = select(AuditLog).order_by(AuditLog.id).execution_options(yield_per=500)
    for row in db.scalars(stmt):
        if row.prev_hash != expected_prev:
            return False, row.id
        record = _record(
            row.occurred_at, row.actor_user_id, row.actor_role, row.action,
            row.entity_type, row.entity_id, normalize_ip(row.ip_address),
            row.user_agent, row.details,
        )
        if compute_row_hash(row.prev_hash, record) != row.row_hash:
            return False, row.id
        expected_prev = row.row_hash
    return True, None
