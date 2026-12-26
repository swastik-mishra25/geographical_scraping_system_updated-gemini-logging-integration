// System 1 Product Enhancements Module
// Adds: onboarding modal, 3-step quick-start strip, extra filters (keywords/job title/company size),
// masked live preview, cost confirmation modal, low-balance prompt, notification bell,
// Save-to-List & Report-Invalid-Lead row actions, and table column sorting.
(function () {
  let _confirmBypassOnce = false;
  let _currentAccount = null;

  function esc(s) {
    return String(s ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#039;");
  }

  function injectStyles() {
    if (document.getElementById("peStyles")) return;
    const st = document.createElement("style");
    st.id = "peStyles";
    st.textContent = `
      .pe-backdrop { position: fixed; inset: 0; background: rgba(15,23,42,0.52); z-index: 9999; display: flex; align-items: center; justify-content: center; padding: 16px; }
      .pe-modal { background: #fff; border-radius: 14px; max-width: 520px; width: 100%; padding: 24px; box-shadow: 0 20px 45px rgba(0,0,0,0.2); max-height: 90vh; overflow-y: auto; }
      .pe-preview-card { margin-top: 12px; padding: 14px 16px; border: 1.5px solid var(--violet-border, #ddd6fe); border-radius: 10px; background: #faf8ff; }
      .pe-preview-table { width: 100%; border-collapse: collapse; font-size: 12px; margin-top: 8px; }
      .pe-preview-table th, .pe-preview-table td { padding: 6px 8px; border-bottom: 1px solid #e9d5ff; text-align: left; }
      .pe-steps { display: flex; gap: 10px; flex-wrap: wrap; align-items: center; justify-content: space-between; padding: 10px 14px; background: #fff; border: 1px solid var(--border-light, #e2e8f0); border-radius: 10px; margin-bottom: 14px; font-size: 12.5px; }
      .pe-step-pill { padding: 4px 10px; border-radius: 999px; background: #f3e8ff; color: #5b21b6; font-weight: 700; }
      .pe-sort-th { cursor: pointer; user-select: none; }
      .pe-sort-th:hover { color: #5b21b6; text-decoration: underline; }
      .pe-row-btn { border: 1px solid #ddd6fe; background: #faf8ff; color: #5b21b6; border-radius: 5px; padding: 2px 6px; font-size: 11px; font-weight: 700; cursor: pointer; margin-top: 4px; margin-right: 4px; }
      .pe-row-btn.danger { border-color: #fecaca; background: #fef2f2; color: #991b1b; }
      .pe-notif-pop { position: fixed; top: 68px; right: 18px; width: 320px; max-width: calc(100vw - 32px); background: #fff; border: 1px solid #e2e8f0; border-radius: 12px; box-shadow: 0 12px 30px rgba(0,0,0,0.14); z-index: 9500; padding: 12px; }
    `;
    document.head.appendChild(st);
  }

  function injectActivationStrip() {
    const strip = document.getElementById("dashboardQuotaStrip");
    if (!strip || document.getElementById("peActivationStrip")) return;
    const bar = document.createElement("div");
    bar.id = "peActivationStrip";
    bar.className = "pe-steps";
    bar.innerHTML = `
      <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
        <strong style="color:#0f172a;">Quick Start:</strong>
        <span class="pe-step-pill">1. Search Location &amp; Filters</span>
        <span>→</span>
        <span class="pe-step-pill">2. Preview Masked Leads</span>
        <span>→</span>
        <span class="pe-step-pill">3. Unlock &amp; Export</span>
      </div>
      <div style="display:flex;gap:8px;align-items:center;">
        <a href="/credits" style="color:#6d28d9;font-weight:700;text-decoration:none;font-size:12px;">🪙 Buy Credits</a>
        <a href="/help" style="color:#475569;font-weight:600;text-decoration:none;font-size:12px;">❓ FAQ</a>
      </div>
    `;
    strip.parentNode.insertBefore(bar, strip.nextSibling);
  }

  function injectExtraFiltersAndPreview() {
    const form = document.getElementById("scrapeForm");
    const submitBtn = document.getElementById("submitButton");
    if (!form || !submitBtn || document.getElementById("peExtraFilters")) return;

    const filters = document.createElement("div");
    filters.id = "peExtraFilters";
    filters.style.cssText = "display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;margin:10px 0;";
    filters.innerHTML = `
      <div>
        <label class="form-label" for="peKeywords">Keywords (optional)</label>
        <input id="peKeywords" class="form-input" placeholder="e.g. SEO, SaaS, clinic" />
      </div>
      <div>
        <label class="form-label" for="peJobTitle">Target Job Title (optional)</label>
        <input id="peJobTitle" class="form-input" placeholder="e.g. Founder, Director" />
      </div>
      <div>
        <label class="form-label" for="peCompanySize">Company Size (optional)</label>
        <select id="peCompanySize" class="form-input">
          <option value="">Any size</option>
          <option value="small">Small (1–50)</option>
          <option value="medium">Medium (51–200)</option>
          <option value="large">Large (200+)</option>
        </select>
      </div>
    `;
    submitBtn.parentNode.insertBefore(filters, submitBtn);

    const previewBtn = document.createElement("button");
    previewBtn.id = "btnPreviewLeads";
    previewBtn.type = "button";
    previewBtn.className = "btn-action-sm btn-violet-outline";
    previewBtn.style.cssText = "width:100%;justify-content:center;padding:10px;margin-bottom:8px;font-weight:700;";
    previewBtn.textContent = "👁️ Preview Matching Leads (Masked, 0 Credits)";
    previewBtn.addEventListener("click", runLeadPreview);
    submitBtn.parentNode.insertBefore(previewBtn, submitBtn);

    const panel = document.createElement("div");
    panel.id = "pePreviewPanel";
    panel.style.display = "none";
    submitBtn.parentNode.insertBefore(panel, submitBtn.nextSibling);
  }

  function gatherScrapeParams() {
    return {
      city: (document.getElementById("city")?.value || "").trim(),
      category: (document.getElementById("category")?.value || "").trim(),
      keywords: (document.getElementById("peKeywords")?.value || "").trim(),
      job_title: (document.getElementById("peJobTitle")?.value || "").trim(),
      company_size: (document.getElementById("peCompanySize")?.value || "").trim(),
      phone_required: Boolean(document.getElementById("phoneRequired")?.checked),
      limit: Math.max(1, parseInt(document.getElementById("limit")?.value || "25", 10) || 25),
    };
  }

  async function runLeadPreview() {
    const panel = document.getElementById("pePreviewPanel");
    if (!panel) return;
    panel.style.display = "block";
    panel.className = "pe-preview-card";
    panel.innerHTML = '<div style="font-size:12.5px;color:#5b21b6;font-weight:700;">Loading masked preview...</div>';
    try {
      const res = await fetch("/api/scrape/preview", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        body: JSON.stringify(gatherScrapeParams()),
      });
      const d = await res.json();
      if (!res.ok) throw new Error((d.detail && (d.detail.message || d.detail)) || `HTTP ${res.status}`);

      const rows = (d.sample_previews || []).map(s => `
        <tr>
          <td><strong>${esc(s.company_name)}</strong>${s.already_unlocked ? ' <span style="color:#059669;font-size:10px;font-weight:800;">UNLOCKED</span>' : ""}</td>
          <td>${esc(s.city)}</td>
          <td style="font-family:var(--font-mono);">${esc(s.email_preview)}</td>
          <td style="font-family:var(--font-mono);">${esc(s.phone_preview)}</td>
          <td>${s.lead_quality_score}/100</td>
        </tr>
      `).join("");

      const balWarn = !d.sufficient_balance
        ? `<div style="margin-top:8px;padding:8px 10px;background:#fef2f2;border:1px solid #fecaca;border-radius:6px;color:#991b1b;font-size:12px;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
            <span>⚠️ Insufficient credits: need <strong>${d.credits_required}</strong>, have <strong>${d.available_credits}</strong> (short by ${d.shortfall_credits}).</span>
            <a href="/credits" class="btn-action-sm btn-violet-solid" style="text-decoration:none;">Buy Credits →</a>
           </div>`
        : "";

      panel.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
          <div style="font-size:13px;font-weight:800;color:#0f172a;">
            Cached Matches: ${d.total_cached_matches} · Already Unlocked: ${d.already_unlocked_count} · Est. Credits: <span style="color:#5b21b6;">${d.credits_required}</span>
          </div>
          <div style="font-size:12px;color:#475569;">Available: <strong>${d.available_credits} credits</strong></div>
        </div>
        ${balWarn}
        ${rows ? `<div style="overflow-x:auto;"><table class="pe-preview-table"><thead><tr><th>Company</th><th>City</th><th>Email Preview</th><th>Phone Preview</th><th>Score</th></tr></thead><tbody>${rows}</tbody></table></div>` : `<div style="margin-top:8px;font-size:12px;color:#475569;">No cached matches yet for these filters. Starting a scrape will discover fresh leads live (unused reservations auto-refund).</div>`}
        <div style="margin-top:6px;font-size:11px;color:#64748b;">${esc(d.note || "")}</div>
      `;
    } catch (err) {
      panel.innerHTML = `<div style="font-size:12.5px;color:#991b1b;">Preview error: ${esc(err.message)}</div>`;
    }
  }

  function interceptScrapeConfirm() {
    const form = document.getElementById("scrapeForm");
    if (!form) return;
    form.addEventListener("submit", async (e) => {
      if (_confirmBypassOnce) {
        _confirmBypassOnce = false;
        setTimeout(() => { if (window.ensureAuthenticated) window.ensureAuthenticated({ redirect: false }); }, 3500);
        return;
      }
      e.preventDefault();
      e.stopImmediatePropagation();
      const params = gatherScrapeParams();
      let estCredits = params.limit;
      let avail = 0;
      let enough = true;
      try {
        const res = await fetch("/api/scrape/preview", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          credentials: "same-origin",
          body: JSON.stringify(params),
        });
        if (res.ok) {
          const d = await res.json();
          estCredits = d.credits_required;
          avail = d.available_credits;
          enough = d.sufficient_balance;
        }
      } catch { /* fallback to form limit */ }

      showConfirmModal({ params, estCredits, avail, enough, form });
    }, true);
  }

  function showConfirmModal({ params, estCredits, avail, enough, form }) {
    const old = document.getElementById("peConfirmModal");
    if (old) old.remove();
    const wrap = document.createElement("div");
    wrap.id = "peConfirmModal";
    wrap.className = "pe-backdrop";
    wrap.innerHTML = `
      <div class="pe-modal">
        <h2 style="font-size:18px;font-weight:800;margin-bottom:6px;">${enough ? "Confirm Credit Usage" : "Insufficient Credit Balance"}</h2>
        <p style="font-size:13px;color:#475569;margin-bottom:14px;">
          Search: <strong>${esc(params.city || "—")}</strong> · <strong>${esc(params.category || "—")}</strong> (limit ${params.limit})
        </p>
        <div style="background:#faf8ff;border:1px solid #ddd6fe;border-radius:8px;padding:12px;font-size:13px;display:flex;flex-direction:column;gap:6px;">
          <div style="display:flex;justify-content:space-between;"><span>Estimated Credits Required</span><strong>${estCredits} credits</strong></div>
          <div style="display:flex;justify-content:space-between;"><span>Available Balance (Plan + Wallet)</span><strong>${avail} credits</strong></div>
          <div style="font-size:11.5px;color:#64748b;margin-top:4px;">Unused or failed lead reservations are refunded automatically on completion.</div>
        </div>
        <div style="display:flex;gap:8px;justify-content:flex-end;margin-top:16px;flex-wrap:wrap;">
          <button type="button" id="peCancelConfirm" class="btn-action-sm btn-violet-outline">Cancel</button>
          ${enough
            ? `<button type="button" id="peProceedConfirm" class="btn-action-sm btn-violet-solid" style="padding:9px 16px;">Confirm &amp; Start Scrape</button>`
            : `<a href="/credits" class="btn-action-sm btn-violet-solid" style="text-decoration:none;padding:9px 16px;">Buy Credits →</a>`
          }
        </div>
      </div>
    `;
    document.body.appendChild(wrap);
    document.getElementById("peCancelConfirm").onclick = () => wrap.remove();
    const go = document.getElementById("peProceedConfirm");
    if (go) {
      go.onclick = () => {
        wrap.remove();
        _confirmBypassOnce = true;
        form.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
      };
    }
  }

  async function maybeShowOnboarding() {
    try {
      const res = await fetch("/api/auth/preferences", { credentials: "same-origin" });
      if (!res.ok) return;
      const { preferences: prefs } = await res.json();
      if (!prefs) return;
      // Apply saved defaults if fields are still untouched defaults
      if (prefs.default_city && document.getElementById("city") && !document.getElementById("city").dataset.peApplied) {
        document.getElementById("city").dataset.peApplied = "1";
      }
      if (prefs.onboarding_completed || prefs.onboarding_skipped) return;

      const wrap = document.createElement("div");
      wrap.id = "peOnboardingModal";
      wrap.className = "pe-backdrop";
      wrap.innerHTML = `
        <div class="pe-modal">
          <h2 style="font-size:20px;font-weight:800;margin-bottom:4px;">Welcome to Dakini AI 👋</h2>
          <p style="font-size:13px;color:#475569;margin-bottom:14px;">Two quick questions to personalize your default lead discovery workspace (optional).</p>
          <div class="form-group" style="margin-bottom:12px;">
            <label class="form-label" for="obRole">Your Role</label>
            <input id="obRole" class="form-input" placeholder="e.g. Agency Owner, Sales Lead, Founder" />
          </div>
          <div class="form-group" style="margin-bottom:12px;">
            <label class="form-label" for="obIndustry">Target Industry</label>
            <input id="obIndustry" class="form-input" value="${esc(prefs.default_industry || "Digital Marketing")}" />
          </div>
          <div class="form-group" style="margin-bottom:14px;">
            <label class="form-label" for="obCity">Default City (optional)</label>
            <input id="obCity" class="form-input" placeholder="e.g. Bhubaneswar, Mumbai, Bengaluru" />
          </div>
          <div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;">
            <button type="button" id="obSkip" class="btn-action-sm btn-violet-outline">Skip for now</button>
            <button type="button" id="obSave" class="btn-action-sm btn-violet-solid" style="padding:9px 18px;">Save &amp; Start</button>
          </div>
        </div>
      `;
      document.body.appendChild(wrap);
      document.getElementById("obSkip").onclick = async () => {
        await fetch("/api/auth/preferences", {
          method: "PUT", headers: { "Content-Type": "application/json" }, credentials: "same-origin",
          body: JSON.stringify({ onboarding_skipped: true }),
        }).catch(() => {});
        wrap.remove();
      };
      document.getElementById("obSave").onclick = async () => {
        const ind = document.getElementById("obIndustry").value.trim() || "Digital Marketing";
        const cty = document.getElementById("obCity").value.trim();
        await fetch("/api/auth/preferences", {
          method: "PUT", headers: { "Content-Type": "application/json" }, credentials: "same-origin",
          body: JSON.stringify({
            role_title: document.getElementById("obRole").value.trim(),
            default_industry: ind, default_city: cty, onboarding_completed: true,
          }),
        }).catch(() => {});
        if (cty && document.getElementById("city")) document.getElementById("city").value = cty;
        if (document.getElementById("category")) document.getElementById("category").value = ind;
        wrap.remove();
      };
    } catch { /* ignore */ }
  }

  window.toggleNotificationsPopover = async function () {
    const existing = document.getElementById("peNotifPopover");
    if (existing) { existing.remove(); return; }
    const pop = document.createElement("div");
    pop.id = "peNotifPopover";
    pop.className = "pe-notif-pop";
    pop.innerHTML = '<div style="font-size:12px;color:#64748b;">Loading notifications...</div>';
    document.body.appendChild(pop);
    try {
      const res = await fetch("/api/notifications", { credentials: "same-origin" });
      const d = await res.json();
      const items = d.notifications || [];
      pop.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
          <strong style="font-size:13px;">Notifications</strong>
          <button type="button" id="peMarkReadBtn" style="border:none;background:none;color:#6d28d9;font-size:11.5px;font-weight:700;cursor:pointer;">Mark all read</button>
        </div>
        ${items.length ? items.slice(0, 8).map(n => `
          <div style="padding:8px;border-radius:6px;background:${n.is_read ? "#f8fafc" : "#faf8ff"};border:1px solid #e2e8f0;margin-bottom:6px;font-size:12px;">
            <div style="font-weight:700;">${esc(n.title)}</div>
            <div style="color:#475569;">${esc(n.message)}</div>
          </div>
        `).join("") : '<div style="font-size:12px;color:#64748b;">No notifications yet.</div>'}
      `;
      document.getElementById("peMarkReadBtn").onclick = async () => {
        await fetch("/api/notifications/read", {
          method: "POST", headers: { "Content-Type": "application/json" }, credentials: "same-origin",
          body: JSON.stringify({}),
        });
        const badge = document.getElementById("hdrNotifCount");
        if (badge) badge.textContent = "0";
        pop.remove();
      };
    } catch { pop.innerHTML = '<div style="font-size:12px;color:#991b1b;">Failed to load.</div>'; }
  };

  async function refreshNotifBadge() {
    try {
      const res = await fetch("/api/notifications?limit=10", { credentials: "same-origin" });
      if (!res.ok) return;
      const d = await res.json();
      const el = document.getElementById("hdrNotifCount");
      if (el) el.textContent = String(d.unread_count || 0);
    } catch { /* ignore */ }
  }

  function openSaveToListModal(companyId, companyName) {
    const old = document.getElementById("peSaveListModal");
    if (old) old.remove();
    const wrap = document.createElement("div");
    wrap.id = "peSaveListModal";
    wrap.className = "pe-backdrop";
    wrap.innerHTML = `
      <div class="pe-modal">
        <h2 style="font-size:17px;font-weight:800;margin-bottom:6px;">Save Lead to List</h2>
        <p style="font-size:12.5px;color:#475569;margin-bottom:10px;">${esc(companyName)}</p>
        <div id="peListChoices" style="margin-bottom:10px;font-size:12.5px;color:#64748b;">Loading lists...</div>
        <div style="display:flex;gap:8px;margin-top:10px;">
          <input id="peNewListName" class="form-input" placeholder="Or create a new list name..." />
          <button type="button" id="peCreateAndSave" class="btn-action-sm btn-violet-solid" style="flex:none;">Create &amp; Save</button>
        </div>
        <div style="display:flex;justify-content:flex-end;margin-top:12px;">
          <button type="button" id="peCloseListModal" class="btn-action-sm btn-violet-outline">Close</button>
        </div>
      </div>
    `;
    document.body.appendChild(wrap);
    document.getElementById("peCloseListModal").onclick = () => wrap.remove();
    fetch("/api/lists", { credentials: "same-origin" }).then(r => r.json()).then(d => {
      const box = document.getElementById("peListChoices");
      const lists = d.lists || [];
      if (!lists.length) {
        box.textContent = "No saved lists yet. Create one below!";
        return;
      }
      box.innerHTML = lists.map(l => `
        <button type="button" data-lid="${esc(l.list_id)}" class="btn-action-sm btn-violet-outline" style="margin:3px;">
          📁 ${esc(l.name)} (${l.item_count || 0})
        </button>
      `).join("");
      box.querySelectorAll("button[data-lid]").forEach(btn => {
        btn.onclick = async () => {
          await fetch(`/api/lists/${encodeURIComponent(btn.dataset.lid)}/items`, {
            method: "POST", headers: { "Content-Type": "application/json" }, credentials: "same-origin",
            body: JSON.stringify({ company_id: companyId }),
          });
          btn.textContent = "✓ Saved!";
          btn.disabled = true;
        };
      });
    });
    document.getElementById("peCreateAndSave").onclick = async () => {
      const name = document.getElementById("peNewListName").value.trim();
      if (!name) return;
      const r1 = await fetch("/api/lists", {
        method: "POST", headers: { "Content-Type": "application/json" }, credentials: "same-origin",
        body: JSON.stringify({ name }),
      });
      if (r1.ok) {
        const created = await r1.json();
        await fetch(`/api/lists/${encodeURIComponent(created.list.list_id)}/items`, {
          method: "POST", headers: { "Content-Type": "application/json" }, credentials: "same-origin",
          body: JSON.stringify({ company_id: companyId }),
        });
        wrap.remove();
      }
    };
  }

  function openFlagLeadModal(companyId, companyName) {
    const old = document.getElementById("peFlagModal");
    if (old) old.remove();
    const wrap = document.createElement("div");
    wrap.id = "peFlagModal";
    wrap.className = "pe-backdrop";
    wrap.innerHTML = `
      <div class="pe-modal">
        <h2 style="font-size:17px;font-weight:800;margin-bottom:6px;">Report Invalid Lead</h2>
        <p style="font-size:12.5px;color:#475569;margin-bottom:10px;">${esc(companyName)}</p>
        <div class="form-group" style="margin-bottom:10px;">
          <label class="form-label" for="peFlagField">Field with Issue</label>
          <select id="peFlagField" class="form-input">
            <option value="email">Invalid / Bounced Email</option>
            <option value="phone">Wrong / Disconnected Phone</option>
            <option value="website">Dead / Wrong Website</option>
            <option value="company">Closed / Duplicate Company</option>
            <option value="other">Other</option>
          </select>
        </div>
        <div class="form-group" style="margin-bottom:12px;">
          <label class="form-label" for="peFlagReason">Reason</label>
          <textarea id="peFlagReason" class="form-input" rows="3" placeholder="Briefly describe what is incorrect..."></textarea>
        </div>
        <div id="peFlagStatus" style="font-size:12px;margin-bottom:8px;"></div>
        <div style="display:flex;gap:8px;justify-content:flex-end;">
          <button type="button" id="peFlagCancel" class="btn-action-sm btn-violet-outline">Cancel</button>
          <button type="button" id="peFlagSubmit" class="btn-action-sm btn-violet-solid">Submit Dispute</button>
        </div>
      </div>
    `;
    document.body.appendChild(wrap);
    document.getElementById("peFlagCancel").onclick = () => wrap.remove();
    document.getElementById("peFlagSubmit").onclick = async () => {
      const reason = document.getElementById("peFlagReason").value.trim();
      const status = document.getElementById("peFlagStatus");
      if (reason.length < 3) { status.style.color = "#991b1b"; status.textContent = "Please describe the issue."; return; }
      const res = await fetch(`/api/leads/${encodeURIComponent(companyId)}/flag`, {
        method: "POST", headers: { "Content-Type": "application/json" }, credentials: "same-origin",
        body: JSON.stringify({ field_type: document.getElementById("peFlagField").value, reason }),
      });
      const d = await res.json();
      if (res.ok) {
        status.style.color = "#065f46";
        status.textContent = d.message || "Dispute submitted!";
        setTimeout(() => wrap.remove(), 1200);
      } else {
        status.style.color = "#991b1b";
        status.textContent = d.detail || "Failed to submit.";
      }
    };
  }

  function enhanceResultsTable() {
    const container = document.getElementById("results");
    if (!container) return;
    const tbl = container.querySelector("table");
    if (!tbl) return;

    // Make headers sortable
    tbl.querySelectorAll("thead th").forEach((th, idx) => {
      if (idx > 5 || th.dataset.peSortBound) return;
      th.dataset.peSortBound = "1";
      th.classList.add("pe-sort-th");
      th.title = "Click to sort";
      th.addEventListener("click", () => {
        const tbody = tbl.querySelector("tbody");
        if (!tbody) return;
        const asc = th.dataset.sortDir !== "asc";
        th.dataset.sortDir = asc ? "asc" : "desc";
        const rows = Array.from(tbody.querySelectorAll("tr"));
        rows.sort((a, b) => {
          const av = (a.children[idx]?.textContent || "").trim().toLowerCase();
          const bv = (b.children[idx]?.textContent || "").trim().toLowerCase();
          return asc ? av.localeCompare(bv, undefined, { numeric: true }) : bv.localeCompare(av, undefined, { numeric: true });
        });
        rows.forEach(r => tbody.appendChild(r));
      });
    });

    // Inject Save-to-List & Report buttons into rows
    tbl.querySelectorAll("tbody tr").forEach(tr => {
      if (tr.dataset.peEnhanced) return;
      tr.dataset.peEnhanced = "1";
      const lastCell = tr.lastElementChild;
      const nameEl = tr.querySelector("td strong");
      if (!lastCell || !nameEl) return;
      const companyName = nameEl.textContent.trim();
      const cidMatch = (tr.innerHTML.match(/company_id["']?\s*[:=]\s*["']([^"']+)/) || []);
      const companyId = cidMatch[1] || companyName.toLowerCase().replace(/[^a-z0-9]+/g, "_").slice(0, 40);

      const bar = document.createElement("div");
      const saveBtn = document.createElement("button");
      saveBtn.type = "button";
      saveBtn.className = "pe-row-btn";
      saveBtn.textContent = "📁 Save";
      saveBtn.onclick = () => openSaveToListModal(companyId, companyName);

      const flagBtn = document.createElement("button");
      flagBtn.type = "button";
      flagBtn.className = "pe-row-btn danger";
      flagBtn.textContent = "🚩 Report";
      flagBtn.onclick = () => openFlagLeadModal(companyId, companyName);

      bar.appendChild(saveBtn);
      bar.appendChild(flagBtn);
      lastCell.appendChild(bar);
    });
  }

  function observeResults() {
    const container = document.getElementById("results");
    if (!container) return;
    new MutationObserver(() => enhanceResultsTable()).observe(container, { childList: true, subtree: true });
  }

  window.addEventListener("dakini:account-ready", (ev) => {
    _currentAccount = ev.detail;
    refreshNotifBadge();
    maybeShowOnboarding();
  });

  document.addEventListener("DOMContentLoaded", () => {
    injectStyles();
    injectActivationStrip();
    injectExtraFiltersAndPreview();
    interceptScrapeConfirm();
    observeResults();
  });
})();
