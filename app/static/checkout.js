// Simple Checkout Order Summary Controller (/checkout)
// Strictly NO payment simulation, NO credit granting, and NO new Razorpay SDK code.
(function () {
  const params = new URLSearchParams(window.location.search);
  const pkgId = params.get("package") || "pack_1500";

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
    } catch (err) {
      showBanner(`Unable to load checkout summary: ${err.message}`, "error");
      const btn = document.getElementById("btnConfirmCheckout");
      if (btn) btn.disabled = true;
    }
  };

  window.handleConfirmNotice = function () {
    showBanner(
      "Live payment gateway is not connected on this checkout page yet. " +
      "No payment was taken and zero credits were added to your wallet. " +
      "Please contact support@dakini-ai.com to complete a manual order or wait until live checkout is enabled.",
      "info"
    );
  };

  document.addEventListener("DOMContentLoaded", async () => {
    if (window.ensureAuthenticated) {
      const acct = await window.ensureAuthenticated({ redirect: true });
      if (!acct) return;
    }
    await window.loadSummary();
  });
})();
