/* SkillPulse Singpass — Interactive Cross-Device PWA Application
 * Supports BOTH live Python REST + SSE backend AND seamless GitHub Pages static fallback. */
(function () {
  "use strict";

  const DEFAULT_PUBLIC_URL = "https://hanitaabhamid.github.io/skillpulse-singpass/";
  const TIER_WEIGHTS = { verified: 1.0, evidenced: 0.9, claimed: 0.75 };

  const state = {
    staticMode: Boolean(window.__SKILLPULSE_STATIC_DATA__),
    authenticated: false,
    selectedPersonaId: "sg-hanita",
    activeTab: "pulse",
    activeVendorSubtab: "supplier",
    matchQuery: "",
    matchWorkMode: "all",
    matchMinScore: 0,
    lastResumeScan: null,
    workspace: null,
    personas: [],
    serverInfo: {
      local_url: window.location.origin,
      lan_url: window.location.origin,
      public_url: DEFAULT_PUBLIC_URL,
      singpass: { mode: "sandbox", live_ready: false },
    },
    sse: null,
    deferredInstallPrompt: null,
  };

  /* ==================== THEME (DARK / LIGHT / SYSTEM) ==================== */
  const SUN_SVG = '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/></svg>';
  const MOON_SVG = '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>';

  function getResolvedTheme() {
    return document.documentElement.getAttribute("data-theme") === "light" ? "light" : "dark";
  }

  function applyTheme(mode, persist = true) {
    const prefersDark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
    const resolved = mode === "system" ? (prefersDark ? "dark" : "light") : mode;
    document.documentElement.setAttribute("data-theme", resolved);
    const meta = document.getElementById("meta-theme-color");
    if (meta) meta.setAttribute("content", resolved === "dark" ? "#0b0e17" : "#f5f7fb");
    document.querySelectorAll(".theme-icon-slot").forEach((el) => {
      el.innerHTML = resolved === "dark" ? SUN_SVG : MOON_SVG;
    });
    if (persist) {
      localStorage.setItem("sp_theme", mode);
      if (state.authenticated && !state.staticMode) {
        apiFetch("/api/profile", { method: "POST", body: JSON.stringify({ theme: mode }) }).catch(() => {});
      }
    }
  }

  function toggleTheme() {
    const next = getResolvedTheme() === "dark" ? "light" : "dark";
    applyTheme(next, true);
    showToast(`Switched to ${next === "dark" ? "Dark" : "Light"} Mode`, "Theme saved for desktop, iPad & mobile.");
  }

  /* ==================== TOAST NOTIFICATIONS ==================== */
  function showToast(title, detail, kind = "default") {
    const host = document.getElementById("toast-container");
    if (!host) return;
    const el = document.createElement("div");
    el.className = `toast ${kind === "vendor" ? "toast-vendor" : kind === "singpass" ? "toast-singpass" : ""}`;
    el.innerHTML = `<strong>${esc(title)}</strong><span>${esc(detail || "")}</span>`;
    host.prepend(el);
    setTimeout(() => {
      el.style.opacity = "0";
      el.style.transform = "translateY(-6px)";
      el.style.transition = "all 0.25s ease";
      setTimeout(() => el.remove(), 260);
    }, 4500);
  }

  function esc(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  /* ==================== STATIC GITHUB PAGES FALLBACK ENGINE ==================== */
  const StaticEngine = {
    STORAGE_KEY: "skillpulse_static_store_v3",
    store: null,

    init() {
      const saved = localStorage.getItem(this.STORAGE_KEY);
      if (saved) {
        try {
          this.store = JSON.parse(saved);
          return;
        } catch (e) {}
      }
      this.store = JSON.parse(JSON.stringify(window.__SKILLPULSE_STATIC_DATA__));
      this.save();
    },

    save() {
      try {
        localStorage.setItem(this.STORAGE_KEY, JSON.stringify(this.store));
      } catch (e) {}
    },

    computeSubsidy(course, user) {
      const fullFee = Number(course.full_fee_sgd);
      const res = user.residency || "SC";
      const age = Number(user.age || 30);
      let rate = 0;
      let label = "Standard Tuition (EP)";
      if (res === "SC" && age >= 40) { rate = 0.9; label = "90% MCES (Age 40+ SC)"; }
      else if (res === "SC") { rate = 0.7; label = "70% SSG Baseline (SC)"; }
      else if (res === "PR") { rate = 0.7; label = "70% SSG Baseline (PR)"; }
      if (course.wsg_ccp && (res === "SC" || res === "PR")) {
        rate = Math.max(rate, 0.9);
        label = "Up to 90% WSG CCP Funding";
      }
      const afterSsg = Math.round(fullFee * (1 - rate) * 100) / 100;
      const lvl = course.levelup_eligible ? Math.min(afterSsg, Number(user.levelup_credit_sgd || 0)) : 0;
      const rem = Math.round((afterSsg - lvl) * 100) / 100;
      const sf = res === "SC" ? Math.min(rem, Number(user.skillsfuture_credit_sgd || 0)) : 0;
      const net = Math.max(0, Math.round((rem - sf) * 100) / 100);
      return {
        full_fee_sgd: fullFee,
        ssg_subsidy_pct: Math.round(rate * 100),
        ssg_subsidy_sgd: Math.round((fullFee - afterSsg) * 100) / 100,
        after_ssg_sgd: afterSsg,
        levelup_used_sgd: lvl,
        skillsfuture_used_sgd: sf,
        net_out_of_pocket_sgd: net,
        scheme_label: label,
      };
    },

    evaluateJob(job, user) {
      const map = new Map((user.skills || []).map((s) => [s.name.trim().toLowerCase(), s]));
      const reqs = job.required_skills || [];
      const totalW = reqs.reduce((acc, s) => acc + Number(s.weight || 1), 0) || 1;
      let earned = 0;
      const matched = [];
      const missing = [];
      for (const req of reqs) {
        const hit = map.get(req.name.trim().toLowerCase());
        if (hit) {
          earned += Number(req.weight || 1) * (TIER_WEIGHTS[hit.tier] || 0.85);
          matched.push({ name: req.name, category: req.category, tier: hit.tier, weight: req.weight });
        } else {
          missing.push({ name: req.name, category: req.category, weight: req.weight });
        }
      }
      const skillsScore = Math.round(Math.min(1, earned / totalW) * 70 * 10) / 10;
      const targetSal = Number(user.target_salary_sgd || 7500);
      const salaryScore = job.salary_max_sgd >= targetSal
        ? (job.salary_min_sgd >= targetSal * 0.9 ? 15 : 13)
        : Math.round(Math.max(0, job.salary_max_sgd / Math.max(targetSal, 1)) * 15 * 10) / 10;
      const prefMode = (user.preferred_work_mode || "Hybrid").toLowerCase();
      const jobMode = (job.work_mode || "Hybrid").toLowerCase();
      let loc = (jobMode === "remote" || jobMode === prefMode) ? 7 : (jobMode === "hybrid" ? 5.5 : 3.5);
      loc += (!user.district || job.district.toLowerCase().includes(user.district.toLowerCase().split("/")[0].trim())) ? 3 : 1.5;
      loc = Math.min(10, Math.round(loc * 10) / 10);
      const pass = (user.residency === "SC" || user.residency === "PR") ? 5 : 3.5;
      const score = Math.min(100, Math.round(skillsScore + salaryScore + loc + pass));

      const recCourses = [];
      const seen = new Set();
      for (const miss of missing) {
        for (const c of this.store.courses) {
          if ((c.skills_covered || []).some((x) => x.toLowerCase() === miss.name.toLowerCase()) && !seen.has(c.id)) {
            seen.add(c.id);
            const gain = Math.round((Number(miss.weight || 1) / totalW) * 70);
            recCourses.push({
              ...c,
              unlocks_skill: miss.name,
              projected_gain_pct: gain,
              projected_score: Math.min(100, score + gain),
              subsidy: this.computeSubsidy(c, user),
            });
          }
        }
      }
      return {
        job,
        match_score: score,
        breakdown: { skills: skillsScore, skills_max: 70, salary: salaryScore, salary_max: 15, location: loc, location_max: 10, singpass: pass, singpass_max: 5 },
        matched_skills: matched,
        missing_skills: missing,
        is_one_skill_away: missing.length === 1 && score >= 60,
        recommended_courses: recCourses,
      };
    },

    pushEvent(type, title, detail, category, actor) {
      const evt = {
        id: Date.now(),
        type,
        title,
        detail,
        category,
        actor,
        timestamp: new Date().toISOString().replace(/\.\d+Z$/, "Z"),
      };
      this.store.live_events.unshift(evt);
      this.store.live_events = this.store.live_events.slice(0, 25);
      this.store.audit.entries.unshift({
        id: this.store.audit.total_entries + 1,
        actor_label: actor,
        action: type,
        detail,
        entry_hash: Array.from({ length: 64 }, () => Math.floor(Math.random() * 16).toString(16)).join(""),
        created_at: evt.timestamp,
      });
      this.store.audit.total_entries += 1;
      this.save();
      return evt;
    },

    buildWorkspace(userId) {
      const user = this.store.users.find((u) => u.id === userId) || this.store.users[0];
      const matches = this.store.jobs
        .map((j) => this.evaluateJob(j, user))
        .sort((a, b) => b.match_score - a.match_score);
      const courses = this.store.courses.map((c) => ({ ...c, subsidy: this.computeSubsidy(c, user) }));
      return {
        authenticated: true,
        user,
        personas: this.store.users,
        matches,
        courses,
        applications: this.store.applications.filter((a) => a.user_id === user.id),
        partner_applications: this.store.applications,
        employer_candidates: this.store.employer_candidates,
        vendor_enrollments: this.store.vendor_enrollments,
        vendor_rfqs: this.store.vendor_rfqs,
        alert_rules: this.store.alert_rules.filter((r) => r.user_id === user.id),
        notifications: this.store.notifications.filter((n) => n.user_id === user.id || n.user_id === "all"),
        audit: this.store.audit,
        live_metrics: {
          active_jobs: this.store.jobs.length,
          ssg_courses: this.store.courses.length,
          myinfo_applications: this.store.applications.length,
          vendor_enrollments: this.store.vendor_enrollments.length,
          open_rfqs: this.store.vendor_rfqs.filter((r) => r.status === "Open RFQ").length,
          rfq_pipeline_sgd: this.store.vendor_rfqs.reduce((s, r) => s + Number(r.budget_sgd || 0), 0),
          audit_events: this.store.audit.total_entries,
        },
        live_events: this.store.live_events,
        server_info: {
          local_url: window.location.href,
          lan_url: window.location.href,
          public_url: DEFAULT_PUBLIC_URL,
          singpass: { mode: "sandbox", live_ready: false },
          sse_clients: 1,
        },
      };
    },
  };

  /* ==================== API TRANSPORT ==================== */
  async function apiFetch(url, options = {}) {
    const res = await fetch(url, {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    return data;
  }

  /* ==================== REAL-TIME SSE CONNECTION ==================== */
  function connectSSE() {
    if (state.staticMode) {
      const el = document.getElementById("sse-status-text");
      if (el) el.textContent = "Live Event Engine";
      return;
    }
    if (state.sse) {
      state.sse.close();
      state.sse = null;
    }
    try {
      const es = new EventSource("/api/events");
      state.sse = es;
      es.addEventListener("connected", () => {
        const el = document.getElementById("sse-status-text");
        if (el) el.textContent = "Live SSE Connected";
      });
      es.addEventListener("domain", (msg) => {
        try {
          const evt = JSON.parse(msg.data);
          if (state.workspace) {
            state.workspace.live_events = [evt, ...(state.workspace.live_events || [])].slice(0, 25);
            renderLiveEventFeed();
            showToast(evt.title, evt.detail, evt.category === "vendor" ? "vendor" : evt.category === "auth" ? "singpass" : "default");
            // Silently refresh workspace metrics & notifications
            apiFetch("/api/bootstrap")
              .then((ws) => {
                if (ws.authenticated) {
                  state.workspace = ws;
                  renderAllWorkspace();
                }
              })
              .catch(() => {});
          }
        } catch (e) {}
      });
      es.onerror = () => {
        const el = document.getElementById("sse-status-text");
        if (el) el.textContent = "Reconnecting SSE...";
      };
    } catch (e) {}
  }

  /* ==================== BOOTSTRAP & SINGPASS AUTH ==================== */
  async function boot() {
    applyTheme(localStorage.getItem("sp_theme") || "system", false);
    bindStaticEvents();
    registerPWA();

    if (state.staticMode) {
      StaticEngine.init();
      state.personas = StaticEngine.store.users;
      const savedUid = localStorage.getItem("sp_static_uid");
      if (savedUid) {
        enterWorkspace(StaticEngine.buildWorkspace(savedUid));
      } else {
        showAuthGate();
      }
      return;
    }

    try {
      const data = await apiFetch("/api/bootstrap");
      state.personas = data.personas || [];
      state.serverInfo = data.server_info || state.serverInfo;
      if (data.authenticated) {
        enterWorkspace(data);
      } else {
        showAuthGate();
      }
    } catch (err) {
      if (window.__SKILLPULSE_STATIC_DATA__) {
        state.staticMode = true;
        StaticEngine.init();
        state.personas = StaticEngine.store.users;
        showAuthGate();
      } else {
        showToast("Connection issue", err.message, "singpass");
      }
    }
  }

  function showAuthGate() {
    state.authenticated = false;
    document.getElementById("auth-gate").classList.remove("hidden");
    document.getElementById("app-shell").classList.add("hidden");
    renderSingpassAuthCard();
  }

  function renderSingpassAuthCard() {
    const modeBadge = document.getElementById("sp-mode-badge");
    const isLive = state.serverInfo?.singpass?.mode === "live";
    if (modeBadge) {
      modeBadge.textContent = isLive ? "Singpass Live OIDC" : "Singpass OIDC Sandbox";
    }

    // Render real scannable QR code on the Singpass login card
    const qrTarget = state.serverInfo?.lan_url || window.location.href;
    const qrWrap = document.getElementById("sp-login-qr-wrap");
    if (qrWrap && window.SkillPulseQR) {
      qrWrap.innerHTML = window.SkillPulseQR.renderSvg(qrTarget, 100, "#0f172a", "#ffffff");
    }

    const list = document.getElementById("persona-list");
    if (!list) return;
    list.innerHTML = state.personas
      .map((p) => {
        const selected = p.id === state.selectedPersonaId;
        const roleTag =
          p.role === "vendor"
            ? '<span class="badge badge-amber">Training Vendor</span>'
            : p.role === "partner"
              ? '<span class="badge badge-partner">Hiring Partner</span>'
              : Number(p.levelup_credit_sgd) > 0
                ? '<span class="badge badge-verified">$4k Level-Up</span>'
                : '<span class="badge badge-verified">' + esc(p.residency) + " Candidate</span>";
        return `
          <button type="button" class="persona-option ${selected ? "selected" : ""}" data-persona-id="${esc(p.id)}">
            <div>
              <strong>${esc(p.full_name)}</strong>
              <small>${esc(p.masked_nric)} • ${esc(p.org_name || p.headline)}</small>
            </div>
            ${roleTag}
          </button>`;
      })
      .join("");

    list.querySelectorAll(".persona-option").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.selectedPersonaId = btn.dataset.personaId;
        renderSingpassAuthCard();
      });
    });

    const chosen = state.personas.find((p) => p.id === state.selectedPersonaId);
    const lbl = document.getElementById("singpass-btn-label");
    if (lbl && chosen) {
      lbl.textContent = `Log in with Singpass as ${chosen.full_name.split(" ")[0]}`;
    }
  }

  async function loginWithSingpass(personaId) {
    const targetId = personaId || state.selectedPersonaId || "sg-hanita";
    if (state.serverInfo?.singpass?.live_ready && state.serverInfo?.singpass?.authorize_url) {
      window.location.href = state.serverInfo.singpass.authorize_url;
      return;
    }

    if (state.staticMode) {
      localStorage.setItem("sp_static_uid", targetId);
      const u = StaticEngine.store.users.find((x) => x.id === targetId);
      StaticEngine.pushEvent(
        "SINGPASS_LOGIN",
        `Singpass Sign-In: ${u.full_name}`,
        `Verified ${u.residency} (${u.masked_nric}) authenticated via Singpass Sandbox.`,
        "auth",
        u.masked_nric
      );
      enterWorkspace(StaticEngine.buildWorkspace(targetId));
      return;
    }

    try {
      const ws = await apiFetch("/api/auth/singpass", {
        method: "POST",
        body: JSON.stringify({ persona_id: targetId, method: "singpass_qr_sandbox" }),
      });
      enterWorkspace(ws);
    } catch (err) {
      showToast("Singpass Login Failed", err.message, "singpass");
    }
  }

  async function logoutSingpass() {
    if (state.sse) {
      state.sse.close();
      state.sse = null;
    }
    if (state.staticMode) {
      localStorage.removeItem("sp_static_uid");
    } else {
      await apiFetch("/api/auth/logout", { method: "POST" }).catch(() => {});
    }
    document.getElementById("switch-modal").classList.add("hidden");
    showAuthGate();
    showToast("Signed Out", "Your Singpass session has been revoked.", "singpass");
  }

  function enterWorkspace(ws) {
    state.authenticated = true;
    state.workspace = ws;
    state.personas = ws.personas || state.personas;
    state.serverInfo = ws.server_info || state.serverInfo;

    document.getElementById("auth-gate").classList.add("hidden");
    document.getElementById("app-shell").classList.remove("hidden");

    // Auto-open Partner/Vendor Portal when signing in as a Vendor or Hiring Partner
    if (ws.user.role === "vendor") {
      switchTab("vendor");
      switchVendorSubtab("supplier");
    } else if (ws.user.role === "partner") {
      switchTab("vendor");
      switchVendorSubtab("hiring");
    } else {
      switchTab("pulse");
    }

    renderAllWorkspace();
    connectSSE();
    showToast(
      `Welcome, ${ws.user.full_name}`,
      `Singpass MyInfo verified (${ws.user.masked_nric} • ${ws.user.residency})`,
      "singpass"
    );
  }

  /* ==================== TAB & SUBTAB NAVIGATION ==================== */
  const TAB_TITLES = {
    pulse: "Live Pulse Dashboard",
    matches: "Explainable Job Matches",
    skillsfuture: "SkillsFuture & $4,000 Level-Up",
    vendor: "Vendor, Partner & Supplier Portal",
    alerts: "Real-Time Alerts & PDPA Audit",
  };

  function switchTab(tabName) {
    state.activeTab = tabName;
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
    const target = document.getElementById(`tab-${tabName}`);
    if (target) target.classList.add("active");

    document.querySelectorAll("[data-tab]").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.tab === tabName);
    });
    const titleEl = document.getElementById("page-title");
    if (titleEl) titleEl.textContent = TAB_TITLES[tabName] || "SkillPulse SG";
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function switchVendorSubtab(sub) {
    state.activeVendorSubtab = sub;
    document.querySelectorAll(".subtab").forEach((b) => b.classList.toggle("active", b.dataset.subtab === sub));
    document.querySelectorAll(".subtab-panel").forEach((p) => p.classList.remove("active"));
    const panel = document.getElementById(`vendor-sub-${sub}`);
    if (panel) panel.classList.add("active");
  }

  /* ==================== RENDERING WORKSPACE ==================== */
  function renderAllWorkspace() {
    if (!state.workspace) return;
    renderSidebarUser();
    renderUnreadBadges();
    renderPulseTab();
    renderMatchesTab();
    renderSkillsFutureTab();
    renderVendorTab();
    renderAlertsTab();
  }

  function renderSidebarUser() {
    const u = state.workspace.user;
    const initials = u.full_name
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((s) => s[0].toUpperCase())
      .join("");
    document.getElementById("user-initials").textContent = initials || "SG";
    document.getElementById("sidebar-user-name").textContent = u.full_name;
    document.getElementById("sidebar-user-nric").textContent = `${u.masked_nric} • ${u.residency} • ${u.role.toUpperCase()}`;
  }

  function renderUnreadBadges() {
    const unread = (state.workspace.notifications || []).filter((n) => !n.is_read).length;
    const dot = document.getElementById("header-unread-dot");
    const pill = document.getElementById("sidebar-unread-pill");
    [dot, pill].forEach((el) => {
      if (!el) return;
      el.textContent = String(unread);
      el.classList.toggle("hidden", unread === 0);
    });
  }

  function renderPulseTab() {
    const ws = state.workspace;
    const u = ws.user;
    const m = ws.live_metrics;
    const topMatch = ws.matches[0]?.match_score || 0;
    const oneAway = ws.matches.filter((x) => x.is_one_skill_away).length;

    document.getElementById("live-kpi-grid").innerHTML = `
      <div class="kpi-card">
        <span class="kpi-label">Top Job Match Score</span>
        <div class="kpi-value">${topMatch}%</div>
        <span class="kpi-sub">${oneAway} role(s) 1-Skill-Away</span>
      </div>
      <div class="kpi-card">
        <span class="kpi-label">SkillsFuture + Level-Up</span>
        <div class="kpi-value">$${(Number(u.skillsfuture_credit_sgd) + Number(u.levelup_credit_sgd)).toLocaleString()}</div>
        <span class="kpi-sub">${u.residency === "SC" && u.age >= 40 ? "90% MCES Active" : "70% SSG Subsidy"}</span>
      </div>
      <div class="kpi-card">
        <span class="kpi-label">Partner Roles &amp; Courses</span>
        <div class="kpi-value">${m.active_jobs} / ${m.ssg_courses}</div>
        <span class="kpi-sub">${m.vendor_enrollments} active seat bookings</span>
      </div>
      <div class="kpi-card">
        <span class="kpi-label">Supplier RFQ Pipeline</span>
        <div class="kpi-value">$${Math.round(m.rfq_pipeline_sgd / 1000)}k</div>
        <span class="kpi-sub">${m.open_rfqs} open RFQ • ${m.audit_events} PDPA logs</span>
      </div>
    `;

    document.getElementById("myinfo-card-body").innerHTML = `
      <div class="myinfo-grid">
        <div class="myinfo-cell"><span>Full Name (Singpass)</span><strong>${esc(u.full_name)}</strong></div>
        <div class="myinfo-cell"><span>PDPA-Masked NRIC</span><strong class="mono">${esc(u.masked_nric)}</strong></div>
        <div class="myinfo-cell"><span>Residency &amp; Work Pass</span><strong>${u.residency === "SC" ? "Singapore Citizen (SC)" : "Permanent Resident (PR)"}</strong></div>
        <div class="myinfo-cell"><span>Target Monthly SGD</span><strong>$${Number(u.target_salary_sgd).toLocaleString()} • ${esc(u.preferred_work_mode)}</strong></div>
      </div>
      <div class="opencerts-list">
        ${(u.opencerts || [])
          .map(
            (cert) => `
          <div class="opencert-item">
            <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.2"><path d="m9 12 2 2 4-4"/><circle cx="12" cy="12" r="9"/></svg>
            <span>${esc(cert)}</span>
          </div>`
          )
          .join("")}
      </div>
    `;

    renderLiveEventFeed();

    document.getElementById("pulse-top-matches").innerHTML = ws.matches
      .slice(0, 3)
      .map((item) => {
        const j = item.job;
        const scoreCls = item.match_score >= 80 ? "" : item.match_score >= 65 ? "mid" : "low";
        return `
          <div class="list-item-card">
            <div class="list-item-top">
              <div>
                <strong>${esc(j.title)}</strong>
                <div class="job-meta">${esc(j.company)} • ${esc(j.district)}</div>
              </div>
              <div class="score-ring ${scoreCls}" style="min-width:50px;height:50px;font-size:0.95rem">${item.match_score}%</div>
            </div>
            <div class="job-meta">$${j.salary_min_sgd.toLocaleString()} – $${j.salary_max_sgd.toLocaleString()} / mo • ${esc(j.work_mode)}</div>
            ${
              item.is_one_skill_away
                ? `<span class="badge badge-amber">⚡ 1-Skill-Away: Unlock ${esc(item.missing_skills[0].name)}</span>`
                : `<span class="badge badge-verified">Ready for 1-Click MyInfo Apply</span>`
            }
          </div>`;
      })
      .join("");
  }

  function renderLiveEventFeed() {
    const host = document.getElementById("live-event-feed");
    if (!host || !state.workspace) return;
    const events = state.workspace.live_events || [];
    if (!events.length) {
      host.innerHTML = `<p class="muted">Listening for live events...</p>`;
      return;
    }
    host.innerHTML = events
      .map(
        (ev) => `
      <div class="event-row">
        <span class="event-dot cat-${esc(ev.category || "system")}"></span>
        <div style="min-width:0;flex:1">
          <strong>${esc(ev.title)}</strong>
          <p>${esc(ev.detail)}</p>
          <time>${esc(ev.actor)} • ${esc((ev.timestamp || "").replace("T", " ").replace("Z", " UTC"))}</time>
        </div>
      </div>`
      )
      .join("");
  }

  function renderMatchesTab() {
    const ws = state.workspace;
    const u = ws.user;
    const appliedIds = new Set((ws.applications || []).map((a) => a.job_id));

    // Render resume scan status banner
    renderResumeScanBanner();

    // Render interactive skills chips
    const chipsHost = document.getElementById("user-skills-chips");
    chipsHost.innerHTML = (u.skills || [])
      .map(
        (sk) => `
      <span class="skill-pill matched">
        ${esc(sk.name)} <small style="opacity:0.75">(${esc(sk.tier)})</small>
        <button type="button" data-remove-skill="${esc(sk.name)}" aria-label="Remove ${esc(sk.name)}">×</button>
      </span>`
      )
      .join("");

    chipsHost.querySelectorAll("[data-remove-skill]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const name = btn.dataset.removeSkill;
        const nextSkills = (u.skills || []).filter((s) => s.name !== name);
        saveUserSkills(nextSkills);
      });
    });

    // Filter matches
    const q = state.matchQuery.trim().toLowerCase();
    const filtered = ws.matches.filter((item) => {
      if (item.match_score < state.matchMinScore) return false;
      if (state.matchWorkMode !== "all" && item.job.work_mode !== state.matchWorkMode) return false;
      if (q) {
        const hay = `${item.job.title} ${item.job.company} ${item.job.district} ${item.job.sector} ${(item.job.required_skills || []).map((s) => s.name).join(" ")}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    const list = document.getElementById("matches-list");
    if (!filtered.length) {
      list.innerHTML = `<div class="card"><p class="muted">No Singapore roles match this threshold (${state.matchMinScore}%). Lower the slider or add skills above.</p></div>`;
      return;
    }

    list.innerHTML = filtered
      .map((item) => {
        const j = item.job;
        const b = item.breakdown;
        const isApplied = appliedIds.has(j.id);
        const scoreCls = item.match_score >= 80 ? "" : item.match_score >= 65 ? "mid" : "low";
        const unlockCourse = item.recommended_courses[0];
        return `
          <article class="job-card">
            <div class="job-top">
              <div>
                <h4>${esc(j.title)}</h4>
                <div class="job-meta">${esc(j.company)} (UEN ${esc(j.company_uen)}) • ${esc(j.district)} • ${esc(j.work_mode)}</div>
                <div class="job-meta" style="margin-top:3px;font-weight:700;color:var(--text)">
                  $${j.salary_min_sgd.toLocaleString()} – $${j.salary_max_sgd.toLocaleString()} SGD / month
                  <span class="badge badge-muted" style="margin-left:6px">${esc(j.mcf_job_id)}</span>
                </div>
              </div>
              <div class="score-ring ${scoreCls}">
                ${item.match_score}%
                <small>Match</small>
              </div>
            </div>

            <p class="muted" style="margin:0">${esc(j.summary)}</p>

            <div class="breakdown-bars">
              <div>
                <div class="b-item-head"><span>Skills Weight</span><span>${b.skills}/${b.skills_max}</span></div>
                <div class="progress-track"><div class="progress-fill" style="width:${(b.skills / b.skills_max) * 100}%"></div></div>
              </div>
              <div>
                <div class="b-item-head"><span>SGD Salary Fit</span><span>${b.salary}/${b.salary_max}</span></div>
                <div class="progress-track"><div class="progress-fill" style="width:${(b.salary / b.salary_max) * 100}%"></div></div>
              </div>
              <div>
                <div class="b-item-head"><span>District &amp; Mode</span><span>${b.location}/${b.location_max}</span></div>
                <div class="progress-track"><div class="progress-fill" style="width:${(b.location / b.location_max) * 100}%"></div></div>
              </div>
              <div>
                <div class="b-item-head"><span>Singpass Residency</span><span>${b.singpass}/${b.singpass_max}</span></div>
                <div class="progress-track"><div class="progress-fill" style="width:${(b.singpass / b.singpass_max) * 100}%"></div></div>
              </div>
            </div>

            <div class="skills-chip-wrap" style="margin:0">
              ${item.matched_skills.map((s) => `<span class="skill-pill matched">✓ ${esc(s.name)}</span>`).join("")}
              ${item.missing_skills.map((s) => `<span class="skill-pill missing">+ Gap: ${esc(s.name)}</span>`).join("")}
            </div>

            ${
              unlockCourse
                ? `<div class="unlock-callout">
                    <strong>${item.is_one_skill_away ? "⚡ 1-Skill-Away Unlock:" : "Recommended Upskilling:"}</strong>
                    Complete <b>${esc(unlockCourse.title)}</b> (${esc(unlockCourse.provider)}) to boost score to
                    <b>${unlockCourse.projected_score}%</b> — Net Cash: <b>$${unlockCourse.subsidy.net_out_of_pocket_sgd.toFixed(0)} SGD</b>
                   </div>`
                : ""
            }

            <div class="job-actions">
              <span class="badge badge-verified">Singpass MyInfo Fast-Track</span>
              <button type="button" class="btn ${isApplied ? "btn-soft" : "btn-singpass"} btn-sm" data-apply-job="${j.id}" ${isApplied ? "disabled" : ""}>
                ${isApplied ? "✓ Applied via Singpass" : "1-Click Apply with Singpass"}
              </button>
            </div>
          </article>`;
      })
      .join("");

    list.querySelectorAll("[data-apply-job]").forEach((btn) => {
      btn.addEventListener("click", () => applyToJob(Number(btn.dataset.applyJob)));
    });
  }

  function renderSkillsFutureTab() {
    const ws = state.workspace;
    const u = ws.user;
    document.getElementById("subsidy-wallet-banner").innerHTML = `
      <div>
        <span class="badge badge-verified">Private Singpass MyInfo Subsidy Wallet</span>
        <h3 style="margin:8px 0 4px">${esc(u.full_name)} • ${u.residency === "SC" && u.age >= 40 ? "90% Mid-Career Enhanced Subsidy (MCES)" : "70% SSG Baseline Funding"}</h3>
        <p class="muted">Real-time net out-of-pocket fee calculations across SSG-approved Training Vendors.</p>
      </div>
      <div class="wallet-stats">
        <div class="wallet-stat"><span>SkillsFuture Credit</span><strong>$${Number(u.skillsfuture_credit_sgd).toLocaleString()}</strong></div>
        <div class="wallet-stat"><span>$4,000 Level-Up Top-Up</span><strong>$${Number(u.levelup_credit_sgd).toLocaleString()}</strong></div>
      </div>
    `;

    const grid = document.getElementById("courses-grid");
    grid.innerHTML = ws.courses
      .map((c) => {
        const s = c.subsidy;
        const left = Math.max(0, Number(c.seats_total) - Number(c.seats_filled));
        return `
          <article class="job-card">
            <div class="job-top">
              <div>
                <span class="badge badge-partner">${esc(c.provider)} • ${esc(c.code)}</span>
                <h4 style="margin-top:8px">${esc(c.title)}</h4>
                <div class="job-meta">${esc(c.duration)} • ${esc(c.next_intake)} • ${left} seats left</div>
              </div>
              <div class="score-ring" style="min-width:66px">
                $${s.net_out_of_pocket_sgd.toFixed(0)}
                <small>Net Cash</small>
              </div>
            </div>

            <div class="skills-chip-wrap" style="margin:0">
              ${(c.skills_covered || []).map((sk) => `<span class="skill-pill">${esc(sk)}</span>`).join("")}
              ${c.levelup_eligible ? '<span class="badge badge-verified">$4k Level-Up</span>' : ""}
              ${c.wsg_ccp ? '<span class="badge badge-cyan">WSG CCP 90%</span>' : ""}
            </div>

            <div class="subsidy-breakdown">
              <div class="sub-line"><span>Full Course Fee</span><span>$${s.full_fee_sgd.toLocaleString()}</span></div>
              <div class="sub-line"><span>${esc(s.scheme_label)} (-${s.ssg_subsidy_pct}%)</span><span>-$${s.ssg_subsidy_sgd.toLocaleString()}</span></div>
              ${s.levelup_used_sgd > 0 ? `<div class="sub-line"><span>$4,000 Level-Up Credit Applied</span><span>-$${s.levelup_used_sgd.toLocaleString()}</span></div>` : ""}
              ${s.skillsfuture_used_sgd > 0 ? `<div class="sub-line"><span>SkillsFuture Credit Applied</span><span>-$${s.skillsfuture_used_sgd.toLocaleString()}</span></div>` : ""}
              <div class="sub-line total"><span>Estimated Out-of-Pocket Cash</span><span>$${s.net_out_of_pocket_sgd.toFixed(2)} SGD</span></div>
            </div>

            <div class="job-actions">
              <span class="muted">Sends live booking to Vendor Portal</span>
              <button type="button" class="btn btn-emerald btn-sm" data-enroll-course="${c.id}">Reserve Seat via Singpass</button>
            </div>
          </article>`;
      })
      .join("");

    grid.querySelectorAll("[data-enroll-course]").forEach((btn) => {
      btn.addEventListener("click", () => reserveCourse(Number(btn.dataset.enrollCourse)));
    });
  }

  function renderVendorTab() {
    const ws = state.workspace;

    // 1. Vendor Learner Seat Reservations
    const enrHost = document.getElementById("vendor-enrollments-list");
    enrHost.innerHTML = (ws.vendor_enrollments || [])
      .map(
        (e) => `
      <div class="list-item-card">
        <div class="list-item-top">
          <div>
            <strong>${esc(e.course_title)}</strong>
            <div class="job-meta">${esc(e.learner_name)} (${esc(e.masked_nric)}) • ${esc(e.provider)}</div>
            <div class="job-meta">${esc(e.subsidy_scheme)} • Net: $${Number(e.net_payable_sgd).toFixed(0)} SGD</div>
          </div>
          <span class="badge ${e.status === "Confirmed Seat" ? "badge-verified" : "badge-amber"}">${esc(e.status)}</span>
        </div>
        <div class="list-item-actions">
          ${
            e.status !== "Confirmed Seat"
              ? `<button class="btn btn-emerald btn-xs" data-enr-id="${e.id}" data-enr-status="Confirmed Seat" type="button">Approve &amp; Confirm Seat</button>`
              : ""
          }
          ${
            e.status !== "Waitlisted"
              ? `<button class="btn btn-soft btn-xs" data-enr-id="${e.id}" data-enr-status="Waitlisted" type="button">Waitlist</button>`
              : ""
          }
        </div>
      </div>`
      )
      .join("") || '<p class="muted">No learner reservations yet.</p>';

    enrHost.querySelectorAll("[data-enr-id]").forEach((btn) => {
      btn.addEventListener("click", () => updateEnrollment(Number(btn.dataset.enrId), btn.dataset.enrStatus));
    });

    // 2. Vendor Cohort Occupancy Cards
    document.getElementById("vendor-cohort-table").innerHTML = (ws.courses || [])
      .map((c) => {
        const pct = Math.min(100, Math.round((c.seats_filled / Math.max(1, c.seats_total)) * 100));
        return `
          <div class="list-item-card">
            <strong>${esc(c.title)}</strong>
            <div class="job-meta">${esc(c.provider)} • ${esc(c.code)} • ${esc(c.next_intake)}</div>
            <div class="b-item-head"><span>Cohort Occupancy</span><span>${c.seats_filled}/${c.seats_total} seats (${pct}%)</span></div>
            <div class="progress-track"><div class="progress-fill" style="width:${pct}%"></div></div>
          </div>`;
      })
      .join("");

    // 3. Supplier RFQs & Quotes
    const rfqHost = document.getElementById("vendor-rfqs-list");
    rfqHost.innerHTML = (ws.vendor_rfqs || [])
      .map(
        (r) => `
      <div class="list-item-card">
        <div class="list-item-top">
          <div>
            <strong>${esc(r.title)}</strong>
            <div class="job-meta">${esc(r.partner_org)} (UEN ${esc(r.partner_uen)}) • ${esc(r.category)} • ${r.seats_or_units} units</div>
            <div class="job-meta">Target Budget: <b>$${Number(r.budget_sgd).toLocaleString()} SGD</b> ${r.vendor_quote_sgd > 0 ? `• Quoted: <b style="color:var(--emerald)">$${Number(r.vendor_quote_sgd).toLocaleString()} SGD</b>` : ""}</div>
            ${r.vendor_notes ? `<div class="job-meta">${esc(r.vendor_notes)}</div>` : ""}
          </div>
          <span class="badge ${r.status === "Open RFQ" ? "badge-amber" : "badge-verified"}">${esc(r.status)}</span>
        </div>
        ${
          r.status === "Open RFQ"
            ? `<div class="list-item-actions">
                <input type="number" id="quote-val-${r.id}" value="${Math.round(r.budget_sgd * 0.92)}" style="max-width:130px;min-height:34px;padding:6px 10px" />
                <button class="btn btn-primary btn-xs" data-submit-quote="${r.id}" type="button">Dispatch Supplier Quote</button>
              </div>`
            : ""
        }
      </div>`
      )
      .join("");

    rfqHost.querySelectorAll("[data-submit-quote]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = Number(btn.dataset.submitQuote);
        const inp = document.getElementById(`quote-val-${id}`);
        dispatchRfqQuote(id, Number(inp?.value || 15000));
      });
    });

    // 4. Hiring Partner Incoming Applications
    const pApps = document.getElementById("partner-apps-list");
    pApps.innerHTML = (ws.partner_applications || [])
      .map(
        (a) => `
      <div class="list-item-card">
        <div class="list-item-top">
          <div>
            <strong>${esc(a.job_title)}</strong>
            <div class="job-meta">${esc(a.masked_nric || "S****821E")} (${esc(a.residency || "SC")}) • Match Score: <b>${a.match_score}%</b></div>
          </div>
          <span class="badge badge-partner">${esc(a.status)}</span>
        </div>
        <div class="list-item-actions">
          <button class="btn btn-emerald btn-xs" data-app-id="${a.id}" data-app-status="Shortlisted for Interview" type="button">Shortlist</button>
          <button class="btn btn-primary btn-xs" data-app-id="${a.id}" data-app-status="Offer Extended" type="button">Extend Offer</button>
        </div>
      </div>`
      )
      .join("") || '<p class="muted">No incoming applications yet.</p>';

    pApps.querySelectorAll("[data-app-id]").forEach((btn) => {
      btn.addEventListener("click", () => updatePartnerAppStatus(Number(btn.dataset.appId), btn.dataset.appStatus));
    });

    // 5. Blind-First Talent Pool
    document.getElementById("partner-candidates-grid").innerHTML = (ws.employer_candidates || [])
      .map(
        (c) => `
      <div class="list-item-card">
        <div class="list-item-top">
          <strong>${esc(c.blind_id)}</strong>
          <span class="badge badge-verified">${esc(c.residency)} Verified</span>
        </div>
        <div class="job-meta">${esc(c.headline)}</div>
        <div class="job-meta">${esc(c.district)} • ${esc(c.preferred_work_mode)} • ${c.opencerts_count} OpenCerts</div>
        <div class="skills-chip-wrap" style="margin:0">
          ${(c.skills || []).slice(0, 4).map((s) => `<span class="skill-pill matched">${esc(s.name)}</span>`).join("")}
        </div>
      </div>`
      )
      .join("");
  }

  function renderAlertsTab() {
    const ws = state.workspace;
    const rulesHost = document.getElementById("alert-rules-list");
    rulesHost.innerHTML = (ws.alert_rules || [])
      .map(
        (r) => `
      <div class="list-item-card">
        <div class="list-item-top">
          <div>
            <strong>Keyword: "${esc(r.keyword)}" • Score ≥ ${r.min_score}%</strong>
            <div class="job-meta">${esc(r.channel)}</div>
          </div>
          <button class="btn btn-ghost btn-xs" data-del-rule="${r.id}" type="button">Remove</button>
        </div>
      </div>`
      )
      .join("") || '<p class="muted">No alert rules armed yet.</p>';

    rulesHost.querySelectorAll("[data-del-rule]").forEach((btn) => {
      btn.addEventListener("click", () => deleteAlertRule(Number(btn.dataset.delRule)));
    });

    const nHost = document.getElementById("notifications-list");
    nHost.innerHTML = (ws.notifications || [])
      .map(
        (n) => `
      <div class="list-item-card" style="${n.is_read ? "opacity:0.7" : "border-color:var(--indigo)"}">
        <div class="list-item-top">
          <strong>${esc(n.title)}</strong>
          ${!n.is_read ? '<span class="badge badge-sandbox">New</span>' : '<span class="badge badge-muted">Read</span>'}
        </div>
        <div class="job-meta">${esc(n.body)}</div>
      </div>`
      )
      .join("") || '<p class="muted">All caught up!</p>';

    const audit = ws.audit || { chain_verified: true, total_entries: 0, entries: [] };
    const badge = document.getElementById("audit-chain-badge");
    badge.textContent = audit.chain_verified
      ? `✓ SHA-256 Chain Verified (${audit.total_entries} logs)`
      : "Chain Integrity Warning";

    document.getElementById("audit-log-list").innerHTML = (audit.entries || [])
      .slice(0, 15)
      .map(
        (a) => `
      <div class="audit-item">
        <div class="audit-head">
          <span><strong>${esc(a.action)}</strong> — ${esc(a.actor_label)}</span>
          <span class="muted">${esc((a.created_at || "").replace("T", " ").replace("Z", " UTC"))}</span>
        </div>
        <div>${esc(a.detail)}</div>
        <div class="audit-hash">sha256: ${esc(a.entry_hash)}</div>
      </div>`
      )
      .join("");
  }

  const RESUME_SKILL_PATTERNS = [
    ["Python", "core", [/\bpython\b/i, /\bflask\b/i, /\bdjango\b/i]],
    ["FastAPI", "core", [/\bfastapi\b/i]],
    ["SQL", "core", [/\bsql\b/i, /\bpostgresql\b/i, /\bmysql\b/i, /\bazure sql\b/i]],
    ["Data Analytics", "core", [/\bdata analytics?\b/i, /\bdata analysis\b/i, /\bpandas\b/i]],
    ["Power BI", "core", [/\bpower\s?bi\b/i]],
    ["Product Analytics", "core", [/\bproduct analytics?\b/i]],
    ["LLM / GenAI", "core", [/\bllm\b/i, /\bgenai\b/i, /\bgenerative ai\b/i, /\bopenai\b/i]],
    ["Kubernetes", "cloud", [/\bkubernetes\b/i, /\bk8s\b/i, /\baks\b/i]],
    ["Docker", "cloud", [/\bdocker\b/i, /\bcontainer/i]],
    ["Azure", "cloud", [/\bazure\b/i, /\bmicrosoft azure\b/i]],
    ["Terraform", "cloud", [/\bterraform\b/i, /\binfrastructure as code\b/i, /\biac\b/i]],
    ["CI/CD", "cloud", [/\bci\/?cd\b/i, /\bgithub actions\b/i, /\bazure devops\b/i]],
    ["Cloud Security", "cloud", [/\bcloud security\b/i, /\bdevsecops\b/i, /\bzero[- ]trust\b/i, /\bwaf\b/i]],
    ["Stakeholder Alignment", "soft", [/\bstakeholder\b/i, /\bclient presentation\b/i]],
  ];

  const SAMPLE_RESUME_TEXT = [
    "HANITA BINTE AB HAMID — Senior Cloud & DevOps Engineer (Singapore Citizen)",
    "NRIC: S9123821E | Mobile: +65 9123 4567 | Email: hanita.demo@example.sg",
    "EXPERIENCE:",
    "- Built cloud-native Python & FastAPI services deployed on Microsoft Azure App Service and AKS Kubernetes.",
    "- Automated multi-zone cloud infrastructure using Terraform (IaC), Docker containers, and GitHub Actions CI/CD.",
    "- Implemented Cloud Security, Azure WAF, SQL analytics, Power BI dashboards, and Azure OpenAI GenAI pilots.",
    "- Led cross-functional stakeholder alignment for Singapore enterprise & vendor teams."
  ].join("\n");

  function scanResumeTextLocal(filename, rawText) {
    let piiCount = 0;
    let cleaned = String(rawText || "")
      .replace(/\b[STFGM]\d{7}[A-Z]\b/gi, () => { piiCount++; return "[NRIC-REDACTED]"; })
      .replace(/(?:\+65[\s-]?)?[689]\d{3}[\s-]?\d{4}\b/g, () => { piiCount++; return "[SG-PHONE-REDACTED]"; })
      .replace(/\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b/g, () => { piiCount++; return "[EMAIL-REDACTED]"; });

    const extracted = [];
    for (const [name, cat, regs] of RESUME_SKILL_PATTERNS) {
      if (regs.some((rx) => rx.test(cleaned))) {
        extracted.push({ name, tier: "evidenced", category: cat });
      }
    }
    return {
      filename,
      extracted_skills: extracted,
      pii_redacted_count: piiCount,
      preview: cleaned.replace(/\s+/g, " ").trim().slice(0, 300),
    };
  }

  function renderResumeScanBanner() {
    const box = document.getElementById("resume-scan-result");
    if (!box) return;
    const u = state.workspace?.user;
    const scan = state.lastResumeScan;
    if (!scan && !u?.resume_filename) {
      box.classList.add("hidden");
      return;
    }
    box.classList.remove("hidden");
    if (scan) {
      box.innerHTML = `
        <strong>✓ Resume Scanned &amp; Applied: ${esc(scan.filename)}</strong>
        <div style="margin-top:4px">
          Detected <b>${scan.extracted_skills.length}</b> skill(s) &amp; masked <b>${scan.pii_redacted_count}</b> sensitive PII item(s) for Singapore PDPA safety. All Job Match % scores updated below!
        </div>
        <div class="skills-chip-wrap" style="margin:8px 0 4px">
          ${scan.extracted_skills.map((s) => `<span class="skill-pill matched">+ ${esc(s.name)}</span>`).join("") || '<span class="muted">No standard ICT skills detected — try adding keywords like Python, Azure, Terraform, or SQL.</span>'}
        </div>
        ${scan.preview ? `<div class="resume-preview-text">${esc(scan.preview)}</div>` : ""}
      `;
    } else {
      box.innerHTML = `<strong>✓ Attached Resume: ${esc(u.resume_filename)}</strong> — Included automatically when you click <b>1-Click Apply with Singpass</b>.`;
    }
  }

  async function processResumeUpload(filename, fileOrText) {
    if (!state.workspace) return;
    const isFile = typeof fileOrText !== "string";

    if (state.staticMode) {
      let text = "";
      if (isFile) {
        const buf = await fileOrText.arrayBuffer();
        text = new TextDecoder("latin1").decode(buf);
      } else {
        text = fileOrText;
      }
      const scan = scanResumeTextLocal(filename, text);
      state.lastResumeScan = scan;
      const u = StaticEngine.store.users.find((x) => x.id === state.workspace.user.id);
      const seen = new Set((u.skills || []).map((s) => s.name.toLowerCase()));
      let added = 0;
      for (const sk of scan.extracted_skills) {
        if (!seen.has(sk.name.toLowerCase())) {
          seen.add(sk.name.toLowerCase());
          u.skills.push(sk);
          added++;
        }
      }
      u.resume_filename = filename;
      u.resume_uploaded_at = new Date().toISOString();
      StaticEngine.pushEvent(
        "RESUME_UPLOADED",
        `Resume Scanned: ${filename}`,
        `${u.full_name} merged +${added} skill(s) (${scan.pii_redacted_count} PII redacted for PDPA).`,
        "profile",
        u.masked_nric
      );
      state.workspace = StaticEngine.buildWorkspace(u.id);
      renderAllWorkspace();
      showToast("Resume Scanned!", `Extracted ${scan.extracted_skills.length} skills & recalculated all Job Match scores.`);
      return;
    }

    const payload = { filename, merge_skills: true };
    if (isFile) {
      const buf = await fileOrText.arrayBuffer();
      const bytes = new Uint8Array(buf);
      let bin = "";
      for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
      payload.content_base64 = btoa(bin);
    } else {
      payload.text = fileOrText;
    }
    try {
      const res = await apiFetch("/api/resume/upload", { method: "POST", body: JSON.stringify(payload) });
      state.lastResumeScan = res.scan;
      state.workspace = res.workspace;
      renderAllWorkspace();
      showToast("Resume Scanned!", `Extracted ${res.scan.extracted_skills.length} skills via Python PDPA scanner.`);
    } catch (err) {
      showToast("Resume Scan Error", err.message, "singpass");
    }
  }

  /* ==================== INTERACTIVE MUTATIONS ==================== */
  async function saveUserSkills(skills) {
    if (state.staticMode) {
      const u = StaticEngine.store.users.find((x) => x.id === state.workspace.user.id);
      u.skills = skills;
      StaticEngine.pushEvent("SKILLS_UPDATED", "SkillsPassport Updated", `${u.full_name} recalculated matches (${skills.length} skills).`, "profile", u.masked_nric);
      state.workspace = StaticEngine.buildWorkspace(u.id);
      renderAllWorkspace();
      showToast("Skills Updated", "All job match scores recalculated live.");
      return;
    }
    const ws = await apiFetch("/api/profile", { method: "POST", body: JSON.stringify({ skills }) });
    state.workspace = ws;
    renderAllWorkspace();
  }

  async function applyToJob(jobId) {
    if (state.staticMode) {
      const u = state.workspace.user;
      const item = state.workspace.matches.find((m) => m.job.id === jobId);
      if (!item) return;
      StaticEngine.store.applications.unshift({
        id: Date.now(),
        user_id: u.id,
        job_id: jobId,
        job_title: item.job.title,
        company: item.job.company,
        match_score: item.match_score,
        masked_nric: u.masked_nric,
        residency: u.residency,
        status: "Submitted via Singpass MyInfo",
        applied_at: new Date().toISOString(),
      });
      StaticEngine.pushEvent("ONE_CLICK_APPLY", `1-Click MyInfo Apply (${item.match_score}%)`, `Applied to ${item.job.title} at ${item.job.company}.`, "partner", u.masked_nric);
      state.workspace = StaticEngine.buildWorkspace(u.id);
      renderAllWorkspace();
      showToast("Application Submitted!", `Singpass MyInfo shared securely with ${item.job.company}.`, "singpass");
      return;
    }
    const res = await apiFetch("/api/apply", { method: "POST", body: JSON.stringify({ job_id: jobId }) });
    state.workspace = res.workspace;
    renderAllWorkspace();
  }

  async function reserveCourse(courseId) {
    if (state.staticMode) {
      const u = state.workspace.user;
      const c = state.workspace.courses.find((x) => x.id === courseId);
      if (!c) return;
      StaticEngine.store.vendor_enrollments.unshift({
        id: Date.now(),
        course_id: courseId,
        course_title: c.title,
        course_code: c.code,
        provider: c.provider,
        user_id: u.id,
        learner_name: u.full_name,
        masked_nric: u.masked_nric,
        net_payable_sgd: c.subsidy.net_out_of_pocket_sgd,
        subsidy_scheme: c.subsidy.scheme_label,
        status: "Pending Vendor Approval",
      });
      StaticEngine.pushEvent("COURSE_SEAT_RESERVED", `Seat Reserved: ${c.title}`, `Sent to ${c.provider} Vendor Portal for approval.`, "vendor", u.masked_nric);
      state.workspace = StaticEngine.buildWorkspace(u.id);
      renderAllWorkspace();
      showToast("Seat Reserved!", `Sent to ${c.provider} Vendor Portal — open Vendor tab to approve live!`, "vendor");
      return;
    }
    const res = await apiFetch("/api/vendor/enroll", { method: "POST", body: JSON.stringify({ course_id: courseId }) });
    state.workspace = res.workspace;
    renderAllWorkspace();
  }

  async function updateEnrollment(enrId, status) {
    if (state.staticMode) {
      const rec = StaticEngine.store.vendor_enrollments.find((e) => e.id === enrId);
      if (rec) {
        rec.status = status;
        const c = StaticEngine.store.courses.find((x) => x.id === rec.course_id);
        if (c && status === "Confirmed Seat") c.seats_filled = Math.min(c.seats_total, c.seats_filled + 1);
        StaticEngine.pushEvent("VENDOR_ENROLLMENT_UPDATED", `Vendor ${status}`, `${rec.provider} marked ${rec.masked_nric} as ${status}.`, "vendor", rec.provider);
        state.workspace = StaticEngine.buildWorkspace(state.workspace.user.id);
        renderAllWorkspace();
        showToast(`Enrollment ${status}`, `Real-time confirmation dispatched to ${rec.masked_nric}.`, "vendor");
      }
      return;
    }
    const res = await apiFetch(`/api/vendor/enrollments/${enrId}/status`, { method: "POST", body: JSON.stringify({ status }) });
    state.workspace = res.workspace;
    renderAllWorkspace();
  }

  async function dispatchRfqQuote(rfqId, amount) {
    if (state.staticMode) {
      const rfq = StaticEngine.store.vendor_rfqs.find((r) => r.id === rfqId);
      if (rfq) {
        rfq.status = "Quote Submitted";
        rfq.vendor_quote_sgd = amount;
        rfq.vendor_notes = "Includes SSG grant advisory & OpenCerts verification.";
        StaticEngine.pushEvent("VENDOR_QUOTE_DISPATCHED", `Supplier Quote $${amount.toLocaleString()} SGD`, `Dispatched quote to ${rfq.partner_org}.`, "vendor", state.workspace.user.org_name || state.workspace.user.full_name);
        state.workspace = StaticEngine.buildWorkspace(state.workspace.user.id);
        renderAllWorkspace();
        showToast("Quote Dispatched!", `$${amount.toLocaleString()} SGD quote sent to ${rfq.partner_org}.`, "vendor");
      }
      return;
    }
    const res = await apiFetch(`/api/vendor/rfqs/${rfqId}/quote`, { method: "POST", body: JSON.stringify({ vendor_quote_sgd: amount }) });
    state.workspace = res.workspace;
    renderAllWorkspace();
  }

  async function updatePartnerAppStatus(appId, status) {
    if (state.staticMode) {
      const a = StaticEngine.store.applications.find((x) => x.id === appId);
      if (a) {
        a.status = status;
        StaticEngine.pushEvent("PARTNER_APPLICATION_UPDATED", `Partner: ${status}`, `${a.job_title} applicant updated.`, "partner", state.workspace.user.org_name || "Partner");
        state.workspace = StaticEngine.buildWorkspace(state.workspace.user.id);
        renderAllWorkspace();
        showToast("Applicant Updated", `Candidate notified in real time: ${status}`);
      }
      return;
    }
    const res = await apiFetch(`/api/partner/applications/${appId}/status`, { method: "POST", body: JSON.stringify({ status }) });
    state.workspace = res.workspace;
    renderAllWorkspace();
  }

  async function deleteAlertRule(ruleId) {
    if (state.staticMode) {
      StaticEngine.store.alert_rules = StaticEngine.store.alert_rules.filter((r) => r.id !== ruleId);
      StaticEngine.save();
      state.workspace = StaticEngine.buildWorkspace(state.workspace.user.id);
      renderAllWorkspace();
      return;
    }
    await apiFetch(`/api/alerts/${ruleId}`, { method: "DELETE" });
    state.workspace = await apiFetch("/api/bootstrap");
    renderAllWorkspace();
  }

  /* ==================== QR CODE SHARE MODAL ==================== */
  function openQrModal() {
    document.getElementById("qr-modal").classList.remove("hidden");
    setQrPreset("public");
  }

  function setQrPreset(preset) {
    document.querySelectorAll("[data-qr-preset]").forEach((b) => b.classList.toggle("active", b.dataset.qrPreset === preset));
    const url =
      preset === "public"
        ? state.serverInfo?.public_url || DEFAULT_PUBLIC_URL
        : preset === "lan"
          ? state.serverInfo?.lan_url || window.location.href
          : window.location.href;
    const inp = document.getElementById("qr-url-input");
    inp.value = url;
    renderQrModalCode(url);
  }

  function renderQrModalCode(url) {
    const frame = document.getElementById("qr-modal-canvas");
    const safeUrl = (url || DEFAULT_PUBLIC_URL).trim();
    if (!frame || !window.SkillPulseQR) return;
    try {
      frame.innerHTML = window.SkillPulseQR.renderSvg(safeUrl, 220, "#0f172a", "#ffffff");
    } catch (e) {
      frame.innerHTML = `<p class="muted" style="color:#0f172a;padding:12px">URL too long for QR</p>`;
    }
  }

  function downloadQr(format) {
    const url = document.getElementById("qr-url-input").value.trim() || DEFAULT_PUBLIC_URL;
    if (format === "svg") {
      const svg = window.SkillPulseQR.renderSvg(url, 360, "#0f172a", "#ffffff");
      triggerDownload(new Blob([svg], { type: "image/svg+xml" }), "skillpulse-singpass-qr.svg");
    } else {
      const dataUrl = window.SkillPulseQR.renderCanvasDataUrl(url, 10);
      const a = document.createElement("a");
      a.href = dataUrl;
      a.download = "skillpulse-singpass-qr.png";
      a.click();
    }
    showToast(`QR ${format.toUpperCase()} Downloaded`, "Share or print so anyone can scan & open SkillPulse.");
  }

  function triggerDownload(blob, filename) {
    const href = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = href;
    a.download = filename;
    a.click();
    setTimeout(() => URL.revokeObjectURL(href), 1000);
  }

  /* ==================== SWITCH IDENTITY MODAL ==================== */
  function openSwitchModal() {
    const modal = document.getElementById("switch-modal");
    const host = document.getElementById("switch-persona-list");
    host.innerHTML = state.personas
      .map(
        (p) => `
      <button type="button" class="persona-option ${state.workspace?.user?.id === p.id ? "selected" : ""}" data-switch-id="${esc(p.id)}">
        <div>
          <strong>${esc(p.full_name)}</strong>
          <small>${esc(p.masked_nric)} • ${esc(p.org_name || p.headline)}</small>
        </div>
        <span class="badge badge-partner">${esc(p.role.toUpperCase())}</span>
      </button>`
      )
      .join("");
    host.querySelectorAll("[data-switch-id]").forEach((btn) => {
      btn.addEventListener("click", () => {
        modal.classList.add("hidden");
        loginWithSingpass(btn.dataset.switchId);
      });
    });
    modal.classList.remove("hidden");
  }

  /* ==================== EVENT BINDINGS ==================== */
  function bindStaticEvents() {
    document.getElementById("auth-theme-btn")?.addEventListener("click", toggleTheme);
    document.getElementById("theme-toggle-btn")?.addEventListener("click", toggleTheme);
    document.getElementById("singpass-login-btn")?.addEventListener("click", () => loginWithSingpass(state.selectedPersonaId));
    document.getElementById("logout-btn")?.addEventListener("click", logoutSingpass);
    document.getElementById("modal-logout-btn")?.addEventListener("click", logoutSingpass);
    document.getElementById("switch-persona-btn")?.addEventListener("click", openSwitchModal);
    document.getElementById("mobile-profile-btn")?.addEventListener("click", openSwitchModal);
    document.getElementById("close-switch-modal")?.addEventListener("click", () => document.getElementById("switch-modal").classList.add("hidden"));

    // Navigation
    document.querySelectorAll("[data-tab]").forEach((b) => b.addEventListener("click", () => switchTab(b.dataset.tab)));
    document.querySelectorAll("[data-goto-tab]").forEach((b) => b.addEventListener("click", () => switchTab(b.dataset.gotoTab)));
    document.querySelectorAll("[data-subtab]").forEach((b) => b.addEventListener("click", () => switchVendorSubtab(b.dataset.subtab)));
    document.getElementById("notif-bell-btn")?.addEventListener("click", () => switchTab("alerts"));

    // QR Modal
    document.getElementById("auth-qr-share-btn")?.addEventListener("click", openQrModal);
    document.getElementById("open-qr-btn")?.addEventListener("click", openQrModal);
    document.getElementById("close-qr-modal")?.addEventListener("click", () => document.getElementById("qr-modal").classList.add("hidden"));
    document.querySelectorAll("[data-qr-preset]").forEach((b) => b.addEventListener("click", () => setQrPreset(b.dataset.qrPreset)));
    document.getElementById("qr-url-input")?.addEventListener("input", (e) => renderQrModalCode(e.target.value));
    document.getElementById("qr-download-png")?.addEventListener("click", () => downloadQr("png"));
    document.getElementById("qr-download-svg")?.addEventListener("click", () => downloadQr("svg"));
    document.getElementById("qr-copy-btn")?.addEventListener("click", async () => {
      const val = document.getElementById("qr-url-input").value;
      try {
        await navigator.clipboard.writeText(val);
        showToast("Link Copied", val);
      } catch (e) {}
    });

    // Backdrop click closes modals
    ["qr-modal", "switch-modal"].forEach((id) => {
      document.getElementById(id)?.addEventListener("click", (e) => {
        if (e.target.id === id) e.target.classList.add("hidden");
      });
    });

    // Matches filters
    document.getElementById("match-search")?.addEventListener("input", (e) => {
      state.matchQuery = e.target.value;
      renderMatchesTab();
    });
    document.querySelectorAll("#mode-filter-chips .chip").forEach((c) => {
      c.addEventListener("click", () => {
        document.querySelectorAll("#mode-filter-chips .chip").forEach((x) => x.classList.remove("active"));
        c.classList.add("active");
        state.matchWorkMode = c.dataset.mode;
        renderMatchesTab();
      });
    });
    document.getElementById("threshold-slider")?.addEventListener("input", (e) => {
      state.matchMinScore = Number(e.target.value);
      document.getElementById("threshold-val").textContent = `${state.matchMinScore}%`;
      renderMatchesTab();
    });

    // Resume file upload & 1-click Sample Resume tester
    document.getElementById("resume-file-input")?.addEventListener("change", (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      processResumeUpload(file.name, file);
      e.target.value = "";
    });
    document.getElementById("sample-resume-btn")?.addEventListener("click", () => {
      const firstName = (state.workspace?.user?.full_name || "Candidate").split(/\s+/)[0];
      processResumeUpload(`${firstName}_Cloud_DevOps_Resume.pdf`, SAMPLE_RESUME_TEXT);
    });

    // Add Skill Form
    document.getElementById("add-skill-form")?.addEventListener("submit", (e) => {
      e.preventDefault();
      const inp = document.getElementById("new-skill-input");
      const tier = document.getElementById("new-skill-tier").value;
      const name = inp.value.trim();
      if (!name || !state.workspace) return;
      const next = [...(state.workspace.user.skills || []), { name, tier, category: "core" }];
      inp.value = "";
      saveUserSkills(next);
    });

    // Simulate Live Event
    document.getElementById("simulate-event-btn")?.addEventListener("click", async () => {
      if (state.staticMode) {
        const evt = StaticEngine.pushEvent(
          "LIVE_MARKET_SIGNAL",
          "Live Singapore Talent Pulse",
          "NUS-ISS opened 3 new SkillsFuture Terraform seats & CloudSG boosted DevOps match priority (+12% demand).",
          "match",
          "Event Bus (SG-SE1)"
        );
        state.workspace = StaticEngine.buildWorkspace(state.workspace.user.id);
        renderAllWorkspace();
        showToast(evt.title, evt.detail);
        return;
      }
      await apiFetch("/api/events/simulate", { method: "POST" });
    });

    // Vendor Course Publish Form
    document.getElementById("vendor-course-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const body = {
        title: fd.get("title"),
        provider: fd.get("provider"),
        full_fee_sgd: Number(fd.get("full_fee_sgd")),
        seats_total: Number(fd.get("seats_total")),
        skills_covered: fd.get("skills_covered"),
        duration: fd.get("duration"),
        levelup_eligible: fd.get("levelup_eligible") === "on",
        wsg_ccp: fd.get("wsg_ccp") === "on",
      };
      if (state.staticMode) {
        const c = {
          id: Date.now(),
          code: `TGS-2026${Math.floor(10000 + Math.random() * 89999)}`,
          ...body,
          seats_filled: 0,
          next_intake: "Next Month • Hybrid",
          skills_covered: String(body.skills_covered).split(",").map((x) => x.trim()).filter(Boolean),
        };
        StaticEngine.store.courses.unshift(c);
        StaticEngine.pushEvent("VENDOR_COURSE_PUBLISHED", `New SSG Course: ${c.title}`, `${c.provider} opened ${c.seats_total} seats.`, "vendor", c.provider);
        state.workspace = StaticEngine.buildWorkspace(state.workspace.user.id);
        renderAllWorkspace();
        showToast("Vendor Course Published!", `${c.title} is now live in SkillsFuture recommendations.`, "vendor");
        e.target.reset();
        return;
      }
      const res = await apiFetch("/api/vendor/courses", { method: "POST", body: JSON.stringify(body) });
      state.workspace = res.workspace;
      renderAllWorkspace();
      e.target.reset();
    });

    // Partner RFQ Create Form
    document.getElementById("rfq-create-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const body = {
        title: fd.get("title"),
        partner_org: fd.get("partner_org"),
        category: fd.get("category"),
        seats_or_units: Number(fd.get("seats_or_units")),
        budget_sgd: Number(fd.get("budget_sgd")),
      };
      if (state.staticMode) {
        const rfq = { id: Date.now(), partner_uen: "201934512M", status: "Open RFQ", vendor_quote_sgd: 0, vendor_notes: "", ...body };
        StaticEngine.store.vendor_rfqs.unshift(rfq);
        StaticEngine.pushEvent("PARTNER_RFQ_CREATED", `New Supplier RFQ: ${rfq.title}`, `${rfq.partner_org} posted $${rfq.budget_sgd.toLocaleString()} SGD RFQ.`, "vendor", rfq.partner_org);
        state.workspace = StaticEngine.buildWorkspace(state.workspace.user.id);
        renderAllWorkspace();
        showToast("Supplier RFQ Broadcasted!", rfq.title, "vendor");
        e.target.reset();
        return;
      }
      const res = await apiFetch("/api/vendor/rfqs", { method: "POST", body: JSON.stringify(body) });
      state.workspace = res.workspace;
      renderAllWorkspace();
      e.target.reset();
    });

    // Hiring Partner Publish Role Form
    document.getElementById("partner-job-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const body = {
        title: fd.get("title"),
        company: fd.get("company"),
        salary_min_sgd: Number(fd.get("salary_min_sgd")),
        salary_max_sgd: Number(fd.get("salary_max_sgd")),
        district: fd.get("district"),
        work_mode: fd.get("work_mode"),
        required_skills: fd.get("required_skills"),
        summary: fd.get("summary") || "Singpass-verified Singapore hiring opportunity.",
      };
      if (state.staticMode) {
        const job = {
          id: Date.now(),
          ...body,
          company_uen: "201934512M",
          sector: "Cloud & AI",
          sc_pr_preferred: true,
          mcf_job_id: `MCF-2026-${Math.floor(1000000 + Math.random() * 8999999)}`,
          required_skills: String(body.required_skills).split(",").map((s) => ({ name: s.trim(), weight: 1.6, category: "core" })).filter((s) => s.name),
        };
        StaticEngine.store.jobs.unshift(job);
        StaticEngine.pushEvent("PARTNER_JOB_PUBLISHED", `New Partner Role: ${job.title}`, `${job.company} published role & triggered instant match evaluation.`, "match", job.company);
        state.workspace = StaticEngine.buildWorkspace(state.workspace.user.id);
        renderAllWorkspace();
        showToast("Role Published!", "Real-time candidate match engine updated.");
        e.target.reset();
        return;
      }
      const res = await apiFetch("/api/jobs", { method: "POST", body: JSON.stringify(body) });
      state.workspace = res.workspace;
      renderAllWorkspace();
      e.target.reset();
    });

    // Alert Rule Create
    document.getElementById("alert-rule-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const body = { keyword: fd.get("keyword"), min_score: Number(fd.get("min_score")) };
      if (state.staticMode) {
        StaticEngine.store.alert_rules.unshift({ id: Date.now(), user_id: state.workspace.user.id, channel: "Real-Time Event Engine", ...body });
        StaticEngine.pushEvent("ALERT_RULE_CREATED", `Alert Armed: ${body.keyword} >= ${body.min_score}%`, "Event rule active.", "match", state.workspace.user.masked_nric);
        state.workspace = StaticEngine.buildWorkspace(state.workspace.user.id);
        renderAllWorkspace();
        showToast("Alert Rule Armed", `Watching for '${body.keyword}' >= ${body.min_score}%`);
        e.target.reset();
        return;
      }
      const res = await apiFetch("/api/alerts", { method: "POST", body: JSON.stringify(body) });
      state.workspace = res.workspace;
      renderAllWorkspace();
      e.target.reset();
    });

    // Mark notifications read
    document.getElementById("mark-read-btn")?.addEventListener("click", async () => {
      if (state.staticMode) {
        StaticEngine.store.notifications.forEach((n) => (n.is_read = 1));
        StaticEngine.save();
        state.workspace = StaticEngine.buildWorkspace(state.workspace.user.id);
        renderAllWorkspace();
        return;
      }
      await apiFetch("/api/notifications/read", { method: "POST" });
      state.workspace = await apiFetch("/api/bootstrap");
      renderAllWorkspace();
    });
  }

  /* ==================== PWA REGISTRATION & INSTALL PROMPT ==================== */
  function registerPWA() {
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.register("./sw.js").catch(() => {});
    }
    window.addEventListener("beforeinstallprompt", (e) => {
      e.preventDefault();
      state.deferredInstallPrompt = e;
      const btn = document.getElementById("install-pwa-btn");
      if (btn) btn.classList.remove("hidden");
    });
    document.getElementById("install-pwa-btn")?.addEventListener("click", async () => {
      if (!state.deferredInstallPrompt) return;
      state.deferredInstallPrompt.prompt();
      await state.deferredInstallPrompt.userChoice;
      state.deferredInstallPrompt = null;
      document.getElementById("install-pwa-btn").classList.add("hidden");
    });
  }

  document.addEventListener("DOMContentLoaded", boot);
})();
