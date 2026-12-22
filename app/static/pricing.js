// Dynamic Pricing Page powered strictly by GET /api/plans
// Reference tiers & policies sourced verbatim from https://dakini-ai.com/ via backend config.
(function () {
  let plansData = [];
  let referencePricing = null;
  let currentSub = null;
  let paymentGateway = { configured: false, provider: "razorpay" };

  function esc(str) {
    if (str === null || str === undefined) return "";
    return String(str)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#039;");
  }

  function showBanner(msg, type = "info") {
    const el = document.getElementById("pricingActionBanner");
    if (!el) return;
    el.style.display = "block";
    el.className = "status-banner" + (type === "success" ? " success" : type === "error" ? " error" : "");
    el.textContent = msg;
    el.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function renderCards() {
    const grid = document.getElementById("pricingCardsGrid");
    if (!grid) return;
    const tiers = (referencePricing && Array.isArray(referencePricing.tiers)) ? referencePricing.tiers : [];
    const activePlanId = currentSub ? currentSub.plan_id : null;
    const pendingPlanId = currentSub ? currentSub.pending_plan_id : null;

    if (!tiers.length) {
      grid.innerHTML = '<div style="grid-column:1/-1;text-align:center;color:var(--text-subtle);">No pricing tiers configured.</div>';
      return;
    }

    grid.innerHTML = tiers.map(tier => {
      const bullets = (tier.features || []).map(b => `<li>${esc(b)}</li>`).join("");
      const mapped = tier.mapped_plan_id || "professional";
      const isPending = pendingPlanId && pendingPlanId === mapped && !tier.is_custom_pricing;
      const isActiveMatch = activePlanId && activePlanId === mapped && tier.tier_id !== "apex";

      let ctaHtml = "";
      if (tier.is_custom_pricing) {
        ctaHtml = `<button type="button" class="btn-submit-scrape" style="padding: 10px;" onclick="openEnterpriseModal()">Contact Sales</button>`;
      } else if (isPending) {
        ctaHtml = `<button type="button" class="btn-action-sm btn-violet-outline" style="width: 100%; padding: 10px;" onclick="window.location.href='/subscription'">Pending Razorpay Confirmation →</button>`;
      } else {
        const btnCls = tier.is_recommended ? "btn-submit-scrape" : "btn-action-sm btn-violet-solid";
        const label = isActiveMatch ? `Active (${tier.name})` : `Choose ${tier.name}`;
        ctaHtml = `<button type="button" class="${btnCls}" style="width: 100%; padding: 10px;" onclick="selectPlan('${esc(mapped)}', '${esc(tier.name)}')" ${isActiveMatch ? "disabled" : ""}>${esc(label)}</button>`;
      }

      return `
        <article class="plan-card ${tier.is_recommended ? "recommended" : ""}">
          ${tier.is_recommended ? '<div class="plan-ribbon">Recommended</div>' : ""}
          <div>
            <div style="display: flex; justify-content: space-between; align-items: center; gap: 6px;">
              <h2 class="plan-name">${esc(tier.name)}</h2>
              ${isActiveMatch ? '<span class="outreach-badge ok">Active</span>' : ""}
            </div>
            <p class="plan-tagline">${esc(tier.tagline)}</p>
            <div class="plan-price-box">
              <div class="plan-price">${esc(tier.rate_display)}</div>
              <div class="plan-price-note">${esc(tier.unit)} · ${esc(referencePricing.currency || "INR")}</div>
            </div>
            <ul class="plan-bullets">${bullets}</ul>
          </div>
          <div>${ctaHtml}</div>
        </article>
      `;
    }).join("");
  }

  function renderPolicies() {
    const meta = document.getElementById("policyMetaText");
    const box = document.getElementById("policiesGrid");
    if (!referencePricing) return;
    if (meta) {
      meta.textContent =
        `Operator: ${referencePricing.operator} · Gateway: ${referencePricing.payment_gateway} · ` +
        `Support: ${referencePricing.support_email} · Verified: ${referencePricing.verified_date}`;
    }
    if (box) {
      const policies = referencePricing.policies || [];
      box.innerHTML = policies.map(p => `
        <div style="background: var(--surface-subtle); border: 1px solid var(--border-light); border-radius: var(--radius-sm); padding: 12px 14px;">
          <div style="font-size: 13px; font-weight: 800; color: var(--text-black); margin-bottom: 4px;">${esc(p.title)}</div>
          <div style="font-size: 12px; color: var(--text-muted); line-height: 1.5;">${esc(p.detail)}</div>
        </div>
      `).join("");
    }
  }

  function renderComparisonTable() {
    const tbl = document.getElementById("comparisonTable");
    if (!tbl || !plansData.length) return;
    const thead = tbl.querySelector("thead");
    const tbody = tbl.querySelector("tbody");
    thead.innerHTML = `<tr><th>Capability / Backend Allowance</th>${plansData.map(p => `<th>${esc(p.name)}</th>`).join("")}</tr>`;

    const yesNo = v => v ? '<span style="color:#16a34a;font-weight:800;">✓</span>' : '<span style="color:#94a3b8;">—</span>';
    const rows = [
      ["Monthly Scraping Credits", p => Number(p.monthly_credits).toLocaleString()],
      ["Daily Request Limit", p => Number(p.daily_request_limit).toLocaleString()],
      ["Max Results per Request", p => Number(p.max_results_per_request).toLocaleString()],
      ["Concurrent Scraping Jobs", p => p.max_concurrent_jobs],
      ["Max Cities per Job", p => p.max_cities_per_job],
      ["Auto-CDE Dossiers / Run", p => p.max_cde_per_run],
      ["Monthly AI Requests", p => Number(p.max_ai_requests_per_month).toLocaleString()],
      ["Daily Export Operations", p => Number(p.max_exports_per_day).toLocaleString()],
      ["API Rate Limit (req/min)", p => p.requests_per_minute],
      ["History Retention (days)", p => `${p.history_retention_days} days`],
      ["Multi-Locality Deep Campaigns", p => yesNo(p.features?.multi_locality_enabled)],
      ["CSV Exports", p => yesNo(p.features?.csv_export_enabled)],
      ["Excel (.xlsx) Exports", p => yesNo(p.features?.export_excel_enabled)],
      ["CRM & Webhook Sync", p => yesNo(p.features?.crm_sync_enabled)],
      ["Client Finder Discovery", p => yesNo(p.features?.client_finder_enabled)],
      ["AI Personalized Email Outreach", p => yesNo(p.features?.email_outreach_enabled)],
      ["Advanced Filtering", p => yesNo(p.features?.advanced_filters_enabled)],
      ["Priority Processing Flag", p => yesNo(p.features?.priority_processing)],
      ["Custom Configuration & Support", p => yesNo(p.features?.custom_configuration)],
    ];

    tbody.innerHTML = rows.map(([label, fn]) =>
      `<tr><td>${esc(label)}</td>${plansData.map(p => `<td>${fn(p)}</td>`).join("")}</tr>`
    ).join("");
  }

  window.selectPlan = async function (planId, tierLabel = "") {
    const acct = window.getDakiniAccount ? window.getDakiniAccount() : null;
    if (!acct || !acct.user) {
      window.location.href = `/signup?next=${encodeURIComponent("/pricing")}`;
      return;
    }
    try {
      const res = await fetch("/api/subscription/change", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        body: JSON.stringify({
          plan_id: planId,
          billing_cycle: "monthly",
          notes: tierLabel ? `Selected Dakini AI tier: ${tierLabel}` : "",
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        const msg = (data.detail && (data.detail.message || data.detail)) || `HTTP ${res.status}`;
        throw new Error(msg);
      }
      currentSub = data.subscription || currentSub;
      renderCards();
      showBanner(data.message || "Plan request recorded pending Razorpay confirmation.", data.activated ? "success" : "info");
      if (window.ensureAuthenticated) {
        await window.ensureAuthenticated({ redirect: false });
      }
    } catch (err) {
      showBanner(err.message, "error");
    }
  };

  window.openEnterpriseModal = function () {
    const acct = window.getDakiniAccount ? window.getDakiniAccount() : null;
    if (!acct || !acct.user) {
      window.location.href = `/login?next=${encodeURIComponent("/pricing")}`;
      return;
    }
    const em = document.getElementById("entEmail");
    if (em && !em.value) em.value = acct.user.email || "";
    const modal = document.getElementById("enterpriseModal");
    if (modal) modal.style.display = "flex";
  };

  window.closeEnterpriseModal = function () {
    const modal = document.getElementById("enterpriseModal");
    if (modal) modal.style.display = "none";
  };

  const entForm = document.getElementById("enterpriseInquiryForm");
  if (entForm) {
    entForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const res = await fetch("/api/subscription/change", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          credentials: "same-origin",
          body: JSON.stringify({
            plan_id: "enterprise",
            billing_cycle: "custom",
            organization: document.getElementById("entOrg").value.trim(),
            contact_email: document.getElementById("entEmail").value.trim(),
            notes: document.getElementById("entNotes").value.trim(),
          }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error((data.detail && (data.detail.message || data.detail)) || `HTTP ${res.status}`);
        window.closeEnterpriseModal();
        showBanner(data.message || "Enterprise inquiry submitted.", "success");
      } catch (err) {
        showBanner(err.message, "error");
      }
    });
  }

  window.addEventListener("dakini:account-ready", (ev) => {
    currentSub = ev.detail && ev.detail.subscription ? ev.detail.subscription : null;
    renderCards();
  });

  async function init() {
    try {
      const res = await fetch("/api/plans");
      const data = await res.json();
      plansData = data.plans || [];
      referencePricing = data.reference_pricing || null;
      paymentGateway = data.payment_gateway || { configured: false, provider: "razorpay" };
      const notice = document.getElementById("pricingGatewayNotice");
      if (notice) {
        notice.style.display = "block";
        notice.textContent = paymentGateway.configured
          ? `Payment gateway (${paymentGateway.provider}) configured. Paid subscriptions activate strictly after verified webhook confirmation.`
          : "Notice: Razorpay credentials are not yet configured on this server. Paid tier requests are saved as pending payment and never auto-activated without verified payment confirmation. " + (data.pricing_notice || "");
      }
      const pol = document.getElementById("creditPolicyText");
      if (pol) pol.textContent = data.credit_policy || "";
      const costsRow = document.getElementById("creditCostsRow");
      if (costsRow && data.credit_costs) {
        costsRow.innerHTML = Object.entries(data.credit_costs)
          .map(([k, v]) => `<span class="outreach-badge violet">${esc(k.replaceAll("_", " "))}: ${v} credit${v === 1 ? "" : "s"}</span>`)
          .join("");
      }
      renderCards();
      renderPolicies();
      renderComparisonTable();
    } catch (err) {
      showBanner(`Unable to load plans: ${err.message}`, "error");
    }
  }

  init();
})();
