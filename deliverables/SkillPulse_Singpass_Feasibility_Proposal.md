# Feasibility Report: Cloud Transformation Strategy for SkillPulse Singpass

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
