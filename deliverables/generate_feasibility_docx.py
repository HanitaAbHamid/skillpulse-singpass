"""Generate the editable 7-page Microsoft Word (.docx) & Markdown (.md)
Feasibility Proposal Report for SkillPulse Singpass on Microsoft Azure.

Styled cleanly to mirror the official TFAM Feasibility Proposal layout:
  - Clean cover page with team names (Hanita Binte Ab Hamid, Arun Karuppiah, Adam Leong Toong Chit)
  - Crisp sky-blue (#5B9BD5) shaded tables with alternating soft blue (#DEEBF7) rows
  - Clear, simple, non-technical executive English
  - Covers all Capstone dimensions: Scalability, Redundancy, Present & Future Azure Costs,
    Integrations, Client Recommendations, Risks, Implementation Plan, Resources & Live PoC QR
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

BASE_DIR = Path(__file__).resolve().parent.parent
DELIV_DIR = Path(__file__).resolve().parent
QR_PNG_PATH = BASE_DIR / "qr-codes" / "skillpulse-public-qr.png"
OUT_DOCX = DELIV_DIR / "SkillPulse_Singpass_Feasibility_Proposal.docx"
OUT_MD = DELIV_DIR / "SkillPulse_Singpass_Feasibility_Proposal.md"

# Clean Sky-Blue Corporate Palette (matching the uploaded TFAM PDF aesthetic)
BLUE_HEAD = "5B9BD5"      # Crisp Word Accent Blue table header
BLUE_ALT = "DEEBF7"       # Soft ice-blue alternating table row
BLUE_LINE = "5B9BD5"      # Clean table border & subtle accent
RULE_GRAY = "7F7F7F"      # Section horizontal divider rule
TEXT_BLACK = "111827"     # Crisp dark ink
TEXT_BODY = "1F2937"      # Clean readable dark slate
TEXT_MUTED = "595959"     # Header/footer gray
NAVY_ACCENT = "1E3A5F"    # Deep navy brand accent
RED_ACCENT = "E11D48"     # Singpass crimson subtle tag


def _esc(text: str) -> str:
    return escape(text, {'"': "&quot;", "'": "&apos;"})


def _run(
    text: str,
    bold: bool = False,
    italic: bool = False,
    size_pt: float = 10.5,
    color: str = TEXT_BODY,
    font: str = "Calibri",
) -> str:
    sz = int(round(size_pt * 2))
    rpr = [
        f'<w:rFonts w:ascii="{font}" w:hAnsi="{font}" w:cs="{font}"/>',
        f'<w:color w:val="{color}"/>',
        f'<w:sz w:val="{sz}"/><w:szCs w:val="{sz}"/>',
    ]
    if bold:
        rpr.append("<w:b/>")
    if italic:
        rpr.append("<w:i/>")
    return f'<w:r><w:rPr>{"".join(rpr)}</w:rPr><w:t xml:space="preserve">{_esc(text)}</w:t></w:r>'


def _p(
    runs: str | list[str],
    space_before: int = 0,
    space_after: int = 120,
    line: int = 260,
    align: str = "left",
    border_top: str | None = None,
    border_bottom: str | None = None,
    indent_left: int = 0,
    hanging: int = 0,
    keep_next: bool = False,
    page_break_before: bool = False,
) -> str:
    content = runs if isinstance(runs, str) else "".join(runs)
    ppr = [f'<w:spacing w:before="{space_before}" w:after="{space_after}" w:line="{line}" w:lineRule="auto"/>']
    if align != "left":
        ppr.append(f'<w:jc w:val="{align}"/>')
    if indent_left or hanging:
        ind_attrs = f'w:left="{indent_left}"'
        if hanging:
            ind_attrs += f' w:hanging="{hanging}"'
        ppr.append(f"<w:ind {ind_attrs}/>")
    if keep_next:
        ppr.append("<w:keepNext/>")
    if page_break_before:
        ppr.append("<w:pageBreakBefore/>")
    if border_top or border_bottom:
        bdr = ["<w:pBdr>"]
        if border_top:
            bdr.append(f'<w:top w:val="single" w:sz="6" w:space="6" w:color="{border_top}"/>')
        if border_bottom:
            bdr.append(f'<w:bottom w:val="single" w:sz="6" w:space="4" w:color="{border_bottom}"/>')
        bdr.append("</w:pBdr>")
        ppr.append("".join(bdr))
    return f'<w:p><w:pPr>{"".join(ppr)}</w:pPr>{content}</w:p>'


def _section_heading(title: str, page_break: bool = False, space_before: int = 180) -> str:
    """Matches TFAM style: clean top divider rule followed by bold ALL-CAPS heading."""
    return _p(
        _run(title.upper(), bold=True, size_pt=10.5, color=TEXT_BLACK),
        space_before=40 if page_break else space_before,
        space_after=140,
        border_top=RULE_GRAY,
        keep_next=True,
        page_break_before=page_break,
    )


def _subhead(title: str, space_before: int = 120) -> str:
    return _p(
        _run(title, bold=True, size_pt=10.5, color=TEXT_BLACK),
        space_before=space_before,
        space_after=80,
        keep_next=True,
    )


def _para(parts: str | list[tuple[str, bool, bool]], space_after: int = 130) -> str:
    if isinstance(parts, str):
        return _p(_run(parts, size_pt=10.5), space_after=space_after)
    runs = [_run(t, bold=b, italic=i, size_pt=10.5) for t, b, i in parts]
    return _p(runs, space_after=space_after)


def _bullet(text: str, bold_prefix: str = "", level: int = 0) -> str:
    if level == 0:
        indent, hang, sym = 540, 260, "●  "
    else:
        indent, hang, sym = 960, 260, "○  "
    runs = [_run(sym, size_pt=9.5, color=TEXT_BLACK)]
    if bold_prefix:
        runs.append(_run(bold_prefix + " ", bold=True, size_pt=10.2, color=TEXT_BLACK))
    runs.append(_run(text, size_pt=10.2, color=TEXT_BODY))
    return _p(runs, space_before=0, space_after=85, line=250, indent_left=indent, hanging=hang)


def _numbered_item(num: int, heading: str) -> str:
    return _p(
        [_run(f"{num}.  ", bold=False, size_pt=10.5, color=TEXT_BLACK), _run(heading, bold=True, size_pt=10.5, color=TEXT_BLACK)],
        space_before=110,
        space_after=65,
        indent_left=420,
        hanging=280,
        keep_next=True,
    )


def _blue_table(
    headers: list[str],
    rows: list[list[str]],
    col_widths_dxa: list[int],
    bold_first_col: bool = True,
    right_align_cols: set[int] | None = None,
    font_size: float = 9.3,
) -> str:
    """Clean sky-blue shaded table matching Pages 5-7 of the TFAM PDF."""
    right_cols = right_align_cols or set()
    total_w = sum(col_widths_dxa)
    tbl_pr = (
        f"<w:tblPr>"
        f'<w:tblW w:w="{total_w}" w:type="dxa"/>'
        f"<w:tblBorders>"
        f'<w:top w:val="single" w:sz="6" w:space="0" w:color="{BLUE_LINE}"/>'
        f'<w:bottom w:val="single" w:sz="8" w:space="0" w:color="{BLUE_LINE}"/>'
        f'<w:left w:val="none"/><w:right w:val="none"/>'
        f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{BLUE_LINE}"/>'
        f'<w:insideV w:val="single" w:sz="4" w:space="0" w:color="{BLUE_LINE}"/>'
        f"</w:tblBorders>"
        f"<w:tblCellMar>"
        f'<w:top w:w="85" w:type="dxa"/><w:bottom w:w="85" w:type="dxa"/>'
        f'<w:left w:w="120" w:type="dxa"/><w:right w:w="120" w:type="dxa"/>'
        f"</w:tblCellMar>"
        f"</w:tblPr>"
    )
    grid = "<w:tblGrid>" + "".join(f'<w:gridCol w:w="{w}"/>' for w in col_widths_dxa) + "</w:tblGrid>"

    # Header row (Sky Blue fill, white bold text)
    h_cells = []
    for idx, h in enumerate(headers):
        tc_pr = (
            f'<w:tcPr><w:tcW w:w="{col_widths_dxa[idx]}" w:type="dxa"/>'
            f'<w:shd w:val="clear" w:color="auto" w:fill="{BLUE_HEAD}"/>'
            f'<w:vAlign w:val="center"/></w:tcPr>'
        )
        align = "right" if idx in right_cols else "left"
        p = _p(_run(h, bold=True, size_pt=font_size, color="FFFFFF"), space_after=0, line=225, align=align)
        h_cells.append(f"<w:tc>{tc_pr}{p}</w:tc>")
    tr_head = f"<w:tr><w:trPr><w:tblHeader/><w:cantSplit/></w:trPr>{''.join(h_cells)}</w:tr>"

    # Data rows (alternating soft ice-blue & white)
    body_trs = []
    for r_idx, row in enumerate(rows):
        fill = BLUE_ALT if r_idx % 2 == 0 else "FFFFFF"
        cells = []
        for c_idx, val in enumerate(row):
            tc_pr = (
                f'<w:tcPr><w:tcW w:w="{col_widths_dxa[c_idx]}" w:type="dxa"/>'
                f'<w:shd w:val="clear" w:color="auto" w:fill="{fill}"/>'
                f'<w:vAlign w:val="top"/></w:tcPr>'
            )
            is_bold = (bold_first_col and c_idx == 0) or (c_idx in right_cols and str(val).startswith("SGD"))
            align = "right" if c_idx in right_cols else "left"
            lines = str(val).split("\n")
            ps = "".join(
                _p(
                    _run(ln, bold=is_bold, size_pt=font_size, color=TEXT_BLACK if is_bold else TEXT_BODY),
                    space_after=40 if i < len(lines) - 1 else 0,
                    line=225,
                    align=align,
                )
                for i, ln in enumerate(lines)
            )
            cells.append(f"<w:tc>{tc_pr}{ps}</w:tc>")
        body_trs.append(f"<w:tr><w:trPr><w:cantSplit/></w:trPr>{''.join(cells)}</w:tr>")

    return f"<w:tbl>{tbl_pr}{grid}{tr_head}{''.join(body_trs)}</w:tbl>" + _p("", space_after=100)


def _inline_qr(rel_id: str, size_in: float = 1.25) -> str:
    cx = int(size_in * 914400)
    drawing = (
        f"<w:r><w:drawing>"
        f'<wp:inline distT="0" distB="0" distL="0" distR="0">'
        f'<wp:extent cx="{cx}" cy="{cx}"/>'
        f'<wp:docPr id="101" name="SkillPulseQRCode"/>'
        f"<wp:cNvGraphicFramePr><a:graphicFrameLocks noChangeAspect=\"1\"/></wp:cNvGraphicFramePr>"
        f'<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        f"<pic:pic>"
        f'<pic:nvPicPr><pic:cNvPr id="102" name="skillpulse-public-qr.png"/><pic:cNvPicPr/></pic:nvPicPr>'
        f'<pic:blipFill><a:blip r:embed="{rel_id}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
        f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cx}"/></a:xfrm>'
        f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>'
        f"</pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r>"
    )
    return _p(drawing, align="center", space_before=60, space_after=40)


def build_document_xml(include_qr: bool = True) -> str:
    b: list[str] = []

    # ================= PAGE 1: CLEAN EXECUTIVE COVER PAGE (LIKE TFAM PAGE 1) =================
    b.append(_p("", space_before=1100, space_after=120))

    # Clean centered brand emblem box (styled similarly to TFAM logo badge)
    emblem_tbl = (
        '<w:tbl><w:tblPr>'
        '<w:tblW w:w="3600" w:type="dxa"/>'
        '<w:jc w:val="center"/>'
        '<w:tblBorders>'
        f'<w:top w:val="single" w:sz="10" w:space="0" w:color="{BLUE_HEAD}"/>'
        f'<w:bottom w:val="single" w:sz="10" w:space="0" w:color="{BLUE_HEAD}"/>'
        f'<w:left w:val="single" w:sz="10" w:space="0" w:color="{BLUE_HEAD}"/>'
        f'<w:right w:val="single" w:sz="10" w:space="0" w:color="{BLUE_HEAD}"/>'
        "</w:tblBorders>"
        '<w:tblCellMar><w:top w:w="140" w:type="dxa"/><w:bottom w:w="140" w:type="dxa"/><w:left w:w="180" w:type="dxa"/><w:right w:w="180" w:type="dxa"/></w:tblCellMar>'
        "</w:tblPr><w:tblGrid><w:gridCol w:w=\"3600\"/></w:tblGrid>"
        "<w:tr><w:tc><w:tcPr><w:tcW w:w=\"3600\" w:type=\"dxa\"/><w:shd w:val=\"clear\" w:color=\"auto\" w:fill=\"F0F6FC\"/></w:tcPr>"
        + _p(
            [_run("SKILLPULSE ", bold=True, size_pt=17, color=NAVY_ACCENT), _run("SG", bold=True, size_pt=17, color=RED_ACCENT)],
            align="center",
            space_after=20,
            line=240,
        )
        + _p(
            _run("SINGPASS  •  AZURE CLOUD EDITION", bold=True, size_pt=8.2, color=BLUE_HEAD),
            align="center",
            space_after=0,
            line=200,
        )
        + "</w:tc></w:tr></w:tbl>"
    )
    b.append(emblem_tbl)

    b.append(_p("", space_before=380, space_after=100))
    for idx, title_line in enumerate(
        (
            "Feasibility Report: Cloud",
            "Transformation Strategy for",
            "SkillPulse Singpass",
        )
    ):
        b.append(
            _p(
                _run(title_line, bold=True, size_pt=25, color=TEXT_BLACK),
                align="center",
                space_after=40 if idx < 2 else 180,
                line=290,
            )
        )
    b.append(
        _p(
            _run("Domain: Human Resources & Workforce  •  Hosted on Microsoft Azure", italic=True, size_pt=11, color=TEXT_MUTED),
            align="center",
            space_after=1400,
        )
    )
    b.append(_p(_run("Prepared by", size_pt=13, color=TEXT_BLACK), align="center", space_after=120))
    for member in (
        "Hanita Binte Ab Hamid",
        "Arun Karuppiah",
        "Adam Leong Toong Chit",
    ):
        b.append(_p(_run(member, bold=True, size_pt=13.5, color=TEXT_BLACK), align="center", space_after=65, line=240))

    # ================= PAGE 2: EXECUTIVE SUMMARY =================
    b.append(_section_heading("EXECUTIVE SUMMARY", page_break=True))
    b.append(
        _para(
            [
                ("This document presents a Feasibility Report for building and hosting ", False, False),
                ("SkillPulse Singpass", False, True),
                (" on ", False, False),
                ("Microsoft Azure", True, False),
                (" to solve everyday hiring, skills-training, and vendor coordination problems in Singapore's Human Resources and Workforce sector.", False, False),
            ]
        )
    )
    b.append(
        _para(
            "Today, Singapore job seekers, employers, and training schools work across separate, outdated websites. Hiring teams waste weeks checking unverified resumes, job seekers receive rejections with zero explanation, government SkillsFuture subsidies are hard to calculate, and training approvals still happen slowly over email. These gaps frustrate users and slow down workforce hiring."
        )
    )
    b.append(_para("The primary purpose of this feasibility report is to:", space_after=90))
    b.append(
        _bullet(
            "Evaluate whether moving to a modern Microsoft Azure cloud setup can keep the platform fast, reliable, and ready to grow from 1,000 to over 100,000 users."
        )
    )
    b.append(
        _bullet(
            "Assess practical, user-friendly features — including passwordless Singpass login, smart resume skill scanning, real-time job alerts, a SkillsFuture subsidy calculator, a Vendor & Partner Portal, and a mobile/iPad Progressive Web App (PWA)."
        )
    )
    b.append(
        _bullet(
            "Provide clear present and future Azure cost estimates in USD and SGD, along with key risks and an actionable rollout plan for non-technical decision makers."
        )
    )
    b.append(
        _para(
            "Through this analysis, we recommend using Microsoft Azure managed services in Singapore (Southeast Asia) — starting at USD $165/month (SGD 223/month) for the pilot phase and scaling smoothly as adoption grows — combined with GitHub Actions automated testing and deployment."
        )
    )
    b.append(
        _para(
            "Our goal is to deliver a simple, trustworthy, mobile-ready platform where Singapore Citizens, Hiring Partners, and Training Vendors connect in real time — turning every skill gap into a clear, subsidized pathway to employment."
        )
    )

    # ================= PAGE 3: BACKGROUND AND PROBLEM STATEMENT =================
    b.append(_section_heading("BACKGROUND AND PROBLEM STATEMENT", page_break=True))
    b.append(
        _para(
            [
                ("SkillPulse Singpass", False, True),
                (" is a Singapore-focused workforce matching and upskilling platform designed for the Human Resources & Workforce domain. It brings three everyday user groups together in one place: Singapore Citizens looking for jobs, Hiring Companies searching for verified talent, and Approved Training Schools (Vendors) offering SkillsFuture courses.", False, False),
            ]
        )
    )
    b.append(
        _para(
            "Many traditional HR websites still run on older single-server systems with separate tools for hiring, training, and partner messaging. Because these tools do not talk to each other in real time, both job seekers and employers experience slow responses, manual paperwork, and poor performance during busy hiring periods."
        )
    )
    b.append(_subhead("The Problem"))
    b.append(
        _para(
            "Job seekers, employers, and training providers currently lack a single, trusted, mobile-friendly platform that verifies profiles quickly, explains job matches clearly, and coordinates training in real time."
        )
    )
    b.append(_para("Four key challenges have been identified:", space_after=60))

    b.append(_numbered_item(1, "Slow Hiring and Unverified Resumes"))
    b.append(
        _bullet(
            "Hiring teams spend 40% to 60% of initial screening time manually checking self-written resumes, qualifications, and Singapore Citizen/PR eligibility.",
            level=1,
        )
    )
    b.append(
        _bullet(
            "This manual checking delays interview shortlisting by 10 to 14 working days and causes top candidates to drop off.",
            level=1,
        )
    )

    b.append(_numbered_item(2, "Confusing Job Rejections Without Feedback"))
    b.append(
        _bullet(
            "Over 65% of job seekers receive automatic rejections without being told which skill they were missing.",
            level=1,
        )
    )
    b.append(
        _bullet(
            "Candidates who are just one skill away from qualifying miss great roles because current portals do not show a transparent match score breakdown.",
            level=1,
        )
    )

    b.append(_numbered_item(3, "Unused SkillsFuture and $4,000 Level-Up Credits"))
    b.append(
        _bullet(
            "Singapore Citizens aged 40+ qualify for up to 90% course funding plus $4,000 in SkillsFuture Level-Up credit, yet calculating the real cash cost across separate school websites is confusing.",
            level=1,
        )
    )
    b.append(
        _bullet(
            "Many workers delay upskilling because they do not see which exact course unlocks their target job for $0 cash out-of-pocket.",
            level=1,
        )
    )

    b.append(_numbered_item(4, "Disconnected Vendor Workflows and Peak-Time Slowdowns"))
    b.append(
        _bullet(
            "Training seat approvals and corporate team-training quotes (RFQs) are still handled through slow email chains taking 3 to 5 days.",
            level=1,
        )
    )
    b.append(
        _bullet(
            "During quarterly hiring waves and career fairs, website visits spike up to 5x normal traffic — slowing older sites beyond 6 seconds and breaking on mobile phones and iPads.",
            level=1,
        )
    )

    # ================= PAGE 4: PROPOSED SOLUTION =================
    b.append(_section_heading("PROPOSED SOLUTION", page_break=True))
    b.append(
        _para(
            "To solve these problems cleanly and affordably, we propose a cloud-native Python web application and Progressive Web App (PWA) hosted on Microsoft Azure (Singapore — Southeast Asia), built around five simple pillars:"
        )
    )

    b.append(_numbered_item(1, "Passwordless Singpass Login & Smart Resume Matching"))
    b.append(
        _bullet(
            "Use Singpass-only sign-in (running in a safe Sandbox for our prototype, with official GovTech OIDC + MyInfo integration ready for live launch) to verify Citizen, Hiring Partner, and Training Vendor roles with PDPA-masked NRICs (e.g., S****821E).",
            level=1,
        )
    )
    b.append(
        _bullet(
            "Allow candidates to upload a resume (.pdf, .docx, or .txt) to automatically hide private NRIC/phone details, extract skills, display a clear 0%–100% Match Score (70% skills, 15% salary, 10% location, 5% Singpass), and highlight '1-Skill-Away' SkillsFuture courses.",
            level=1,
        )
    )

    b.append(_numbered_item(2, "Scalable, Reliable Microsoft Azure Cloud Infrastructure"))
    b.append(
        _bullet(
            "Host the Python application on Azure App Service (Linux) with automatic horizontal scaling (2 to 10+ servers) and Azure Front Door (CDN + Firewall) to keep page loads under 2 seconds even during 5x traffic spikes.",
            level=1,
        )
    )
    b.append(
        _bullet(
            "Ensure high availability (99.95% uptime SLA) using Multi-Zone Redundancy in Azure Southeast Asia, Azure SQL Database automatic failover (recovery under 15 minutes), East Asia geo-backups, and zero-downtime Blue-Green updates via GitHub Actions CI/CD.",
            level=1,
        )
    )

    b.append(_numbered_item(3, "Real-Time Notifications & Live Dashboards"))
    b.append(
        _bullet(
            "Use Azure Service Bus and Server-Sent Events (SSE) so candidates get instant alerts when a new job matches their threshold (e.g., 80%+) or when a training vendor confirms their seat.",
            level=1,
        )
    )
    b.append(
        _bullet(
            "Record every login, resume upload, application, and vendor action in a tamper-proof SHA-256 PDPA audit log, monitored continuously with Azure Monitor and Application Insights.",
            level=1,
        )
    )

    b.append(_numbered_item(4, "Dedicated Vendor, Partner, and Supplier Portal"))
    b.append(
        _bullet(
            "Give Training Vendors (e.g., NUS-ISS, SMU Academy) a portal to list courses, monitor live seat counts, approve enrollments in one click, and send instant price quotes for corporate training RFQs.",
            level=1,
        )
    )
    b.append(
        _bullet(
            "Give Hiring Partners blind-first, verified candidate shortlists and 1-click job posting that automatically notifies matching candidates.",
            level=1,
        )
    )

    b.append(_numbered_item(5, "Cross-Device Mobile/iPad PWA, QR Onboarding & Future AI Growth"))
    b.append(
        _bullet(
            "Provide an installable Progressive Web App (PWA) with Dark/Light mode and scannable QR codes so anyone can open the app immediately on a laptop, iPad, or phone.",
            level=1,
        )
    )
    b.append(
        _bullet(
            "Support future growth into neighboring ASEAN markets and optional Azure OpenAI features (AI career gap coaching and automated RFQ quote drafting) without rebuilding the core platform.",
            level=1,
        )
    )

    # ================= PAGE 5: RISKS & HIGH LEVEL IMPLEMENTATION PLAN =================
    b.append(_section_heading("RISKS", page_break=True))
    b.append(
        _blue_table(
            ["Risk", "Impact", "Likelihood", "Mitigation Strategy"],
            [
                ["Migration & Update Downtime", "High", "Low", "Use Azure App Service Blue-Green deployment slots and GitHub Actions health checks for zero-downtime releases."],
                ["Cloud Cost Overruns", "Medium", "Medium", "Set Azure budget alerts (75%/90%), cap auto-scaling limits, cache frequent lookups in Redis, and use 1-Year Reserved Instances."],
                ["Data Privacy & PDPA Security", "High", "Low", "Keep all data inside Azure Singapore (southeastasia), mask NRICs, encrypt data in transit/at rest, use Azure Key Vault, and keep SHA-256 audit logs."],
                ["Singpass Live Approval Delay", "Medium", "Medium", "Run the safe Singpass Sandbox during pilot testing while submitting ACRA UEN onboarding paperwork early in Phase 1."],
                ["Partner & Vendor Adoption", "Medium", "High", "Provide 1-tap Singpass Business login, scannable QR mobile access, and short pilot workshops with early anchor partners."],
            ],
            [2150, 950, 1150, 5388],
            font_size=9.1,
        )
    )

    b.append(_section_heading("HIGH LEVEL IMPLEMENTATION PLAN", space_before=140))
    b.append(
        _para(
            "SkillPulse Singpass will be rolled out in five clear phases to deliver early working value while keeping risk low:",
            space_after=100,
        )
    )
    b.append(
        _blue_table(
            ["Phase", "Timeline", "Key Activities", "Deliverables"],
            [
                ["Phase 1: Planning\nand Design", "Weeks\n1–3", "• Finalize Azure Singapore design & security plan\n• Set up GitHub Actions CI/CD & Azure Key Vault\n• Start Singpass Developer Portal UEN application", "• Approved Feasibility Report\n• Dev & Staging Azure Setup"],
                ["Phase 2: Core\nPlatform Build", "Weeks\n4–7", "• Connect Azure SQL & Service Bus live alerts\n• Build Resume Scanner, Match Score & Subsidy tool\n• Launch Vendor/Partner Portal & QR PWA", "• Working Staging Web & Mobile App\n• Automated Python Test Suite"],
                ["Phase 3: Security &\nPilot Testing", "Weeks\n8–10", "• Run PDPA security audit & Azure WAF rules\n• Test 5x peak traffic load & zone failover\n• Pilot with 2 training schools & 3 employers", "• Security & Load Test Report\n• Pilot User Feedback Sign-Off"],
                ["Phase 4: Live\nProduction Launch", "Weeks\n11–12", "• Connect live Singpass OIDC & MyInfo APIs\n• Perform zero-downtime Blue-Green go-live\n• Distribute scannable QR onboarding kits", "• Live SkillPulse Singpass Platform\n• 99.95% Uptime SLA Monitoring"],
                ["Phase 5: AI &\nRegional Growth", "Months\n4–6", "• Add optional Azure OpenAI career & RFQ helper\n• Activate Reserved Instances (save up to 35%)\n• Prepare ASEAN multi-market expansion", "• Cost Optimization Report\n• AI Assistant & Scale Playbook"],
            ],
            [1700, 1000, 3888, 3050],
            font_size=8.8,
        )
    )

    # ================= PAGE 6: RESOURCES REQUIRED =================
    b.append(_section_heading("RESOURCES REQUIRED", page_break=True))
    b.append(_subhead("People Resources", space_before=40))
    b.append(
        _blue_table(
            ["Role", "Description", "Estimated Effort"],
            [
                ["Cloud Solutions Architect", "Design Microsoft Azure cloud setup, high availability, and cost controls", "Full-time (Months 1–3); Advisory (4–12)"],
                ["DevOps Engineer", "Manage GitHub Actions CI/CD pipelines, auto-scaling, and Azure Monitor", "Full-time (6 months)"],
                ["Full-Stack Python Developers", "Build Python APIs, Resume Scanner, Match Engine, PWA & Vendor Portal", "2 Developers (6 months)"],
                ["Security & PDPA Engineer", "Configure Singpass OIDC, Azure WAF, Key Vault, and security audits", "Part-time (4 months)"],
                ["Project Manager / Analyst", "Coordinate hiring partners, training vendors, milestones, and client demos", "Part-time (6 months)"],
                ["QA / Test Engineer", "Run automated tests, mobile/iPad usability checks, and 5x surge load tests", "1 Engineer (ongoing across phases)"],
            ],
            [2450, 4888, 2300],
            font_size=9.1,
        )
    )

    b.append(_subhead("Technology Resources (Microsoft Azure & Ecosystem)", space_before=100))
    b.append(
        _blue_table(
            ["Component", "Details"],
            [
                ["Cloud Platform", "Microsoft Azure — Southeast Asia (Singapore) Primary, East Asia Backup"],
                ["Web & API Hosting", "Azure App Service (Linux, Python 3.12+) with Auto-Scaling & Blue-Green Slots"],
                ["Managed Database & Cache", "Azure SQL Database (Zone-Redundant HA) + Azure Cache for Redis"],
                ["Global Speed & Security", "Azure Front Door (CDN) + Azure Web Application Firewall (WAF)"],
                ["Real-Time Messaging", "Azure Service Bus + Server-Sent Events (SSE) Live Notifications"],
                ["Identity & Integrations", "Singpass / Corppass OIDC 2.0 + MyInfo, SkillsFuture SSG, OpenCerts, Azure OpenAI (Optional)"],
                ["DevOps & Monitoring", "GitHub Actions CI/CD, Azure Container Registry (ACR), Azure Monitor, Key Vault"],
            ],
            [2800, 6838],
            font_size=9.1,
        )
    )

    # ================= PAGE 7: FINANCIAL ESTIMATES & LIVE POC QR =================
    b.append(_section_heading("FINANCIAL ESTIMATES", page_break=True))
    b.append(_subhead("1. Estimated Azure Cloud Cost Projections (Present Pilot vs. Future Scale)", space_before=20))
    b.append(
        _blue_table(
            ["Growth Stage", "Expected Users", "Monthly USD", "Monthly SGD (1 USD ≈ 1.35)"],
            [
                ["Present: MVP Pilot", "Up to 1,000 Monthly Users", "$165 / month", "SGD 223 / month"],
                ["Year 1: Production Growth", "Up to 25,000 Monthly Users", "$980 / month", "SGD 1,323 / month"],
                ["Year 2–3: ASEAN Expansion", "100,000+ Monthly Users", "$3,450 / month", "SGD 4,658 / month"],
            ],
            [2600, 2500, 1950, 2588],
            right_align_cols={2, 3},
            font_size=9.1,
        )
    )

    b.append(_subhead("2. Full 12-Month Launch & Delivery Budget (Year 1 Production)", space_before=60))
    b.append(
        _blue_table(
            ["Item", "USD Estimate", "SGD Equivalent (1 USD ≈ 1.35 SGD)"],
            [
                ["Azure Cloud Infrastructure (Annual, Year 1)", "$11,760 – $15,000", "SGD 15,876 – SGD 20,250"],
                ["Security, WAF & Singpass Integration", "$8,000 – $12,000", "SGD 10,800 – SGD 16,200"],
                ["Development & Implementation Services", "$60,000 – $74,000", "SGD 81,000 – SGD 99,900"],
                ["Contingency Budget (15%)", "$11,964 – $15,150", "SGD 16,151 – SGD 20,453"],
            ],
            [4000, 2400, 3238],
            right_align_cols={1, 2},
            font_size=9.2,
        )
    )

    # Total callout matching TFAM Page 7 style
    b.append(
        _p(
            _run("TOTAL ESTIMATED 12-MONTH PROJECT COST IN SGD:", bold=True, size_pt=10.2, color=TEXT_BLACK),
            space_before=60,
            space_after=60,
            border_bottom=TEXT_BLACK,
        )
    )
    b.append(
        _p(
            _run("SGD 123,827 – SGD 156,803", bold=True, size_pt=11.5, color=NAVY_ACCENT),
            align="right",
            space_after=110,
        )
    )
    b.append(
        _para(
            [
                (
                    "This budget covers the full 12-month Azure cloud rollout, security hardening, Singpass readiness, development effort, and a 15% safety buffer. Switching steady compute servers to 1-Year Azure Reserved Instances after Month 3 can further lower annual cloud fees by 28%–35%.",
                    False,
                    True,
                )
            ],
            space_after=120,
        )
    )

    # Working Proof of Concept + Embedded QR Code
    b.append(_subhead("Working Proof of Concept (Live Interactive Demo)", space_before=40))
    b.append(
        _para(
            [
                ("Live Web / iPad / Mobile App: ", True, False),
                ("https://hanitaabhamid.github.io/skillpulse-singpass/", False, False),
                ("   |   ", False, False),
                ("GitHub Repo: ", True, False),
                ("https://github.com/HanitaAbHamid/skillpulse-singpass", False, False),
            ],
            space_after=60,
        )
    )
    if include_qr:
        b.append(_inline_qr("rId5", size_in=1.25))
        b.append(
            _p(
                _run("Scan with any iPhone, iPad, or Android camera to open SkillPulse Singpass immediately", italic=True, size_pt=8.8, color=TEXT_MUTED),
                align="center",
                space_after=0,
            )
        )

    # Section properties: header & footer shown on EVERY page (1 of 7 .. 7 of 7) just like TFAM PDF!
    sect_pr = (
        "<w:sectPr>"
        '<w:headerReference w:type="default" r:id="rId3"/>'
        '<w:footerReference w:type="default" r:id="rId4"/>'
        '<w:pgSz w:w="11906" w:h="16838"/>'
        '<w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134" w:header="560" w:footer="560" w:gutter="0"/>'
        "</w:sectPr>"
    )

    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        f"<w:body>{''.join(b)}{sect_pr}</w:body>"
        "</w:document>"
    )


def build_header_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:hdr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        + _p(
            _run("SkillPulse Singpass – Feasibility Proposal Report", size_pt=9.5, color=TEXT_MUTED),
            space_after=0,
        )
        + "</w:hdr>"
    )


def build_footer_xml() -> str:
    fld_rpr = '<w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/><w:sz w:val="18"/><w:szCs w:val="18"/><w:color w:val="111827"/></w:rPr>'
    fld_rpr_bold = '<w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/><w:b/><w:sz w:val="18"/><w:szCs w:val="18"/><w:color w:val="111827"/></w:rPr>'
    p = (
        "<w:p><w:pPr>"
        '<w:spacing w:before="0" w:after="0"/>'
        '<w:tabs><w:tab w:val="right" w:pos="9638"/></w:tabs>'
        "</w:pPr>"
        + _run("SkillPulse Singpass — Azure Cloud Capstone", size_pt=9.0, color=TEXT_MUTED)
        + "<w:r><w:tab/></w:r>"
        + _run("Page ", size_pt=9.0, color=TEXT_BLACK)
        + f'<w:fldSimple w:instr=" PAGE "><w:r>{fld_rpr_bold}<w:t>1</w:t></w:r></w:fldSimple>'
        + _run(" of ", size_pt=9.0, color=TEXT_BLACK)
        + f'<w:fldSimple w:instr=" NUMPAGES "><w:r>{fld_rpr}<w:t>7</w:t></w:r></w:fldSimple>'
        + "</w:p>"
    )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:ftr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        + p
        + "</w:ftr>"
    )


def build_styles_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:docDefaults><w:rPrDefault><w:rPr>"
        '<w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/>'
        '<w:sz w:val="21"/><w:szCs w:val="21"/>'
        f'<w:color w:val="{TEXT_BODY}"/>'
        "</w:rPr></w:rPrDefault></w:docDefaults>"
        '<w:style w:type="paragraph" w:default="1" w:styleId="Normal">'
        '<w:name w:val="Normal"/></w:style>'
        "</w:styles>"
    )


def build_markdown_copy() -> str:
    return """# Feasibility Report: Cloud Transformation Strategy for SkillPulse Singpass

