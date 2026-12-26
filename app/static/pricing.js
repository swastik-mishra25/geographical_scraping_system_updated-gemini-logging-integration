// Dynamic Pricing Page powered strictly by GET /api/plans + Razorpay Standard Checkout
(function () {
  let plansData = [];
  let referencePricing = null;
  let currentSub = null;
  let billingCycle = "monthly";
  let paymentGateway = { configured: false, checkout_ready: false, provider: "razorpay", mode: "unconfigured" };

  function esc(str) {
    if (str === null || str === undefined) return "";
    return String(str)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#039;");
  }

  function fmtPrice(val, currency) {
    const sym = currency === "INR" ? "₹" : `${currency || "INR"} `;
    return `${sym}${Number(val).toLocaleString("en-IN", { minimumFractionDigits: 0, maximumFractionDigits: 2 })}`;
  }

  function showBanner(msg, type = "info") {
    const el = document.getElementById("pricingActionBanner");
    if (!el) return;
    el.style.display = "block";
    el.className = "status-banner" + (type === "success" ? " success" : type === "error" ? " error" : "");
    el.textContent = msg;
    el.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function showInvoiceBox(vData) {
    const box = document.getElementById("pricingInvoiceBox");
    if (!box) return;
    box.style.display = "block";
    const invLinks = vData.invoice_id
      ? ` · <a href="/api/invoices/${encodeURIComponent(vData.invoice_id)}/download" target="_blank" style="color:#065f46;font-weight:800;">View GST Invoice (HTML)</a>` +
        ` · <a href="/api/invoices/${encodeURIComponent(vData.invoice_id)}/pdf" target="_blank" style="color:#065f46;font-weight:800;">Download PDF</a>`
      : "";
    box.innerHTML =
      `<strong>✓ Subscription Activated:</strong> ${esc(String(vData.plan_id || "").toUpperCase())} plan is now active` +
      (vData.invoice_number ? ` · Invoice <strong>${esc(vData.invoice_number)}</strong>` : "") +
      invLinks +
      ` · <a href="/subscription" style="color:#5b21b6;font-weight:800;">Manage Subscription →</a>`;
  }

  window.setBillingCycle = function (cycle) {
    billingCycle = cycle === "annual" ? "annual" : "monthly";
    document.getElementById("btnCycleMonthly")?.classList.toggle("active", billingCycle === "monthly");
    document.getElementById("btnCycleAnnual")?.classList.toggle("active", billingCycle === "annual");
    renderSaasPlans();
  };

  function renderSaasPlans() {
    const grid = document.getElementById("saasPlansGrid");
    if (!grid) return;
    if (!plansData.length) {
      grid.innerHTML = "";
      return;
    }
    const activePlanId = currentSub ? currentSub.plan_id : null;
    const activeCycle = currentSub ? currentSub.billing_cycle : null;
    const pendingPlanId = currentSub ? currentSub.pending_plan_id : null;

    grid.innerHTML = plansData.map(plan => {
      const pid = plan.plan_id;
      const isActive = activePlanId === pid && (pid === "free" || activeCycle === billingCycle);
      const isPending = pendingPlanId === pid && !isActive && !plan.is_custom_pricing;
      const rawPrice = billingCycle === "annual" ? plan.annual_price : plan.monthly_price;
      const hasPrice = rawPrice !== null && rawPrice !== undefined && Number(rawPrice) > 0;
      const curr = plan.currency || "INR";

      let priceMain = "Free";
      let priceNote = "Forever free starter tier";
      if (plan.is_custom_pricing) {
        priceMain = "Custom";
        priceNote = "Tailored volume pricing";
      } else if (pid !== "free") {
        if (hasPrice) {
          priceMain = fmtPrice(rawPrice, curr);
          priceNote = billingCycle === "annual" ? `per year · ${curr}` : `per month · ${curr}`;
        } else {
          priceMain = "Price TBD";
          priceNote = `Configure ${billingCycle} price in .env or Admin API`;
        }
      }

      const bullets = ((plan.features && plan.features.feature_bullets) || []).map(b => `<li>${esc(b)}</li>`).join("");
      let ctaHtml = "";
      if (plan.is_custom_pricing || plan.contact_sales_required) {
        ctaHtml = `<button type="button" class="btn-submit-scrape" style="padding: 10px;" onclick="openEnterpriseModal()">Contact Sales</button>`;
      } else if (isActive) {
        ctaHtml = `<button type="button" class="btn-action-sm btn-violet-outline" style="width: 100%; padding: 10px;" disabled>Current Active Plan</button>`;
      } else if (pid === "free") {
        ctaHtml = `<button type="button" class="btn-action-sm btn-violet-outline" style="width: 100%; padding: 10px;" onclick="selectPlan('free', 'Free')">Switch to Free</button>`;
      } else {
        const btnCls = plan.is_highlighted ? "btn-submit-scrape" : "btn-action-sm btn-violet-solid";
        const label = isPending
          ? `Retry Checkout (${plan.name})`
          : (hasPrice && paymentGateway.checkout_ready ? `Pay & Activate ${plan.name}` : `Choose ${plan.name}`);
        ctaHtml = `<button type="button" class="${btnCls}" style="width: 100%; padding: 10px;" onclick="selectPlan('${esc(pid)}', '${esc(plan.name)}')">${esc(label)}</button>`;
      }

      return `
        <article class="plan-card ${plan.is_highlighted ? "recommended" : ""}">
          ${plan.is_highlighted ? '<div class="plan-ribbon">Recommended</div>' : ""}
          <div>
            <div style="display: flex; justify-content: space-between; align-items: center; gap: 6px;">
              <h2 class="plan-name">${esc(plan.name)}</h2>
              ${isActive ? '<span class="outreach-badge ok">Active</span>' : (isPending ? '<span class="outreach-badge warn">Pending</span>' : "")}
            </div>
            <p class="plan-tagline">${esc(plan.tagline)}</p>
            <div class="plan-price-box">
              <div class="plan-price">${esc(priceMain)}</div>
              <div class="plan-price-note">${esc(priceNote)}</div>
            </div>
            <ul class="plan-quota-list">
              <li><span>Monthly Credits</span><strong>${Number(plan.monthly_credits).toLocaleString()}</strong></li>
              <li><span>Daily Requests</span><strong>${Number(plan.daily_request_limit).toLocaleString()}</strong></li>
              <li><span>Max Leads / Run</span><strong>${Number(plan.max_results_per_request).toLocaleString()}</strong></li>
            </ul>
            <ul class="plan-bullets">${bullets}</ul>
          </div>
          <div>${ctaHtml}</div>
        </article>
      `;
    }).join("");
  }

  function renderCards() {
    const grid = document.getElementById("pricingCardsGrid");
    if (!grid) return;
    const tiers = (referencePricing && Array.isArray(referencePricing.tiers)) ? referencePricing.tiers : [];
    const activePlanId = currentSub ? currentSub.plan_id : null;

    if (!tiers.length) {
      grid.innerHTML = '<div style="grid-column:1/-1;text-align:center;color:var(--text-subtle);">No reference tiers configured.</div>';
      return;
    }

    grid.innerHTML = tiers.map(tier => {
      const bullets = (tier.features || []).map(b => `<li>${esc(b)}</li>`).join("");
      const mapped = tier.mapped_plan_id || "professional";
      const isActiveMatch = activePlanId && activePlanId === mapped && tier.tier_id !== "apex";

      let ctaHtml = "";
      if (tier.is_custom_pricing) {
        ctaHtml = `<button type="button" class="btn-submit-scrape" style="padding: 10px;" onclick="openEnterpriseModal()">Contact Sales</button>`;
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
    const buyerState = (document.getElementById("pricingBuyerState")?.value || "").trim();
    const endpoint = planId === "free" ? "/api/subscription/change" : "/api/payments/checkout";

    try {
      const res = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        body: JSON.stringify({
          plan_id: planId,
          billing_cycle: planId === "free" ? "monthly" : billingCycle,
          buyer_state: buyerState,
          notes: tierLabel ? `Selected plan: ${tierLabel}` : "",
        }),
      });
      const data = await res.json();

      if (!res.ok) {
        const msg =
          data.message ||
          (data.detail && (data.detail.message || data.detail)) ||
          `HTTP ${res.status}`;
        currentSub = data.subscription || currentSub;
        renderSaasPlans();
        renderCards();
        showBanner(msg, res.status === 503 || res.status === 422 ? "info" : "error");
        return;
      }

      currentSub = data.subscription || currentSub;
      renderSaasPlans();
      renderCards();

      // Open Razorpay Standard Checkout when backend returned a live/test order
      if (data.order_id && data.key_id && typeof window.openRazorpayStandardCheckout === "function") {
        await window.openRazorpayStandardCheckout({
          keyId: data.key_id,
          orderId: data.order_id,
          amountPaise: data.amount_paise,
          currency: data.currency || "INR",
          name: "Dakini AI",
          description: `${data.plan_name || planId} Plan (${data.billing_cycle || billingCycle})`,
          transactionId: data.transaction_id,
          prefill: {
            name: acct.user.full_name || "",
            email: acct.user.email || "",
          },
          notes: {
            transaction_id: data.transaction_id,
            plan_id: planId,
            billing_cycle: billingCycle,
          },
          onVerified: async (vData) => {
            if (vData.subscription) currentSub = vData.subscription;
            showBanner(vData.message || "Payment verified and subscription activated!", "success");
            showInvoiceBox(vData);
            if (window.ensureAuthenticated) {
              const refreshed = await window.ensureAuthenticated({ redirect: false });
              if (refreshed && refreshed.subscription) currentSub = refreshed.subscription;
            }
            renderSaasPlans();
            renderCards();
          },
          onCancelled: async (msg) => {
            showBanner(msg, "info");
            if (window.ensureAuthenticated) {
              const refreshed = await window.ensureAuthenticated({ redirect: false });
              if (refreshed && refreshed.subscription) currentSub = refreshed.subscription;
            }
            renderSaasPlans();
            renderCards();
          },
          onFailed: async (msg) => {
            showBanner(msg, "error");
            if (window.ensureAuthenticated) {
              const refreshed = await window.ensureAuthenticated({ redirect: false });
              if (refreshed && refreshed.subscription) currentSub = refreshed.subscription;
            }
            renderSaasPlans();
            renderCards();
          },
        });
        return;
      }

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
    renderSaasPlans();
    renderCards();
  });

  async function init() {
    try {
      const res = await fetch("/api/plans");
      const data = await res.json();
      plansData = data.plans || [];
      referencePricing = data.reference_pricing || null;
      paymentGateway = data.payment_gateway || { configured: false, checkout_ready: false, provider: "razorpay", mode: "unconfigured" };
      const notice = document.getElementById("pricingGatewayNotice");
      if (notice) {
        notice.style.display = "block";
        notice.textContent = paymentGateway.checkout_ready
          ? `Razorpay Standard Checkout ready (${String(paymentGateway.mode || "").toUpperCase()} mode). Paid plans activate strictly after verified payment confirmation.`
          : "Notice: Razorpay credentials are not yet configured on this server. Paid tier requests are saved as pending payment and never auto-activated without verified confirmation. " + (data.pricing_notice || "");
      }
      const pol = document.getElementById("creditPolicyText");
      if (pol) pol.textContent = data.credit_policy || "";
      const costsRow = document.getElementById("creditCostsRow");
      if (costsRow && data.credit_costs) {
        costsRow.innerHTML = Object.entries(data.credit_costs)
          .map(([k, v]) => `<span class="outreach-badge violet">${esc(k.replaceAll("_", " "))}: ${v} credit${v === 1 ? "" : "s"}</span>`)
          .join("");
      }
      renderSaasPlans();
      renderCards();
      renderPolicies();
      renderComparisonTable();
    } catch (err) {
      showBanner(`Unable to load plans: ${err.message}`, "error");
    }
  }

  init();
})();
