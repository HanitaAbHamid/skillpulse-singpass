# SkillPulse Singpass (Python Edition)

**Singpass-Only Singapore Career Match Engine, Real-Time Event Dashboard, SkillsFuture $4,000 Level-Up Subsidy Calculator, and Vendor / Partner / Supplier Portal** — built 100% with **Python** (zero external dependencies) as a cross-device **Progressive Web App (PWA)** with **Dark / Light Mode** and **Scannable QR Code** sharing.
Live Demo: https://app-skillpulse-hanita-dev-fcbfe847e4e7.azurewebsites.net/

---

## Key Capabilities

1. **Singpass-Only Frictionless Login**
   - Clean dedicated Singpass sign-in screen with zero password clutter.
   - Works immediately in **Singpass OIDC Sandbox** mode (QR scan + 1-tap Singapore Citizen, $4,000 Level-Up Mid-Career, Hiring Partner, and SSG Training Vendor identities) with **Live Singpass OIDC + PKCE (`S256`)** env hooks ready in `app.py` / `.env.example`.
2. **Mobile-Responsive PWA + Instant Dark / Light Mode**
   - Adaptive desktop sidebar, iPad/tablet split layout, and native-feeling mobile bottom navigation with safe-area support.
   - Installable via **Add to Home Screen** (`manifest.webmanifest` + `sw.js` service worker).
   - Zero-FOUC Dark / Light / System mode toggle across login and app views.
3. **Real-Time Notifications, Live Dashboards & Event-Driven Bus**
   - Multi-threaded Python **Server-Sent Events (`GET /api/events`)** Event Bus broadcasting real-time toasts, KPI updates, and live event streams across connected desktops, iPads, and phones.
   - Publishing a Partner Role or Vendor Course immediately evaluates candidates and dispatches real-time match alerts.
4. **Vendor, Partner & Supplier-Facing Portal**
   - **Training Vendors / SSG Suppliers**: Publish SkillsFuture courses, monitor live cohort seat capacity, and approve/waitlist Singpass MyInfo seat reservations.
   - **Supplier RFQs & Quotes**: Broadcast corporate training supply RFQs and dispatch instant supplier quotes.
   - **Hiring Partners**: Publish weighted roles, inspect TAFEP blind-first Singpass-verified talent cards, and shortlist/extend offers with live candidate notifications.
5. **Scannable QR Code Access (`qr-codes/`)**
   - Built-in pure-Python **ISO/IEC 18004 QR Code Generator** (`qr_generator.py`) creates high-contrast `.png` and `.svg` QR codes — plus an interactive **QR Code Share** button inside the app.

---

## Quick Start (Python — Zero `pip install` Needed)

```bash
python app.py
```

Open on your devices:
- **Desktop**: `http://localhost:8080`
- **iPad / Mobile (same Wi-Fi)**: scan `qr-codes/skillpulse-local-lan-qr.png` or open the LAN URL shown in your terminal.

---

## Build Public GitHub Pages Bundle & QR Codes

```bash
python build_gh_pages.py --public-url https://hanitaabhamid.github.io/skillpulse-singpass/
```

## Run Automated Tests

```bash
python -m unittest discover -s tests -v
```