**Domain:** Human Resources & Workforce (Hosted on Microsoft Azure — Southeast Asia)  
**Prepared by:**
- **Hanita Binte Ab Hamid**
- **Arun Karuppiah**
- **Adam Leong Toong Chit**

**Live Proof of Concept:** https://hanitaabhamid.github.io/skillpulse-singpass/  
**GitHub Repository:** https://github.com/HanitaAbHamid/skillpulse-singpass

---

## EXECUTIVE SUMMARY

This document presents a Feasibility Report for building and hosting **SkillPulse Singpass** on **Microsoft Azure** to solve everyday hiring, skills-training, and vendor coordination problems in Singapore's Human Resources and Workforce sector.

Today, Singapore job seekers, employers, and training schools work across separate, outdated websites. Hiring teams waste weeks checking unverified resumes, job seekers receive rejections with zero explanation, government SkillsFuture subsidies are hard to calculate, and training approvals still happen slowly over email.

The primary purpose of this feasibility report is to:
- Evaluate whether moving to a modern **Microsoft Azure** cloud setup can keep the platform fast, reliable, and ready to grow from 1,000 to over 100,000 users.
- Assess practical, user-friendly features — including passwordless **Singpass login**, smart **resume skill scanning**, **real-time job alerts**, a **SkillsFuture subsidy calculator**, a **Vendor & Partner Portal**, and a mobile/iPad **Progressive Web App (PWA)**.
- Provide clear **present and future Azure cost estimates** in USD and SGD, along with key risks and an actionable rollout plan for non-technical decision makers.

