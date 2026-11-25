"""Unit & HTTP Integration Tests for SkillPulse Singpass (Python)."""

from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

os.environ["SKILLPULSE_QUIET"] = "1"

import app as sp_app
import database as db
import matcher
import qr_generator as qr
from event_bus import EventBus


class TestQRCodeGenerator(unittest.TestCase):
    def test_qr_roundtrip_multiple_versions(self) -> None:
        urls = [
            "https://sg.app",
            "http://192.168.1.42:8080",
            "https://hanitaabhamid.github.io/skillpulse-singpass/",
            "https://hanitaabhamid.github.io/skillpulse-singpass/?source=qr&device=ipad&mode=singpass-oidc-sandbox&v=2026",
        ]
        for url in urls:
            mat = qr.generate_qr_matrix(url)
            decoded = qr.verify_qr_matrix_decode(mat)
            self.assertEqual(decoded, url)

    def test_qr_svg_and_png_outputs(self) -> None:
        url = "https://hanitaabhamid.github.io/skillpulse-singpass/"
        svg = qr.render_qr_svg(url, caption="Scan SkillPulse")
        self.assertIn("<svg", svg)
        self.assertIn("Scan SkillPulse", svg)

        png = qr.render_qr_png_bytes(url, scale=6)
        self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertGreater(len(png), 500)


