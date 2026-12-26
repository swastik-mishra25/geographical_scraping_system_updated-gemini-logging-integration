"""Production-ready baseline legal policy HTML pages (/privacy, /terms, /refund, /billing-policy, /cookies, /acceptable-use)."""
from __future__ import annotations

import html
import os

POLICY_VERSION = "2026-12-26"


def _operator_meta() -> dict[str, str]:
    return {
        "company": os.getenv("COMPANY_LEGAL_NAME", "White Mountain Techsoft Private Limited"),
        "address": os.getenv("COMPANY_REGISTERED_ADDRESS", "[REGISTERED_OFFICE_ADDRESS_PLACEHOLDER]"),
        "gstin": os.getenv("COMPANY_GSTIN", "[GSTIN_PLACEHOLDER]"),
        "grievance_officer": os.getenv("GRIEVANCE_OFFICER_NAME", "[GRIEVANCE_OFFICER_PLACEHOLDER]"),
        "support_email": os.getenv("SUPPORT_EMAIL", "support@dakini-ai.com"),
        "effective_date": os.getenv("LEGAL_EFFECTIVE_DATE", "2026-12-26"),
        "policy_version": POLICY_VERSION,
    }


_POLICIES: dict[str, tuple[str, str]] = {
    "privacy": (
        "Privacy Policy",
        """
        <h2>1. Information We Collect</h2>
        <p>We collect account registration details (name, email address, organization), authentication metadata managed via Supabase Auth, subscription and GST billing records, API usage counters, and customer-initiated geographical scraping/research job logs.</p>
        <h2>2. How We Use Information</h2>
        <ul>
          <li>Authenticate users, isolate multi-tenant workspaces, and enforce subscription quotas.</li>
          <li>Operate System 1 (Geographical Lead Scraper) and System 2 (Customer Discovery Engine &amp; AI Email Outreach).</li>
          <li>Process payments via Razorpay, issue GST invoices, detect abuse, and ship diagnostic traces (with secret redaction and PII scrubbing).</li>
        </ul>
        <h2>3. Third-Party Processors &amp; International Transfers</h2>
        <p>Data may be processed by configured infrastructure providers including Supabase (database &amp; authentication), Google Gemini API (structured extraction/drafting), Razorpay (payments), Sentry (optional error telemetry), and customer-configured SMTP relays.</p>
        <h2>4. Retention, Security &amp; Your Rights</h2>
        <p>Passwords are never stored in plaintext. Cookies use <code>HttpOnly</code> and <code>SameSite=Lax</code> protections (with <code>Secure</code> enforced over HTTPS). You may request access, correction, or deletion of your account data via <strong>{support_email}</strong>. Grievance Officer: {grievance_officer}.</p>
        <p class="note"><strong>Launch Placeholder:</strong> Legal counsel should review this baseline policy and populate registered address ({address}) and Grievance Officer details prior to public commercial launch.</p>
        """,
    ),
    "terms": (
        "Terms of Service",
        """
        <h2>1. Acceptance of Terms</h2>
        <p>By accessing or using the Dakini AI Geographical Scraping &amp; SaaS Platform operated by <strong>{company}</strong>, you agree to these Terms of Service and our Acceptable Use Policy.</p>
        <h2>2. Account Responsibility &amp; Tenant Isolation</h2>
        <p>You are responsible for safeguarding your login credentials, API keys, SMTP credentials, and all activity performed under your account. Sharing credentials across unauthorized organizations is prohibited.</p>
        <h2>3. Usage Quotas, Credits &amp; Billing</h2>
        <p>Platform access is governed by your active subscription plan quotas (monthly credits, daily requests, concurrency, AI estimates, and export caps) enforced on the backend. Paid subscriptions are activated only upon cryptographically verified payment confirmation via Razorpay.</p>
        <h2>4. Public Web Data &amp; Customer Compliance</h2>
        <p>Users remain solely responsible for ensuring their downstream outreach, CRM imports, and data processing comply with applicable laws (including India's DPDP Act, GDPR, CAN-SPAM, and anti-spam regulations).</p>
        <h2>5. Limitation of Liability &amp; Governing Law</h2>
        <p>The platform is provided on an "as is" and "as available" basis. Public search results and AI outputs may contain inaccuracies and must be verified prior to reliance. Governing law: India ([JURISDICTION_CITY_PLACEHOLDER]).</p>
        <p class="note"><strong>Launch Placeholder:</strong> Complete legal review, jurisdiction city, registered address ({address}), and GSTIN ({gstin}) before commercial launch.</p>
        """,
    ),
    "billing-policy": (
        "Credits & Billing Policy",
        """
        <h2>1. Credit System &amp; Default Consumption Rules</h2>
        <ul>
          <li><strong>Geographical Scrape:</strong> 1 credit per delivered qualified lead (unused/failed reservations auto-refund).</li>
          <li><strong>CDE 6-Stage Research Dossier:</strong> 5 credits flat per company across internal stages and retries.</li>
          <li><strong>Client Finder Scan:</strong> 3 credits per scan.</li>
          <li><strong>AI Email Draft:</strong> 1 credit per generated message.</li>
          <li><strong>CSV / Excel Exports:</strong> 0 scraping credits (governed by daily export count cap; re-downloading past exports costs 0 extra credits).</li>
        </ul>
        <h2>2. Credit Deduction, Duplicate Protection &amp; Negative-Balance Guard</h2>
        <p>All credit deductions are enforced atomically on the server. Frontend requests cannot modify credit balances, and balances cannot become negative. Leads previously unlocked by the same user are tracked in <code>user_unlocked_leads</code> to prevent duplicate unlock charges.</p>
        <h2>3. Top-Ups, Checkout &amp; Payment Confirmation</h2>
        <p>Credit packages on <code>/credits</code> and order summaries on <code>/checkout</code> display base pricing, configured GST breakdown ({gstin}), and total payable amount. <strong>No credits are granted when clicking Checkout alone</strong>; top-ups and paid plans activate strictly upon verified server-side payment confirmation.</p>
        <h2>4. Credit Expiry, History &amp; Invoices</h2>
        <p>Subscription credits reset monthly. Purchased wallet credit expiry: <strong>[TOPUP_CREDIT_EXPIRY_PLACEHOLDER]</strong>. Full transaction history appears under <code>/usage</code> and <code>/subscription</code>, with GST HTML/PDF invoice downloads when verified payments and GST details are configured.</p>
        <h2>5. Failed &amp; Duplicate Transactions</h2>
        <p>Failed or cancelled payments add zero credits. Duplicate webhook deliveries are ignored idempotently. Contact <strong>{support_email}</strong> for billing inquiries.</p>
        <p class="note"><strong>Legal Review Required:</strong> Final commercial package pricing, GST-inclusive/exclusive display, and top-up credit expiry terms must be approved prior to launch. Policy version: {policy_version}.</p>
        """,
    ),
    "refund": (
        "Refund & Cancellation Policy",
        """
        <h2>1. Cancel Anytime (No Lock-In)</h2>
        <p>You may cancel your subscription at any time from <code>/subscription</code> with zero lock-in fees or cancellation penalties. Access continues through the end of the current paid billing period.</p>
        <h2>2. 14-Day Money-Back Guarantee</h2>
        <p>Initial subscription plans qualify for a full refund within <strong>14 calendar days</strong> of purchase if the platform does not meet your operational expectations, subject to compliance with the Acceptable Use Policy.</p>
        <h2>3. Downtime Credits</h2>
        <p>Verified platform outages exceeding <strong>24 continuous hours</strong> qualify for proportional service credits or a prorated refund.</p>
        <h2>4. Duplicate or Erroneous Charges</h2>
        <p>Duplicate or erroneous billing transactions are refunded in full. Email <strong>{support_email}</strong> with your Organization Name, Invoice Number, and Razorpay Transaction ID.</p>
        <h2>5. GST Invoice Adjustments</h2>
        <p>Approved refunds generate an adjusted accounting record referencing the original GST invoice issued by {company} (GSTIN: {gstin}).</p>
        """,
    ),
    "cookies": (
        "Cookie Policy",
        """
        <h2>1. Strictly Necessary Cookies</h2>
        <ul>
          <li><code>dakini_session</code> (<code>HttpOnly</code>, <code>SameSite=Lax</code>): Maintains your authenticated session.</li>
          <li><code>dakini_refresh</code> (<code>HttpOnly</code>, <code>SameSite=Lax</code>): Refreshes short-lived Supabase JWT tokens securely.</li>
        </ul>
        <h2>2. Functional &amp; Security Controls</h2>
        <p>We do not deploy third-party advertising trackers or cross-site behavioral cookies in the core dashboard or CDE workbench. Disabling strictly necessary cookies will prevent login and protected workspace access.</p>
        <h2>3. Contact</h2>
        <p>Questions about cookie usage can be sent to <strong>{support_email}</strong>.</p>
        """,
    ),
    "acceptable-use": (
        "Acceptable Use Policy",
        """
        <h2>1. Permitted Use</h2>
        <p>You may use Dakini AI for lawful B2B lead discovery, public-web account research, internal CRM enrichment, and compliant business outreach with valid opt-out handling.</p>
        <h2>2. Prohibited Activities</h2>
        <ul>
          <li>Sending unsolicited spam, bypassing permanent unsubscribe/suppression lists, or fabricating sender identities.</li>
          <li>Attempting to circumvent subscription quotas, rate limits (<code>429</code>), payload caps (<code>413</code>), authentication, or tenant isolation.</li>
          <li>Probing private/internal networks (SSRF), defeating CAPTCHAs/anti-bot controls, or scraping unlawful or sensitive personal data.</li>
          <li>Uploading malware, executing automated credential stuffing, or reselling platform access without written enterprise authorization.</li>
        </ul>
        <h2>3. Enforcement</h2>
        <p>Violations may result in immediate API throttling, campaign suspension, or permanent account termination without refund eligibility under the 14-day guarantee. Report abuse to <strong>{support_email}</strong>.</p>
        """,
    ),
}