We recommend Microsoft Azure managed services in Singapore (`southeastasia`), starting at **USD $165/month (SGD 223/month)** for the MVP pilot and scaling smoothly to **USD $980/month (SGD 1,323/month)** in Year 1 with **99.95% uptime SLA**.

---

## BACKGROUND AND PROBLEM STATEMENT

*SkillPulse Singpass* connects three everyday user groups in Singapore: Citizens looking for jobs, Hiring Companies searching for verified talent, and Approved Training Schools (Vendors) offering SkillsFuture courses.

### The Problem
Job seekers, employers, and training providers lack a single, trusted, mobile-friendly platform that verifies profiles quickly, explains job matches clearly, and coordinates training in real time.

1. **Slow Hiring and Unverified Resumes**
   - Hiring teams spend 40%–60% of initial screening time manually checking self-written resumes and SC/PR work eligibility, delaying shortlisting by 10–14 working days.
2. **Confusing Job Rejections Without Feedback**
   - Over 65% of job seekers receive rejections without learning which missing skill blocked them — even when they are just "1 skill away".
3. **Unused SkillsFuture and $4,000 Level-Up Credits**
   - Mid-career Singapore Citizens (aged 40+) qualify for up to 90% course funding plus $4,000 Level-Up credit, yet calculating the real cash cost across separate school sites is difficult.
