"""SkillPulse Singpass — Python Web Server, Singpass-Only Auth, Real-Time SSE Bus,
Vendor/Partner/Supplier Portal, and Live Scannable QR Code Endpoints.

Zero external dependencies! Runs directly on Python 3.9+ across Windows, macOS, Linux.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import mimetypes
import os
import queue
import re
import secrets
import socket
import sys
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlencode, urlparse

import database as db
import matcher
import qr_generator as qr
import resume_parser
from event_bus import EventBus

BASE_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"
PUBLIC_URL_DEFAULT = os.environ.get(
    "SKILLPULSE_PUBLIC_URL",
    "https://hanitaabhamid.github.io/skillpulse-singpass/",
)

mimetypes.add_type("application/manifest+json", ".webmanifest")
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("image/svg+xml", ".svg")


def detect_lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except OSError:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:
            return "127.0.0.1"


def build_live_singpass_authorize_url() -> dict[str, Any]:
    """Build real Singpass OIDC 2.0 + PKCE (S256) authorization URL when SINGPASS_MODE=live."""
    mode = os.environ.get("SINGPASS_MODE", "sandbox").lower()
    client_id = os.environ.get("SINGPASS_CLIENT_ID", "")
    redirect_uri = os.environ.get("SINGPASS_REDIRECT_URI", "")
    issuer = os.environ.get("SINGPASS_ISSUER", "https://stg-id.singpass.gov.sg")

    if mode != "live" or not client_id or not redirect_uri:
        return {
            "mode": "sandbox",
            "live_ready": False,
            "issuer": issuer,
            "authorize_url": None,
        }

    state = secrets.token_urlsafe(24)
    nonce = secrets.token_urlsafe(24)
    code_verifier = secrets.token_urlsafe(48)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(code_verifier.encode("ascii")).digest())
        .rstrip(b"=")
        .decode("ascii")
    )
    params = urlencode(
        {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "scope": "openid uinfin name",
            "state": state,
            "nonce": nonce,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
    )
    return {
        "mode": "live",
        "live_ready": True,
        "issuer": issuer,
        "authorize_url": f"{issuer.rstrip('/')}/auth?{params}",
    }


class SkillPulseHandler(BaseHTTPRequestHandler):
    server_version = "SkillPulseSingpass/2.0"
    db_path: Path | None = None
    event_bus: EventBus = EventBus()
    lan_ip: str = "127.0.0.1"
    listen_port: int = 8080

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        if os.environ.get("SKILLPULSE_QUIET") == "1":
            return
        sys.stdout.write(f"[SkillPulse] {self.address_string()} - {format % args}\n")

    # ---- Auth & response helpers ------------------------------------------

    def _get_session_token(self) -> str | None:
        auth = self.headers.get("Authorization", "")
        if auth.lower().startswith("bearer "):
            return auth[7:].strip()
        cookie_hdr = self.headers.get("Cookie", "")
        if cookie_hdr:
            c = SimpleCookie()
            c.load(cookie_hdr)
            if "sp_session" in c:
                return c["sp_session"].value
        return None

    def _current_user(self) -> dict[str, Any] | None:
        return db.get_user_by_token(self._get_session_token(), db_path=self.db_path)

    def _require_user(self) -> dict[str, Any] | None:
        user = self._current_user()
        if not user:
            self._send_json(
                {"error": "Singpass authentication required"}, HTTPStatus.UNAUTHORIZED
            )
            return None
        return user

    def _send_json(
        self,
        payload: Any,
        status: int = HTTPStatus.OK,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def _send_bytes(
        self,
        data: bytes,
        content_type: str,
        status: int = HTTPStatus.OK,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _send_file(self, file_path: Path, cache_header: str = "no-cache") -> None:
        if not file_path.exists() or not file_path.is_file():
            self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
            return
        ctype, _ = mimetypes.guess_type(str(file_path))
        if not ctype:
            ctype = "application/octet-stream"
        if ctype.startswith(("text/", "application/javascript", "application/json")):
            ctype = f"{ctype}; charset=utf-8"
        self._send_bytes(
            file_path.read_bytes(), ctype, extra_headers={"Cache-Control": cache_header}
        )

    def _read_json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            return {}
        if length > 2_000_000:
            raise ValueError("Payload too large")
        raw = self.rfile.read(length)
        parsed = json.loads(raw.decode("utf-8"))
        if not isinstance(parsed, dict):
            raise ValueError("JSON body must be an object")
        return parsed

    def _server_info(self) -> dict[str, Any]:
        return {
            "python_version": sys.version.split()[0],
            "local_url": f"http://localhost:{self.listen_port}",
            "lan_url": f"http://{self.lan_ip}:{self.listen_port}",
            "public_url": PUBLIC_URL_DEFAULT,
            "singpass": build_live_singpass_authorize_url(),
            "sse_clients": self.event_bus.subscriber_count(),
        }

    def _build_workspace_payload(self, user: dict[str, Any]) -> dict[str, Any]:
        jobs = db.list_jobs(self.db_path)
        courses = db.list_courses(self.db_path)
        ranked = matcher.rank_jobs_for_user(jobs, user, courses)
        courses_with_subsidy = [
            {**c, "subsidy": matcher.compute_course_subsidy(c, user)} for c in courses
        ]
        return {
            "authenticated": True,
            "user": user,
            "personas": db.list_personas(self.db_path),
            "matches": ranked,
            "courses": courses_with_subsidy,
            "applications": db.list_applications(user["id"], self.db_path),
            "partner_applications": db.list_partner_applications(self.db_path),
            "employer_candidates": db.list_employer_candidates(self.db_path),
            "vendor_enrollments": db.list_vendor_enrollments(self.db_path),
            "vendor_rfqs": db.list_vendor_rfqs(self.db_path),
            "alert_rules": db.list_alert_rules(user["id"], self.db_path),
            "notifications": db.list_notifications(user["id"], self.db_path),
            "audit": db.list_audit_logs(limit=25, db_path=self.db_path),
            "live_metrics": db.get_live_metrics(self.db_path),
            "live_events": self.event_bus.recent(limit=20),
            "server_info": self._server_info(),
        }

    # ---- HTTP Verbs -------------------------------------------------------

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        try:
            if path in ("/", "/index.html"):
                self._send_file(TEMPLATES_DIR / "index.html")
                return
            if path == "/sw.js":
                self._send_file(STATIC_DIR / "sw.js")
                return
            if path == "/manifest.webmanifest":
                self._send_file(STATIC_DIR / "manifest.webmanifest")
                return
            if path.startswith("/static/"):
                rel = unquote(path[len("/static/") :])
                candidate = (STATIC_DIR / rel).resolve()
                if not str(candidate).startswith(str(STATIC_DIR.resolve())):
                    self._send_json({"error": "Forbidden"}, HTTPStatus.FORBIDDEN)
                    return
                self._send_file(candidate)
                return

            if path == "/api/health":
                self._send_json(
                    {
                        "status": "ok",
                        "metrics": db.get_live_metrics(self.db_path),
                        **self._server_info(),
                    }
                )
                return

            # Public Singpass login metadata (personas + OIDC mode)
            if path == "/api/auth/config":
                user = self._current_user()
                self._send_json(
                    {
                        "authenticated": user is not None,
                        "personas": db.list_personas(self.db_path),
                        "server_info": self._server_info(),
                    }
                )
                return

            # Scannable QR code generator endpoints (SVG & PNG)
            if path == "/api/qr.svg":
                target = qs.get("url", [self._server_info()["lan_url"]])[0]
                caption = qs.get("caption", [None])[0]
                svg = qr.render_qr_svg(target, caption=caption)
                self._send_bytes(
                    svg.encode("utf-8"),
                    "image/svg+xml; charset=utf-8",
                    extra_headers={"Cache-Control": "no-store"},
                )
                return

            if path == "/api/qr.png":
                target = qs.get("url", [self._server_info()["lan_url"]])[0]
                png = qr.render_qr_png_bytes(target, scale=10, quiet_zone=4)
                self._send_bytes(
                    png,
                    "image/png",
                    extra_headers={
                        "Content-Disposition": 'inline; filename="skillpulse-singpass-qr.png"',
                        "Cache-Control": "no-store",
                    },
                )
                return

            # Real-time Server-Sent Events stream
            if path == "/api/events":
                self._handle_sse_stream()
                return

            if path == "/api/bootstrap":
                user = self._current_user()
                if not user:
                    self._send_json(
                        {
                            "authenticated": False,
                            "personas": db.list_personas(self.db_path),
                            "live_metrics": db.get_live_metrics(self.db_path),
                            "server_info": self._server_info(),
                        }
                    )
                    return
                self._send_json(self._build_workspace_payload(user))
                return

            if path == "/api/matches":
                user = self._require_user()
                if not user:
                    return
                min_score = int(qs.get("min_score", ["0"])[0])
                q_str = qs.get("q", [None])[0]
                mode = qs.get("work_mode", [None])[0]
                jobs = db.list_jobs(self.db_path)
                courses = db.list_courses(self.db_path)
                self._send_json(
                    matcher.rank_jobs_for_user(
                        jobs, user, courses, min_score=min_score, query=q_str, work_mode=mode
                    )
                )
                return

            if path == "/api/audit":
                user = self._require_user()
                if not user:
                    return
                self._send_json(db.list_audit_logs(limit=40, db_path=self.db_path))
                return

            self._send_json({"error": "Endpoint not found"}, HTTPStatus.NOT_FOUND)
        except Exception as exc:  # noqa: BLE001
            self._send_json({"error": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def _handle_sse_stream(self) -> None:
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.end_headers()

        q = self.event_bus.subscribe()
        try:
            hello = json.dumps(
                {
                    "type": "connected",
                    "clients": self.event_bus.subscriber_count(),
                    "metrics": db.get_live_metrics(self.db_path),
                }
            )
            self.wfile.write(f"event: connected\ndata: {hello}\n\n".encode("utf-8"))
            self.wfile.flush()

            while True:
                try:
                    evt = q.get(timeout=15.0)
                    payload = json.dumps(evt, ensure_ascii=False)
                    self.wfile.write(f"event: domain\ndata: {payload}\n\n".encode("utf-8"))
                    self.wfile.flush()
                except queue.Empty:
                    self.wfile.write(b": heartbeat\n\n")
                    self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            self.event_bus.unsubscribe(q)

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        try:
            body = self._read_json_body()

            # Singpass-Only Login endpoint
            if path == "/api/auth/singpass":
                persona_id = str(body.get("persona_id") or "sg-hanita")
                method = str(body.get("method") or "singpass_qr_sandbox")
                result = db.create_singpass_session(
                    persona_id, auth_method=method, db_path=self.db_path
                )
                if not result:
                    self._send_json({"error": "Unknown Singpass persona"}, HTTPStatus.BAD_REQUEST)
                    return
                token, user = result
                self.event_bus.publish(
                    "SINGPASS_LOGIN",
                    f"Singpass Sign-In: {user['full_name']}",
                    f"Verified {user['residency']} ({user['masked_nric']}) entered as {user['role'].title()}.",
                    category="auth",
                    actor=user["masked_nric"],
                )
                payload = self._build_workspace_payload(user)
                payload["token"] = token
                self._send_json(
                    payload,
                    HTTPStatus.OK,
                    extra_headers={
                        "Set-Cookie": f"sp_session={token}; Path=/; HttpOnly; SameSite=Lax"
                    },
                )
                return

            if path == "/api/auth/logout":
                db.revoke_session(self._get_session_token(), db_path=self.db_path)
                self._send_json(
                    {"ok": True},
                    extra_headers={"Set-Cookie": "sp_session=; Path=/; Max-Age=0; SameSite=Lax"},
                )
                return

            user = self._require_user()
            if not user:
                return

            if path == "/api/profile":
                updated = db.update_user_profile(user["id"], body, db_path=self.db_path)
                if not updated:
                    self._send_json({"error": "Profile not found"}, HTTPStatus.NOT_FOUND)
                    return
                self.event_bus.publish(
                    "SKILLS_UPDATED",
                    "SkillsPassport Updated",
                    f"{updated['full_name']} updated skills/preferences; match scores recalculated.",
                    category="profile",
                    actor=updated["masked_nric"],
                )
                self._send_json(self._build_workspace_payload(updated))
                return

            if path == "/api/resume/upload":
                filename = str(body.get("filename") or "resume.txt").strip()[:120]
                content_b64 = body.get("content_base64")
                raw_text = str(body.get("text") or "")
                if content_b64:
                    raw_bytes = base64.b64decode(str(content_b64))
                    raw_text = resume_parser.extract_text_from_bytes(filename, raw_bytes)
                if not raw_text.strip():
                    self._send_json({"error": "Resume file had no readable text"}, HTTPStatus.BAD_REQUEST)
                    return
                scan = resume_parser.scan_resume_text(filename, raw_text)
                auto_merge = bool(body.get("merge_skills", True))
                updated_user = db.save_user_resume(
                    user["id"],
                    filename=filename,
                    extracted_skills=scan["extracted_skills"] if auto_merge else [],
                    pii_redacted_count=scan["pii_redacted_count"],
                    db_path=self.db_path,
                )
                if not updated_user:
                    self._send_json({"error": "User not found"}, HTTPStatus.NOT_FOUND)
                    return
                self.event_bus.publish(
                    "RESUME_UPLOADED",
                    f"Resume Scanned: {filename}",
                    f"{updated_user['full_name']} extracted {len(scan['extracted_skills'])} skill(s) ({scan['pii_redacted_count']} PII item(s) masked for PDPA).",
                    category="profile",
                    actor=updated_user["masked_nric"],
                )
                self._send_json(
                    {"scan": scan, "workspace": self._build_workspace_payload(updated_user)},
                    HTTPStatus.OK,
                )
                return

            if path == "/api/apply":
                job_id = int(body.get("job_id", 0))
                jobs = db.list_jobs(self.db_path)
                courses = db.list_courses(self.db_path)
                target_job = next((j for j in jobs if j["id"] == job_id), None)
                if not target_job:
                    self._send_json({"error": "Job not found"}, HTTPStatus.NOT_FOUND)
                    return
                ev = matcher.evaluate_job_match(target_job, user, courses)
                app_rec = db.apply_to_job(user, job_id, ev["match_score"], db_path=self.db_path)
                self.event_bus.publish(
                    "ONE_CLICK_APPLY",
                    f"1-Click MyInfo Application ({ev['match_score']}%)",
                    f"{user['residency']} candidate ({user['masked_nric']}) applied to {target_job['title']} at {target_job['company']}.",
                    category="partner",
                    actor=user["masked_nric"],
                    meta={"job_id": job_id, "score": ev["match_score"]},
                )
                self._send_json(
                    {"application": app_rec, "workspace": self._build_workspace_payload(user)},
                    HTTPStatus.CREATED,
                )
                return

            if path == "/api/jobs":
                new_job, dispatched = db.create_job(user, body, db_path=self.db_path)
                self.event_bus.publish(
                    "PARTNER_JOB_PUBLISHED",
                    f"New Partner Role: {new_job['title']}",
                    f"{new_job['company']} ({new_job['district']}) published role; {len(dispatched)} real-time candidate alert(s) triggered.",
                    category="match",
                    actor=new_job["company"],
                    meta={"job_id": new_job["id"], "alerts_sent": len(dispatched)},
                )
                self._send_json(
                    {
                        "job": new_job,
                        "alerts_dispatched": len(dispatched),
                        "workspace": self._build_workspace_payload(user),
                    },
                    HTTPStatus.CREATED,
                )
                return

            if path == "/api/vendor/courses":
                course = db.create_vendor_course(user, body, db_path=self.db_path)
                self.event_bus.publish(
                    "VENDOR_COURSE_PUBLISHED",
                    f"New SSG Course: {course['title']}",
                    f"Vendor {course['provider']} opened {course['seats_total']} seats (${course['full_fee_sgd']:,.0f} SGD).",
                    category="vendor",
                    actor=course["provider"],
                )
                self._send_json(
                    {"course": course, "workspace": self._build_workspace_payload(user)},
                    HTTPStatus.CREATED,
                )
                return

            if path == "/api/vendor/enroll":
                course_id = int(body.get("course_id", 0))
                enr = db.reserve_course_seat(user, course_id, db_path=self.db_path)
                self.event_bus.publish(
                    "COURSE_SEAT_RESERVED",
                    f"SkillsFuture Seat Reserved: {enr['course_title']}",
                    f"{user['full_name']} ({user['masked_nric']}) reserved a seat with {enr['provider']} (Net: ${enr['net_payable_sgd']:.0f}).",
                    category="vendor",
                    actor=user["masked_nric"],
                )
                self._send_json(
                    {"enrollment": enr, "workspace": self._build_workspace_payload(user)},
                    HTTPStatus.CREATED,
                )
                return

            m_enr = re.fullmatch(r"/api/vendor/enrollments/(\d+)/status", path)
            if m_enr:
                enr_id = int(m_enr.group(1))
                status = str(body.get("status") or "Confirmed Seat")
                updated = db.update_enrollment_status(user, enr_id, status, db_path=self.db_path)
                if not updated:
                    self._send_json({"error": "Enrollment not found"}, HTTPStatus.NOT_FOUND)
                    return
                self.event_bus.publish(
                    "VENDOR_ENROLLMENT_UPDATED",
                    f"Vendor {status}: {updated['course_title']}",
                    f"Seat updated for {updated['masked_nric']} by {updated['provider']}.",
                    category="vendor",
                    actor=updated["provider"],
                )
                self._send_json(
                    {"enrollment": updated, "workspace": self._build_workspace_payload(user)}
                )
                return

            if path == "/api/vendor/rfqs":
                rfq = db.create_vendor_rfq(user, body, db_path=self.db_path)
                self.event_bus.publish(
                    "PARTNER_RFQ_CREATED",
                    f"New Supplier RFQ: {rfq['title']}",
                    f"{rfq['partner_org']} posted ${rfq['budget_sgd']:,.0f} SGD RFQ ({rfq['seats_or_units']} units).",
                    category="vendor",
                    actor=rfq["partner_org"],
                )
                self._send_json(
                    {"rfq": rfq, "workspace": self._build_workspace_payload(user)},
                    HTTPStatus.CREATED,
                )
                return

            m_rfq = re.fullmatch(r"/api/vendor/rfqs/(\d+)/quote", path)
            if m_rfq:
                rfq_id = int(m_rfq.group(1))
                updated = db.submit_rfq_quote(user, rfq_id, body, db_path=self.db_path)
                if not updated:
                    self._send_json({"error": "RFQ not found"}, HTTPStatus.NOT_FOUND)
                    return
                self.event_bus.publish(
                    "VENDOR_QUOTE_DISPATCHED",
                    f"Supplier Quote Dispatched (${updated['vendor_quote_sgd']:,.0f})",
                    f"Quote submitted for '{updated['title']}' ({updated['partner_org']}).",
                    category="vendor",
                    actor=user.get("org_name") or user["full_name"],
                )
                self._send_json(
                    {"rfq": updated, "workspace": self._build_workspace_payload(user)}
                )
                return

            m_app = re.fullmatch(r"/api/partner/applications/(\d+)/status", path)
            if m_app:
                app_id = int(m_app.group(1))
                status = str(body.get("status") or "Shortlisted for Interview")
                updated = db.update_application_status(user, app_id, status, db_path=self.db_path)
                if not updated:
                    self._send_json({"error": "Application not found"}, HTTPStatus.NOT_FOUND)
                    return
                self.event_bus.publish(
                    "PARTNER_APPLICATION_UPDATED",
                    f"Partner Action: {status}",
                    f"Application #{app_id} moved to '{status}' via Singpass Business Portal.",
                    category="partner",
                    actor=user.get("org_name") or user["full_name"],
                )
                self._send_json(
                    {"application": updated, "workspace": self._build_workspace_payload(user)}
                )
                return

            if path == "/api/alerts":
                rule = db.create_alert_rule(user, body, db_path=self.db_path)
                self.event_bus.publish(
                    "ALERT_RULE_CREATED",
                    f"Alert Rule Armed: '{rule['keyword']}' >= {rule['min_score']}%",
                    f"Real-time event matching activated for {user['masked_nric']}.",
                    category="match",
                    actor=user["masked_nric"],
                )
                self._send_json(
                    {"rule": rule, "workspace": self._build_workspace_payload(user)},
                    HTTPStatus.CREATED,
                )
                return

            if path == "/api/notifications/read":
                db.mark_notifications_read(user["id"], db_path=self.db_path)
                self._send_json({"ok": True})
                return

            if path == "/api/events/simulate":
                evt = self.event_bus.publish(
                    "LIVE_MARKET_SIGNAL",
                    "Live Singapore Talent Pulse",
                    "3 new SkillsFuture Terraform seats opened at NUS-ISS & CloudSG boosted DevOps match priority (+12% demand).",
                    category="match",
                    actor="Event Bus (SG-SE1)",
                )
                self._send_json({"event": evt})
                return

            self._send_json({"error": "Endpoint not found"}, HTTPStatus.NOT_FOUND)
        except ValueError as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
        except Exception as exc:  # noqa: BLE001
            self._send_json({"error": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def do_DELETE(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        try:
            user = self._require_user()
            if not user:
                return
            m_rule = re.fullmatch(r"/api/alerts/(\d+)", path)
            if m_rule:
                ok = db.delete_alert_rule(user["id"], int(m_rule.group(1)), db_path=self.db_path)
                if not ok:
                    self._send_json({"error": "Alert rule not found"}, HTTPStatus.NOT_FOUND)
                    return
                self._send_json({"deleted": True})
                return
            self._send_json({"error": "Endpoint not found"}, HTTPStatus.NOT_FOUND)
        except Exception as exc:  # noqa: BLE001
            self._send_json({"error": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)


def create_server(
    host: str = "0.0.0.0",
    port: int = 8080,
    db_path: Path | None = None,
    seed: bool = True,
) -> ThreadingHTTPServer:
    db.init_db(db_path=db_path, seed=seed)
    lan_ip = detect_lan_ip()
    bus = EventBus()
    bus.publish(
        "SYSTEM_READY",
        "Real-Time Event Bus Online",
        f"SkillPulse Singpass Python server initialized on LAN {lan_ip}:{port}.",
        category="system",
        actor="Python Engine",
    )

    class ConfiguredHandler(SkillPulseHandler):
        pass

    ConfiguredHandler.db_path = db_path
    ConfiguredHandler.event_bus = bus
    ConfiguredHandler.lan_ip = lan_ip
    ConfiguredHandler.listen_port = port

    ThreadingHTTPServer.allow_reuse_address = True
    server = ThreadingHTTPServer((host, port), ConfiguredHandler)
    ConfiguredHandler.listen_port = server.server_address[1]
    return server


def main() -> None:
    parser = argparse.ArgumentParser(description="Run SkillPulse Singpass (Python)")
    parser.add_argument("--host", default=os.environ.get("HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8080")))
    args = parser.parse_args()

    server = create_server(host=args.host, port=args.port)
    lan_ip = detect_lan_ip()
    lan_url = f"http://{lan_ip}:{args.port}"

    # Refresh local LAN QR code on startup
    qr_dir = BASE_DIR / "qr-codes"
    qr.save_qr_files(lan_url, qr_dir / "skillpulse-local-lan-qr", caption=f"Scan on Wi-Fi: {lan_url}")

    print("=" * 64)
    print("  SkillPulse Singpass — Python PWA + Real-Time Event Platform")
    print("=" * 64)
    print(f"  Desktop (Local):    http://localhost:{args.port}")
    print(f"  iPad / Mobile LAN:  {lan_url}")
    print(f"  Local QR Code PNG:  {qr_dir / 'skillpulse-local-lan-qr.png'}")
    print(f"  Public GitHub URL:  {PUBLIC_URL_DEFAULT}")
    print("  Press Ctrl+C to stop.")
    print("=" * 64, flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down SkillPulse Singpass...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
