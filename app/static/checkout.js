// Credit Package Checkout Controller (/checkout) — Razorpay Standard Checkout
// Always creates orders & verifies signatures on the backend; never simulates payment success.
(function () {
  const params = new URLSearchParams(window.location.search);
  const pkgId = params.get("package") || "pack_1500";
  let lastSummary = null;

  function esc(s) {
    return String(s ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }

  function fmtMoney(val, currency) {
    const sym = currency === "INR" ? "₹" : `${currency} `;
    return `${sym}${Number(val || 0).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  }

  function showBanner(msg, kind = "info") {
    const el = document.getElementById("checkoutBanner");
    if (!el) return;
    el.style.display = "block";
    el.className = "status-banner" + (kind === "error" ? " error" : (kind === "success" ? " success" : ""));
    el.textContent = msg;
    el.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function updatePayButtonState(loading, labelOverride) {
    const btn = document.getElementById("btnConfirmCheckout");
    if (!btn) return;
    btn.disabled = Boolean(loading);
    if (labelOverride) {
      btn.textContent = labelOverride;
    } else if (lastSummary) {
      const cur = lastSummary.currency || "INR";
      btn.textContent = lastSummary.payment_connected
        ? `Pay ${fmtMoney(lastSummary.total_payable, cur)} with Razorpay`
        : "Pay with Razorpay (Gateway Setup Required)";
    }
  }

  window.loadSummary = async function () {
    const stateVal = (document.getElementById("coState")?.value || "").trim();
    try {
      const res = await fetch("/api/checkout/summary", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        body: JSON.stringify({ package_id: pkgId, buyer_state: stateVal }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error((data.detail && (data.detail.message || data.detail)) || `HTTP ${res.status}`);
      }
      lastSummary = data;
      const pkg = data.package || {};
      const cust = data.customer || {};
      const tax = data.tax_breakdown || {};
      const cur = data.currency || "INR";

      document.getElementById("coName").value = cust.full_name || "—";
      document.getElementById("coEmail").value = cust.email || "—";
      document.getElementById("sumPkgName").textContent = pkg.name || pkgId;
      document.getElementById("sumCredits").textContent = `${Number(pkg.credits || 0).toLocaleString()} credits`;
      document.getElementById("sumWalletBal").textContent = `${Number(data.wallet_balance_credits || 0).toLocaleString()} credits`;
      document.getElementById("sumBase").textContent = fmtMoney(tax.taxable_value ?? pkg.base_price, cur);
      const gstTotal = Number(tax.tax_amount || 0);
      document.getElementById("sumTaxLabel").textContent = `GST (${Number(tax.gst_rate_pct || 0)}%)`;
      document.getElementById("sumTax").textContent = fmtMoney(gstTotal, cur);
      if (Number(tax.cgst_amount || 0) > 0 || Number(tax.sgst_amount || 0) > 0) {
        document.getElementById("sumSplit").textContent = `CGST ${fmtMoney(tax.cgst_amount, cur)} + SGST ${fmtMoney(tax.sgst_amount, cur)}`;
      } else {
        document.getElementById("sumSplit").textContent = `IGST ${fmtMoney(tax.igst_amount || gstTotal, cur)}`;
      }
      document.getElementById("sumTotal").textContent = fmtMoney(data.total_payable, cur);

      const noticeBox = document.getElementById("checkoutGatewayNotice");
      const noticeText = document.getElementById("checkoutGatewayNoticeText");
      if (noticeBox && noticeText) {
        if (data.payment_connected) {
          noticeBox.style.background = "#f5f3ff";
          noticeBox.style.borderColor = "#c4b5fd";
          noticeBox.style.color = "#4c1d95";
          noticeText.textContent =
            data.notice ||
            `Razorpay Standard Checkout is ready (${String(data.payment_mode || "").toUpperCase()} mode). Credits & GST invoice unlock strictly after verified server-side confirmation.`;
        } else {
          noticeBox.style.background = "#fffbeb";
          noticeBox.style.borderColor = "#fcd34d";
          noticeBox.style.color = "#78350f";
          noticeText.textContent =
            data.notice ||
            "Razorpay credentials are not yet configured on this server. No payment is collected and no credits are added without verified server-side confirmation.";
        }
      }
      updatePayButtonState(false);
    } catch (err) {
      showBanner(`Unable to load checkout summary: ${err.message}`, "error");
      updatePayButtonState(true, "Unavailable");
    }
  };

  window.startRazorpayTopup = async function () {
    const stateVal = (document.getElementById("coState")?.value || "").trim();
    updatePayButtonState(true, "Creating Razorpay Order...");

    try {
      const res = await fetch("/api/wallet/topup", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        body: JSON.stringify({ package_id: pkgId, buyer_state: stateVal }),
      });
      const orderData = await res.json();
      if (!res.ok) {
        const msg =
          orderData.message ||
          (orderData.detail && (orderData.detail.message || orderData.detail)) ||
          `Unable to initiate Razorpay checkout (HTTP ${res.status}).`;
        showBanner(msg, res.status === 503 ? "info" : "error");
        updatePayButtonState(false);
        return;
      }

      if (!orderData.order_id || !orderData.key_id) {
        showBanner(orderData.message || "Payment gateway did not return a Razorpay order ID.", "info");
        updatePayButtonState(false);
        return;
      }

      const cust = (lastSummary && lastSummary.customer) || {};
      const pkg = (lastSummary && lastSummary.package) || {};
      updatePayButtonState(true, "Waiting for Razorpay Checkout...");

      await window.openRazorpayStandardCheckout({
        keyId: orderData.key_id,
        orderId: orderData.order_id,
        amountPaise: orderData.amount_paise,
        currency: orderData.currency || "INR",
        name: "Dakini AI",
        description: `${pkg.name || orderData.package_name || pkgId} (${Number(orderData.credits || 0).toLocaleString()} credits)`,
        transactionId: orderData.transaction_id,
        prefill: { name: cust.full_name || "", email: cust.email || "" },
        notes: { transaction_id: orderData.transaction_id, package_id: pkgId },
        onVerified: async (vData) => {
          showBanner(vData.message || "Payment verified and credits added to your wallet!", "success");
          const balEl = document.getElementById("sumWalletBal");
          if (balEl && vData.balance_credits !== undefined && vData.balance_credits !== null) {
            balEl.textContent = `${Number(vData.balance_credits).toLocaleString()} credits`;
          }
          const box = document.getElementById("checkoutSuccessBox");
          const det = document.getElementById("checkoutSuccessDetails");
          const links = document.getElementById("checkoutInvoiceLinks");
          if (box && det && links) {
            box.style.display = "block";
            det.innerHTML =
              `Transaction: <code>${esc(vData.transaction_id)}</code> · ` +
              `New Wallet Balance: <strong>${Number(vData.balance_credits || 0).toLocaleString()} credits</strong>` +
              (vData.invoice_number ? ` · GST Invoice: <strong>${esc(vData.invoice_number)}</strong>` : "");
            links.innerHTML = vData.invoice_id
              ? `<a href="/api/invoices/${encodeURIComponent(vData.invoice_id)}/download" target="_blank" class="btn-action-sm btn-violet-outline" style="text-decoration:none;">View GST Invoice (HTML)</a>` +
                `<a href="/api/invoices/${encodeURIComponent(vData.invoice_id)}/pdf" target="_blank" class="btn-action-sm btn-violet-solid" style="text-decoration:none;">Download GST Invoice (PDF)</a>` +
                `<a href="/usage" class="btn-action-sm btn-violet-outline" style="text-decoration:none;">Go to Usage &amp; Wallet →</a>`
              : `<a href="/usage" class="btn-action-sm btn-violet-solid" style="text-decoration:none;">Go to Usage &amp; Wallet →</a>`;
          }
          if (window.ensureAuthenticated) {
            await window.ensureAuthenticated({ redirect: false });
          }
          updatePayButtonState(false);
        },
        onCancelled: (msg) => {
          showBanner(msg, "info");
          updatePayButtonState(false);
        },
        onFailed: (msg) => {
          showBanner(msg, "error");
          updatePayButtonState(false);
        },
      });
    } catch (err) {
      showBanner(`Checkout error: ${err.message}`, "error");
      updatePayButtonState(false);
    }
  };

  // Preserve backward-compatible alias if referenced anywhere
  window.handleConfirmNotice = window.startRazorpayTopup;

  document.addEventListener("DOMContentLoaded", async () => {
    if (window.ensureAuthenticated) {
      const acct = await window.ensureAuthenticated({ redirect: true });
      if (!acct) return;
    }
    await window.loadSummary();
  });
})();