4. **Disconnected Vendor Workflows and Peak-Time Slowdowns**
   - Training seat approvals and corporate RFQs still take 3–5 days over email, while older websites slow past 6 seconds during 5x hiring spikes and break on mobile phones and iPads.

---

## PROPOSED SOLUTION

1. **Passwordless Singpass Login & Smart Resume Matching** — Singpass-only sign-in (safe Sandbox in PoC; GovTech OIDC + MyInfo ready for production), resume upload (`.pdf`, `.docx`, `.txt`) with automatic PDPA PII masking, honest 0%–100% match scores, and "1-Skill-Away" course recommendations.
2. **Scalable, Reliable Microsoft Azure Cloud Infrastructure** — Azure App Service (Linux) auto-scaling (2–10+ nodes), Azure Front Door CDN (< 2s load time), Multi-Zone Redundancy in Singapore (`southeastasia`, 99.95% SLA), Azure SQL automatic failover (< 15 min RTO), East Asia geo-backups, and Blue-Green updates via GitHub Actions CI/CD.
3. **Real-Time Notifications & Live Dashboards** — Azure Service Bus + Server-Sent Events (SSE) for instant job and seat alerts, SHA-256 PDPA audit ledger, and Azure Monitor observability.
4. **Dedicated Vendor, Partner, and Supplier Portal** — Training Vendors manage courses, live seats, and corporate RFQ quotes; Hiring Partners publish jobs and review blind-first verified shortlists.
5. **Cross-Device Mobile/iPad PWA, QR Onboarding & Future AI Growth** — Installable PWA with Dark/Light mode, scannable QR codes, ASEAN expansion readiness, and optional Azure OpenAI career/RFQ assistance.