def render_legal_page(slug: str) -> str:
    if slug not in _POLICIES:
        raise KeyError(slug)
    title, body_tmpl = _POLICIES[slug]
    meta = {k: html.escape(v) for k, v in _operator_meta().items()}
    body_html = body_tmpl.format(**meta)

    nav_links = [
        ("privacy", "Privacy"),
        ("terms", "Terms"),
        ("refund", "Refunds"),
        ("billing-policy", "Credits & Billing"),
        ("cookies", "Cookies"),
        ("acceptable-use", "Acceptable Use"),
    ]
    nav_html = " ".join(
        f'<a class="nav-pill{" active" if key == slug else ""}" href="/{key}">{label}</a>'
        for key, label in nav_links
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{html.escape(title)} — Dakini AI</title>
  <style>
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: #f8fafc;
      color: #0f172a;
      margin: 0;
      padding: 32px 20px;
      line-height: 1.65;
    }}
    .container {{ max-width: 860px; margin: 0 auto; }}
    .nav {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 20px; align-items: center; }}
    .nav-pill {{
      text-decoration: none;
      font-size: 13px;
      font-weight: 600;
      color: #334155;
      background: #fff;
      border: 1px solid #e2e8f0;
      padding: 6px 12px;
      border-radius: 999px;
    }}
    .nav-pill.active {{ background: #ede9fe; border-color: #a78bfa; color: #5b21b6; }}
    .card {{
      background: #fff;
      border: 1px solid #e2e8f0;
      border-radius: 14px;
      padding: 32px;
      box-shadow: 0 1px 3px rgba(0,0,0,0.04);
    }}
    h1 {{ font-size: 26px; margin: 0 0 6px; }}
    .meta {{ color: #64748b; font-size: 13px; margin-bottom: 24px; }}
    h2 {{ font-size: 17px; margin: 22px 0 8px; color: #0f172a; }}
    p, li {{ font-size: 14.5px; color: #334155; }}
    ul {{ padding-left: 20px; margin: 8px 0; }}
    code {{ background: #f1f5f9; padding: 2px 5px; border-radius: 4px; font-size: 13px; }}
    .note {{
      margin-top: 24px;
      padding: 12px 14px;
      background: #fffbeb;
      border: 1px solid #fcd34d;
      border-radius: 8px;
      font-size: 13px;
      color: #78350f;
    }}
    footer {{ margin-top: 20px; font-size: 12.5px; color: #64748b; text-align: center; }}
  </style>
</head>
<body>
  <div class="container">
    <nav class="nav">
      <a class="nav-pill" href="/">← Dashboard</a>
      {nav_html}
    </nav>
    <main class="card">
      <h1>{html.escape(title)}</h1>
      <div class="meta">Operator: {meta['company']} · Effective Date: {meta['effective_date']} · Contact: {meta['support_email']}</div>
      {body_html}
    </main>
    <footer>© {meta['company']} · GSTIN: {meta['gstin']} · <a href="/pricing">Pricing</a> · <a href="/credits">Buy Credits</a> · <a href="/help">Help &amp; FAQ</a> · <a href="/api-docs">API Limits</a></footer>
  </div>
</body>
</html>
"""
