// Account Console Controller (/usage, /subscription, /profile)
(function () {
  function esc(str) {
    if (str === null || str === undefined) return "";
    return String(str)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#039;");
  }

  function showBanner(msg, kind = "info") {
    const el = document.getElementById("accountBanner");
    if (!el) return;
    el.style.display = "block";
    el.className = "status-banner" + (kind === "success" ? " success" : kind === "error" ? " error" : "");
    el.textContent = msg;
  }

  function fmtDate(iso) {
    if (!iso) return "—";
    return String(iso).slice(0, 19).replace("T", " ") + " UTC";
  }

  function barClass(pct) {
    if (pct >= 100) return "progress-fill crit";
    if (pct >= 80) return "progress-fill warn";
    return "progress-fill";
  }

  window.switchAccountTab = function (tab) {
    const map = {
      usage: ["paneUsage", "acctTabUsage"],
      subscription: ["paneSubscription", "acctTabSubscription"],
      profile: ["paneProfile", "acctTabProfile"],
    };
    Object.entries(map).forEach(([k, [pId, bId]]) => {
      const p = document.getElementById(pId);
      const b = document.getElementById(bId);
      if (p) p.style.display = k === tab ? "block" : "none";
      if (b) b.classList.toggle("active", k === tab);
    });
    if (tab === "usage") loadUsage();
    else if (tab === "subscription") loadSubscription();
    else if (tab === "profile") loadProfileAndHistory();
  };

  async function loadUsage() {
    try {
      const [uRes, lRes] = await Promise.all([
        fetch("/api/usage", { credentials: "same-origin" }),
        fetch("/api/usage/ledger?limit=30", { credentials: "same-origin" }),
      ]);
      if (!uRes.ok) return;
      const u = await uRes.json();

      document.getElementById("usagePlanName").textContent = u.plan_name || u.plan_id;
      document.getElementById("usagePlanStatus").textContent = `Status: ${u.subscription_status}`;
      document.getElementById("usageCreditsRemaining").textContent = Number(u.monthly.credits_remaining).toLocaleString();
      document.getElementById("usageCreditsMeta").textContent =
        `${u.monthly.credits_used} used · ${u.monthly.credits_reserved} reserved of ${u.monthly.credits_limit}`;
      const cBar = document.getElementById("usageCreditsBar");
      cBar.style.width = `${u.monthly.percent_used}%`;
      cBar.className = barClass(u.monthly.percent_used);
      document.getElementById("usageMonthlyReset").textContent = `Resets: ${fmtDate(u.monthly.reset_at)}`;

      document.getElementById("usageDailyRequests").textContent = `${u.daily.requests_used} / ${u.daily.requests_limit}`;
      document.getElementById("usageDailyMeta").textContent = `${u.daily.requests_remaining} remaining today`;
      const dBar = document.getElementById("usageDailyBar");
      dBar.style.width = `${u.daily.percent_used}%`;
      dBar.className = barClass(u.daily.percent_used);
      document.getElementById("usageDailyReset").textContent = `Resets: ${fmtDate(u.daily.reset_at)}`;

      document.getElementById("usageJobsTotal").textContent = Number(u.jobs.total).toLocaleString();
      document.getElementById("usageJobsBreakdown").textContent = `✓ ${u.jobs.succeeded} succeeded · ✕ ${u.jobs.failed} failed`;
      document.getElementById("usageJobsConcurrent").textContent = `Running: ${u.jobs.running} / ${u.jobs.max_concurrent} concurrent`;

      document.getElementById("usageExportsText").textContent = `${u.daily.exports_used} / ${u.daily.exports_limit}`;
      const exPct = u.daily.exports_limit > 0 ? Math.min(100, u.daily.exports_used / u.daily.exports_limit * 100) : 100;
      const exBar = document.getElementById("usageExportsBar");
      exBar.style.width = `${exPct}%`;
      exBar.className = barClass(exPct);

      document.getElementById("usageAiText").textContent = `${u.monthly.ai_requests_used} / ${u.monthly.ai_requests_limit}`;
      const aiPct = u.monthly.ai_requests_limit > 0 ? Math.min(100, u.monthly.ai_requests_used / u.monthly.ai_requests_limit * 100) : 100;
      const aiBar = document.getElementById("usageAiBar");
      aiBar.style.width = `${aiPct}%`;
      aiBar.className = barClass(aiPct);

      const limGrid = document.getElementById("usageLimitsGrid");
      if (limGrid && u.limits) {
        limGrid.innerHTML = Object.entries(u.limits)
          .map(([k, v]) => `<div style="background:var(--surface-subtle);padding:8px 10px;border-radius:6px;border:1px solid var(--border-light);"><div style="font-size:11px;color:var(--text-subtle);">${esc(k.replaceAll("_", " "))}</div><div style="font-weight:800;font-family:var(--font-mono);color:#5b21b6;">${esc(v)}</div></div>`)
          .join("");
      }

      const warnBox = document.getElementById("usageWarningsContainer");
      if (warnBox) {
        warnBox.innerHTML = (u.warnings || [])
          .map(w => `<div class="warn-strip ${esc(w.level)}"><span>⚠️ ${esc(w.message)}</span><a href="/pricing" class="btn-action-sm btn-violet-solid" style="flex:none;text-decoration:none;">Upgrade Plan</a></div>`)
          .join("");
      }

      if (lRes.ok) {
        const lData = await lRes.json();
        const body = document.getElementById("usageLedgerBody");
        const entries = lData.entries || [];
        if (!entries.length) {
          body.innerHTML = '<tr><td colspan="5" style="text-align:center;color:var(--text-subtle);">No credit activity recorded yet.</td></tr>';
        } else {
          body.innerHTML = entries.map(e => {
            const cls = e.status === "committed" ? "ok" : (e.status === "refunded" ? "warn" : "violet");
            return `<tr>
              <td style="font-family:var(--font-mono);">${esc(fmtDate(e.created_at))}</td>
              <td>${esc(e.action_type)}</td>
              <td>${e.reserved_amount}</td>
              <td>${e.settled_amount}</td>
              <td><span class="outreach-badge ${cls}">${esc(e.status)}</span></td>
            </tr>`;
          }).join("");
        }
      }
    } catch (err) {
      showBanner(`Error loading usage: ${err.message}`, "error");
    }
  }

  async function loadSubscription() {
    try {
      const res = await fetch("/api/subscription", { credentials: "same-origin" });
      if (!res.ok) return;
      const d = await res.json();
      const s = d.subscription;
      document.getElementById("subPlanTitle").textContent = `${s.plan_name} Plan (${s.status.toUpperCase()})`;
      document.getElementById("subPeriodInfo").textContent =
        `Billing cycle: ${s.billing_cycle} · Current period ends: ${fmtDate(s.current_period_end)}` +
        (s.cancel_at_period_end ? " · Cancellation scheduled at period end" : "") +
        (s.pending_plan_id ? ` · Pending change: ${s.pending_plan_id}` : "");
      const gw = d.payment_gateway || {};
      document.getElementById("subGatewayInfo").textContent = gw.configured
        ? `Payment gateway: ${gw.provider} (verified webhook activation enabled).`
        : "Payment gateway: Razorpay credentials not yet configured — paid plan upgrades remain pending until verified webhook confirmation.";
      document.getElementById("btnDowngradeFree").style.display = s.plan_id === "free" ? "none" : "inline-flex";

      const reqBody = document.getElementById("subRequestsBody");
      const reqs = d.recent_requests || [];
      reqBody.innerHTML = reqs.length
        ? reqs.map(r => `<tr><td style="font-family:var(--font-mono);">${esc(fmtDate(r.created_at).slice(0, 10))}</td><td>${esc(r.requested_plan_id)}</td><td>${esc(r.request_type)}</td><td><span class="outreach-badge violet">${esc(r.status)}</span></td></tr>`).join("")
        : '<tr><td colspan="4" style="text-align:center;color:var(--text-subtle);">No plan change requests.</td></tr>';

      const txBody = document.getElementById("subTxBody");
      const txs = d.transactions || [];
      txBody.innerHTML = txs.length
        ? txs.map(t => `<tr><td style="font-family:var(--font-mono);">${esc(fmtDate(t.created_at).slice(0, 10))}</td><td>${esc(t.plan_id)}</td><td>${esc(t.provider)}</td><td><span class="outreach-badge ${t.status === "verified" ? "ok" : "warn"}">${esc(t.status)}</span></td></tr>`).join("")
        : '<tr><td colspan="4" style="text-align:center;color:var(--text-subtle);">No payment transactions.</td></tr>';
    } catch (err) {
      showBanner(`Error loading subscription: ${err.message}`, "error");
    }
  }

  window.downgradeToFree = async function () {
    if (!confirm("Switch your account to the Free plan immediately?")) return;
    try {
      const res = await fetch("/api/subscription/change", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        body: JSON.stringify({ plan_id: "free", billing_cycle: "monthly" }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error((data.detail && (data.detail.message || data.detail)) || `HTTP ${res.status}`);
      showBanner(data.message, "success");
      loadSubscription();
    } catch (err) {
      showBanner(err.message, "error");
    }
  };

  window.cancelSubscription = async function () {
    if (!confirm("Cancel pending upgrades or schedule subscription cancellation at period end?")) return;
    try {
      const res = await fetch("/api/subscription/cancel", { method: "POST", credentials: "same-origin" });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
      showBanner(data.message, "success");
      loadSubscription();
    } catch (err) {
      showBanner(err.message, "error");
    }
  };

  async function loadProfileAndHistory() {
    try {
      const [meRes, histRes] = await Promise.all([
        fetch("/api/auth/me", { credentials: "same-origin" }),
        fetch("/api/auth/history?limit=50", { credentials: "same-origin" }),
      ]);
      if (meRes.ok) {
        const me = await meRes.json();
        const u = me.user;
        document.getElementById("profFullName").value = u.full_name || "";
        document.getElementById("profEmail").value = u.email || "";
        document.getElementById("profCreatedAt").textContent = fmtDate(u.created_at);
        document.getElementById("profLastLogin").textContent = fmtDate(u.last_login_at);
        document.getElementById("profRole").textContent = u.role || "user";
        const vb = document.getElementById("profVerifiedBadge");
        const rv = document.getElementById("btnResendVerify");
        if (u.email_verified) {
          vb.innerHTML = '<span class="outreach-badge ok">Verified</span>';
          rv.style.display = "none";
        } else {
          vb.innerHTML = '<span class="outreach-badge warn">Not Verified</span>';
          rv.style.display = "inline-flex";
        }
      }
      if (histRes.ok) {
        const h = await histRes.json();
        const body = document.getElementById("profileHistoryBody");
        const runs = h.runs || [];
        body.innerHTML = runs.length
          ? runs.map(r => `<tr>
              <td style="font-family:var(--font-mono);">${esc(r.run_id)}</td>
              <td>${esc(r.city)}</td>
              <td>${esc(r.industry)}</td>
              <td><span class="outreach-badge ${r.execution_status === "completed" ? "ok" : "violet"}">${esc(r.execution_status)}</span></td>
              <td>${r.businesses_validated || 0}</td>
              <td style="font-family:var(--font-mono);">${esc(fmtDate(r.started_at))}</td>
            </tr>`).join("")
          : '<tr><td colspan="6" style="text-align:center;color:var(--text-subtle);">No scraping runs yet.</td></tr>';
      }
    } catch (err) {
      showBanner(`Error loading profile: ${err.message}`, "error");
    }
  }

  window.resendEmailVerify = async function () {
    try {
      const res = await fetch("/api/auth/resend-verification", { method: "POST", credentials: "same-origin" });
      const data = await res.json();
      showBanner(data.message || "Verification request processed.", data.sent ? "success" : "info");
    } catch (err) {
      showBanner(err.message, "error");
    }
  };

  document.getElementById("profileForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await fetch("/api/auth/me", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        body: JSON.stringify({ full_name: document.getElementById("profFullName").value.trim() }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
      showBanner("Profile updated successfully.", "success");
    } catch (err) {
      showBanner(err.message, "error");
    }
  });

  document.getElementById("passwordForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await fetch("/api/auth/change-password", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        body: JSON.stringify({
          current_password: document.getElementById("pwCurrent").value,
          new_password: document.getElementById("pwNew").value,
          confirm_password: document.getElementById("pwConfirm").value,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
      document.getElementById("passwordForm").reset();
      showBanner(data.message || "Password updated.", "success");
    } catch (err) {
      showBanner(err.message, "error");
    }
  });

  const p = window.location.pathname.toLowerCase();
  if (p.startsWith("/subscription")) window.switchAccountTab("subscription");
  else if (p.startsWith("/profile")) window.switchAccountTab("profile");
  else window.switchAccountTab("usage");
})();