---

## RISKS

| Risk | Impact | Likelihood | Mitigation Strategy |
| :--- | :--- | :--- | :--- |
| **Migration & Update Downtime** | High | Low | Azure App Service Blue-Green deployment slots and GitHub Actions health checks. |
| **Cloud Cost Overruns** | Medium | Medium | Azure budget alerts (75%/90%), auto-scale caps, Redis caching, and 1-Year Reserved Instances. |
| **Data Privacy & PDPA Security** | High | Low | Keep all data in Azure Singapore (`southeastasia`), mask NRICs, encrypt data, use Key Vault & SHA-256 audit logs. |
| **Singpass Live Approval Delay** | Medium | Medium | Run Singpass Sandbox in pilot while submitting ACRA UEN onboarding in Phase 1. |
| **Partner & Vendor Adoption** | Medium | High | 1-tap Singpass Business login, scannable QR mobile access, and anchor partner pilot workshops. |

---

## HIGH LEVEL IMPLEMENTATION PLAN

| Phase | Timeline | Key Activities | Deliverables |
| :--- | :--- | :--- | :--- |
| **Phase 1: Planning and Design** | Weeks 1–3 | Finalize Azure Singapore design, CI/CD, Key Vault & Singpass UEN filing | Approved Feasibility Report; Dev & Staging Azure Setup |
| **Phase 2: Core Platform Build** | Weeks 4–7 | Wire Azure SQL, Service Bus alerts, Resume Scanner, Subsidy tool & Vendor Portal | Working Staging Web & Mobile App; Automated Python Tests |
| **Phase 3: Security & Pilot Testing** | Weeks 8–10 | PDPA security audit, WAF tuning, 5x surge load test, 2 ATO + 3 Employer pilot | Security & Load Test Report; Pilot Feedback Sign-Off |
| **Phase 4: Live Production Launch** | Weeks 11–12 | Connect live Singpass OIDC/MyInfo, Blue-Green launch, distribute QR kits | Live SkillPulse Singpass Platform (99.95% SLA) |
| **Phase 5: AI & Regional Growth** | Months 4–6 | Optional Azure OpenAI career/RFQ helper, Reserved Instances, ASEAN scale prep | Cost Optimization Report; AI Assistant & Scale Playbook |

