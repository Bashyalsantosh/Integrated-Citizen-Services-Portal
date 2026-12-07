"""Demo seed data (काल्पनिक डाटा मात्र)।  चलाउने: python -m scripts.seed"""
import os
import sys

import psycopg2
from argon2 import PasswordHasher
from psycopg2.extras import Json

from app.core.crypto import get_crypto

DEMO_PASSWORD = os.environ.get("SEED_DEMO_PASSWORD", "Demo@12345!")

ROLES = [
    ("citizen", "नागरिक", "Citizen", False),
    ("ward_clerk", "वडा कर्मचारी", "Ward Clerk", True),
    ("ward_officer", "वडा अधिकृत", "Ward Officer", True),
    ("municipal_officer", "नगरपालिका अधिकृत", "Municipal Officer", True),
    ("dept_officer", "विभागीय अधिकृत", "Department Officer", True),
    ("ministry_viewer", "मन्त्रालय प्रयोगकर्ता", "Ministry Viewer", True),
    ("finance_officer", "लेखा/राजस्व कर्मचारी", "Finance Officer", True),
    ("helpdesk_agent", "सहायता कर्मचारी", "Helpdesk Agent", True),
    ("service_admin", "सेवा प्रशासक", "Service Admin", True),
    ("system_admin", "प्रणाली प्रशासक", "System Admin", True),
    ("auditor", "लेखा परीक्षक", "Auditor", True),
]

PERMISSIONS = [
    "profile:manage_own", "application:create", "application:read_own",
    "application:read_office", "document:verify", "application:approve",
    "application:reject", "payment:read_own", "payment:verify", "payment:refund",
    "complaint:create", "complaint:manage", "feedback:create", "service:configure",
    "workflow:configure", "user:manage", "officer:manage", "report:view", "audit:read",
]

ROLE_PERMISSIONS = {
    "citizen": ["profile:manage_own", "application:create", "application:read_own",
                "payment:read_own", "complaint:create", "feedback:create"],
    "ward_clerk": ["application:read_office", "document:verify"],
    "ward_officer": ["application:read_office", "document:verify", "application:approve",
                     "application:reject", "report:view"],
    "municipal_officer": ["application:read_office", "document:verify", "application:approve",
                          "application:reject", "complaint:manage", "report:view"],
    "dept_officer": ["application:read_office", "application:approve", "application:reject",
                     "report:view"],
    "ministry_viewer": ["report:view"],
    "finance_officer": ["payment:verify", "payment:refund", "report:view"],
    "helpdesk_agent": ["complaint:manage"],
    "service_admin": ["service:configure", "workflow:configure", "report:view"],
    "system_admin": ["user:manage", "officer:manage"],
    "auditor": ["audit:read", "report:view"],
}

# (code, parent_code, name_ne, name_en, level)
OFFICES = [
    ("DEMO-MIN", None, "संघीय मन्त्रालय (डेमो)", "Federal Ministry (Demo)", "MINISTRY"),
    ("DEMO-DEPT", "DEMO-MIN", "विभाग (डेमो)", "Department (Demo)", "DEPARTMENT"),
    ("DEMO-MUN-01", "DEMO-MIN", "नमुना नगरपालिका (डेमो)", "Sample Municipality (Demo)", "MUNICIPALITY"),
    ("DEMO-MUN-01-W01", "DEMO-MUN-01", "नमुना नगरपालिका वडा नं. १ (डेमो)", "Sample Municipality Ward 1 (Demo)", "WARD"),
    ("DEMO-MUN-01-W02", "DEMO-MUN-01", "नमुना नगरपालिका वडा नं. २ (डेमो)", "Sample Municipality Ward 2 (Demo)", "WARD"),
]

PENDING = "आधिकारिक प्रमाणीकरण बाँकी (Phase 1, R-01)"


def schema(*fields):
    return {"fields": [{"name": n, "type": t, "required": r} for n, t, r in fields]}


