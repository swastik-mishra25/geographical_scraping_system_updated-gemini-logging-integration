// Controller for /login, /signup, /forgot-password, /reset-password, /verify-email
(function () {
  const params = new URLSearchParams(window.location.search);
  const nextUrl = (() => {
    const raw = (params.get("next") || "/").trim();
    return raw.startsWith("/") && !raw.startsWith("//") ? raw : "/";
  })();

  const alertBox = document.getElementById("authAlert");
  const heading = document.getElementById("authHeading");
  const subheading = document.getElementById("authSubheading");
  const tabs = document.getElementById("authModeTabs");

  function showAlert(msg, kind = "error") {
    if (!alertBox) return;
    alertBox.className = `auth-alert ${kind}`;
    alertBox.textContent = msg;
  }

  function clearAlert() {
    if (!alertBox) return;
    alertBox.className = "auth-alert";
    alertBox.textContent = "";
  }

  window.switchAuthMode = function (mode) {
    clearAlert();
    const views = {
      login: document.getElementById("loginForm"),
      signup: document.getElementById("signupForm"),
      forgot: document.getElementById("forgotForm"),
      reset: document.getElementById("resetForm"),
      verify: document.getElementById("verifyPanel"),
    };
    Object.entries(views).forEach(([k, el]) => {
      if (el) el.style.display = k === mode ? "flex" : "none";
    });
    if (tabs) tabs.style.display = mode === "login" || mode === "signup" ? "grid" : "none";
    const tLogin = document.getElementById("tabAuthLogin");
    const tSignup = document.getElementById("tabAuthSignup");
    if (tLogin) tLogin.classList.toggle("active", mode === "login");
    if (tSignup) tSignup.classList.toggle("active", mode === "signup");

    if (heading && subheading) {
      const meta = {
        login: ["Sign in to your account", "Access your private leads, scraping runs, credits, and outreach workspace."],
        signup: ["Create your Dakini AI account", "Start with the Free plan. No payment card required."],
        forgot: ["Forgot your password?", "Enter your account email to receive password reset instructions."],
        reset: ["Set a new password", "Enter your reset token and choose a strong new password."],
        verify: ["Verify your email address", "Confirm your email address to complete account verification."],
      }[mode] || ["Account Access", ""];
      heading.textContent = meta[0];
      subheading.textContent = meta[1];
    }
  };

  async function postJson(url, body) {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "same-origin",
      body: JSON.stringify(body),
    });
    let data = {};
    try {
      data = await res.json();
    } catch {
      data = {};
    }
    if (!res.ok) {
      const detail = typeof data.detail === "string"
        ? data.detail
        : (Array.isArray(data.detail) ? data.detail.map(d => d.msg || "").join("; ") : `Request failed (HTTP ${res.status})`);
      throw new Error(detail || `HTTP ${res.status}`);
    }
    return data;
  }

  function detectInitialMode() {
    const path = window.location.pathname.toLowerCase();
    if (path.startsWith("/signup") || path.startsWith("/register")) return "signup";
    if (path.startsWith("/forgot-password")) return "forgot";
    if (path.startsWith("/reset-password")) return "reset";
    if (path.startsWith("/verify-email")) return "verify";
    return "login";
  }

  const initialMode = detectInitialMode();
  window.switchAuthMode(initialMode);

  const hashParams = new URLSearchParams((window.location.hash || "").replace(/^#/, ""));
  const resetTokFromUrl = params.get("token") || params.get("token_hash") || hashParams.get("access_token") || "";
  if (initialMode === "reset" && resetTokFromUrl) {
    const tokIn = document.getElementById("resetToken");
    if (tokIn) tokIn.value = resetTokFromUrl;
  }

  // Surface clear setup hint when Supabase Auth is enabled without credentials
  fetch("/api/auth/config")
    .then(r => (r.ok ? r.json() : null))
    .then(cfg => {
      if (cfg && cfg.auth_provider === "supabase" && !cfg.supabase_configured) {
        showAlert("Supabase Auth is enabled (AUTH_PROVIDER=supabase), but SUPABASE_URL and SUPABASE_ANON_KEY are not yet configured in .env.", "info");
      }
    })
    .catch(() => undefined);

  // If already logged in (and on login/signup), redirect straight to destination
  if (initialMode === "login" || initialMode === "signup") {
    fetch("/api/auth/me", { credentials: "same-origin" })
      .then(r => {
        if (r.ok) window.location.replace(nextUrl);
      })
      .catch(() => undefined);
  }

  // Login submit
  const loginForm = document.getElementById("loginForm");
  if (loginForm) {
    loginForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      clearAlert();
      const btn = document.getElementById("btnLoginSubmit");
      if (btn) btn.disabled = true;
      try {
        await postJson("/api/auth/login", {
          email: document.getElementById("loginEmail").value.trim(),
          password: document.getElementById("loginPassword").value,
          remember_me: Boolean(document.getElementById("loginRememberMe").checked),
        });
        window.location.replace(nextUrl);
      } catch (err) {
        showAlert(err.message, "error");
      } finally {
        if (btn) btn.disabled = false;
      }
    });
  }

  // Signup submit
  const signupForm = document.getElementById("signupForm");
  if (signupForm) {
    signupForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      clearAlert();
      const pw = document.getElementById("signupPassword").value;
      const cpw = document.getElementById("signupConfirmPassword").value;
      const terms = Boolean(document.getElementById("signupTerms")?.checked);
      const privacyEl = document.getElementById("signupPrivacy");
      const privacy = privacyEl ? Boolean(privacyEl.checked) : true;
      if (pw !== cpw) {
        showAlert("Password and confirm password do not match.", "error");
        return;
      }
      if (!terms || !privacy) {
        showAlert("Please accept both the Terms of Service and Privacy Policy to continue.", "error");
        return;
      }
      const btn = document.getElementById("btnSignupSubmit");
      if (btn) btn.disabled = true;
      try {
        const data = await postJson("/api/auth/signup", {
          full_name: document.getElementById("signupFullName").value.trim(),
          email: document.getElementById("signupEmail").value.trim(),
          password: pw,
          confirm_password: cpw,
          terms_accepted: terms,
        });
        if (data.access_token) {
          window.location.replace(nextUrl);
        } else {
          showAlert("Account created! Please verify your email before logging in.", "success");
        }
      } catch (err) {
        showAlert(err.message, "error");
      } finally {
        if (btn) btn.disabled = false;
      }
    });
  }

  // Forgot password submit
  const forgotForm = document.getElementById("forgotForm");
  if (forgotForm) {
    forgotForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      clearAlert();
      const btn = document.getElementById("btnForgotSubmit");
      if (btn) btn.disabled = true;
      try {
        const res = await postJson("/api/auth/forgot-password", {
          email: document.getElementById("forgotEmail").value.trim(),
        });
        showAlert(res.message || "Reset instructions processed.", res.email_delivery_configured ? "success" : "info");
      } catch (err) {
        showAlert(err.message, "error");
      } finally {
        if (btn) btn.disabled = false;
      }
    });
  }

  // Reset password submit
  const resetForm = document.getElementById("resetForm");
  if (resetForm) {
    resetForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      clearAlert();
      const pw = document.getElementById("resetPassword").value;
      const cpw = document.getElementById("resetConfirmPassword").value;
      if (pw !== cpw) {
        showAlert("Passwords do not match.", "error");
        return;
      }
      const btn = document.getElementById("btnResetSubmit");
      if (btn) btn.disabled = true;
      try {
        const res = await postJson("/api/auth/reset-password", {
          token: document.getElementById("resetToken").value.trim(),
          new_password: pw,
          confirm_password: cpw,
        });
        showAlert(res.message || "Password reset complete.", "success");
        setTimeout(() => window.switchAuthMode("login"), 1400);
      } catch (err) {
        showAlert(err.message, "error");
      } finally {
        if (btn) btn.disabled = false;
      }
    });
  }

  // Verify email handler
  const btnVerify = document.getElementById("btnVerifyNow");
  async function runEmailVerify() {
    const tok = (params.get("token_hash") || params.get("token") || hashParams.get("access_token") || "").trim();
    if (!tok) {
      if (hashParams.get("access_token") || params.get("type") === "signup") {
        showAlert("Email verification link processed! You can now log in.", "success");
        return;
      }
      showAlert("No verification token found in URL.", "error");
      return;
    }
    try {
      const res = await postJson("/api/auth/verify-email", { token: tok });
      showAlert(res.message || "Email verified!", "success");
    } catch (err) {
      showAlert(err.message, "error");
    }
  }
  if (btnVerify) btnVerify.addEventListener("click", runEmailVerify);
  if (initialMode === "verify" && (params.get("token") || params.get("token_hash") || hashParams.get("access_token"))) {
    runEmailVerify();
  }
})();
