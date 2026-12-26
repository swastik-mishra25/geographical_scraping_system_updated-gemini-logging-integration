# Privacy Policy — Dakini AI

> **Legal Review Notice:** Baseline operational privacy policy aligned to the current codebase. It is **not** a substitute for counsel-approved compliance documentation under India's DPDP Act, GDPR, or other jurisdictions. Replace all `[PLACEHOLDER]` fields before commercial launch.

**Operator:** `[COMPANY_LEGAL_NAME_PLACEHOLDER]` *(configured default in app env: `White Mountain Techsoft Private Limited`)*  
**Registered Address:** `[REGISTERED_OFFICE_ADDRESS_PLACEHOLDER]`  
**Grievance Officer:** `[GRIEVANCE_OFFICER_PLACEHOLDER]`  
**Policy Version:** `2026-12-26`  
**Contact:** `support@dakini-ai.com`

---

## 1. User Information Collected
- **Account Data:** Full name, email address, hashed password (managed by Supabase Auth or offline `scrypt` fallback), role, email verification status, terms/policy consent timestamp & version, and optional onboarding preferences (role, default industry, default city).
- **Usage & Billing Data:** Active plan, credit balance, daily/monthly counters, transaction ledger entries, saved lead lists, export history, invalid-lead dispute reports, API key prefixes/hashes (never plaintext secrets after creation), and invoice metadata.
- **Operational Telemetry:** Request IDs, timestamps, IP addresses (for rate limiting), error traces (with PII/secret redaction enabled), and scraping run metadata.

## 2. How Information Is Processed
- Authenticate sessions (`HttpOnly`, `SameSite=Lax` cookies; `Secure` enforced on HTTPS production) and enforce multi-tenant workspace isolation (`tenant_id` / `owner_user_id`).
- Execute user-requested geographical scraping, research, saved list organization, CSV/Excel exports, and configured CRM/webhook deliveries.
- Enforce plan quotas, rate limits, and credit accounting accurately and atomically.

## 3. Public Business Lead Data
Dakini AI collects **publicly accessible B2B business information** (company names, websites, publicly listed emails/phones, services, addresses, and public leadership titles) from public search results and official company websites while respecting `robots.txt` and blocking private/internal IPs. Users are responsible for compliant downstream processing and opt-out handling.

## 4. Third-Party Integrations & Processors
Depending on operator configuration, data may pass through:
- **Supabase** (PostgreSQL database & GoTrue authentication)
- **Google Gemini API** (AI extraction, research synthesis, and email drafting)
- **Search / Research Providers** (public Bing, Yahoo India, DuckDuckGo; optional Tavily API when configured)
- **Payment Provider** (existing Razorpay webhook integration — inactive until live keys are configured; **no payment card details are stored by Dakini AI**)
- **Monitoring & Email** (optional Sentry error tracking; customer/operator SMTP relay)
- **Customer CRM / Webhooks** (only destinations explicitly configured by the user)

## 5. Storage, Retention & Security
- Primary schema lives in **Supabase PostgreSQL** (`29+` tables with Row Level Security restricted to `service_role`); local embedded SQLite WAL acts as fallback when Supabase runtime write-through is inactive.
- Plan history retention defaults (`7–365` days depending on tier) apply to scraping run visibility; exact statutory retention windows for billing/GST records must be confirmed by tax/legal counsel (`[DATA_RETENTION_PERIOD_PLACEHOLDER]`).
- Secrets and passwords are never stored or logged in plaintext.

## 6. Privacy Rights & Account Deletion
You may request access, correction, export, or deletion of your personal account data by emailing `support@dakini-ai.com` (or contacting Grievance Officer: `[GRIEVANCE_OFFICER_PLACEHOLDER]`).
