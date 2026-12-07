import os
import uuid

import psycopg2
import psycopg2.errors
import pytest

DATABASE_URL = os.environ.get("DATABASE_URL")
pytestmark = pytest.mark.skipif(not DATABASE_URL, reason="DATABASE_URL set छैन")

EXPECTED_TABLES = {
    "roles", "permissions", "role_permissions", "government_offices", "citizens", "users",
    "officers", "services", "service_required_documents", "approval_workflows", "applications",
    "application_documents", "application_status_history", "payments", "refunds",
    "notifications", "complaints", "service_ratings", "faqs", "audit_logs",
}


@pytest.fixture
def conn():
    connection = psycopg2.connect(DATABASE_URL)
    yield connection
    connection.rollback()  # परीक्षणका डाटा कहिल्यै Commit नगर्ने
    connection.close()


def make_application(cur, status="SUBMITTED", reason=None):
    suffix = uuid.uuid4().hex[:10]
    cur.execute(
        "INSERT INTO government_offices (code, name_ne, name_en, level) "
        "VALUES (%s, 'परीक्षण', 'Test', 'WARD') RETURNING id", (f"T-{suffix}",))
    office_id = cur.fetchone()[0]
    cur.execute(
        "INSERT INTO citizens (full_name_ne, full_name_en, date_of_birth, gender) "
        "VALUES ('परीक्षण', 'Test', '1990-01-01', 'OTHER') RETURNING id")
    citizen_id = cur.fetchone()[0]
    cur.execute(
        "INSERT INTO services (code, name_ne, name_en, category, handling_office_level, integration_type) "
        "VALUES (%s, 'परीक्षण', 'Test', 'TEST', 'WARD', 'FULL') RETURNING id", (f"SVC-{suffix}",))
    service_id = cur.fetchone()[0]
    cur.execute(
        "INSERT INTO applications (application_no, citizen_id, service_id, office_id, status, "
        "submitted_at, rejection_reason) VALUES (%s, %s, %s, %s, %s, now(), %s) RETURNING id",
        (f"TEST-{suffix}", citizen_id, service_id, office_id, status, reason))
    return cur.fetchone()[0]


def insert_payment(cur, application_id, status):
    suffix = uuid.uuid4().hex
    cur.execute(
        "INSERT INTO payments (application_id, reference_no, amount, gateway, status, "
        "idempotency_key, paid_at) VALUES (%s, %s, 100, 'MOCK', %s, %s, now())",
        (application_id, f"REF-{suffix[:12]}", status, f"IDEM-{suffix}"))


def test_all_expected_tables_exist(conn):
    cur = conn.cursor()
    cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='public'")
    existing = {row[0] for row in cur.fetchall()}
    assert EXPECTED_TABLES <= existing


def test_rejected_application_requires_reason(conn):
    cur = conn.cursor()
    with pytest.raises(psycopg2.errors.CheckViolation):
        make_application(cur, status="REJECTED", reason=None)


def test_audit_log_is_append_only(conn):
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO audit_logs (action, entity_type, row_hash) VALUES ('TEST', 'test', %s) RETURNING id",
        ("a" * 64,))
    audit_id = cur.fetchone()[0]
    with pytest.raises(psycopg2.errors.RaiseException):
        cur.execute("UPDATE audit_logs SET action = 'TAMPERED' WHERE id = %s", (audit_id,))


def test_only_one_successful_payment_per_application(conn):
    cur = conn.cursor()
    application_id = make_application(cur)
    insert_payment(cur, application_id, "SUCCESS")
    with pytest.raises(psycopg2.errors.UniqueViolation):
        insert_payment(cur, application_id, "SUCCESS")
