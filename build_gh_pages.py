"""Build the GitHub Pages interactive static PWA bundle (`docs/`) + scannable QR codes.

Run:
    python build_gh_pages.py --public-url https://hanitaabhamid.github.io/skillpulse-singpass/
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import tempfile
from pathlib import Path

import app as sp_app
import database as db
import qr_generator as qr

BASE_DIR = Path(__file__).resolve().parent
DOCS_DIR = BASE_DIR / "docs"
QR_DIR = BASE_DIR / "qr-codes"


def build_static_snapshot() -> dict:
    """Export a clean seeded snapshot directly from the Python SQLite database."""
    with tempfile.TemporaryDirectory() as tmp:
        tmp_db = Path(tmp) / "seed.db"
        db.init_db(db_path=tmp_db, seed=True)
        with db.get_conn(tmp_db) as conn:
            users = [db._row_to_user(r) for r in conn.execute("SELECT * FROM users ORDER BY id ASC").fetchall()]
            alert_rules = [dict(r) for r in conn.execute("SELECT * FROM alert_rules ORDER BY id DESC").fetchall()]
            notifications = [dict(r) for r in conn.execute("SELECT * FROM notifications ORDER BY id DESC").fetchall()]
        return {
            "users": users,
            "jobs": db.list_jobs(tmp_db),
            "courses": db.list_courses(tmp_db),
            "applications": db.list_partner_applications(tmp_db),
            "employer_candidates": db.list_employer_candidates(tmp_db),
            "vendor_enrollments": db.list_vendor_enrollments(tmp_db),
            "vendor_rfqs": db.list_vendor_rfqs(tmp_db),
            "alert_rules": alert_rules,
            "notifications": notifications,
            "audit": db.list_audit_logs(limit=25, db_path=tmp_db),
            "live_events": [
                {
                    "id": 1,
                    "type": "SYSTEM_READY",
                    "category": "system",
                    "title": "SkillPulse Singpass PWA Online",
                    "detail": "Real-time Event Engine, Singpass Sandbox, SkillsFuture $4,000 Level-Up & Vendor Portal ready.",
                    "actor": "SkillPulse SG",
                    "timestamp": "2026-11-25T02:00:00Z",
                }
            ],
        }


def build_all(public_url: str, port: int = 8080) -> dict[str, str]:
    snapshot = build_static_snapshot()

    # 1. Build docs/ for GitHub Pages
    if DOCS_DIR.exists():
        shutil.rmtree(DOCS_DIR)
    (DOCS_DIR / "static").mkdir(parents=True, exist_ok=True)

    for fname in ("styles.css", "app.js", "qr-client.js", "icon.svg", "manifest.webmanifest", "sw.js"):
        src = BASE_DIR / "static" / fname
        if fname in ("manifest.webmanifest", "sw.js"):
            shutil.copy2(src, DOCS_DIR / fname)
        shutil.copy2(src, DOCS_DIR / "static" / fname)

    template_html = (BASE_DIR / "templates" / "index.html").read_text(encoding="utf-8")
    inject_script = (
        "<script>window.__SKILLPULSE_STATIC_DATA__ = "
        + json.dumps(snapshot, ensure_ascii=False)
        + ";</script>"
    )
    rendered_html = template_html.replace("<!--STATIC_DATA_INJECT-->", inject_script)
    (DOCS_DIR / "index.html").write_text(rendered_html, encoding="utf-8")
    (DOCS_DIR / ".nojekyll").write_text("", encoding="utf-8")

    # 2. Generate scannable QR codes (PNG + SVG)
    public_png, public_svg = qr.save_qr_files(
        public_url,
        QR_DIR / "skillpulse-public-qr",
        caption="Scan to Open SkillPulse Singpass",
    )
    shutil.copy2(public_png, DOCS_DIR / "qr-code.png")
    shutil.copy2(public_svg, DOCS_DIR / "qr-code.svg")

    lan_ip = sp_app.detect_lan_ip()
    lan_url = f"http://{lan_ip}:{port}"
    lan_png, lan_svg = qr.save_qr_files(
        lan_url,
        QR_DIR / "skillpulse-local-lan-qr",
        caption=f"Local Wi-Fi: {lan_url}",
    )

    return {
        "public_url": public_url,
        "lan_url": lan_url,
        "public_qr_png": str(public_png),
        "public_qr_svg": str(public_svg),
        "lan_qr_png": str(lan_png),
        "lan_qr_svg": str(lan_svg),
        "docs_index": str(DOCS_DIR / "index.html"),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build GitHub Pages PWA bundle and QR codes.")
    parser.add_argument(
        "--public-url",
        default=os.environ.get(
            "SKILLPULSE_PUBLIC_URL",
            "https://hanitaabhamid.github.io/skillpulse-singpass/",
        ),
    )
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    out = build_all(args.public_url, port=args.port)
    print(json.dumps(out, indent=2))