---

## RESOURCES REQUIRED

### People Resources
| Role | Description | Estimated Effort |
| :--- | :--- | :--- |
| **Cloud Solutions Architect** | Design Microsoft Azure setup, high availability, and cost controls | Full-time (Months 1–3); Advisory (4–12) |
| **DevOps Engineer** | Manage GitHub Actions CI/CD, auto-scaling, and Azure Monitor | Full-time (6 months) |
| **Full-Stack Python Developers** | Build Python APIs, Resume Scanner, Match Engine, PWA & Vendor Portal | 2 Developers (6 months) |
| **Security & PDPA Engineer** | Configure Singpass OIDC, Azure WAF, Key Vault, and security audits | Part-time (4 months) |
| **Project Manager / Analyst** | Coordinate hiring partners, training vendors, milestones, and client demos | Part-time (6 months) |
| **QA / Test Engineer** | Run automated tests, mobile/iPad usability checks, and 5x surge load tests | 1 Engineer (ongoing) |

### Technology Resources
| Component | Details |
| :--- | :--- |
| **Cloud Platform** | Microsoft Azure — Southeast Asia (Singapore) Primary, East Asia Backup |
| **Web & API Hosting** | Azure App Service (Linux, Python 3.12+) with Auto-Scaling & Blue-Green Slots |
| **Managed Database & Cache** | Azure SQL Database (Zone-Redundant HA) + Azure Cache for Redis |
| **Global Speed & Security** | Azure Front Door (CDN) + Azure Web Application Firewall (WAF) |
| **Real-Time Messaging** | Azure Service Bus + Server-Sent Events (SSE) Live Notifications |
| **Identity & Integrations** | Singpass / Corppass OIDC 2.0 + MyInfo, SkillsFuture SSG, OpenCerts, Azure OpenAI (Optional) |
| **DevOps & Monitoring** | GitHub Actions CI/CD, Azure Container Registry (ACR), Azure Monitor, Key Vault |

