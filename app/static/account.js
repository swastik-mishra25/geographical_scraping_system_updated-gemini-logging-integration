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
      const [uRes, lRes, wRes] = await Promise.all([
        fetch("/api/usage", { credentials: "same-origin" }),
        fetch("/api/usage/ledger?limit=30", { credentials: "same-origin" }),
        fetch("/api/wallet", { credentials: "same-origin" }),
      ]);
      if (wRes.ok) {
        const w = await wRes.json();
        const wb = document.getElementById("walletBalText");
        const wp = document.getElementById("walletPurchText");
        if (wb) wb.textContent = Number(w.balance_credits || 0).toLocaleString();
        if (wp) wp.textContent = Number(w.lifetime_purchased || 0).toLocaleString();
        const tBody = document.getElementById("walletTopupsBody");
        if (tBody) {
          const tops = w.recent_topups || [];
          tBody.innerHTML = tops.length
            ? tops.map(t => {
                const cls = t.status === "credited" ? "ok" : (t.status === "failed" || t.status === "cancelled" ? "warn" : "violet");
                const lbl = t.package_name || t.package_id || `${Number(t.credits || 0).toLocaleString()} Credits`;
                return `<tr>
                  <td style="font-family:var(--font-mono);">${esc(fmtDate(t.created_at).slice(0, 10))}</td>
                  <td>${esc(lbl)}</td>
                  <td style="font-family:var(--font-mono);">${Number(t.credits || 0).toLocaleString()}</td>
                  <td style="font-family:var(--font-mono);">${esc(t.currency || "INR")} ${Number(t.amount || 0).toFixed(2)}</td>
                  <td><span class="outreach-badge ${cls}">${esc(t.status)}</span></td>
                </tr>`;
              }).join("")
            : '<tr><td colspan="5" style="text-align:center;color:var(--text-subtle);">No credit top-ups yet.</td></tr>';
        }
      }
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
      document.getElementById("subGatewayInfo").textContent = gw.checkout_ready
        ? `Payment gateway: ${gw.provider} (${String(gw.mode || "").toUpperCase()} mode — Razorpay Standard Checkout & verified webhook enabled).`
        : "Payment gateway: Razorpay credentials not yet configured — paid plan upgrades remain pending until verified confirmation.";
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

      const invBody = document.getElementById("subInvoicesBody");
      if (invBody) {
        try {
          const iRes = await fetch("/api/invoices", { credentials: "same-origin" });
          const iData = iRes.ok ? await iRes.json() : { invoices: [] };
          const invs = iData.invoices || [];
          invBody.innerHTML = invs.length
            ? invs.map(i => {
                const ptype = i.purchase_type === "credit_topup" ? "Credit Pack" : "Subscription";
                return `<tr>
                  <td style="font-family:var(--font-mono);">${esc(i.invoice_number)}</td>
                  <td><span class="outreach-badge violet">${esc(ptype)}</span></td>
                  <td>${esc(fmtDate(i.issued_at || i.created_at).slice(0, 10))}</td>
                  <td style="font-family:var(--font-mono);">${esc(i.currency || "INR")} ${Number(i.total_amount || 0).toFixed(2)}</td>
                  <td><span class="outreach-badge ok">${esc(i.status || "issued")}</span></td>
                  <td>
                    <a href="/api/invoices/${encodeURIComponent(i.invoice_id)}/download" target="_blank" style="color:#6d28d9;font-weight:700;margin-right:8px;">HTML</a>
                    <a href="/api/invoices/${encodeURIComponent(i.invoice_id)}/pdf" target="_blank" style="color:#6d28d9;font-weight:700;">PDF</a>
                  </td>
                </tr>`;
              }).join("")
            : '<tr><td colspan="6" style="text-align:center;color:var(--text-subtle);">No GST invoices issued yet.</td></tr>';
        } catch {
          invBody.innerHTML = '<tr><td colspan="6" style="text-align:center;color:var(--text-subtle);">Unable to load invoices.</td></tr>';
        }
      }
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
              <td>${r.execution_status === "failed" || r.execution_status === "partial"
                ? `<button type="button" class="btn-action-sm btn-violet-outline" style="padding:2px 8px;font-size:11px;" onclick="retryRun('${esc(r.run_id)}')">↻ Retry</button>`
                : "—"}</td>
            </tr>`).join("")
          : '<tr><td colspan="7" style="text-align:center;color:var(--text-subtle);">No scraping runs yet.</td></tr>';
      }
      await Promise.all([loadSavedLists(), loadExportHistory(), loadDisputes(), loadApiKeys()]);
    } catch (err) {
      showBanner(`Error loading profile: ${err.message}`, "error");
    }
  }

  window.retryRun = async function (runId) {
    try {
      const res = await fetch(`/api/runs/${encodeURIComponent(runId)}/resume`, { method: "POST", credentials: "same-origin" });
      const data = await res.json();
      if (!res.ok) throw new Error((data.detail && (data.detail.message || data.detail)) || `HTTP ${res.status}`);
      showBanner(`Run ${runId} retried successfully.`, "success");
      loadProfileAndHistory();
    } catch (err) {
      showBanner(`Retry failed: ${err.message}`, "error");
    }
  };

  async function loadSavedLists() {
    const body = document.getElementById("acctSavedListsBody");
    if (!body) return;
    const res = await fetch("/api/lists", { credentials: "same-origin" });
    if (!res.ok) return;
    const d = await res.json();
    const lists = d.lists || [];
    body.innerHTML = lists.length
      ? lists.map(l => `<tr><td><strong>${esc(l.name)}</strong></td><td>${l.item_count || 0}</td><td><button type="button" class="btn-action-sm btn-violet-outline" style="padding:2px 8px;font-size:11px;color:#dc2626;" onclick="deleteAcctList('${esc(l.list_id)}')">Delete</button></td></tr>`).join("")
      : '<tr><td colspan="3" style="text-align:center;color:var(--text-subtle);">No saved lists yet.</td></tr>';
  }

  window.createAcctList = async function () {
    const input = document.getElementById("acctNewListName");
    const name = (input?.value || "").trim();
    if (!name) return;
    const res = await fetch("/api/lists", {
      method: "POST", headers: { "Content-Type": "application/json" }, credentials: "same-origin",
      body: JSON.stringify({ name }),
    });
    if (res.ok) { input.value = ""; loadSavedLists(); showBanner("Saved list created.", "success"); }
  };

  window.deleteAcctList = async function (listId) {
    if (!confirm("Delete this saved list?")) return;
    await fetch(`/api/lists/${encodeURIComponent(listId)}`, { method: "DELETE", credentials: "same-origin" });
    loadSavedLists();
  };

  async function loadExportHistory() {
    const body = document.getElementById("acctExportsBody");
    if (!body) return;
    const res = await fetch("/api/exports/history?limit=30", { credentials: "same-origin" });
    if (!res.ok) return;
    const d = await res.json();
    const exps = d.exports || [];
    body.innerHTML = exps.length
      ? exps.map(e => `<tr><td>${esc(fmtDate(e.created_at).slice(0, 10))}</td><td>${esc(e.export_type)}</td><td>${esc(e.city || "All")}</td><td>${e.row_count || 0}</td><td><a href="${esc(e.download_url)}" style="color:#6d28d9;font-weight:700;">Re-download</a></td></tr>`).join("")
      : '<tr><td colspan="5" style="text-align:center;color:var(--text-subtle);">No exports recorded yet.</td></tr>';
  }

  async function loadDisputes() {
    const body = document.getElementById("acctDisputesBody");
    if (!body) return;
    const res = await fetch("/api/disputes", { credentials: "same-origin" });
    if (!res.ok) return;
    const d = await res.json();
    const rows = d.disputes || [];
    body.innerHTML = rows.length
      ? rows.map(r => `<tr><td>${esc(fmtDate(r.created_at).slice(0, 10))}</td><td style="font-family:var(--font-mono);">${esc(r.company_id)}</td><td>${esc(r.field_type)}</td><td><span class="outreach-badge ${r.status === "approved_refund" ? "ok" : "warn"}">${esc(r.status)}</span></td><td>${r.refund_credits || 0}</td></tr>`).join("")
      : '<tr><td colspan="5" style="text-align:center;color:var(--text-subtle);">No reported leads.</td></tr>';
  }

  async function loadApiKeys() {
    const body = document.getElementById("acctApiKeysBody");
    if (!body) return;
    const res = await fetch("/api/auth/api-keys", { credentials: "same-origin" });
    if (!res.ok) return;
    const d = await res.json();
    const keys = d.api_keys || [];
    body.innerHTML = keys.length
      ? keys.map(k => `<tr><td>${esc(k.name)}</td><td style="font-family:var(--font-mono);">${esc(k.key_prefix)}...</td><td><span class="outreach-badge ${k.is_active ? "ok" : "warn"}">${k.is_active ? "active" : "revoked"}</span></td><td>${k.is_active ? `<button type="button" class="btn-action-sm btn-violet-outline" style="padding:2px 8px;font-size:11px;color:#dc2626;" onclick="revokeAcctKey('${esc(k.key_id)}')">Revoke</button>` : "—"}</td></tr>`).join("")
      : '<tr><td colspan="4" style="text-align:center;color:var(--text-subtle);">No API keys generated.</td></tr>';
  }

  window.createAcctApiKey = async function () {
    const input = document.getElementById("acctNewKeyName");
    const name = (input?.value || "").trim() || "Workspace Key";
    const res = await fetch("/api/auth/api-keys", {
      method: "POST", headers: { "Content-Type": "application/json" }, credentials: "same-origin",
      body: JSON.stringify({ name }),
    });
    if (res.ok) {
      const d = await res.json();
      if (input) input.value = "";
      const box = document.getElementById("acctNewKeyReveal");
      if (box) {
        box.style.display = "block";
        box.textContent = `Copy now (shown once): ${d.api_key}`;
      }
      loadApiKeys();
    }
  };

  window.revokeAcctKey = async function (keyId) {
    if (!confirm("Revoke this API key?")) return;
    await fetch(`/api/auth/api-keys/${encodeURIComponent(keyId)}`, { method: "DELETE", credentials: "same-origin" });
    loadApiKeys();
  };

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