# fee/sla/कागजात सबै उदाहरण (Placeholder) हुन्, आधिकारिक होइनन्।
SERVICES = [
    dict(code="CITIZENSHIP_RECOMMENDATION", ne="नागरिकता सिफारिस", en="Citizenship Recommendation",
         cat="RECOMMENDATION", level="WARD", fee=100, sla=3, integ="FULL", active=True,
         form=schema(("father_name_ne", "text", True), ("mother_name_ne", "text", True),
                     ("purpose", "text", False))),
    dict(code="BIRTH_REGISTRATION", ne="जन्मदर्ता", en="Birth Registration",
         cat="CIVIL_REGISTRATION", level="WARD", fee=0, sla=3, integ="FULL", active=True,
         form=schema(("child_name_ne", "text", True), ("child_birth_date", "date", True),
                     ("birth_place", "text", True))),
    dict(code="DEATH_REGISTRATION", ne="मृत्युदर्ता", en="Death Registration",
         cat="CIVIL_REGISTRATION", level="WARD", fee=0, sla=3, integ="FULL", active=True,
         form=schema(("deceased_name_ne", "text", True), ("death_date", "date", True),
                     ("death_place", "text", True))),
    dict(code="NID_SERVICE", ne="राष्ट्रिय परिचयपत्र सेवा", en="National ID Service",
         cat="IDENTITY", level="DEPARTMENT", fee=0, sla=15, integ="MOCK", active=True),
    dict(code="PASSPORT_APPLICATION", ne="राहदानी आवेदन", en="Passport Application",
         cat="TRAVEL", level="DEPARTMENT", fee=0, sla=15, integ="MOCK", active=True),
    dict(code="PAN_REGISTRATION", ne="PAN दर्ता", en="PAN Registration",
         cat="TAX", level="DEPARTMENT", fee=0, sla=7, integ="MOCK", active=True),
    dict(code="LAND_REVENUE", ne="जग्गा तथा मालपोत सेवा", en="Land and Revenue Service",
         cat="LAND", level="DEPARTMENT", fee=0, sla=15, integ="MOCK", active=True),
    dict(code="MARRIAGE_REGISTRATION", ne="विवाह दर्ता", en="Marriage Registration",
         cat="CIVIL_REGISTRATION", level="WARD", fee=0, sla=3, integ="MOCK", active=False),
    dict(code="MIGRATION_REGISTRATION", ne="बसाइँसराइ दर्ता", en="Migration Registration",
         cat="CIVIL_REGISTRATION", level="WARD", fee=0, sla=3, integ="MOCK", active=False),
    dict(code="BUSINESS_REGISTRATION", ne="व्यवसाय दर्ता", en="Business Registration",
         cat="BUSINESS", level="MUNICIPALITY", fee=0, sla=7, integ="MOCK", active=False),
    dict(code="SOCIAL_SECURITY_ALLOWANCE", ne="सामाजिक सुरक्षा भत्ता आवेदन",
         en="Social Security Allowance", cat="SOCIAL", level="WARD", fee=0, sla=7,
         integ="MOCK", active=False),
    dict(code="LOCAL_RECOMMENDATION", ne="स्थानीय तहका सिफारिस", en="Local Level Recommendation",
         cat="RECOMMENDATION", level="WARD", fee=0, sla=3, integ="MOCK", active=False),
]

REQUIRED_DOCS = {
    "CITIZENSHIP_RECOMMENDATION": [
        ("PARENT_CITIZENSHIP", "आमाबुबाको नागरिकता प्रमाणपत्र", "Parent's citizenship certificate"),
        ("BIRTH_PROOF", "जन्म प्रमाण", "Proof of birth"),
        ("PHOTO", "पासपोर्ट साइज फोटो", "Passport-size photo"),
    ],
    "BIRTH_REGISTRATION": [
        ("HOSPITAL_RECORD", "अस्पतालको जन्म विवरण", "Hospital birth record"),
        ("PARENT_ID", "आमा/बुबाको परिचय", "Parent ID"),
    ],
    "DEATH_REGISTRATION": [
        ("DEATH_PROOF", "मृत्यु प्रमाण/साक्षी", "Death proof or witness"),
        ("APPLICANT_ID", "निवेदकको परिचय", "Applicant ID"),
    ],
}

WORKFLOW_STEPS = [
    (1, "कागजात जाँच", "Document Verification", "ward_clerk", "VERIFY", 24),
    (2, "अन्तिम स्वीकृति", "Final Approval", "ward_officer", "APPROVE", 48),
]