---

## FINANCIAL ESTIMATES

### 1. Azure Cloud Cost Projections (Present Pilot vs. Future Scale)
| Growth Stage | Expected Users | Monthly USD | Monthly SGD (1 USD ≈ 1.35) |
| :--- | :--- | ---: | ---: |
| **Present: MVP Pilot** | Up to 1,000 Monthly Users | $165 / month | SGD 223 / month |
| **Year 1: Production Growth** | Up to 25,000 Monthly Users | $980 / month | SGD 1,323 / month |
| **Year 2–3: ASEAN Expansion** | 100,000+ Monthly Users | $3,450 / month | SGD 4,658 / month |

### 2. Full 12-Month Launch & Delivery Budget (Year 1 Production)
| Item | USD Estimate | SGD Equivalent (1 USD ≈ 1.35 SGD) |
| :--- | ---: | ---: |
| **Azure Cloud Infrastructure (Annual, Year 1)** | $11,760 – $15,000 | SGD 15,876 – SGD 20,250 |
| **Security, WAF & Singpass Integration** | $8,000 – $12,000 | SGD 10,800 – SGD 16,200 |
| **Development & Implementation Services** | $60,000 – $74,000 | SGD 81,000 – SGD 99,900 |
| **Contingency Budget (15%)** | $11,964 – $15,150 | SGD 16,151 – SGD 20,453 |

