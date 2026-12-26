// Shared Razorpay Standard Checkout Helper (Credit Top-Ups & Subscriptions)
// Always verifies payments on the backend via POST /api/payments/razorpay/verify.
(function () {
  let _checkoutInFlight = false;

  function loadRazorpaySdk() {
    return new Promise((resolve, reject) => {
      if (typeof window.Razorpay === "function") {
        resolve(window.Razorpay);
        return;
      }
      const existing = document.querySelector('script[src*="checkout.razorpay.com/v1/checkout.js"]');
      if (existing) {
        existing.addEventListener("load", () => {
          if (typeof window.Razorpay === "function") resolve(window.Razorpay);
          else reject(new Error("Razorpay Checkout SDK loaded but window.Razorpay is unavailable."));
        });
        existing.addEventListener("error", () => reject(new Error("Failed to load Razorpay Checkout SDK.")));
        return;
      }
      const script = document.createElement("script");
      script.src = "https://checkout.razorpay.com/v1/checkout.js";
      script.async = true;
      script.onload = () => {
        if (typeof window.Razorpay === "function") resolve(window.Razorpay);
        else reject(new Error("Razorpay Checkout SDK loaded but window.Razorpay is unavailable."));
      };
      script.onerror = () => reject(new Error("Failed to load Razorpay Checkout SDK. Check network/CSP settings."));
      document.head.appendChild(script);
    });
  }

  async function reportCancelOrFailure({ orderId, transactionId, status, reason }) {
    try {
      await fetch("/api/payments/razorpay/cancel", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        body: JSON.stringify({
          razorpay_order_id: orderId || "",
          transaction_id: transactionId || "",
          status: status === "failed" ? "failed" : "cancelled",
          reason: String(reason || "").slice(0, 350),
        }),
      });
    } catch {
      // Non-fatal: server keeps order pending/non-activated regardless
    }
  }

  window.openRazorpayStandardCheckout = async function (opts) {
    if (_checkoutInFlight) {
      return { status: "busy", message: "A Razorpay Checkout session is already open." };
    }
    _checkoutInFlight = true;

    let RazorpayCtor;
    try {
      RazorpayCtor = await loadRazorpaySdk();
    } catch (err) {
      _checkoutInFlight = false;
      if (typeof opts.onFailed === "function") opts.onFailed(err.message);
      return { status: "sdk_error", message: err.message };
    }

    let settled = false;
    const orderId = opts.orderId || "";
    const transactionId = opts.transactionId || "";

    return new Promise((resolve) => {
      const rzpOptions = {
        key: opts.keyId,
        amount: opts.amountPaise,
        currency: opts.currency || "INR",
        name: opts.name || "Dakini AI",
        description: opts.description || "Dakini AI Payment",
        order_id: orderId,
        prefill: {
          name: (opts.prefill && opts.prefill.name) || "",
          email: (opts.prefill && opts.prefill.email) || "",
        },
        notes: opts.notes || {},
        theme: { color: "#6d28d9" },
        handler: async function (response) {
          if (settled) return;
          settled = true;
          try {
            const verifyRes = await fetch("/api/payments/razorpay/verify", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              credentials: "same-origin",
              body: JSON.stringify({
                razorpay_order_id: response.razorpay_order_id || orderId,
                razorpay_payment_id: response.razorpay_payment_id || "",
                razorpay_signature: response.razorpay_signature || "",
              }),
            });
            const verifyData = await verifyRes.json();
            if (!verifyRes.ok) {
              const errMsg =
                (verifyData.detail && (verifyData.detail.message || verifyData.detail)) ||
                `Verification failed (HTTP ${verifyRes.status})`;
              if (typeof opts.onFailed === "function") opts.onFailed(errMsg);
              _checkoutInFlight = false;
              resolve({ status: "verify_failed", message: errMsg });
              return;
            }
            if (typeof opts.onVerified === "function") opts.onVerified(verifyData);
            _checkoutInFlight = false;
            resolve({ status: "verified", data: verifyData });
          } catch (err) {
            const msg = `Payment completed in Razorpay, but verification request failed: ${err.message}. If charged, credits/plan will sync via webhook.`;
            if (typeof opts.onFailed === "function") opts.onFailed(msg);
            _checkoutInFlight = false;
            resolve({ status: "verify_error", message: msg });
          }
        },
        modal: {
          ondismiss: async function () {
            if (settled) return;
            settled = true;
            await reportCancelOrFailure({
              orderId,
              transactionId,
              status: "cancelled",
              reason: "Checkout popup dismissed by user",
            });
            const msg = "Payment cancelled. No charges were confirmed and no credits/plan changes were applied.";
            if (typeof opts.onCancelled === "function") opts.onCancelled(msg);
            _checkoutInFlight = false;
            resolve({ status: "cancelled", message: msg });
          },
        },
      };

      try {
        const rzp = new RazorpayCtor(rzpOptions);
        rzp.on("payment.failed", async function (resp) {
          if (settled) return;
          settled = true;
          const errObj = (resp && resp.error) || {};
          const reason = errObj.description || errObj.reason || "Payment failed or was declined.";
          await reportCancelOrFailure({
            orderId: (errObj.metadata && errObj.metadata.order_id) || orderId,
            transactionId,
            status: "failed",
            reason,
          });
          if (typeof opts.onFailed === "function") opts.onFailed(`Payment failed: ${reason}`);
          _checkoutInFlight = false;
          resolve({ status: "failed", message: reason });
        });
        rzp.open();
      } catch (err) {
        settled = true;
        _checkoutInFlight = false;
        const msg = `Unable to open Razorpay Checkout: ${err.message}`;
        if (typeof opts.onFailed === "function") opts.onFailed(msg);
        resolve({ status: "open_error", message: msg });
      }
    });
  };
})();