FAQS = [
    ("GENERAL", "यो पोर्टलबाट प्रमाणपत्र जारी हुन्छ?",
     "Does this portal issue certificates?",
     "होइन। यो पोर्टलले आवेदन, समन्वय र ट्र्याकिङ गर्छ। प्रमाणपत्र सम्बन्धित सरकारी निकायले मात्र जारी गर्छ।",
     "No. The portal handles applications, coordination and tracking. Only the relevant government body issues certificates."),
    ("GENERAL", "आवेदनको अवस्था कसरी हेर्ने?",
     "How do I check my application status?",
     "Dashboard वा Application Tracking पृष्ठमा आवेदन नम्बर राखेर हेर्नुहोस्।",
     "Use your Dashboard or the Application Tracking page with your application number."),
    ("PAYMENT", "भुक्तानी असफल भए के गर्ने?",
     "What if my payment fails?",
     "केही मिनेटपछि पुनः प्रयास गर्नुहोस्। रकम कटेको भए भुक्तानी इतिहास हेरी गुनासो दर्ता गर्नुहोस्।",
     "Retry after a few minutes. If money was deducted, check payment history and file a complaint."),
]

STAFF = [  # (email, role, employee_code, office_code, designation_ne, designation_en)
    ("clerk01@example.test", "ward_clerk", "EMP-0001", "DEMO-MUN-01-W01", "वडा कर्मचारी", "Ward Clerk"),
    ("wardofficer01@example.test", "ward_officer", "EMP-0002", "DEMO-MUN-01-W01", "वडा अधिकृत", "Ward Officer"),
    ("municipal01@example.test", "municipal_officer", "EMP-0003", "DEMO-MUN-01", "नगरपालिका अधिकृत", "Municipal Officer"),
    ("finance01@example.test", "finance_officer", "EMP-0004", "DEMO-MUN-01", "लेखा अधिकृत", "Finance Officer"),
    ("helpdesk01@example.test", "helpdesk_agent", "EMP-0005", "DEMO-MUN-01", "सहायता कर्मचारी", "Helpdesk Agent"),
]

NON_OFFICER_USERS = [
    ("admin@example.test", "system_admin"),
    ("serviceadmin@example.test", "service_admin"),
    ("auditor@example.test", "auditor"),
    ("ministry@example.test", "ministry_viewer"),
]


def fetch_id(cur, sql, params):
    cur.execute(sql, params)
    row = cur.fetchone()
    return row[0] if row else None


def ensure_user(cur, email, phone, role_id, password_hash, citizen_id=None):
    user_id = fetch_id(cur, "SELECT id FROM users WHERE lower(email) = lower(%s)", (email,))
    if user_id:
        return user_id
    return fetch_id(
        cur,
        """INSERT INTO users (citizen_id, role_id, email, phone, password_hash,
                              is_email_verified, is_phone_verified)
           VALUES (%s, %s, %s, %s, %s, TRUE, TRUE) RETURNING id""",
        (citizen_id, role_id, email, phone, password_hash),
    )


