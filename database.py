"""SQLite persistence for SkillPulse Singpass (Candidate, Vendor/Partner/Supplier Portal,
Real-Time Event Feed & PDPA SHA-256 Hash-Chained Audit Log)."""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = Path(os.environ.get("SKILLPULSE_DB_PATH", str(DATA_DIR / "skillpulse.db")))


@contextmanager
def get_conn(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    path = db_path or DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def init_db(db_path: Path | None = None, seed: bool = True) -> None:
    with get_conn(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                singpass_sub TEXT UNIQUE NOT NULL,
                full_name TEXT NOT NULL,
                masked_nric TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'candidate',
                residency TEXT NOT NULL DEFAULT 'SC',
                age INTEGER NOT NULL DEFAULT 30,
                headline TEXT NOT NULL DEFAULT '',
                district TEXT NOT NULL DEFAULT 'Central / CBD',
                preferred_work_mode TEXT NOT NULL DEFAULT 'Hybrid',
                target_salary_sgd INTEGER NOT NULL DEFAULT 7500,
                skillsfuture_credit_sgd REAL NOT NULL DEFAULT 500,
                levelup_credit_sgd REAL NOT NULL DEFAULT 0,
                singpass_verified INTEGER NOT NULL DEFAULT 1,
                org_name TEXT DEFAULT '',
                org_uen TEXT DEFAULT '',
                skills_json TEXT NOT NULL DEFAULT '[]',
                opencerts_json TEXT NOT NULL DEFAULT '[]',
                resume_filename TEXT DEFAULT '',
                resume_uploaded_at TEXT DEFAULT '',
                theme TEXT NOT NULL DEFAULT 'system'
            );

            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                auth_method TEXT NOT NULL DEFAULT 'singpass_sandbox',
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                company TEXT NOT NULL,
                company_uen TEXT NOT NULL,
                sector TEXT NOT NULL,
                district TEXT NOT NULL,
                work_mode TEXT NOT NULL DEFAULT 'Hybrid',
                salary_min_sgd INTEGER NOT NULL,
                salary_max_sgd INTEGER NOT NULL,
                sc_pr_preferred INTEGER NOT NULL DEFAULT 1,
                mcf_job_id TEXT NOT NULL,
                summary TEXT NOT NULL,
                required_skills_json TEXT NOT NULL,
                posted_at TEXT NOT NULL,
                posted_by_user_id TEXT DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS courses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL,
                title TEXT NOT NULL,
                provider TEXT NOT NULL,
                provider_uen TEXT NOT NULL DEFAULT '200604346E',
                duration TEXT NOT NULL,
                full_fee_sgd REAL NOT NULL,
                seats_total INTEGER NOT NULL DEFAULT 25,
                seats_filled INTEGER NOT NULL DEFAULT 18,
                next_intake TEXT NOT NULL DEFAULT 'Next Monday • Hybrid',
                levelup_eligible INTEGER NOT NULL DEFAULT 1,
                wsg_ccp INTEGER NOT NULL DEFAULT 0,
                skills_covered_json TEXT NOT NULL,
                url TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS applications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                job_id INTEGER NOT NULL,
                match_score INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'Submitted via Singpass MyInfo',
                consent_shared INTEGER NOT NULL DEFAULT 1,
                applied_at TEXT NOT NULL,
                UNIQUE(user_id, job_id),
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS vendor_enrollments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                course_id INTEGER NOT NULL,
                user_id TEXT NOT NULL,
                learner_name TEXT NOT NULL,
                masked_nric TEXT NOT NULL,
                net_payable_sgd REAL NOT NULL,
                subsidy_scheme TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Pending Vendor Approval',
                created_at TEXT NOT NULL,
                FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE CASCADE,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS vendor_rfqs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                partner_org TEXT NOT NULL,
                partner_uen TEXT NOT NULL,
                title TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'Training Supply',
                seats_or_units INTEGER NOT NULL DEFAULT 15,
                budget_sgd REAL NOT NULL DEFAULT 18000,
                status TEXT NOT NULL DEFAULT 'Open RFQ',
                vendor_quote_sgd REAL DEFAULT 0,
                vendor_notes TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS alert_rules (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                keyword TEXT NOT NULL,
                min_score INTEGER NOT NULL DEFAULT 80,
                channel TEXT NOT NULL DEFAULT 'Real-Time SSE + Singpass Inbox',
                active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                title TEXT NOT NULL,
                body TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'match',
                match_score INTEGER DEFAULT 0,
                is_read INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                actor_id TEXT NOT NULL,
                actor_label TEXT NOT NULL,
                action TEXT NOT NULL,
                detail TEXT NOT NULL,
                prev_hash TEXT NOT NULL,
                entry_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )

        count = conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
        if seed and count == 0:
            _seed_singapore_data(conn)


def _append_audit(
    conn: sqlite3.Connection, actor_id: str, actor_label: str, action: str, detail: str
) -> dict[str, Any]:
    last = conn.execute(
        "SELECT entry_hash FROM audit_logs ORDER BY id DESC LIMIT 1"
    ).fetchone()
    prev_hash = last["entry_hash"] if last else "0" * 64
    ts = _utc_now()
    canonical = f"{prev_hash}|{actor_id}|{action}|{detail}|{ts}"
    entry_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    cur = conn.execute(
        """
        INSERT INTO audit_logs (actor_id, actor_label, action, detail, prev_hash, entry_hash, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (actor_id, actor_label, action, detail, prev_hash, entry_hash, ts),
    )
    row = conn.execute("SELECT * FROM audit_logs WHERE id = ?", (cur.lastrowid,)).fetchone()
    return dict(row)


def _seed_singapore_data(conn: sqlite3.Connection) -> None:
    now = _utc_now()

    users = [
        (
            "sg-hanita",
            "sp-u-821e-hanita",
            "Hanita Binte Ab Hamid",
            "S****821E",
            "candidate",
            "SC",
            34,
            "Cloud & DevOps Engineer • Python / Azure / Kubernetes",
            "One-North / Central",
            "Hybrid",
            8500,
            1000.0,
            4000.0,
            1,
            "",
            "",
            json.dumps(
                [
                    {"name": "Python", "tier": "verified", "category": "core"},
                    {"name": "Kubernetes", "tier": "verified", "category": "cloud"},
                    {"name": "Docker", "tier": "verified", "category": "cloud"},
                    {"name": "Azure", "tier": "verified", "category": "cloud"},
                    {"name": "CI/CD", "tier": "evidenced", "category": "cloud"},
                    {"name": "Stakeholder Alignment", "tier": "evidenced", "category": "soft"},
                ]
            ),
            json.dumps(
                [
                    "Cloud & DevOps Engineering Capstone (OpenCerts Verified)",
                    "WSQ Specialist Diploma in Cloud Engineering (SkillsPassport)",
                ]
            ),
            "",
            "",
            "system",
        ),
        (
            "sg-arun-partner",
            "sp-b-910a-arun",
            "Arun Karuppiah (Hiring Partner)",
            "S****910A",
            "partner",
            "SC",
            38,
            "Head of Talent Acquisition • CloudSG Pte Ltd",
            "Marina Bay / CBD",
            "Hybrid",
            11000,
            500.0,
            0.0,
            1,
            "CloudSG Pte Ltd",
            "201934512M",
            json.dumps(
                [
                    {"name": "Stakeholder Alignment", "tier": "verified", "category": "soft"},
                    {"name": "Python", "tier": "claimed", "category": "core"},
                ]
            ),
            json.dumps(
                [
                    "Singpass Business Verified Partner (ACRA UEN 201934512M)",
                ]
            ),
            "",
            "",
            "system",
        ),
        (
            "sg-adam-vendor",
            "sp-b-774z-adam",
            "Adam Leong Toong Chit (Training Vendor)",
            "S****774Z",
            "vendor",
            "SC",
            41,
            "Director of Industry Programmes • NUS-ISS Training Supplier",
            "Kent Ridge / One-North",
            "Hybrid",
            12000,
            500.0,
            4000.0,
            1,
            "NUS-ISS (SSG Approved ATO)",
            "200604346E",
            json.dumps(
                [
                    {"name": "Python", "tier": "verified", "category": "core"},
                    {"name": "Terraform", "tier": "verified", "category": "cloud"},
                    {"name": "LLM / GenAI", "tier": "verified", "category": "core"},
                ]
            ),
            json.dumps(
                [
                    "SSG Approved Training Organisation (UEN 200604346E)",
                    "Singpass Business Supplier Portal Verified",
                ]
            ),
            "",
            "",
            "system",
        ),
        (
            "sg-aisyah",
            "sp-u-492k-aisyah",
            "Nur Aisyah Binte Ismail",
            "S****492K",
            "candidate",
            "SC",
            42,
            "Mid-Career AI & Data Analytics Specialist (90% MCES + $4k Level-Up)",
            "Marina Bay / CBD",
            "Hybrid",
            7200,
            500.0,
            4000.0,
            1,
            "",
            "",
            json.dumps(
                [
                    {"name": "Python", "tier": "verified", "category": "core"},
                    {"name": "SQL", "tier": "verified", "category": "core"},
                    {"name": "Data Analytics", "tier": "verified", "category": "core"},
                    {"name": "Product Analytics", "tier": "evidenced", "category": "core"},
                    {"name": "Stakeholder Alignment", "tier": "verified", "category": "soft"},
                ]
            ),
            json.dumps(
                [
                    "SMU Academy Data Analytics Certificate (OpenCerts Verified)",
                    "SkillsFuture Level-Up Programme ($4,000 Top-Up Active)",
                ]
            ),
            "",
            "",
            "system",
        ),
    ]
    conn.executemany(
        """
        INSERT INTO users (
            id, singpass_sub, full_name, masked_nric, role, residency, age,
            headline, district, preferred_work_mode, target_salary_sgd,
            skillsfuture_credit_sgd, levelup_credit_sgd, singpass_verified,
            org_name, org_uen, skills_json, opencerts_json,
            resume_filename, resume_uploaded_at, theme
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        users,
    )

    jobs = [
        (
            "Senior Platform & DevOps Engineer (Azure / AKS)",
            "CloudSG Pte Ltd",
            "201934512M",
            "Cloud & Infrastructure",
            "One-North / Buona Vista",
            "Hybrid",
            8500,
            11500,
            1,
            "MCF-2026-0891421",
            "Architect resilient Southeast Asia clusters, automate Terraform IaC pipelines, and mentor Singapore engineering squads.",
            json.dumps(
                [
                    {"name": "Kubernetes", "weight": 2.0, "category": "cloud"},
                    {"name": "Azure", "weight": 2.0, "category": "cloud"},
                    {"name": "Terraform", "weight": 1.8, "category": "cloud"},
                    {"name": "Python", "weight": 1.5, "category": "core"},
                    {"name": "CI/CD", "weight": 1.2, "category": "cloud"},
                    {"name": "Docker", "weight": 1.0, "category": "cloud"},
                ]
            ),
            now,
            "sg-arun-partner",
        ),
        (
            "Applied AI & Python Solutions Engineer",
            "LionPay Singapore",
            "202088123D",
            "FinTech & AI",
            "Marina Bay / CBD",
            "Hybrid",
            8000,
            12000,
            1,
            "MCF-2026-0912044",
            "Build MAS-compliant GenAI risk workflows, Python microservices, and real-time fraud scoring APIs for ASEAN payments.",
            json.dumps(
                [
                    {"name": "Python", "weight": 2.2, "category": "core"},
                    {"name": "LLM / GenAI", "weight": 2.0, "category": "core"},
                    {"name": "FastAPI", "weight": 1.5, "category": "core"},
                    {"name": "SQL", "weight": 1.2, "category": "core"},
                    {"name": "Docker", "weight": 1.0, "category": "cloud"},
                ]
            ),
            now,
            "sg-arun-partner",
        ),
        (
            "AI Product & Data Analytics Lead",
            "Merlion HealthTech",
            "201812440K",
            "HealthTech & Analytics",
            "Marina Bay / CBD",
            "Hybrid",
            6800,
            9200,
            1,
            "MCF-2026-0918823",
            "Translate national clinical & patient insights into executive Power BI dashboards and predictive adoption funnels.",
            json.dumps(
                [
                    {"name": "SQL", "weight": 2.0, "category": "core"},
                    {"name": "Data Analytics", "weight": 2.0, "category": "core"},
                    {"name": "Python", "weight": 1.5, "category": "core"},
                    {"name": "Power BI", "weight": 1.5, "category": "core"},
                    {"name": "Stakeholder Alignment", "weight": 1.2, "category": "soft"},
                ]
            ),
            now,
            "sg-arun-partner",
        ),
        (
            "Cloud Security & DevSecOps Specialist",
            "Sentosa Digital Bank",
            "202145670N",
            "Digital Banking",
            "Raffles Place / CBD",
            "Hybrid",
            9200,
            13500,
            1,
            "MCF-2026-0923019",
            "Embed zero-trust policies, MAS TRM compliance automation, and container security across Kubernetes production workloads.",
            json.dumps(
                [
                    {"name": "Kubernetes", "weight": 2.0, "category": "cloud"},
                    {"name": "Cloud Security", "weight": 2.2, "category": "cloud"},
                    {"name": "Azure", "weight": 1.6, "category": "cloud"},
                    {"name": "Python", "weight": 1.3, "category": "core"},
                    {"name": "CI/CD", "weight": 1.2, "category": "cloud"},
                ]
            ),
            now,
            "sg-arun-partner",
        ),
        (
            "Full-Stack Python & Smart Nation Engineer",
            "GovTech Partner Labs",
            "201604491E",
            "Public Sector Tech",
            "One-North / Fusionopolis",
            "Hybrid",
            7200,
            10200,
            1,
            "MCF-2026-0927701",
            "Ship accessible citizen-first digital services integrated with Singpass OIDC, MyInfo, and OpenCerts.",
            json.dumps(
                [
                    {"name": "Python", "weight": 2.0, "category": "core"},
                    {"name": "Docker", "weight": 1.4, "category": "cloud"},
                    {"name": "SQL", "weight": 1.4, "category": "core"},
                    {"name": "CI/CD", "weight": 1.2, "category": "cloud"},
                    {"name": "Stakeholder Alignment", "weight": 1.2, "category": "soft"},
                ]
            ),
            now,
            "sg-arun-partner",
        ),
    ]
    conn.executemany(
        """
        INSERT INTO jobs (
            title, company, company_uen, sector, district, work_mode,
            salary_min_sgd, salary_max_sgd, sc_pr_preferred, mcf_job_id,
            summary, required_skills_json, posted_at, posted_by_user_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        jobs,
    )

    courses = [
        (
            "TGS-202604112",
            "Infrastructure as Code with Terraform & Azure Cloud",
            "NUS-ISS",
            "200604346E",
            "3 Days • Hybrid",
            2400.0,
            24,
            19,
            "Dec 07 • Kent Ridge & Online",
            1,
            0,
            json.dumps(["Terraform", "Azure", "CI/CD"]),
            "https://www.myskillsfuture.gov.sg/",
        ),
        (
            "TGS-202604589",
            "Applied Generative AI & LLM Engineering in Python",
            "SMU Academy",
            "200000267Z",
            "5 Weeks • Part-Time",
            3600.0,
            30,
            24,
            "Dec 14 • Bras Basah",
            1,
            1,
            json.dumps(["LLM / GenAI", "Python", "FastAPI"]),
            "https://www.myskillsfuture.gov.sg/",
        ),
        (
            "TGS-202604910",
            "Executive Power BI & Data Storytelling for Decision Makers",
            "NTUC LearningHub",
            "200409359E",
            "2 Days • Live Online",
            1450.0,
            30,
            22,
            "Dec 03 • Live Online",
            1,
            0,
            json.dumps(["Power BI", "Data Analytics", "SQL"]),
            "https://www.myskillsfuture.gov.sg/",
        ),
        (
            "TGS-202605104",
            "Cloud Security Architecture & MAS TRM DevSecOps",
            "SIT Continuing Education",
            "200917667D",
            "4 Days • Hybrid",
            2900.0,
            20,
            14,
            "Dec 10 • Punggol Digital District",
            1,
            1,
            json.dumps(["Cloud Security", "Kubernetes", "Docker"]),
            "https://www.myskillsfuture.gov.sg/",
        ),
        (
            "TGS-202605711",
            "Modern Python APIs with FastAPI & SQL Performance",
            "NUS-ISS",
            "200604346E",
            "3 Days • Hybrid",
            1950.0,
            25,
            17,
            "Dec 16 • Hybrid",
            1,
            0,
            json.dumps(["FastAPI", "Python", "SQL"]),
            "https://www.myskillsfuture.gov.sg/",
        ),
    ]
    conn.executemany(
        """
        INSERT INTO courses (
            code, title, provider, provider_uen, duration, full_fee_sgd,
            seats_total, seats_filled, next_intake, levelup_eligible, wsg_ccp,
            skills_covered_json, url
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        courses,
    )

    # Seed Vendor Enrollments & Corporate Training RFQs (Supplier/Partner Portal)
    conn.execute(
        """
        INSERT INTO vendor_enrollments (
            course_id, user_id, learner_name, masked_nric, net_payable_sgd,
            subsidy_scheme, status, created_at
        ) VALUES (1, 'sg-hanita', 'Hanita Binte Ab Hamid', 'S****821E', 0.0,
                  '70% SSG Baseline + $4,000 Level-Up Credit', 'Pending Vendor Approval', ?)
        """,
        (now,),
    )
    conn.execute(
        """
        INSERT INTO vendor_enrollments (
            course_id, user_id, learner_name, masked_nric, net_payable_sgd,
            subsidy_scheme, status, created_at
        ) VALUES (3, 'sg-aisyah', 'Nur Aisyah Binte Ismail', 'S****492K', 0.0,
                  '90% MCES (Age 40+ SC) + Level-Up Credit', 'Confirmed Seat', ?)
        """,
        (now,),
    )

    rfqs = [
        (
            "CloudSG Pte Ltd",
            "201934512M",
            "Corporate Terraform & AKS Upskilling Cohort (18 Engineers)",
            "Training Supply",
            18,
            28500.0,
            "Open RFQ",
            0.0,
            "",
            now,
        ),
        (
            "LionPay Singapore",
            "202088123D",
            "MAS-Compliant GenAI Risk Engineering Bootcamp",
            "Partner Enablement",
            12,
            24000.0,
            "Quote Submitted",
            21800.0,
            "Includes NUS-ISS lab sandbox + 70% SSG absentee payroll advisory.",
            now,
        ),
        (
            "Merlion HealthTech",
            "201812440K",
            "SkillsPassport OpenCerts Verification API Onboarding",
            "Supplier Integration",
            1,
            15000.0,
            "Open RFQ",
            0.0,
            "",
            now,
        ),
    ]
    conn.executemany(
        """
        INSERT INTO vendor_rfqs (
            partner_org, partner_uen, title, category, seats_or_units,
            budget_sgd, status, vendor_quote_sgd, vendor_notes, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rfqs,
    )

    # Seed candidate application so Partner Portal already shows an incoming Singpass MyInfo applicant
    conn.execute(
        """
        INSERT INTO applications (user_id, job_id, match_score, status, consent_shared, applied_at)
        VALUES ('sg-hanita', 5, 89, 'Submitted via Singpass MyInfo', 1, ?)
        """,
        (now,),
    )

    # Seed alert rules & initial notifications
    conn.execute(
        """
        INSERT INTO alert_rules (user_id, keyword, min_score, channel, active, created_at)
        VALUES ('sg-hanita', 'DevOps', 80, 'Real-Time SSE + Singpass Inbox', 1, ?)
        """,
        (now,),
    )
    conn.execute(
        """
        INSERT INTO alert_rules (user_id, keyword, min_score, channel, active, created_at)
        VALUES ('sg-aisyah', 'Analytics', 75, 'Real-Time SSE + Singpass Inbox', 1, ?)
        """,
        (now,),
    )
    notifications = [
        (
            "sg-hanita",
            "1-Skill-Away Unlock: Senior Platform & DevOps Engineer",
            "Adding Terraform via NUS-ISS ($0 net cash with SkillsFuture Credit) boosts your match from 82% to 95%.",
            "unlock",
            82,
            now,
        ),
        (
            "sg-aisyah",
            "$4,000 Level-Up Credit Ready for Power BI Unlock",
            "Merlion HealthTech AI Product & Data Analytics Lead is 1 skill away. Net out-of-pocket: $0 SGD.",
            "unlock",
            83,
            now,
        ),
        (
            "sg-arun-partner",
            "New Singpass-Verified Candidate Application (89% Match)",
            "SC Candidate (S****821E) applied to Full-Stack Python & Smart Nation Engineer via MyInfo.",
            "partner",
            89,
            now,
        ),
        (
            "sg-adam-vendor",
            "New Corporate Training RFQ from CloudSG Pte Ltd",
            "18-seat Terraform & AKS Cohort RFQ ($28,500 SGD budget) awaits supplier quote.",
            "vendor",
            0,
            now,
        ),
    ]
    conn.executemany(
        """
        INSERT INTO notifications (user_id, title, body, category, match_score, is_read, created_at)
        VALUES (?, ?, ?, ?, ?, 0, ?)
        """,
        notifications,
    )

    _append_audit(
        conn,
        "system",
        "SkillPulse Platform",
        "SYSTEM_INIT",
        "Initialized Singpass-Only Auth, Real-Time SSE Event Bus, Vendor/Partner Portal & PDPA SHA-256 Audit Ledger.",
    )


def _row_to_user(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["skills"] = json.loads(d.pop("skills_json") or "[]")
    d["opencerts"] = json.loads(d.pop("opencerts_json") or "[]")
    d["singpass_verified"] = bool(d["singpass_verified"])
    return d


def _row_to_job(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["required_skills"] = json.loads(d.pop("required_skills_json") or "[]")
    d["sc_pr_preferred"] = bool(d["sc_pr_preferred"])
    return d


def _row_to_course(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["skills_covered"] = json.loads(d.pop("skills_covered_json") or "[]")
    d["levelup_eligible"] = bool(d["levelup_eligible"])
    d["wsg_ccp"] = bool(d["wsg_ccp"])
    return d


def list_personas(db_path: Path | None = None) -> list[dict[str, Any]]:
    with get_conn(db_path) as conn:
        rows = conn.execute("SELECT * FROM users ORDER BY id ASC").fetchall()
        out = []
        for r in rows:
            u = _row_to_user(r)
            out.append(
                {
                    "id": u["id"],
                    "full_name": u["full_name"],
                    "masked_nric": u["masked_nric"],
                    "role": u["role"],
                    "residency": u["residency"],
                    "age": u["age"],
                    "headline": u["headline"],
                    "skillsfuture_credit_sgd": u["skillsfuture_credit_sgd"],
                    "levelup_credit_sgd": u["levelup_credit_sgd"],
                    "org_name": u["org_name"],
                    "org_uen": u["org_uen"],
                }
            )
        return out


def get_user(user_id: str, db_path: Path | None = None) -> dict[str, Any] | None:
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return _row_to_user(row) if row else None


def create_singpass_session(
    user_id: str,
    auth_method: str = "singpass_qr_sandbox",
    db_path: Path | None = None,
) -> tuple[str, dict[str, Any]] | None:
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not row:
            return None
        user = _row_to_user(row)
        token = secrets.token_urlsafe(32)
        conn.execute(
            "INSERT INTO sessions (token, user_id, auth_method, created_at) VALUES (?, ?, ?, ?)",
            (token, user_id, auth_method, _utc_now()),
        )
        _append_audit(
            conn,
            user["id"],
            f"{user['full_name']} ({user['masked_nric']})",
            "SINGPASS_LOGIN",
            f"Authenticated via Singpass ({auth_method}) with MyInfo consent (Role: {user['role']}, Residency: {user['residency']}).",
        )
        return token, user


def get_user_by_token(token: str | None, db_path: Path | None = None) -> dict[str, Any] | None:
    if not token:
        return None
    with get_conn(db_path) as conn:
        row = conn.execute(
            """
            SELECT u.* FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token = ?
            """,
            (token,),
        ).fetchone()
        return _row_to_user(row) if row else None


def revoke_session(token: str | None, db_path: Path | None = None) -> None:
    if not token:
        return
    with get_conn(db_path) as conn:
        row = conn.execute(
            """
            SELECT u.id, u.full_name, u.masked_nric
            FROM sessions s JOIN users u ON u.id = s.user_id
            WHERE s.token = ?
            """,
            (token,),
        ).fetchone()
        if row:
            _append_audit(
                conn,
                row["id"],
                f"{row['full_name']} ({row['masked_nric']})",
                "SINGPASS_LOGOUT",
                "Revoked Singpass session token.",
            )
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))


def update_user_profile(
    user_id: str, updates: dict[str, Any], db_path: Path | None = None
) -> dict[str, Any] | None:
    with get_conn(db_path) as conn:
        existing = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not existing:
            return None
        user = _row_to_user(existing)
        fields: dict[str, Any] = {}
        if "theme" in updates and updates["theme"] in {"dark", "light", "system"}:
            fields["theme"] = updates["theme"]
        if "target_salary_sgd" in updates:
            fields["target_salary_sgd"] = max(2500, min(35000, int(updates["target_salary_sgd"])))
        if "preferred_work_mode" in updates and updates["preferred_work_mode"] in {
            "Hybrid",
            "Remote",
            "On-site",
        }:
            fields["preferred_work_mode"] = updates["preferred_work_mode"]
        if "district" in updates:
            fields["district"] = str(updates["district"])[:80]
        if "skills" in updates and isinstance(updates["skills"], list):
            cleaned = []
            seen = set()
            for item in updates["skills"]:
                name = str(item.get("name", "")).strip()
                if not name or name.lower() in seen:
                    continue
                seen.add(name.lower())
                tier = item.get("tier", "claimed")
                if tier not in {"verified", "evidenced", "claimed"}:
                    tier = "claimed"
                cat = item.get("category", "core")
                cleaned.append({"name": name, "tier": tier, "category": cat})
            fields["skills_json"] = json.dumps(cleaned)

        if fields:
            clause = ", ".join(f"{k} = ?" for k in fields)
            conn.execute(
                f"UPDATE users SET {clause} WHERE id = ?",
                [*fields.values(), user_id],
            )
            if "skills_json" in fields:
                _append_audit(
                    conn,
                    user["id"],
                    f"{user['full_name']} ({user['masked_nric']})",
                    "SKILLS_UPDATED",
                    f"Updated Singpass SkillsPassport ({len(json.loads(fields['skills_json']))} skills).",
                )
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return _row_to_user(row)


def save_user_resume(
    user_id: str,
    filename: str,
    extracted_skills: list[dict[str, str]],
    pii_redacted_count: int = 0,
    db_path: Path | None = None,
) -> dict[str, Any] | None:
    """Persist resume upload metadata, merge newly extracted skills, and log PDPA audit."""
    with get_conn(db_path) as conn:
        existing = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not existing:
            return None
        user = _row_to_user(existing)
        current_skills = list(user["skills"])
        seen = {s["name"].strip().lower() for s in current_skills}
        added = 0
        for sk in extracted_skills:
            key = sk["name"].strip().lower()
            if key and key not in seen:
                seen.add(key)
                current_skills.append(
                    {
                        "name": sk["name"].strip(),
                        "tier": sk.get("tier", "evidenced"),
                        "category": sk.get("category", "core"),
                    }
                )
                added += 1

        now = _utc_now()
        conn.execute(
            """
            UPDATE users
            SET skills_json = ?, resume_filename = ?, resume_uploaded_at = ?
            WHERE id = ?
            """,
            (json.dumps(current_skills), filename[:120], now, user_id),
        )
        _append_audit(
            conn,
            user["id"],
            f"{user['full_name']} ({user['masked_nric']})",
            "RESUME_UPLOADED",
            f"Scanned resume '{filename}' (+{added} new skills merged; {pii_redacted_count} PII item(s) masked for PDPA).",
        )
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return _row_to_user(row)


def list_jobs(db_path: Path | None = None) -> list[dict[str, Any]]:
    with get_conn(db_path) as conn:
        rows = conn.execute("SELECT * FROM jobs ORDER BY id DESC").fetchall()
        return [_row_to_job(r) for r in rows]


def create_job(
    user: dict[str, Any], data: dict[str, Any], db_path: Path | None = None
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    title = str(data.get("title", "")).strip()
    if not title:
        raise ValueError("Job title is required")
    company = str(data.get("company") or user.get("org_name") or "CloudSG Pte Ltd").strip()
    uen = str(data.get("company_uen") or user.get("org_uen") or "201934512M").strip()
    sector = str(data.get("sector") or "Cloud & AI").strip()
    district = str(data.get("district") or "Marina Bay / CBD").strip()
    work_mode = str(data.get("work_mode") or "Hybrid")
    if work_mode not in {"Hybrid", "Remote", "On-site"}:
        work_mode = "Hybrid"
    sal_min = max(2500, int(data.get("salary_min_sgd", 7500)))
    sal_max = max(sal_min, int(data.get("salary_max_sgd", sal_min + 2500)))
    summary = str(data.get("summary") or "Singpass-verified Singapore partner hiring role.").strip()
    raw_skills = data.get("required_skills") or []
    if isinstance(raw_skills, str):
        req_skills = [
            {"name": s.strip(), "weight": 1.6, "category": "core"}
            for s in raw_skills.split(",")
            if s.strip()
        ]
    else:
        req_skills = [
            {
                "name": str(s.get("name", "")).strip(),
                "weight": float(s.get("weight", 1.6)),
                "category": str(s.get("category", "core")),
            }
            for s in raw_skills
            if str(s.get("name", "")).strip()
        ]
    if not req_skills:
        req_skills = [{"name": "Python", "weight": 2.0, "category": "core"}]

    mcf_id = f"MCF-2026-{secrets.randbelow(8999999) + 1000000}"
    now = _utc_now()
    dispatched: list[dict[str, Any]] = []

    with get_conn(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO jobs (
                title, company, company_uen, sector, district, work_mode,
                salary_min_sgd, salary_max_sgd, sc_pr_preferred, mcf_job_id,
                summary, required_skills_json, posted_at, posted_by_user_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?)
            """,
            (
                title,
                company,
                uen,
                sector,
                district,
                work_mode,
                sal_min,
                sal_max,
                mcf_id,
                summary,
                json.dumps(req_skills),
                now,
                user["id"],
            ),
        )
        new_job = _row_to_job(
            conn.execute("SELECT * FROM jobs WHERE id = ?", (cur.lastrowid,)).fetchone()
        )
        _append_audit(
            conn,
            user["id"],
            f"{user['full_name']} ({user['masked_nric']})",
            "PARTNER_JOB_PUBLISHED",
            f"Partner {company} (UEN {uen}) published '{title}' ({mcf_id}).",
        )

        import matcher

        all_courses = [_row_to_course(r) for r in conn.execute("SELECT * FROM courses").fetchall()]
        rules = conn.execute("SELECT * FROM alert_rules WHERE active = 1").fetchall()
        for rule in rules:
            u_row = conn.execute("SELECT * FROM users WHERE id = ?", (rule["user_id"],)).fetchone()
            if not u_row:
                continue
            cand = _row_to_user(u_row)
            ev = matcher.evaluate_job_match(new_job, cand, all_courses)
            kw = rule["keyword"].lower()
            hay = f"{title} {sector} " + " ".join(s["name"] for s in req_skills)
            if ev["match_score"] >= rule["min_score"] and (not kw or kw in hay.lower()):
                n_title = f"Live Match Alert ({ev['match_score']}%): {title}"
                n_body = f"{company} ({district}) matched your '{rule['keyword']}' rule."
                conn.execute(
                    """
                    INSERT INTO notifications (user_id, title, body, category, match_score, is_read, created_at)
                    VALUES (?, ?, ?, 'match', ?, 0, ?)
                    """,
                    (cand["id"], n_title, n_body, ev["match_score"], now),
                )
                dispatched.append({"user_id": cand["id"], "score": ev["match_score"], "title": n_title})
        return new_job, dispatched


def list_courses(db_path: Path | None = None) -> list[dict[str, Any]]:
    with get_conn(db_path) as conn:
        rows = conn.execute("SELECT * FROM courses ORDER BY id DESC").fetchall()
        return [_row_to_course(r) for r in rows]


def create_vendor_course(
    user: dict[str, Any], data: dict[str, Any], db_path: Path | None = None
) -> dict[str, Any]:
    title = str(data.get("title", "")).strip()
    if not title:
        raise ValueError("Course title is required")
    provider = str(data.get("provider") or user.get("org_name") or "NUS-ISS").strip()
    provider_uen = str(data.get("provider_uen") or user.get("org_uen") or "200604346E").strip()
    duration = str(data.get("duration") or "3 Days • Hybrid").strip()
    full_fee = max(100.0, float(data.get("full_fee_sgd", 2200)))
    seats_total = max(5, min(200, int(data.get("seats_total", 25))))
    next_intake = str(data.get("next_intake") or "Next Month • Hybrid").strip()
    levelup = 1 if data.get("levelup_eligible", True) else 0
    wsg_ccp = 1 if data.get("wsg_ccp", False) else 0
    raw_skills = data.get("skills_covered") or []
    if isinstance(raw_skills, str):
        skills_cov = [s.strip() for s in raw_skills.split(",") if s.strip()]
    else:
        skills_cov = [str(s).strip() for s in raw_skills if str(s).strip()]
    if not skills_cov:
        skills_cov = ["Python"]
    code = f"TGS-2026{secrets.randbelow(89999) + 10000}"

    with get_conn(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO courses (
                code, title, provider, provider_uen, duration, full_fee_sgd,
                seats_total, seats_filled, next_intake, levelup_eligible, wsg_ccp,
                skills_covered_json, url
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, 'https://www.myskillsfuture.gov.sg/')
            """,
            (
                code,
                title,
                provider,
                provider_uen,
                duration,
                full_fee,
                seats_total,
                next_intake,
                levelup,
                wsg_ccp,
                json.dumps(skills_cov),
            ),
        )
        row = conn.execute("SELECT * FROM courses WHERE id = ?", (cur.lastrowid,)).fetchone()
        _append_audit(
            conn,
            user["id"],
            f"{user['full_name']} ({user['masked_nric']})",
            "VENDOR_COURSE_PUBLISHED",
            f"Vendor {provider} published SSG course '{title}' ({code}, ${full_fee:.0f} SGD, {seats_total} seats).",
        )
        return _row_to_course(row)


def reserve_course_seat(
    user: dict[str, Any], course_id: int, db_path: Path | None = None
) -> dict[str, Any]:
    import matcher

    with get_conn(db_path) as conn:
        c_row = conn.execute("SELECT * FROM courses WHERE id = ?", (course_id,)).fetchone()
        if not c_row:
            raise ValueError("Course not found")
        course = _row_to_course(c_row)
        subsidy = matcher.compute_course_subsidy(course, user)
        now = _utc_now()
        cur = conn.execute(
            """
            INSERT INTO vendor_enrollments (
                course_id, user_id, learner_name, masked_nric, net_payable_sgd,
                subsidy_scheme, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, 'Pending Vendor Approval', ?)
            """,
            (
                course_id,
                user["id"],
                user["full_name"],
                user["masked_nric"],
                subsidy["net_out_of_pocket_sgd"],
                subsidy["scheme_label"],
                now,
            ),
        )
        conn.execute(
            """
            INSERT INTO notifications (user_id, title, body, category, match_score, is_read, created_at)
            VALUES ('sg-adam-vendor', ?, ?, 'vendor', 0, 0, ?)
            """,
            (
                f"New Seat Reservation: {course['title']}",
                f"{user['full_name']} ({user['masked_nric']}) reserved a SkillsFuture seat (Net: ${subsidy['net_out_of_pocket_sgd']:.0f} SGD).",
                now,
            ),
        )
        _append_audit(
            conn,
            user["id"],
            f"{user['full_name']} ({user['masked_nric']})",
            "COURSE_SEAT_RESERVED",
            f"Reserved seat for '{course['title']}' ({course['code']}) via Singpass MyInfo.",
        )
        row = conn.execute(
            """
            SELECT e.*, c.title AS course_title, c.code AS course_code, c.provider
            FROM vendor_enrollments e JOIN courses c ON c.id = e.course_id
            WHERE e.id = ?
            """,
            (cur.lastrowid,),
        ).fetchone()
        return dict(row)


def list_vendor_enrollments(db_path: Path | None = None) -> list[dict[str, Any]]:
    with get_conn(db_path) as conn:
        rows = conn.execute(
            """
            SELECT e.*, c.title AS course_title, c.code AS course_code, c.provider
            FROM vendor_enrollments e JOIN courses c ON c.id = e.course_id
            ORDER BY e.id DESC
            """
        ).fetchall()
        return [dict(r) for r in rows]


def update_enrollment_status(
    user: dict[str, Any], enrollment_id: int, status: str, db_path: Path | None = None
) -> dict[str, Any] | None:
    if status not in {"Confirmed Seat", "Waitlisted", "Pending Vendor Approval"}:
        raise ValueError("Invalid enrollment status")
    with get_conn(db_path) as conn:
        existing = conn.execute(
            """
            SELECT e.*, c.title AS course_title, c.code AS course_code, c.provider
            FROM vendor_enrollments e JOIN courses c ON c.id = e.course_id
            WHERE e.id = ?
            """,
            (enrollment_id,),
        ).fetchone()
        if not existing:
            return None
        prev_status = existing["status"]
        conn.execute(
            "UPDATE vendor_enrollments SET status = ? WHERE id = ?",
            (status, enrollment_id),
        )
        if status == "Confirmed Seat" and prev_status != "Confirmed Seat":
            conn.execute(
                "UPDATE courses SET seats_filled = MIN(seats_total, seats_filled + 1) WHERE id = ?",
                (existing["course_id"],),
            )
            conn.execute(
                """
                INSERT INTO notifications (user_id, title, body, category, match_score, is_read, created_at)
                VALUES (?, ?, ?, 'vendor', 0, 0, ?)
                """,
                (
                    existing["user_id"],
                    f"Seat Confirmed by {existing['provider']}!",
                    f"Your enrollment for {existing['course_title']} ({existing['course_code']}) is confirmed.",
                    _utc_now(),
                ),
            )
        _append_audit(
            conn,
            user["id"],
            f"{user['full_name']} ({user['masked_nric']})",
            "VENDOR_ENROLLMENT_UPDATED",
            f"Marked enrollment #{enrollment_id} ({existing['masked_nric']}) as '{status}'.",
        )
        row = conn.execute(
            """
            SELECT e.*, c.title AS course_title, c.code AS course_code, c.provider
            FROM vendor_enrollments e JOIN courses c ON c.id = e.course_id
            WHERE e.id = ?
            """,
            (enrollment_id,),
        ).fetchone()
        return dict(row)


def list_vendor_rfqs(db_path: Path | None = None) -> list[dict[str, Any]]:
    with get_conn(db_path) as conn:
        rows = conn.execute("SELECT * FROM vendor_rfqs ORDER BY id DESC").fetchall()
        return [dict(r) for r in rows]


def create_vendor_rfq(
    user: dict[str, Any], data: dict[str, Any], db_path: Path | None = None
) -> dict[str, Any]:
    title = str(data.get("title", "")).strip()
    if not title:
        raise ValueError("RFQ title is required")
    partner_org = str(data.get("partner_org") or user.get("org_name") or "CloudSG Pte Ltd").strip()
    partner_uen = str(data.get("partner_uen") or user.get("org_uen") or "201934512M").strip()
    category = str(data.get("category") or "Training Supply").strip()
    seats = max(1, int(data.get("seats_or_units", 15)))
    budget = max(500.0, float(data.get("budget_sgd", 15000)))
    now = _utc_now()
    with get_conn(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO vendor_rfqs (
                partner_org, partner_uen, title, category, seats_or_units,
                budget_sgd, status, vendor_quote_sgd, vendor_notes, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, 'Open RFQ', 0, '', ?)
            """,
            (partner_org, partner_uen, title, category, seats, budget, now),
        )
        _append_audit(
            conn,
            user["id"],
            f"{user['full_name']} ({user['masked_nric']})",
            "PARTNER_RFQ_CREATED",
            f"Created supplier RFQ '{title}' (${budget:,.0f} SGD, {seats} units) for {partner_org}.",
        )
        row = conn.execute("SELECT * FROM vendor_rfqs WHERE id = ?", (cur.lastrowid,)).fetchone()
        return dict(row)


def submit_rfq_quote(
    user: dict[str, Any], rfq_id: int, data: dict[str, Any], db_path: Path | None = None
) -> dict[str, Any] | None:
    quote = max(100.0, float(data.get("vendor_quote_sgd", 10000)))
    notes = str(data.get("vendor_notes") or "Includes SSG grant filing & OpenCerts issuance.").strip()
    with get_conn(db_path) as conn:
        existing = conn.execute("SELECT * FROM vendor_rfqs WHERE id = ?", (rfq_id,)).fetchone()
        if not existing:
            return None
        conn.execute(
            """
            UPDATE vendor_rfqs
            SET status = 'Quote Submitted', vendor_quote_sgd = ?, vendor_notes = ?
            WHERE id = ?
            """,
            (quote, notes, rfq_id),
        )
        conn.execute(
            """
            INSERT INTO notifications (user_id, title, body, category, match_score, is_read, created_at)
            VALUES ('sg-arun-partner', ?, ?, 'vendor', 0, 0, ?)
            """,
            (
                f"Supplier Quote Received: ${quote:,.0f} SGD",
                f"{user.get('org_name') or user['full_name']} quoted on '{existing['title']}'.",
                _utc_now(),
            ),
        )
        _append_audit(
            conn,
            user["id"],
            f"{user['full_name']} ({user['masked_nric']})",
            "VENDOR_QUOTE_DISPATCHED",
            f"Submitted ${quote:,.0f} SGD quote on RFQ #{rfq_id} ('{existing['title']}').",
        )
        row = conn.execute("SELECT * FROM vendor_rfqs WHERE id = ?", (rfq_id,)).fetchone()
        return dict(row)


def apply_to_job(
    user: dict[str, Any], job_id: int, match_score: int, db_path: Path | None = None
) -> dict[str, Any]:
    with get_conn(db_path) as conn:
        job_row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if not job_row:
            raise ValueError("Job not found")
        now = _utc_now()
        conn.execute(
            """
            INSERT OR REPLACE INTO applications (
                user_id, job_id, match_score, status, consent_shared, applied_at
            ) VALUES (?, ?, ?, 'Submitted via Singpass MyInfo', 1, ?)
            """,
            (user["id"], job_id, match_score, now),
        )
        conn.execute(
            """
            INSERT INTO notifications (user_id, title, body, category, match_score, is_read, created_at)
            VALUES ('sg-arun-partner', ?, ?, 'partner', ?, 0, ?)
            """,
            (
                f"New MyInfo Applicant ({match_score}%): {job_row['title']}",
                f"{user['residency']} Verified Candidate ({user['masked_nric']}) applied with 1-Click Singpass MyInfo.",
                match_score,
                now,
            ),
        )
        _append_audit(
            conn,
            user["id"],
            f"{user['full_name']} ({user['masked_nric']})",
            "ONE_CLICK_APPLY",
            f"Shared Singpass MyInfo verified profile for '{job_row['title']}' at {job_row['company']} ({match_score}% match).",
        )
        row = conn.execute(
            """
            SELECT a.*, j.title AS job_title, j.company, j.district, j.salary_min_sgd, j.salary_max_sgd
            FROM applications a JOIN jobs j ON j.id = a.job_id
            WHERE a.user_id = ? AND a.job_id = ?
            """,
            (user["id"], job_id),
        ).fetchone()
        return dict(row)


def list_applications(user_id: str, db_path: Path | None = None) -> list[dict[str, Any]]:
    with get_conn(db_path) as conn:
        rows = conn.execute(
            """
            SELECT a.*, j.title AS job_title, j.company, j.district, j.salary_min_sgd, j.salary_max_sgd
            FROM applications a JOIN jobs j ON j.id = a.job_id
            WHERE a.user_id = ?
            ORDER BY a.applied_at DESC
            """,
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def list_partner_applications(db_path: Path | None = None) -> list[dict[str, Any]]:
    """Applications visible in the Hiring Partner Portal with masked PDPA identifiers."""
    with get_conn(db_path) as conn:
        rows = conn.execute(
            """
            SELECT a.id, a.job_id, a.match_score, a.status, a.applied_at,
                   u.masked_nric, u.residency, u.headline, u.user_id_alias,
                   j.title AS job_title, j.company
            FROM (
                SELECT id, id AS user_id_alias, masked_nric, residency, headline FROM users
            ) u
            JOIN applications a ON a.user_id = u.id
            JOIN jobs j ON j.id = a.job_id
            ORDER BY a.applied_at DESC
            """
        ).fetchall()
        return [dict(r) for r in rows]


def update_application_status(
    user: dict[str, Any], app_id: int, status: str, db_path: Path | None = None
) -> dict[str, Any] | None:
    if status not in {"Shortlisted for Interview", "Submitted via Singpass MyInfo", "Offer Extended"}:
        raise ValueError("Invalid application status")
    with get_conn(db_path) as conn:
        existing = conn.execute(
            """
            SELECT a.*, j.title AS job_title, j.company
            FROM applications a JOIN jobs j ON j.id = a.job_id
            WHERE a.id = ?
            """,
            (app_id,),
        ).fetchone()
        if not existing:
            return None
        conn.execute("UPDATE applications SET status = ? WHERE id = ?", (status, app_id))
        conn.execute(
            """
            INSERT INTO notifications (user_id, title, body, category, match_score, is_read, created_at)
            VALUES (?, ?, ?, 'partner', ?, 0, ?)
            """,
            (
                existing["user_id"],
                f"Application Update: {status}",
                f"{existing['company']} updated your application for {existing['job_title']}.",
                existing["match_score"],
                _utc_now(),
            ),
        )
        _append_audit(
            conn,
            user["id"],
            f"{user['full_name']} ({user['masked_nric']})",
            "PARTNER_APPLICATION_UPDATED",
            f"Partner updated application #{app_id} ('{existing['job_title']}') to '{status}'.",
        )
        return dict(conn.execute("SELECT * FROM applications WHERE id = ?", (app_id,)).fetchone())


def list_alert_rules(user_id: str, db_path: Path | None = None) -> list[dict[str, Any]]:
    with get_conn(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM alert_rules WHERE user_id = ? ORDER BY id DESC", (user_id,)
        ).fetchall()
        return [dict(r) for r in rows]


def create_alert_rule(
    user: dict[str, Any], data: dict[str, Any], db_path: Path | None = None
) -> dict[str, Any]:
    keyword = str(data.get("keyword", "")).strip() or "Python"
    min_score = max(50, min(100, int(data.get("min_score", 80))))
    channel = str(data.get("channel") or "Real-Time SSE + Singpass Inbox")
    with get_conn(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO alert_rules (user_id, keyword, min_score, channel, active, created_at)
            VALUES (?, ?, ?, ?, 1, ?)
            """,
            (user["id"], keyword, min_score, channel, _utc_now()),
        )
        row = conn.execute("SELECT * FROM alert_rules WHERE id = ?", (cur.lastrowid,)).fetchone()
        return dict(row)


def delete_alert_rule(user_id: str, rule_id: int, db_path: Path | None = None) -> bool:
    with get_conn(db_path) as conn:
        cur = conn.execute(
            "DELETE FROM alert_rules WHERE id = ? AND user_id = ?", (rule_id, user_id)
        )
        return cur.rowcount > 0


def list_notifications(user_id: str, db_path: Path | None = None) -> list[dict[str, Any]]:
    with get_conn(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM notifications WHERE user_id = ? ORDER BY id DESC LIMIT 25",
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def mark_notifications_read(user_id: str, db_path: Path | None = None) -> None:
    with get_conn(db_path) as conn:
        conn.execute("UPDATE notifications SET is_read = 1 WHERE user_id = ?", (user_id,))


def list_audit_logs(limit: int = 30, db_path: Path | None = None) -> dict[str, Any]:
    with get_conn(db_path) as conn:
        rows = conn.execute("SELECT * FROM audit_logs ORDER BY id ASC").fetchall()
        valid = True
        expected_prev = "0" * 64
        for r in rows:
            canonical = f"{r['prev_hash']}|{r['actor_id']}|{r['action']}|{r['detail']}|{r['created_at']}"
            recomputed = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            if r["prev_hash"] != expected_prev or r["entry_hash"] != recomputed:
                valid = False
                break
            expected_prev = r["entry_hash"]

        latest = [dict(r) for r in reversed(rows[-limit:])]
        return {
            "chain_verified": valid,
            "total_entries": len(rows),
            "entries": latest,
        }


def list_employer_candidates(db_path: Path | None = None) -> list[dict[str, Any]]:
    with get_conn(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM users WHERE role = 'candidate' ORDER BY id ASC"
        ).fetchall()
        out = []
        for idx, r in enumerate(rows, start=1):
            u = _row_to_user(r)
            out.append(
                {
                    "blind_id": f"SG-CAND-{100 + idx}",
                    "residency": u["residency"],
                    "singpass_verified": u["singpass_verified"],
                    "headline": u["headline"],
                    "district": u["district"],
                    "preferred_work_mode": u["preferred_work_mode"],
                    "target_salary_sgd": u["target_salary_sgd"],
                    "skills": u["skills"],
                    "opencerts_count": len(u["opencerts"]),
                }
            )
        return out


def get_live_metrics(db_path: Path | None = None) -> dict[str, Any]:
    with get_conn(db_path) as conn:
        jobs_cnt = conn.execute("SELECT COUNT(*) AS c FROM jobs").fetchone()["c"]
        courses_cnt = conn.execute("SELECT COUNT(*) AS c FROM courses").fetchone()["c"]
        apps_cnt = conn.execute("SELECT COUNT(*) AS c FROM applications").fetchone()["c"]
        enroll_cnt = conn.execute("SELECT COUNT(*) AS c FROM vendor_enrollments").fetchone()["c"]
        rfqs_open = conn.execute(
            "SELECT COUNT(*) AS c FROM vendor_rfqs WHERE status = 'Open RFQ'"
        ).fetchone()["c"]
        rfq_value = conn.execute(
            "SELECT COALESCE(SUM(budget_sgd), 0) AS s FROM vendor_rfqs"
        ).fetchone()["s"]
        audit_cnt = conn.execute("SELECT COUNT(*) AS c FROM audit_logs").fetchone()["c"]
        return {
            "active_jobs": jobs_cnt,
            "ssg_courses": courses_cnt,
            "myinfo_applications": apps_cnt,
            "vendor_enrollments": enroll_cnt,
            "open_rfqs": rfqs_open,
            "rfq_pipeline_sgd": round(float(rfq_value), 2),
            "audit_events": audit_cnt,
        }