**TOTAL ESTIMATED 12-MONTH PROJECT COST IN SGD: SGD 123,827 – SGD 156,803**

*Covers full 12-month Azure rollout, security hardening, Singpass readiness, development effort, and 15% safety buffer. 1-Year Reserved Instances after Month 3 can further reduce cloud spend by 28%–35%.*
"""


def generate_docx() -> tuple[Path, Path]:
    DELIV_DIR.mkdir(parents=True, exist_ok=True)
    has_qr = QR_PNG_PATH.exists()

    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Default Extension="png" ContentType="image/png"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
        '<Override PartName="/word/header1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"/>'
        '<Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/>'
        '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
        '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>'
        "</Types>"
    )

    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
        '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>'
        "</Relationships>"
    )

    img_rel = (
        '<Relationship Id="rId5" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/qr_public.png"/>'
        if has_qr
        else ""
    )
    doc_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/header" Target="header1.xml"/>'
        '<Relationship Id="rId4" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer1.xml"/>'
        f"{img_rel}"
        "</Relationships>"
    )

    core_props = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/">'
        "<dc:title>Feasibility Report: Cloud Transformation Strategy for SkillPulse Singpass</dc:title>"
        "<dc:subject>Group Capstone Project — Microsoft Azure</dc:subject>"
        "<dc:creator>Hanita Binte Ab Hamid, Arun Karuppiah, Adam Leong Toong Chit</dc:creator>"
        "</cp:coreProperties>"
    )

    app_props = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
        "<Application>SkillPulse Python Report Generator</Application>"
        "</Properties>"
    )

    xml_files = {
        "[Content_Types].xml": content_types,
        "_rels/.rels": root_rels,
        "word/_rels/document.xml.rels": doc_rels,
        "word/document.xml": build_document_xml(include_qr=has_qr),
        "word/styles.xml": build_styles_xml(),
        "word/header1.xml": build_header_xml(),
        "word/footer1.xml": build_footer_xml(),
        "docProps/core.xml": core_props,
        "docProps/app.xml": app_props,
    }

    for content in xml_files.values():
        ET.fromstring(content.encode("utf-8"))

    with zipfile.ZipFile(OUT_DOCX, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, content in xml_files.items():
            zf.writestr(name, content.encode("utf-8"))
        if has_qr:
            zf.write(QR_PNG_PATH, "word/media/qr_public.png")

    OUT_MD.write_text(build_markdown_copy(), encoding="utf-8")
    return OUT_DOCX, OUT_MD


def verify_docx(docx_path: Path) -> dict[str, int | bool]:
    with zipfile.ZipFile(docx_path, "r") as zf:
        names = set(zf.namelist())
        for name in names:
            if name.endswith((".xml", ".rels")):
                ET.fromstring(zf.read(name))
        rels_root = ET.fromstring(zf.read("word/_rels/document.xml.rels"))
        rel_ids = set()
        for rel in rels_root:
            rel_ids.add(rel.attrib["Id"])
            assert f"word/{rel.attrib['Target']}" in names, f"Missing word/{rel.attrib['Target']}"
        doc_xml = zf.read("word/document.xml").decode("utf-8")
        for ref in ("rId3", "rId4", "rId5"):
            if ref in doc_xml:
                assert ref in rel_ids, f"Dangling {ref}"
        has_png = "word/media/qr_public.png" in names and zf.read("word/media/qr_public.png").startswith(b"\x89PNG\r\n\x1a\n")
        return {"parts": len(names), "rels_valid": True, "qr_embedded": has_png}


if __name__ == "__main__":
    docx_p, md_p = generate_docx()
    check = verify_docx(docx_p)
    print(f"Generated DOCX: {docx_p} ({docx_p.stat().st_size:,} bytes) | Verified: {check}")
    print(f"Generated MD:   {md_p} ({md_p.stat().st_size:,} bytes)")