def main() -> None:
    if os.environ.get("ENVIRONMENT") != "development":
        sys.exit("Seed केवल ENVIRONMENT=development मा अनुमति छ।")

    crypto = get_crypto()
    password_hash = PasswordHasher().hash(DEMO_PASSWORD)
    conn = psycopg2.connect(os.environ["DATABASE_URL"])
    try:
        with conn, conn.cursor() as cur:
            # roles
            role_ids = {}
            for code, ne, en, is_staff in ROLES:
                cur.execute(
                    "INSERT INTO roles (code, name_ne, name_en, is_staff) VALUES (%s,%s,%s,%s) "
                    "ON CONFLICT (code) DO NOTHING", (code, ne, en, is_staff))
                role_ids[code] = fetch_id(cur, "SELECT id FROM roles WHERE code=%s", (code,))

            # permissions
            perm_ids = {}
            for code in PERMISSIONS:
                cur.execute("INSERT INTO permissions (code) VALUES (%s) ON CONFLICT (code) DO NOTHING", (code,))
                perm_ids[code] = fetch_id(cur, "SELECT id FROM permissions WHERE code=%s", (code,))
            for role_code, perms in ROLE_PERMISSIONS.items():
                for perm in perms:
                    cur.execute(
                        "INSERT INTO role_permissions (role_id, permission_id) VALUES (%s,%s) "
                        "ON CONFLICT DO NOTHING", (role_ids[role_code], perm_ids[perm]))

            # offices
            office_ids = {}
            for code, parent, ne, en, level in OFFICES:
                parent_id = office_ids.get(parent)
                cur.execute(
                    "INSERT INTO government_offices (code, parent_id, name_ne, name_en, level, province, district) "
                    "VALUES (%s,%s,%s,%s,%s,'Demo Province','Demo District') ON CONFLICT (code) DO NOTHING",
                    (code, parent_id, ne, en, level))
                office_ids[code] = fetch_id(cur, "SELECT id FROM government_offices WHERE code=%s", (code,))

            # services + required documents + workflow
            service_ids = {}
            for s in SERVICES:
                cur.execute(
                    """INSERT INTO services (code, name_ne, name_en, category, handling_office_level,
                           fee_amount, sla_days, integration_type, legal_basis, form_schema, is_active)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (code) DO NOTHING""",
                    (s["code"], s["ne"], s["en"], s["cat"], s["level"], s["fee"], s["sla"],
                     s["integ"], PENDING, Json(s.get("form", {})), s["active"]))
                service_ids[s["code"]] = fetch_id(cur, "SELECT id FROM services WHERE code=%s", (s["code"],))

            for code, docs in REQUIRED_DOCS.items():
                for doc_type, ne, en in docs:
                    cur.execute(
                        "INSERT INTO service_required_documents (service_id, doc_type, name_ne, name_en) "
                        "VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING", (service_ids[code], doc_type, ne, en))
                for order, ne, en, role, action, sla_hours in WORKFLOW_STEPS:
                    cur.execute(
                        "INSERT INTO approval_workflows (service_id, step_order, step_name_ne, step_name_en, "
                        "required_role_id, action_type, sla_hours) VALUES (%s,%s,%s,%s,%s,%s,%s) "
                        "ON CONFLICT DO NOTHING",
                        (service_ids[code], order, ne, en, role_ids[role], action, sla_hours))

            # FAQs (खाली भए मात्र)
            if fetch_id(cur, "SELECT count(*) FROM faqs", ()) == 0:
                for i, (cat, q_ne, q_en, a_ne, a_en) in enumerate(FAQS, start=1):
                    cur.execute(
                        "INSERT INTO faqs (category, question_ne, question_en, answer_ne, answer_en, sort_order) "
                        "VALUES (%s,%s,%s,%s,%s,%s)", (cat, q_ne, q_en, a_ne, a_en, i))

            # demo नागरिक (Mock NID सँग मेल खाने)
            nid = "MOCK-NID-0001"
            nid_hash = crypto.blind_index(nid)
            citizen_id = fetch_id(cur, "SELECT id FROM citizens WHERE nid_hash=%s", (nid_hash,))
            if not citizen_id:
                citizen_id = fetch_id(
                    cur,
                    """INSERT INTO citizens (full_name_ne, full_name_en, date_of_birth, gender,
                           nid_encrypted, nid_hash, ward_office_id, address_line,
                           identity_status, identity_verified_at)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'VERIFIED', now()) RETURNING id""",
                    ("नमुना नागरिक एक", "Namuna Nagarik Ek", "1993-04-28", "MALE",
                     psycopg2.Binary(crypto.encrypt(nid, aad=b"citizens.nid")), nid_hash,
                     office_ids["DEMO-MUN-01-W01"], "Demo Address"))
            ensure_user(cur, "citizen1@example.test", "9800000001", role_ids["citizen"],
                        password_hash, citizen_id)

            # कर्मचारी
            for email, role, emp_code, office_code, des_ne, des_en in STAFF:
                user_id = ensure_user(cur, email, None, role_ids[role], password_hash)
                cur.execute(
                    "INSERT INTO officers (user_id, office_id, employee_code, designation_ne, designation_en) "
                    "VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                    (user_id, office_ids[office_code], emp_code, des_ne, des_en))
            for email, role in NON_OFFICER_USERS:
                ensure_user(cur, email, None, role_ids[role], password_hash)

            counts = {}
            for table in ["roles", "permissions", "government_offices", "services", "users",
                          "officers", "citizens", "faqs", "approval_workflows"]:
                counts[table] = fetch_id(cur, f"SELECT count(*) FROM {table}", ())
        print("Seed complete:", ", ".join(f"{k}={v}" for k, v in counts.items()))
        print(f"Demo password (सबै demo खाता): {DEMO_PASSWORD}  [केवल Development]")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