class TestMatcherAndSubsidies(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test.db"
        db.init_db(self.db_path, seed=True)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_mces_levelup_subsidy_zero_cash(self) -> None:
        aisyah = db.get_user("sg-aisyah", self.db_path)
        courses = db.list_courses(self.db_path)
        assert aisyah is not None
        pbi = next(c for c in courses if "Power BI" in c["title"])
        sub = matcher.compute_course_subsidy(pbi, aisyah)
        self.assertEqual(sub["ssg_subsidy_pct"], 90)
        self.assertEqual(sub["net_out_of_pocket_sgd"], 0.0)

    def test_one_skill_away_detection(self) -> None:
        hanita = db.get_user("sg-hanita", self.db_path)
        assert hanita is not None
        ranked = matcher.rank_jobs_for_user(
            db.list_jobs(self.db_path), hanita, db.list_courses(self.db_path)
        )
        devops = next(m for m in ranked if "DevOps" in m["job"]["title"])
        self.assertTrue(devops["is_one_skill_away"])
        self.assertEqual(devops["missing_skills"][0]["name"], "Terraform")
        self.assertGreaterEqual(len(devops["recommended_courses"]), 1)


class TestEventBus(unittest.TestCase):
    def test_pubsub_delivery(self) -> None:
        bus = EventBus()
        q = bus.subscribe()
        evt = bus.publish("TEST_EVENT", "Hello", "Detail", category="vendor")
        got = q.get(timeout=1.0)
        self.assertEqual(got["id"], evt["id"])
        self.assertEqual(got["title"], "Hello")
        bus.unsubscribe(q)
        self.assertEqual(bus.subscriber_count(), 0)


class TestHTTPServerAndPortals(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "api.db"
        self.server = sp_app.create_server(
            host="127.0.0.1", port=0, db_path=self.db_path, seed=True
        )
        self.port = self.server.server_address[1]
        self.base = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.tmp.cleanup()

    def _req(
        self,
        path: str,
        method: str = "GET",
        body: dict | None = None,
        token: str | None = None,
    ) -> tuple[int, bytes]:
        headers = {}
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = Request(f"{self.base}{path}", data=data, headers=headers, method=method)
        try:
            with urlopen(req, timeout=5) as resp:
                return resp.status, resp.read()
        except HTTPError as err:
            return err.code, err.read()

    def test_pwa_assets_and_qr_endpoints(self) -> None:
        for route in ("/", "/manifest.webmanifest", "/sw.js", "/static/styles.css", "/static/app.js", "/static/qr-client.js"):
            code, raw = self._req(route)
            self.assertEqual(code, 200, f"Failed on {route}")
            self.assertGreater(len(raw), 50)

        code, png = self._req("/api/qr.png?url=https://hanitaabhamid.github.io/skillpulse-singpass/")
        self.assertEqual(code, 200)
        self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))

        code, svg = self._req("/api/qr.svg?url=https://hanitaabhamid.github.io/skillpulse-singpass/")
        self.assertEqual(code, 200)
        self.assertIn(b"<svg", svg)

    def test_singpass_only_auth_and_vendor_partner_flows(self) -> None:
        # Protected route rejects unauthenticated requests
        code, _ = self._req("/api/matches")
        self.assertEqual(code, 401)

        # 1. Singpass login as SC Candidate (Hanita Binte Ab Hamid)
        code, raw = self._req(
            "/api/auth/singpass",
            method="POST",
            body={"persona_id": "sg-hanita", "method": "singpass_qr_sandbox"},
        )
        self.assertEqual(code, 200)
        ws = json.loads(raw)
        hanita_token = ws["token"]
        self.assertEqual(ws["user"]["full_name"], "Hanita Binte Ab Hamid")
        self.assertEqual(ws["user"]["masked_nric"], "S****821E")

        # 1b. SC Candidate uploads resume -> PDPA PII masked & Terraform extracted
        code, raw = self._req(
            "/api/resume/upload",
            method="POST",
            body={
                "filename": "Hanita_Resume.txt",
                "text": "Hanita NRIC S9123821E +65 9123 4567 hanita@test.sg. Skills: Python, Terraform, Power BI, Azure.",
            },
            token=hanita_token,
        )
        self.assertEqual(code, 200)
        scan_resp = json.loads(raw)
        self.assertEqual(scan_resp["scan"]["pii_redacted_count"], 3)
        extracted_names = {s["name"] for s in scan_resp["scan"]["extracted_skills"]}
        self.assertIn("Terraform", extracted_names)
        self.assertEqual(scan_resp["workspace"]["user"]["resume_filename"], "Hanita_Resume.txt")

        # 2. Candidate reserves a SkillsFuture seat -> hits Vendor Portal
        course_id = ws["courses"][0]["id"]
        code, raw = self._req(
            "/api/vendor/enroll",
            method="POST",
            body={"course_id": course_id},
            token=hanita_token,
        )
        self.assertEqual(code, 201)
        enrollment_id = json.loads(raw)["enrollment"]["id"]

        # 3. Sign in via Singpass as Training Vendor (Adam Leong Toong Chit) & confirm seat + quote RFQ
        code, raw = self._req(
            "/api/auth/singpass",
            method="POST",
            body={"persona_id": "sg-adam-vendor"},
        )
        self.assertEqual(code, 200)
        vendor_token = json.loads(raw)["token"]

        code, raw = self._req(
            f"/api/vendor/enrollments/{enrollment_id}/status",
            method="POST",
            body={"status": "Confirmed Seat"},
            token=vendor_token,
        )
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(raw)["enrollment"]["status"], "Confirmed Seat")

        # Create & quote supplier RFQ
        code, raw = self._req(
            "/api/vendor/rfqs",
            method="POST",
            body={"title": "AKS FinTech Cohort", "seats_or_units": 12, "budget_sgd": 20000},
            token=vendor_token,
        )
        self.assertEqual(code, 201)
        rfq_id = json.loads(raw)["rfq"]["id"]

        code, raw = self._req(
            f"/api/vendor/rfqs/{rfq_id}/quote",
            method="POST",
            body={"vendor_quote_sgd": 18500},
            token=vendor_token,
        )
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(raw)["rfq"]["status"], "Quote Submitted")

        # 4. Hiring Partner (Arun Karuppiah) publishes DevOps job -> triggers real-time alert for Hanita
        code, raw = self._req(
            "/api/auth/singpass",
            method="POST",
            body={"persona_id": "sg-arun-partner"},
        )
        self.assertEqual(code, 200)
        arun_token = json.loads(raw)["token"]

        code, raw = self._req(
            "/api/jobs",
            method="POST",
            body={
                "title": "Lead DevOps & Kubernetes Architect",
                "company": "CloudSG Pte Ltd",
                "salary_min_sgd": 9500,
                "salary_max_sgd": 13000,
                "required_skills": "Python, Kubernetes, Azure, Docker, CI/CD",
            },
            token=arun_token,
        )
        self.assertEqual(code, 201)
        self.assertGreaterEqual(json.loads(raw)["alerts_dispatched"], 1)

        # 5. Verify PDPA SHA-256 hash chain integrity across all events
        code, raw = self._req("/api/audit", token=arun_token)
        self.assertEqual(code, 200)
        audit = json.loads(raw)
        self.assertTrue(audit["chain_verified"])
        self.assertGreaterEqual(audit["total_entries"], 8)


if __name__ == "__main__":
    unittest.main()
