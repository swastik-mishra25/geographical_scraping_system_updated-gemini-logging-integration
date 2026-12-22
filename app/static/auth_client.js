// Shared frontend session helper & global 401 handler for Dakini AI SaaS
(function () {
  const _origFetch = window.fetch.bind(window);
  let _cachedAccount = null;

  window.dakiniAccount = null;

  window.fetch = async function (input, init) {
    const opts = { ...(init || {}) };
    if (!opts.credentials) opts.credentials = "same-origin";
    const resp = await _origFetch(input, opts);
    try {
      const urlStr = typeof input === "string" ? input : (input && input.url) || "";
      const isAuthApi = urlStr.includes("/api/auth/");
      const isPublic = urlStr.includes("/api/plans") || urlStr.includes("/api/health");
      if (resp.status === 401 && !isAuthApi && !isPublic && urlStr.includes("/api/") && !urlStr.includes("/api/settings/") && !urlStr.includes("/api/email/")) {
        // Session expired — redirect cleanly to login preserving current location
        const next = encodeURIComponent(window.location.pathname + window.location.search);
        window.location.replace(`/login?next=${next}`);
      }
    } catch {
      // never disrupt fetch return
    }
    return resp;
  };

  window.ensureAuthenticated = async function ({ redirect = true } = {}) {
    try {
      const res = await _origFetch("/api/auth/me", { credentials: "same-origin" });
      if (!res.ok) {
        if (redirect) {
          const next = encodeURIComponent(window.location.pathname + window.location.search);
          window.location.replace(`/login?next=${next}`);
        }
        return null;
      }
      const data = await res.json();
      _cachedAccount = data;
      window.dakiniAccount = data;
      window.dispatchEvent(new CustomEvent("dakini:account-ready", { detail: data }));
      updateHeaderAuthUI(data);
      return data;
    } catch {
      return null;
    }
  };

  window.getDakiniAccount = function () {
    return _cachedAccount;
  };

  window.dakiniLogout = async function () {
    try {
      await _origFetch("/api/auth/logout", { method: "POST", credentials: "same-origin" });
    } catch {
      // ignore network issue
    }
    sessionStorage.removeItem("dakini_outreach_api_key");
    window.location.replace("/login");
  };

  function updateHeaderAuthUI(account) {
    const userBadge = document.getElementById("hdrUserName");
    const creditBadge = document.getElementById("hdrCreditsText");
    const planBadge = document.getElementById("hdrPlanBadge");
    const envBtn = document.getElementById("btnHeaderEnvSettings");
    const loginLink = document.getElementById("hdrLoginLink");
    const logoutBtn = document.getElementById("btnHeaderLogout");
    const accountNav = document.getElementById("hdrAccountNav");

    if (!account || !account.user) {
      if (loginLink) loginLink.style.display = "inline-flex";
      if (accountNav) accountNav.style.display = "none";
      return;
    }

    if (loginLink) loginLink.style.display = "none";
    if (accountNav) accountNav.style.display = "inline-flex";
    if (logoutBtn) logoutBtn.style.display = "inline-flex";
    if (userBadge) userBadge.textContent = account.user.full_name || account.user.email;
    if (envBtn && account.user.role !== "admin") {
      envBtn.style.display = "none";
    }
    if (planBadge && account.subscription && account.subscription.plan_name) {
      planBadge.textContent = account.subscription.plan_name;
    }
    if (creditBadge && account.usage && account.usage.monthly) {
      const m = account.usage.monthly;
      creditBadge.textContent = `${m.credits_remaining} / ${m.credits_limit} credits`;
    }

    const quotaStrip = document.getElementById("dashboardQuotaStrip");
    const quotaText = document.getElementById("dashboardQuotaText");
    if (quotaStrip && quotaText && account.usage && account.usage.monthly) {
      const m = account.usage.monthly;
      const d = account.usage.daily || {};
      const planName = (account.subscription && account.subscription.plan_name) || "Free";
      const warnings = Array.isArray(account.usage.warnings) ? account.usage.warnings : [];
      const hasCritical = warnings.some(w => w.level === "critical" || w.level === "exceeded");
      const hasWarn = warnings.length > 0;
      quotaStrip.style.display = "flex";
      quotaStrip.className = "status-banner" + (hasCritical ? " error" : "");
      if (!hasCritical && hasWarn) {
        quotaStrip.style.background = "#fffbeb";
        quotaStrip.style.borderColor = "#fde68a";
        quotaStrip.style.color = "#92400e";
      } else if (!hasCritical) {
        quotaStrip.style.background = "#faf8ff";
        quotaStrip.style.borderColor = "var(--violet-border, #e9d5ff)";
        quotaStrip.style.color = "var(--text-black)";
      }
      const esc = (s) => String(s ?? "").replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
      const warnText = warnings.length > 0 ? ` · <strong>⚠️ ${esc(warnings[0].message)}</strong>` : "";
      const resetShort = m.reset_at ? String(m.reset_at).slice(0, 10) : "—";
      quotaText.innerHTML =
        `<span><strong>${esc(planName)} Plan</strong></span>` +
        `<span>Credits: <strong>${Number(m.credits_remaining).toLocaleString()}</strong> / ${Number(m.credits_limit).toLocaleString()} left</span>` +
        `<span>Today: <strong>${Number(d.requests_used || 0).toLocaleString()}</strong> / ${Number(d.requests_limit || 0).toLocaleString()} req</span>` +
        `<span style="color: var(--text-muted);">Resets ${esc(resetShort)} UTC</span>` +
        warnText;
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    const p = window.location.pathname.toLowerCase();
    const isProtectedPage = p === "/" || p.startsWith("/profile") || p.startsWith("/usage") || p.startsWith("/subscription");
    const isPublicPage = p.startsWith("/pricing") || p.startsWith("/api-docs");
    if (isProtectedPage) {
      window.ensureAuthenticated({ redirect: true });
    } else if (isPublicPage) {
      window.ensureAuthenticated({ redirect: false });
    }
  });
})();
