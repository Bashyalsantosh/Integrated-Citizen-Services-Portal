"""initial schema

Revision ID: 0001
Revises:
"""
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

UPDATED_AT_TABLES = [
    "government_offices",
    "citizens",
    "users",
    "officers",
    "services",
    "applications",
    "payments",
    "complaints",
]

STATEMENTS = [
    # ------------------------------------------------------------------ extensions / functions
    "CREATE EXTENSION IF NOT EXISTS pg_trgm",
    """
    CREATE FUNCTION set_updated_at() RETURNS trigger AS $$
    BEGIN
        NEW.updated_at = now();
        RETURN NEW;
    END;
    $$ LANGUAGE plpgsql
    """,
    """
    CREATE FUNCTION prevent_row_modification() RETURNS trigger AS $$
    BEGIN
        RAISE EXCEPTION 'append-only table: UPDATE, DELETE and TRUNCATE are not allowed';
    END;
    $$ LANGUAGE plpgsql
    """,
    "CREATE SEQUENCE application_no_seq START 1",
    "CREATE SEQUENCE complaint_no_seq START 1",
    # ------------------------------------------------------------------ RBAC
    """
    CREATE TABLE roles (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        code VARCHAR(50) NOT NULL UNIQUE,
        name_ne VARCHAR(150) NOT NULL,
        name_en VARCHAR(150) NOT NULL,
        description TEXT,
        is_staff BOOLEAN NOT NULL DEFAULT TRUE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE TABLE permissions (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        code VARCHAR(100) NOT NULL UNIQUE,
        description TEXT
    )
    """,
    """
    CREATE TABLE role_permissions (
        role_id UUID NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
        permission_id UUID NOT NULL REFERENCES permissions(id) ON DELETE CASCADE,
        PRIMARY KEY (role_id, permission_id)
    )
    """,
    "CREATE INDEX ix_role_permissions_permission ON role_permissions (permission_id)",
    # ------------------------------------------------------------------ offices
    """
    CREATE TABLE government_offices (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        parent_id UUID REFERENCES government_offices(id) ON DELETE RESTRICT,
        code VARCHAR(50) NOT NULL UNIQUE,
        name_ne VARCHAR(200) NOT NULL,
        name_en VARCHAR(200) NOT NULL,
        level VARCHAR(20) NOT NULL
            CHECK (level IN ('MINISTRY','DEPARTMENT','PROVINCE','MUNICIPALITY','WARD')),
        province VARCHAR(100),
        district VARCHAR(100),
        address TEXT,
        is_active BOOLEAN NOT NULL DEFAULT TRUE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        CONSTRAINT chk_office_not_own_parent CHECK (parent_id IS NULL OR parent_id <> id)
    )
    """,
    "CREATE INDEX ix_offices_parent ON government_offices (parent_id)",
    "CREATE INDEX ix_offices_level ON government_offices (level) WHERE is_active",
    # ------------------------------------------------------------------ citizens
    """
    CREATE TABLE citizens (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        full_name_ne VARCHAR(200) NOT NULL,
        full_name_en VARCHAR(200) NOT NULL,
        date_of_birth DATE NOT NULL,
        gender VARCHAR(10) NOT NULL CHECK (gender IN ('MALE','FEMALE','OTHER')),
        nid_encrypted BYTEA,
        nid_hash CHAR(64) UNIQUE,
        citizenship_no_encrypted BYTEA,
        citizenship_no_hash CHAR(64) UNIQUE,
        ward_office_id UUID REFERENCES government_offices(id),
        address_line VARCHAR(255),
        identity_status VARCHAR(15) NOT NULL DEFAULT 'UNVERIFIED'
            CHECK (identity_status IN ('UNVERIFIED','PENDING','VERIFIED','REJECTED')),
        identity_verified_at TIMESTAMPTZ,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        deleted_at TIMESTAMPTZ,
        CONSTRAINT chk_nid_pair CHECK ((nid_encrypted IS NULL) = (nid_hash IS NULL)),
        CONSTRAINT chk_citizenship_pair
            CHECK ((citizenship_no_encrypted IS NULL) = (citizenship_no_hash IS NULL))
    )
    """,
    "CREATE INDEX ix_citizens_ward ON citizens (ward_office_id)",
    "CREATE INDEX ix_citizens_name_en_trgm ON citizens USING GIN (full_name_en gin_trgm_ops)",
    # ------------------------------------------------------------------ users / officers
    """
    CREATE TABLE users (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        citizen_id UUID UNIQUE REFERENCES citizens(id) ON DELETE RESTRICT,
        role_id UUID NOT NULL REFERENCES roles(id),
        email VARCHAR(254),
        phone VARCHAR(20),
        password_hash VARCHAR(255) NOT NULL,
        is_active BOOLEAN NOT NULL DEFAULT TRUE,
        is_email_verified BOOLEAN NOT NULL DEFAULT FALSE,
        is_phone_verified BOOLEAN NOT NULL DEFAULT FALSE,
        is_mfa_enabled BOOLEAN NOT NULL DEFAULT FALSE,
        mfa_secret_encrypted BYTEA,
        failed_login_count SMALLINT NOT NULL DEFAULT 0,
        locked_until TIMESTAMPTZ,
        last_login_at TIMESTAMPTZ,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        CONSTRAINT chk_user_contact CHECK (email IS NOT NULL OR phone IS NOT NULL)
    )
    """,
    "CREATE UNIQUE INDEX uq_users_email_lower ON users (lower(email)) WHERE email IS NOT NULL",
    "CREATE UNIQUE INDEX uq_users_phone ON users (phone) WHERE phone IS NOT NULL",
    "CREATE INDEX ix_users_role ON users (role_id)",
    """
    CREATE TABLE officers (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        user_id UUID NOT NULL UNIQUE REFERENCES users(id) ON DELETE RESTRICT,
        office_id UUID NOT NULL REFERENCES government_offices(id),
        employee_code VARCHAR(50) NOT NULL UNIQUE,
        designation_ne VARCHAR(150) NOT NULL,
        designation_en VARCHAR(150) NOT NULL,
        is_active BOOLEAN NOT NULL DEFAULT TRUE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    "CREATE INDEX ix_officers_office ON officers (office_id) WHERE is_active",
    # ------------------------------------------------------------------ services
    """
    CREATE TABLE services (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        code VARCHAR(60) NOT NULL UNIQUE,
        name_ne VARCHAR(200) NOT NULL,
        name_en VARCHAR(200) NOT NULL,
        description_ne TEXT,
        description_en TEXT,
        category VARCHAR(50) NOT NULL,
        handling_office_level VARCHAR(20) NOT NULL
            CHECK (handling_office_level IN ('MINISTRY','DEPARTMENT','PROVINCE','MUNICIPALITY','WARD')),
        fee_amount NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK (fee_amount >= 0),
        currency CHAR(3) NOT NULL DEFAULT 'NPR',
        sla_days SMALLINT NOT NULL DEFAULT 7 CHECK (sla_days > 0),
        integration_type VARCHAR(10) NOT NULL
            CHECK (integration_type IN ('FULL','MOCK','MANUAL')),
        legal_basis TEXT,
        legal_verified BOOLEAN NOT NULL DEFAULT FALSE,
        form_schema JSONB NOT NULL DEFAULT '{}'::jsonb,
        is_active BOOLEAN NOT NULL DEFAULT TRUE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    "CREATE INDEX ix_services_category ON services (category) WHERE is_active",
    "CREATE INDEX ix_services_name_ne_trgm ON services USING GIN (name_ne gin_trgm_ops)",
    "CREATE INDEX ix_services_name_en_trgm ON services USING GIN (name_en gin_trgm_ops)",
    """
    CREATE TABLE service_required_documents (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        service_id UUID NOT NULL REFERENCES services(id) ON DELETE CASCADE,
        doc_type VARCHAR(50) NOT NULL,
        name_ne VARCHAR(200) NOT NULL,
        name_en VARCHAR(200) NOT NULL,
        is_mandatory BOOLEAN NOT NULL DEFAULT TRUE,
        CONSTRAINT uq_service_doc UNIQUE (service_id, doc_type)
    )
    """,
    """
    CREATE TABLE approval_workflows (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        service_id UUID NOT NULL REFERENCES services(id) ON DELETE CASCADE,
        step_order SMALLINT NOT NULL CHECK (step_order > 0),
        step_name_ne VARCHAR(150) NOT NULL,
        step_name_en VARCHAR(150) NOT NULL,
        required_role_id UUID NOT NULL REFERENCES roles(id),
        action_type VARCHAR(10) NOT NULL CHECK (action_type IN ('VERIFY','APPROVE')),
        sla_hours INTEGER NOT NULL DEFAULT 24 CHECK (sla_hours > 0),
        is_active BOOLEAN NOT NULL DEFAULT TRUE,
        CONSTRAINT uq_workflow_step UNIQUE (service_id, step_order)
    )
    """,
    # ------------------------------------------------------------------ applications
    """
    CREATE TABLE applications (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        application_no VARCHAR(30) NOT NULL UNIQUE,
        citizen_id UUID NOT NULL REFERENCES citizens(id),
        service_id UUID NOT NULL REFERENCES services(id),
        office_id UUID NOT NULL REFERENCES government_offices(id),
        status VARCHAR(20) NOT NULL DEFAULT 'DRAFT'
            CHECK (status IN ('DRAFT','SUBMITTED','UNDER_REVIEW','RETURNED','VERIFIED',
                              'APPROVED','REJECTED','COMPLETED','CANCELLED')),
        form_data JSONB NOT NULL DEFAULT '{}'::jsonb,
        current_step_order SMALLINT,
        assigned_officer_id UUID REFERENCES officers(id),
        submitted_at TIMESTAMPTZ,
        decided_at TIMESTAMPTZ,
        sla_due_at TIMESTAMPTZ,
        rejection_reason TEXT,
        idempotency_key VARCHAR(100),
        version INTEGER NOT NULL DEFAULT 1,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        CONSTRAINT chk_reject_reason CHECK (
            status <> 'REJECTED'
            OR (rejection_reason IS NOT NULL AND length(trim(rejection_reason)) > 0)
        ),
        CONSTRAINT chk_submitted_at CHECK (
            status IN ('DRAFT','CANCELLED') OR submitted_at IS NOT NULL
        )
    )
    """,
    "CREATE INDEX ix_applications_citizen ON applications (citizen_id, created_at DESC)",
    "CREATE INDEX ix_applications_office_status ON applications (office_id, status)",
    """
    CREATE INDEX ix_applications_assigned ON applications (assigned_officer_id)
        WHERE status IN ('SUBMITTED','UNDER_REVIEW','VERIFIED')
    """,
    """
    CREATE INDEX ix_applications_sla ON applications (sla_due_at)
        WHERE status IN ('SUBMITTED','UNDER_REVIEW','VERIFIED')
    """,
    """
    CREATE UNIQUE INDEX uq_applications_idempotency ON applications (citizen_id, idempotency_key)
        WHERE idempotency_key IS NOT NULL
    """,
    """
    CREATE TABLE application_documents (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        application_id UUID NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
        doc_type VARCHAR(50) NOT NULL,
        original_filename VARCHAR(255) NOT NULL,
        storage_key VARCHAR(255) NOT NULL UNIQUE,
        mime_type VARCHAR(100) NOT NULL,
        size_bytes INTEGER NOT NULL CHECK (size_bytes BETWEEN 1 AND 10485760),
        sha256 CHAR(64) NOT NULL,
        scan_status VARCHAR(10) NOT NULL DEFAULT 'PENDING'
            CHECK (scan_status IN ('PENDING','CLEAN','INFECTED')),
        verification_status VARCHAR(10) NOT NULL DEFAULT 'PENDING'
            CHECK (verification_status IN ('PENDING','VERIFIED','REJECTED')),
        verified_by_officer_id UUID REFERENCES officers(id),
        verified_at TIMESTAMPTZ,
        uploaded_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    "CREATE INDEX ix_app_documents_application ON application_documents (application_id)",
    """
    CREATE TABLE application_status_history (
        id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        application_id UUID NOT NULL REFERENCES applications(id),
        from_status VARCHAR(20),
        to_status VARCHAR(20) NOT NULL,
        actor_user_id UUID REFERENCES users(id),
        remark TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE INDEX ix_status_history_application
        ON application_status_history (application_id, created_at)
    """,
    # ------------------------------------------------------------------ payments
    """
    CREATE TABLE payments (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        application_id UUID NOT NULL REFERENCES applications(id),
        reference_no VARCHAR(40) NOT NULL UNIQUE,
        amount NUMERIC(12,2) NOT NULL CHECK (amount > 0),
        currency CHAR(3) NOT NULL DEFAULT 'NPR',
        gateway VARCHAR(30) NOT NULL,
        gateway_txn_id VARCHAR(100),
        status VARCHAR(20) NOT NULL DEFAULT 'INITIATED'
            CHECK (status IN ('INITIATED','SUCCESS','FAILED','REFUND_PENDING','REFUNDED')),
        idempotency_key VARCHAR(100) NOT NULL UNIQUE,
        paid_at TIMESTAMPTZ,
        reconciled BOOLEAN NOT NULL DEFAULT FALSE,
        reconciled_at TIMESTAMPTZ,
        gateway_payload JSONB,
        version INTEGER NOT NULL DEFAULT 1,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        CONSTRAINT chk_paid_at CHECK (status <> 'SUCCESS' OR paid_at IS NOT NULL)
    )
    """,
    "CREATE INDEX ix_payments_application ON payments (application_id)",
    """
    CREATE UNIQUE INDEX uq_payments_one_success_per_application ON payments (application_id)
        WHERE status = 'SUCCESS'
    """,
    """
    CREATE UNIQUE INDEX uq_payments_gateway_txn ON payments (gateway, gateway_txn_id)
        WHERE gateway_txn_id IS NOT NULL
    """,
    """
    CREATE INDEX ix_payments_unreconciled ON payments (created_at)
        WHERE status = 'SUCCESS' AND NOT reconciled
    """,
    """
    CREATE TABLE refunds (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        payment_id UUID NOT NULL REFERENCES payments(id),
        amount NUMERIC(12,2) NOT NULL CHECK (amount > 0),
        reason TEXT NOT NULL,
        status VARCHAR(12) NOT NULL DEFAULT 'REQUESTED'
            CHECK (status IN ('REQUESTED','APPROVED','REJECTED','PROCESSED')),
        requested_by_user_id UUID NOT NULL REFERENCES users(id),
        decided_by_user_id UUID REFERENCES users(id),
        decided_at TIMESTAMPTZ,
        processed_at TIMESTAMPTZ,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    "CREATE INDEX ix_refunds_payment ON refunds (payment_id)",
    # ------------------------------------------------------------------ notifications
    """
    CREATE TABLE notifications (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        application_id UUID REFERENCES applications(id) ON DELETE SET NULL,
        channel VARCHAR(10) NOT NULL CHECK (channel IN ('IN_APP','SMS','EMAIL')),
        template_code VARCHAR(60) NOT NULL,
        title VARCHAR(200) NOT NULL,
        body TEXT NOT NULL,
        status VARCHAR(10) NOT NULL DEFAULT 'PENDING'
            CHECK (status IN ('PENDING','SENT','FAILED')),
        retry_count SMALLINT NOT NULL DEFAULT 0,
        sent_at TIMESTAMPTZ,
        read_at TIMESTAMPTZ,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    "CREATE INDEX ix_notifications_user ON notifications (user_id, created_at DESC)",
    """
    CREATE INDEX ix_notifications_pending ON notifications (created_at)
        WHERE status IN ('PENDING','FAILED')
    """,
    """
    CREATE INDEX ix_notifications_unread ON notifications (user_id)
        WHERE channel = 'IN_APP' AND read_at IS NULL
    """,
    # ------------------------------------------------------------------ support
    """
    CREATE TABLE complaints (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        complaint_no VARCHAR(30) NOT NULL UNIQUE,
        citizen_id UUID NOT NULL REFERENCES citizens(id),
        application_id UUID REFERENCES applications(id),
        office_id UUID REFERENCES government_offices(id),
        category VARCHAR(50) NOT NULL,
        subject VARCHAR(200) NOT NULL,
        description TEXT NOT NULL,
        priority VARCHAR(10) NOT NULL DEFAULT 'MEDIUM'
            CHECK (priority IN ('LOW','MEDIUM','HIGH')),
        status VARCHAR(15) NOT NULL DEFAULT 'OPEN'
            CHECK (status IN ('OPEN','ASSIGNED','IN_PROGRESS','RESOLVED','CLOSED')),
        assigned_officer_id UUID REFERENCES officers(id),
        resolution TEXT,
        resolved_at TIMESTAMPTZ,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        CONSTRAINT chk_resolution CHECK (
            status NOT IN ('RESOLVED','CLOSED') OR resolution IS NOT NULL
        )
    )
    """,
    "CREATE INDEX ix_complaints_citizen ON complaints (citizen_id)",
    "CREATE INDEX ix_complaints_office_status ON complaints (office_id, status)",
    """
    CREATE TABLE service_ratings (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        application_id UUID NOT NULL UNIQUE REFERENCES applications(id),
        citizen_id UUID NOT NULL REFERENCES citizens(id),
        rating SMALLINT NOT NULL CHECK (rating BETWEEN 1 AND 5),
        comment TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE TABLE faqs (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        category VARCHAR(50) NOT NULL,
        question_ne TEXT NOT NULL,
        question_en TEXT NOT NULL,
        answer_ne TEXT NOT NULL,
        answer_en TEXT NOT NULL,
        sort_order INTEGER NOT NULL DEFAULT 0,
        is_published BOOLEAN NOT NULL DEFAULT TRUE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    "CREATE INDEX ix_faqs_category ON faqs (category) WHERE is_published",
    # ------------------------------------------------------------------ audit
    """
    CREATE TABLE audit_logs (
        id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        occurred_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        actor_user_id UUID,
        actor_role VARCHAR(50),
        action VARCHAR(80) NOT NULL,
        entity_type VARCHAR(50) NOT NULL,
        entity_id VARCHAR(64),
        ip_address INET,
        user_agent VARCHAR(300),
        details JSONB NOT NULL DEFAULT '{}'::jsonb,
        prev_hash CHAR(64),
        row_hash CHAR(64) NOT NULL
    )
    """,
    "CREATE INDEX ix_audit_entity ON audit_logs (entity_type, entity_id)",
    "CREATE INDEX ix_audit_actor ON audit_logs (actor_user_id, occurred_at DESC)",
    "CREATE INDEX ix_audit_time ON audit_logs (occurred_at)",
    # ------------------------------------------------------------------ append-only triggers
    """
    CREATE TRIGGER trg_audit_logs_append_only
        BEFORE UPDATE OR DELETE ON audit_logs
        FOR EACH ROW EXECUTE FUNCTION prevent_row_modification()
    """,
    """
    CREATE TRIGGER trg_audit_logs_no_truncate
        BEFORE TRUNCATE ON audit_logs
        FOR EACH STATEMENT EXECUTE FUNCTION prevent_row_modification()
    """,
    """
    CREATE TRIGGER trg_status_history_append_only
        BEFORE UPDATE OR DELETE ON application_status_history
        FOR EACH ROW EXECUTE FUNCTION prevent_row_modification()
    """,
]


def upgrade() -> None:
    bind = op.get_bind()
    for statement in STATEMENTS:
        bind.exec_driver_sql(statement)
    for table in UPDATED_AT_TABLES:
        bind.exec_driver_sql(
            f"CREATE TRIGGER trg_{table}_updated_at BEFORE UPDATE ON {table} "
            f"FOR EACH ROW EXECUTE FUNCTION set_updated_at()"
        )


def downgrade() -> None:
    bind = op.get_bind()
    bind.exec_driver_sql(
        "DROP TABLE IF EXISTS audit_logs, faqs, service_ratings, complaints, notifications, "
        "refunds, payments, application_status_history, application_documents, applications, "
        "approval_workflows, service_required_documents, services, officers, users, citizens, "
        "government_offices, role_permissions, permissions, roles CASCADE"
    )
    bind.exec_driver_sql("DROP SEQUENCE IF EXISTS application_no_seq, complaint_no_seq")
    bind.exec_driver_sql("DROP FUNCTION IF EXISTS set_updated_at(), prevent_row_modification()")
