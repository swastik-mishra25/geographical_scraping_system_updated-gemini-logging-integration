// Dedicated Buy Credits Page Controller (/credits)
(function () {
  let packages = [];
  let selectedId = null;

  function esc(s) {
    return String(s ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }

  function fmtMoney(amount, currency) {
    const sym = currency === "INR" ? "₹" : `${currency} `;
    return `${sym}${Number(amount || 0).toLocaleString("en-IN", { minimumFractionDigits: 0, maximumFractionDigits: 2 })}`;
  }

  function renderPackages() {
    const grid = document.getElementById("packagesGrid");
    if (!grid) return;
    if (!packages.length) {
      grid.innerHTML = '<div style="color: var(--text-subtle);">No credit packages are configured.</div>';
      return;
    }
    grid.innerHTML = packages.map(p => {
      const cls = ["pkg-card", p.recommended ? "recommended" : "", p.package_id === selectedId ? "selected" : ""].filter(Boolean).join(" ");
      return `
        <article class="${cls}" role="button" tabindex="0" onclick="selectCreditPackage('${esc(p.package_id)}')" onkeydown="if(event.key==='Enter'||event.key===' ')selectCreditPackage('${esc(p.package_id)}')">
          ${p.recommended ? '<span class="pkg-ribbon">Recommended</span>' : ""}
          <div>
            <h2 style="font-size: 16px; font-weight: 800; color: var(--text-black);">${esc(p.name)}</h2>
            <p style="font-size: 12px; color: var(--text-muted); margin-top: 4px;">${esc(p.description || "")}</p>
            <div style="margin-top: 14px;">
              <div class="pkg-price">${fmtMoney(p.base_price, p.currency || "INR")}</div>
              <div style="font-size: 12px; color: var(--text-subtle); margin-top: 2px;">
                <strong>${Number(p.credits).toLocaleString()} credits</strong> · ${fmtMoney(p.price_per_credit, p.currency || "INR")} / credit
              </div>
            </div>
          </div>
          <button type="button" class="${p.package_id === selectedId ? "btn-submit-scrape" : "btn-action-sm btn-violet-outline"}" style="width: 100%; padding: 9px;" onclick="event.stopPropagation(); selectCreditPackage('${esc(p.package_id)}');">
            ${p.package_id === selectedId ? "✓ Selected" : "Select Package"}
          </button>
        </article>
      `;
    }).join("");

    const sel = packages.find(p => p.package_id === selectedId);
    const sumEl = document.getElementById("selectedPkgSummary");
    const btn = document.getElementById("btnProceedCheckout");
    if (sel && sumEl && btn) {
      sumEl.textContent = `${sel.name} (${Number(sel.credits).toLocaleString()} credits — ${fmtMoney(sel.base_price, sel.currency || "INR")})`;
      btn.disabled = false;
    } else if (sumEl && btn) {
      sumEl.textContent = "None";
      btn.disabled = true;
    }
  }

  window.selectCreditPackage = function (pkgId) {
    selectedId = pkgId;
    renderPackages();
  };

  window.proceedToCheckout = function () {
    if (!selectedId) return;
    window.location.href = `/checkout?package=${encodeURIComponent(selectedId)}`;
  };

  async function loadWallet() {
    try {
      const res = await fetch("/api/wallet", { credentials: "same-origin" });
      if (res.ok) {
        const w = await res.json();
        document.getElementById("walletBalanceNum").textContent = Number(w.balance_credits || 0).toLocaleString();
      }
    } catch {
      // Guest viewer
    }
  }

  window.addEventListener("dakini:account-ready", (ev) => {
    const m = ev.detail && ev.detail.usage && ev.detail.usage.monthly;
    if (m) {
      document.getElementById("monthlyBalanceNum").textContent = Number(m.credits_remaining || 0).toLocaleString();
    }
    loadWallet();
  });

  async function init() {
    try {
      const res = await fetch("/api/credits/packages");
      const data = await res.json();
      packages = data.packages || [];
      const rec = packages.find(p => p.recommended) || packages[0];
      if (rec) selectedId = rec.package_id;

      const notice = document.getElementById("creditsNotice");
      if (notice && data.pricing_notice) {
        notice.style.display = "block";
        notice.textContent = "ℹ️ " + data.pricing_notice;
      }
      renderPackages();
      if (window.ensureAuthenticated) {
        await window.ensureAuthenticated({ redirect: false });
      }
    } catch (err) {
      const notice = document.getElementById("creditsNotice");
      if (notice) {
        notice.style.display = "block";
        notice.className = "status-banner error";
        notice.textContent = `Unable to load packages: ${err.message}`;
      }
    }
  }

  init();
})();
