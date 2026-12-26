# Dakini AI — Complete Product Functionality Audit & Feature Gap Analysis

**Product Audited:** **System 1 — Dakini AI Geographical Lead Discovery & CRM System** *(plus shared SaaS Authentication, Wallet, Credit, Billing & Account Console layers)*  
**Note on Multi-System Scope:** This repository houses two systems: **System 1** (Geographical Lead Discovery & CRM at `/`, `/api/scrape`, `/api/campaign/*`, `/api/crm/*` — the lead-generation system targeted by this checklist) and **System 2** (Customer Discovery Engine & AI Personalized Email Outreach at `/cde`, `/api/cde/*`, `/api/email/*`, excluded except where shared SaaS flows apply).  
**Repository:** `https://github.com/swastik-mishra25/geographical_scraping_system_updated-gemini-logging-integration`  
**Audit Basis:** Direct static source-code inspection across frontend (`app/static/*`), backend (`app/main.py`, `app/auth_api.py`, `app/saas_api.py`, `app/services/*`), database schema (`supabase_schema.sql` — 29 tables live in Supabase + local SQLite WAL fallback), and existing documentation (`PRODUCT_FUNCTIONALITY.md`, `COMPLETE_SYSTEM_DOCUMENTATION.md`). No payment transactions or destructive operations were executed.  
**Audit Date:** `2026-12-26` *(Post-Enhancement Addendum added at top; original baseline matrix preserved below for traceability.)*

---

## Post-Enhancement Update Summary (`2026-12-26`)

Following the baseline audit below, the following missing & partial items were **actively implemented and verified** (`167/167` offline pytest tests passing: `156` existing + `11` new in `tests/test_product_enhancements.py`):

| Area | Newly Implemented / Upgraded | Remaining External Dependency / Gap |
|---|---|---|
| **Policies & Consent** | `TERMS_OF_SERVICE.md`, `PRIVACY_POLICY.md`, `REFUND_AND_CANCELLATION_POLICY.md`, `CREDITS_AND_BILLING_POLICY.md`, live `/billing-policy` route, clickable `/terms` & `/privacy` links on `/signup`, backend policy version (`2026-12-26`) tracking, footers across all pages | Legal counsel review & `[PLACEHOLDER]` company details |
| **Onboarding & Auth** | Onboarding preferences modal + skip (`GET/PUT /api/auth/preferences`), 3-step quick-start strip, Google OAuth redirect endpoint (`GET /api/auth/oauth/google` — returns honest `503` until configured), optional export verification gate (`AUTH_REQUIRE_VERIFIED_EXPORT`) | Enable Google provider in Supabase Dashboard (`AUTH_GOOGLE_OAUTH_ENABLED=true`) |
| **Core Search & Preview** | Optional `keywords`, `job_title`, `company_size` inputs, **Masked Live Preview (`POST /api/scrape/preview` — `j***@company.com`, `+91 ********3210`)**, pre-run **Cost Confirmation Modal** with low-balance link to `/credits`, **sortable table headers**, in-app **notification bell** | Live search preview still reads cached DB leads before running live public search; job-completion emails require SMTP |
| **Credits, Checkout & Invoices** | Dedicated **Buy Credits (`/credits`)** & **Checkout (`/checkout`)** pages with real GST breakdown (`POST /api/checkout/summary` — **NO payment simulation & NO new Razorpay module added**), persistent navbar credit balance across `/usage`/`/subscription`/`/profile`, Wallet summary card, GST Invoice HTML/PDF download table | Live payment gateway connection & finalized `CREDIT_PACKAGES_JSON` / `PLAN_*` pricing |
| **History, Lists & Support** | **Saved Lists** CRUD + tenant isolation (`/api/lists*`), **Export History** with free re-downloads (`/api/exports/history`), **Per-user duplicate-unlock tracking (`user_unlocked_leads`)**, **Invalid Lead Dispute & atomic idempotent refund flow (`/api/leads/{id}/flag`, `/api/admin/disputes/*`)**, **Self-service hashed API Keys (`/api/auth/api-keys`)**, **Retry button** on failed runs, dedicated **Support & FAQ (`/help`)** page | Mirror the 8 new SQLite tables to Supabase Postgres migration during full DB cutover; OTP verification option remains unbuilt |

> **Baseline Audit Below:** The original pre-enhancement audit snapshot (`30` Implemented / `25` Partial / `24` Missing / `3` UI-Only out of `82` requirements) is preserved below for before/after comparison.

---

## Status Legend

- `✅ IMPLEMENTED` — Implemented across frontend, backend, and persistence with working intended workflow.
- `🟡 PARTIALLY IMPLEMENTED` — Some parts exist (e.g., backend-only API, partial UI, or env-gated), but the complete user workflow is incomplete.
- `❌ NOT IMPLEMENTED` — No meaningful implementation exists in the codebase.
- `⚠️ NOT VERIFIED` — Cannot be confirmed from static code inspection or local offline environment.
- `🔵 UI ONLY / PLACEHOLDER` — Visible UI/button/text exists, but underlying behavior is static, mocked, reference-only, or disconnected.

---

## Section 1: Executive Summary

- **Product Name:** Dakini AI — Geographical Lead Discovery & CRM SaaS Platform (System 1 + Shared SaaS Layer)
- **Purpose of Audit:** Compare every requirement in the SaaS lead-generation product checklist against actual frontend-to-backend-to-database code to determine true implementation readiness before commercial launch.
- **Total Sub-Requirements Evaluated:** **`82`** *(every individual bullet in Sections A–E mapped 1:1 in Section 2)*

| Status Category | Count | Share |
|---|---:|---:|
| `✅ IMPLEMENTED` | **30** | 36.6% |
| `🟡 PARTIALLY IMPLEMENTED` | **25** | 30.5% |
| `❌ NOT IMPLEMENTED` | **24** | 29.3% |
| `🔵 UI ONLY / PLACEHOLDER` | **3** | 3.7% |
| `⚠️ NOT VERIFIED` | **0** | 0.0% |
| **Total** | **82** | **100.0%** |

### Overall Implementation Assessment
The platform has a **strong technical core** for geo-targeted scraping, validation, scoring, CSV/Excel/CRM export, Supabase Auth (`email/password`), credit reservation/settlement, and backend Razorpay/GST invoice/wallet endpoints. **However, from a commercial SaaS customer-journey perspective, the product is NOT yet customer-ready:** key conversion, billing-UX, and trust workflows — including **Google OAuth, onboarding wizard, masked live lead preview, cost-confirmation modal, frontend Razorpay checkout / wallet top-up UI, frontend GST invoice downloads, saved lead lists, duplicate-unlock billing protection, bounced-lead reporting, user API keys, and FAQ/Help Center** — are either **backend-only** or **completely missing**.

---

## Section 2: Complete Feature Verification Matrix

*All `82` sub-requirements audited end-to-end (Frontend → Backend → Database).*

### A. Onboarding Flow (`15` requirements)

| Category | Feature | Status | Evidence / Code Location | Explanation |
|---|---|---|---|---|
| Onboarding | Email/password registration | `✅ IMPLEMENTED` | `app/static/auth.html:188-213`, `app/static/auth.js`, `app/auth_api.py` (`POST /api/auth/signup`), `app/services/supabase_auth.py` | Full signup form, validation, Supabase GoTrue registration (`local` `scrypt` fallback), and shadow profile persistence. |
| Onboarding | Google OAuth authentication | `❌ NOT IMPLEMENTED` | Codebase-wide scan (`0` hits in `app/`, `app/static/`, `frontend/src/`) | No Google Sign-In button, `/authorize` redirect, or OAuth callback route exists. |
| Onboarding | Terms and Privacy Policy acceptance checkbox | `🟡 PARTIALLY IMPLEMENTED` | `app/static/auth.html:206-211`, `app/services/legal_pages.py` | Required checkbox + `terms_accepted_at` DB tracking exist, **but** `/terms` and `/privacy` routes are NOT linked inside the checkbox label (plain text only). |
| Onboarding | Proper authentication and session handling | `✅ IMPLEMENTED` | `app/static/auth_client.js:8-60`, `app/auth_api.py`, `app/services/supabase_auth.py` | HttpOnly cookies, Remember Me (30d), `/api/auth/refresh`, logout, and global `401` redirect to `/login`. |
| Onboarding | Verification through email link or OTP | `🟡 PARTIALLY IMPLEMENTED` | `app/static/auth.html:248-256`, `app/auth_api.py` (`POST /verify-email`), `app/services/supabase_auth.py:309` | Email-link / token verification works; **OTP verification is not implemented**. Custom SMTP is unconfigured in `.env` (currently `mailer_autoconfirm: True` locally). |
| Onboarding | Verification status tracking | `✅ IMPLEMENTED` | `app/static/account.js:207-215`, `supabase_schema.sql` (`users.email_verified`) | Tracks `email_verified` boolean, displays Verified / Not Verified badge on `/profile`, and provides Resend Verification button. |
| Onboarding | Enter application before verification | `✅ IMPLEMENTED` | `app/services/auth.py:100`, `.env` (`AUTH_REQUIRE_EMAIL_VERIFICATION=false`) | Users can access `/` immediately when verification is optional (note: Supabase prod with `Confirm email ON` blocks session until link clicked). |
| Onboarding | Verification enforcement before exporting leads | `❌ NOT IMPLEMENTED` | `app/main.py` `/api/export/*`, `app/services/auth.py:614` | `AUTH_REQUIRE_EMAIL_VERIFICATION` only gates login, **never** CSV/Excel exports specifically. |
| Onboarding | One or two onboarding questions | `❌ NOT IMPLEMENTED` | Codebase-wide scan (`0` wizard hits in `app/static/`) | No post-signup onboarding screen or questionnaire exists. |
| Onboarding | Target industry or user role selection (onboarding) | `❌ NOT IMPLEMENTED` | `app/static/auth.js`, `app/static/index.html` | Users land directly on `/` with hardcoded `Digital Marketing` default; no role/industry onboarding step. |
| Onboarding | Personalization of application defaults | `❌ NOT IMPLEMENTED` | `app/services/auth.py`, `app/static/account.html` | No stored per-user default city, industry, or export preferences. |
| Onboarding | Ability to skip onboarding | `❌ NOT IMPLEMENTED` | N/A | No onboarding flow exists to skip. |
| Onboarding | Three-step quick-start workflow (Search → Preview → Export) | `❌ NOT IMPLEMENTED` | `app/static/index.html`, `app/static/app.js` | No guided 3-step activation checklist or preview-before-export flow. |
| Onboarding | Guidance for first-time users | `❌ NOT IMPLEMENTED` | `app/static/index.html` | No product tour, tooltips walkthrough, or first-run checklist card. |
| Onboarding | Clear indication of next action | `🟡 PARTIALLY IMPLEMENTED` | `app/static/app.js:461-464` | Empty table tells users to click `"Start Geographical Scrape"`, but no broader step-by-step activation guidance exists. |

### B. Core Usage Flow (`27` requirements)

| Category | Feature | Status | Evidence / Code Location | Explanation |
|---|---|---|---|---|
| Core Usage | Location-based search | `✅ IMPLEMENTED` | `app/static/index.html`, `app/main.py` (`POST /api/scrape`, `/api/campaign/start`) | Full country/state/city + optional multi-locality campaign search. |
| Core Usage | Industry selection | `🟡 PARTIALLY IMPLEMENTED` | `app/static/index.html:200-250`, `app/config.py` | Free-text input + 7 preset pills exist, **but** `12/13` configured industries are marked `status="disabled"` in `app/config.py` (only `Digital Marketing` is active). |
| Core Usage | Job title filtering | `❌ NOT IMPLEMENTED` | `app/static/index.html`, `app/models.py` (`ScrapeRequest`) | System 1 scraper has **no** job-title/role filter (`contact_role` is only extracted and used downstream in System 2 email outreach). |
| Core Usage | Keyword-based search | `❌ NOT IMPLEMENTED` | `app/static/index.html`, `app/models.py` (`ScrapeRequest`) | No custom keyword query field in scraper input (`tableSearchInput` only filters already-loaded rows client-side). |
| Core Usage | Company size filtering | `🟡 PARTIALLY IMPLEMENTED` | `app/models.py`, `app/static/index.html:752` (`leadFilterSize`) | `company_size` is extracted/exported/scored in System 1, **but** there is no company-size filter on System 1 discovery (filter only exists in System 2 outreach lead picker). |
| Core Usage | Other available lead-generation criteria | `✅ IMPLEMENTED` | `app/static/index.html`, `app/models.py` | Includes lead `limit`, `batch_size`, `phoneRequired`, `multiLocalityCampaign`, webhook URL, and optional `run_cde_top_n`. |
| Core Usage | Display total matching leads (pre-run preview) | `❌ NOT IMPLEMENTED` | `app/static/index.html`, `app/main.py` | No pre-scrape matching-lead count endpoint or UI; counts only appear *after* scraping completes. |
| Core Usage | Display masked lead previews | `❌ NOT IMPLEMENTED` | Codebase-wide scan (`masked` only appears for `.env` API keys in `env_settings.js`) | Zero lead preview or record masking logic exists. |
| Core Usage | Masked email examples (`j***@company.com`) | `❌ NOT IMPLEMENTED` | Codebase-wide scan (`0` hits) | No email obfuscation helper or preview card exists. |
| Core Usage | Preview results before credit deductions/purchases | `❌ NOT IMPLEMENTED` | `app/main.py` (`POST /api/scrape`), `app/static/app.js` | Credits are reserved immediately on Scrape click without a preview step. |
| Core Usage | Display how many credits selected leads consume | `🟡 PARTIALLY IMPLEMENTED` | `app/static/pricing.js:231-236`, `app/services/plans.py` | Credit policy (`1 cr/lead`) is shown on `/pricing`, **not** dynamically calculated next to the `Start Scrape` button on `/`. |
| Core Usage | Show estimated cost before unlocking/generating | `❌ NOT IMPLEMENTED` | `app/static/index.html`, `app/static/app.js` | No pre-run credit or INR (`₹`) cost estimator in the scraper form. |
| Core Usage | Obtain user confirmation before deducting credits | `❌ NOT IMPLEMENTED` | `app/static/app.js` | Clicking Start Scrape submits `POST /api/scrape` immediately with no confirmation modal. |
| Core Usage | Processing indicators | `✅ IMPLEMENTED` | `app/static/app.js:52-55`, `app/static/index.html` | Active spinners, disabled buttons, and campaign progress panel during runs. |
| Core Usage | Progress bar or asynchronous job status | `✅ IMPLEMENTED` | `app/static/app.js:129-195`, `app/main.py` (`GET /api/campaign/status`) | Multi-locality campaigns show live progress bar polling `/api/campaign/status` and progressive DB table refresh. *(Note: single `/api/scrape` runs synchronously.)* |
| Core Usage | Handling large searches | `🟡 PARTIALLY IMPLEMENTED` | `app/main.py` (`/api/campaign/start`), `app/services/security.py:348` | Multi-locality campaigns shard large targets (`10–5000`), **but** single `/api/scrape` is synchronous with a `300s` HTTP timeout and no Redis/Celery queue. |
| Core Usage | Job completion notifications (in-app) | `🟡 PARTIALLY IMPLEMENTED` | `app/static/app.js:159-190` | Campaign UI updates inline on completion when tab stays open; no persistent notification bell/history center. |
| Core Usage | Email notification when results become available | `❌ NOT IMPLEMENTED` | `app/services/dunning.py`, `app/services/orchestrator.py` | No email sent when long scraping/campaign jobs complete. |
| Core Usage | Display unlocked leads (results table) | `✅ IMPLEMENTED` | `app/static/app.js:457-560`, `app/static/index.html` | Renders company, website, city/locality/type, phone, email, contact person, services, evidence, score, and CDE status. |
| Core Usage | Email and phone verification status | `✅ IMPLEMENTED` | `app/static/app.js:526-556` | Shows phone/no-phone badges, `contact_validation`, `Qualified`, Readiness `/100`, and `priority_band` *(syntactic/evidence-based, not live HLR/SMTP ping)*. |
| Core Usage | Search and sorting functionality (results table) | `🟡 PARTIALLY IMPLEMENTED` | `app/static/app.js:440-454` (`searchFilterQuery`) | Client-side search box works; **column sorting is NOT implemented** (`0` `.sort(` calls in `app.js`). |
| Core Usage | Clean and usable lead-management interface | `✅ IMPLEMENTED` | `app/static/index.html`, `app/static/styles.css` | Responsive tabbed dashboard (`Phone Leads` / `All Discovery`) with badges, filters, and modal workflows. |
| Core Usage | CSV download | `✅ IMPLEMENTED` | `app/static/app.js:279-296`, `app/main.py` (`/api/export/phone-leads`, `/companies`, `/discovery`) | Working scoped and master CSV downloads with daily export quota enforcement. |
| Core Usage | Excel download | `✅ IMPLEMENTED` | `app/static/index.html:179-181`, `app/main.py` (`/api/export/excel`, `/discovery/excel`) | Native `.xlsx` download button wired directly to backend exporter. |
| Core Usage | Copy-to-clipboard functionality | `✅ IMPLEMENTED` | `app/static/app.js:531,538,902` | Working 📋 buttons copy phone numbers and emails to clipboard directly from table rows. |
| Core Usage | CRM integration | `✅ IMPLEMENTED` | `app/main.py` (`/api/crm/*`), `app/services/crm_service.py`, `app/static/index.html` | Tenant-scoped HubSpot/Zoho/generic destination CRUD, connection probe, manual/auto sync, and export audit logs (`8/8` live E2E passed). |
| Core Usage | Webhook integration | `✅ IMPLEMENTED` | `app/main.py` (`POST /api/webhook/stream-batch`), `app/services/webhook_batch_pipeline.py` | Batch streaming (`batch_size=10`) with custom webhook URL per run. |

### C. Wallet and Credit Flow (`15` requirements)

| Category | Feature | Status | Evidence / Code Location | Explanation |
|---|---|---|---|---|
| Wallet | Visible credit balance in application navbar | `🟡 PARTIALLY IMPLEMENTED` | `app/static/index.html:34`, `pricing.html`, `auth_client.js:87-90` | Shown in header on `/` and `/pricing` (`hdrCreditsText`), **missing** on `/usage`, `/subscription`, `/profile` (`account.html` lacks `hdrCreditsText`). |
| Wallet | Real-time or appropriately refreshed balance | `🟡 PARTIALLY IMPLEMENTED` | `app/static/auth_client.js:27-45`, `app/static/app.js` | Loads on page load and after plan changes, **not** automatically refreshed after every `/api/scrape` or `/api/campaign` run without reload. |
| Wallet | Warning when users lack sufficient credits | `✅ IMPLEMENTED` | `app/static/auth_client.js:94-120`, `app/static/account.js:98-103`, `app/services/usage.py` | Displays warning strip on dashboard & `/usage` when low/exceeded, plus `403`/`429` error banners. |
| Wallet | Modal or inline notification (low balance) | `🟡 PARTIALLY IMPLEMENTED` | `app/static/auth_client.js:101-120`, `app/static/app.js:740,799` | Inline banner exists; **no dedicated low-balance modal** with quick top-up action. |
| Wallet | Direct link to purchase additional credits | `🟡 PARTIALLY IMPLEMENTED` | `app/static/index.html:81`, `app/static/account.js:101` | Upgrade Plan button links to `/pricing` (subscription page), **not** a credit top-up purchase flow. |
| Wallet | Available credit packages or pricing tiers | `🔵 UI ONLY / PLACEHOLDER` | `app/static/pricing.html:174-176`, `app/static/pricing.js:28-76`, `app/services/plans.py` | `/pricing` renders **`dakini-ai.com` voice-agent rates** (`₹3.1/₹4.5/₹7.8 per connected minute`) with static non-interactive `.billing-toggle-wrap`, while scraping `PLAN_STARTER_*`/`PLAN_PRO_*` prices are `None`. |
| Wallet | Payment gateway integration (Razorpay) | `🟡 PARTIALLY IMPLEMENTED` | `app/services/payment.py`, `app/saas_api.py` (`POST /api/payments/checkout`) | Backend `RazorpayPaymentProvider` SDK order creation exists, **but** no Razorpay `checkout.js` frontend trigger and keys are empty in `.env`. |
| Wallet | Actual checkout process (end-to-end UI) | `🔵 UI ONLY / PLACEHOLDER` | `app/static/pricing.js:133-164` | Clicking `Choose Plan` calls `/api/subscription/change` to record a **pending request** instead of opening a live Razorpay payment modal. |
| Wallet | Payment confirmation through webhooks | `🟡 PARTIALLY IMPLEMENTED` | `app/saas_api.py` (`POST /api/subscriptions/webhook/{provider_name}`), `app/services/payment.py` | HMAC-SHA256 signature verification + `300s` replay window implemented & unit-tested offline; **unverified live** (no Razorpay webhook secret configured). |
| Wallet | Automatic credit balance update after payment | `🟡 PARTIALLY IMPLEMENTED` | `app/services/wallet.py`, `app/services/payment.py` | Backend webhook updates subscription/wallet credits; unverified against live Razorpay events and missing top-up UI. |
| Wallet | Protection against duplicate credit allocation | `✅ IMPLEMENTED` | `app/services/payment.py`, `app/services/invoices.py`, `app/services/usage.py` | Idempotent event handling (`provider_event_id` uniqueness) and idempotent ledger settlement tested in `tests/test_payments_and_invoices.py`. |
| Wallet | Credit purchase history (billing UI) | `🟡 PARTIALLY IMPLEMENTED` | `app/static/account.js:152-156`, `app/saas_api.py` (`/api/wallet`) | `/subscription` displays `payment_transactions` table; **PAYG wallet top-up history (`/api/wallet`) is backend-only** (no UI). |
| Wallet | Credit deductions for searches and exports | `✅ IMPLEMENTED` | `app/static/account.js:105-123`, `app/services/usage.py` | Tracks per-action `reserved_amount`, `settled_amount`, and `status` (`committed`/`refunded`) in `usage_ledger`. |
| Wallet | Transaction ledger | `✅ IMPLEMENTED` | `app/static/account.js:105-123` (`GET /api/usage/ledger?limit=30`) | Clean ledger table rendered inside `/usage` tab. |
| Wallet | Downloadable GST or tax invoices | `🟡 PARTIALLY IMPLEMENTED` | `app/saas_api.py` (`GET /api/invoices`, `/download`, `/pdf`), `app/services/invoices.py` | **Backend-only complete** (CGST/SGST/IGST/export HTML + valid pure-Python PDF 1.4 tested offline), **zero UI buttons or table** in `account.html`/`account.js`, and `COMPANY_GSTIN` unset. |

### D. History and Lead Management Flow (`10` requirements)

| Category | Feature | Status | Evidence / Code Location | Explanation |
|---|---|---|---|---|
| History | Group unlocked leads into folders/campaigns | `❌ NOT IMPLEMENTED` | Codebase-wide scan (`0` saved-list/folder tables in `supabase_schema.sql`) | Multi-locality scrape campaigns exist, **but** no user-managed folders, tags, or saved lead lists exist. |
| History | Persistent saved lists | `❌ NOT IMPLEMENTED` | `supabase_schema.sql`, `app/static/index.html` | No UI or DB model for naming/saving curated subsets of leads. |
| History | Lead organization and management | `🟡 PARTIALLY IMPLEMENTED` | `app/static/index.html`, `app/main.py` (`/api/data/*`) | Users can view by city or all locations and filter client-side, but cannot tag, move, archive, or delete individual leads into custom lists. |
| History | Search history | `✅ IMPLEMENTED` | `app/static/account.js:217-231`, `app/auth_api.py` (`GET /api/auth/history`) | `/profile` displays tenant-scoped scraping runs (`run_id`, `city`, `industry`, `status`, `businesses_validated`, `started_at`). |
| History | Export history | `🟡 PARTIALLY IMPLEMENTED` | `app/main.py` (`GET /api/crm/logs`), `app/static/index.html` | CRM/webhook export history exists (`crm_export_logs`), **but** CSV/Excel file download history is not persisted or listed on `/profile`. |
| History | Download previous exports again | `🟡 PARTIALLY IMPLEMENTED` | `app/static/app.js:849-859`, `app/main.py` (`GET /api/download`) | Download links appear only for the *active session run* and master exports; `/profile` history table has **no download links** per historical run. |
| History | Prevent extra charges for previously paid exports | `✅ IMPLEMENTED` | `app/services/plans.py:29-30` (`export_csv=0`, `export_excel=0`) | Exports charge **0 scraping credits** (only counted against daily export cap). |
| History | Detection of previously unlocked leads | `🟡 PARTIALLY IMPLEMENTED` | `app/services/dedupe.py` (`IndexedDeduplicator`) | Entity deduplication merges repeated businesses within scraping/DB, **not** a per-user `unlocked_leads` registry tracking which records a user already paid to unlock. |
| History | Prevention of repeated credit deductions (re-scrape) | `❌ NOT IMPLEMENTED` | `app/services/usage.py`, `app/main.py` (`POST /api/scrape`) | Re-running a search for the same city/leads reserves & charges credits again without checking if the user previously unlocked them. |
| History | Duplicate checking across searches and exports | `🟡 PARTIALLY IMPLEMENTED` | `app/services/dedupe.py` | DB-level entity deduplication prevents duplicate company rows in exports, **but** no billing-level duplicate-unlock check exists. |

### E. Support and Edge-Case Flow (`15` requirements)

| Category | Feature | Status | Evidence / Code Location | Explanation |
|---|---|---|---|---|
| Support | Clear message when searches return zero results | `✅ IMPLEMENTED` | `app/static/app.js:459-466` | Renders clean empty-state banner naming the location when `leads.length === 0`. |
| Support | Suggestions to adjust filters | `🟡 PARTIALLY IMPLEMENTED` | `app/static/app.js:461-464` | Prompts clicking Start Scrape, **not** specific advice to broaden city/industry/search filters. |
| Support | Appropriate empty-state interface | `✅ IMPLEMENTED` | `app/static/app.js:459-466`, `app/static/account.js:110,150,156,230` | Empty states present across leads table, credit ledger, requests, transactions, and run history. |
| Support | Ability to flag incorrect/bounced lead data | `❌ NOT IMPLEMENTED` | Codebase-wide scan (`0` dispute/flag endpoints in `app/`) | No "Report Invalid Lead" button or API endpoint exists. |
| Support | Automated or manual credit refund workflow (disputes) | `❌ NOT IMPLEMENTED` | `app/services/usage.py` (auto-refund on job failure only) | No bounced-lead dispute refund workflow (only failed-job settlement refunds exist). |
| Support | Tracking of reported leads and refund status | `❌ NOT IMPLEMENTED` | `supabase_schema.sql` (`0` dispute tables) | No tracking table or UI for reported leads/disputes. |
| Support | Clear search failure messages | `✅ IMPLEMENTED` | `app/static/app.js:740,799`, `app/main.py` | Returns structured HTTP errors (`403`/`422`/`429`/`500`/`504`) surfaced in UI banners. |
| Support | Timeout handling | `✅ IMPLEMENTED` | `app/services/security.py:340-384` (`RequestTimeoutMiddleware`) | Bounds HTTP requests (`120s` std / `300s` scrape) with JSON `504` response. |
| Support | Retry functionality (UI + Backend) | `🟡 PARTIALLY IMPLEMENTED` | `app/main.py:674` (`POST /api/runs/{run_id}/resume`), `app/config.py` (`MAX_RUN_RETRIES=3`) | Backend retries external fetches and exposes `/api/runs/{run_id}/resume`, **but** there is no one-click **Retry** button on failed runs in `/profile` history UI. |
| Support | Automatic credit refunds when eligible searches fail | `✅ IMPLEMENTED` | `app/main.py:577,600,603,606,717,1368`, `app/services/usage.py` | `settle_job_quota(..., actual_results=0, actual_credits=0, status="failed")` refunds unused/failed reservations automatically. |
| Support | Prevent duplicate credit deductions during retries | `✅ IMPLEMENTED` | `app/services/usage.py` (`usage_ledger` idempotent settlement) | Atomic `BEGIN IMMEDIATE` reserve/settle prevents double-settling the same job reservation. |
| Support | User profile settings | `✅ IMPLEMENTED` | `app/static/account.html`, `app/static/account.js:193-262` | View email/role/dates/verification status and edit `full_name` via `PUT /api/auth/me`. |
| Support | Password management | `✅ IMPLEMENTED` | `app/static/account.js:264-284`, `app/static/auth.html:215-245`, `app/auth_api.py` | Change password (`POST /api/auth/change-password`), Forgot Password, and Reset Password flows implemented. |
| Support | API key management (self-service) | `❌ NOT IMPLEMENTED` | Codebase-wide scan (`0` user API key tables/routes) | Only operator env `EMAIL_OUTREACH_API_KEY` exists — no user-scoped API key generate/list/revoke UI. |
| Support | Visible support or FAQ section | `🔵 UI ONLY / PLACEHOLDER` | `app/static/account.html:187`, `app/static/pricing.html:224` | Only mentions `support@dakini-ai.com` inline in policy footnotes; **no FAQ page, Help Center, or support ticket form**. |

---

## Section 3: Missing Functionalities (`❌ NOT IMPLEMENTED`)

*Grouped logically by customer impact:*

1. **Google OAuth Authentication** *(Onboarding)* — Missing across UI, API, and Supabase Auth wrapper. **Impact:** Higher signup friction for SMB buyers. **Needs:** `Google` button on `auth.html`, Supabase GoTrue OAuth redirect (`/auth/v1/authorize?provider=google`), callback route, and Google Cloud OAuth credentials in Supabase Dashboard.
2. **Email Verification Gate Before Export** *(Onboarding)* — Unverified users can export CSV/Excel freely when `AUTH_REQUIRE_EMAIL_VERIFICATION=false`. **Needs:** Check `current_user["email_verified"]` in `/api/export/*` routes + UI prompt.
3. **Minimal User Setup & First-Run 3-Step Activation Wizard** *(Onboarding — 6 missing items)* — No onboarding questions, role/industry personalization, skip option, guided `Search → Preview → Export` flow, or first-run tour. **Needs:** `user_preferences` columns/table, lightweight modal/route on first login, and dashboard activation checklist.
4. **Job Title & Custom Keyword Filters (System 1)** *(Core Usage)* — `ScrapeRequest` lacks `job_title` and `keywords` parameters. **Needs:** Extend `app/models.py`, `query_generator.py`, `index.html`, and post-extraction filtering.
5. **Pre-Scrape Live Preview, Matching Count & Masked Emails (`j***@company.com`)** *(Core Usage — 4 missing items)* — Users cannot preview count or masked sample records before committing credits. **Needs:** Preview endpoint (`POST /api/scrape/preview`), deterministic email/phone masking helper, and preview card UI.
6. **Pre-Run Cost Estimator & Credit Deduction Confirmation Modal** *(Core Usage — 2 missing items)* — Scraping deducts/reserves credits on first click with zero confirmation modal. **Needs:** Inline estimator (`limit × 1 credit` + `₹` equivalent) and confirmation modal in `index.html`/`app.js`.
7. **Job Completion Email Notifications** *(Core Usage)* — Long-running campaigns never email users when finished. **Needs:** Completion hook in `orchestrator.py` calling configured SMTP mailer.
8. **Saved Lists / Folders / Lead Collections** *(History — 2 missing items)* — Users cannot organize unlocked leads into custom named folders. **Needs:** `saved_lists` + `saved_list_items` tables in Supabase/SQLite, CRUD routes, and folder picker UI.
9. **Per-User Duplicate-Unlock Credit Protection** *(History)* — Re-scraping the same city/business charges credits again. **Needs:** `user_unlocked_leads(user_id, company_id)` table + deduction bypass in `usage.py` when already unlocked.
10. **Bounced / Invalid Lead Reporting & Dispute Refund Workflow** *(Support — 3 missing items)* — No button/API/table to flag bad phone/email data and track refund requests. **Needs:** `lead_disputes` table, `POST /api/leads/{id}/flag`, admin review tab, and credit-refund ledger entry.
11. **Self-Service User API Key Management** *(Support)* — API access exists (`168` routes) but users cannot issue or revoke personal API keys. **Needs:** `user_api_keys` table (hashed keys), CRUD routes, Bearer-key middleware check, and `/profile` UI panel.

---

## Section 4: Partially Implemented Functionalities (`🟡 PARTIALLY IMPLEMENTED`)

| Feature | What Currently Works | What Is Incomplete | Layer Missing |
|---|---|---|---|
| **Terms & Privacy Checkbox** | Required checkbox + `terms_accepted_at` saved | No clickable links to `/terms` & `/privacy` inside `auth.html` | Frontend |
| **Email Verification** | Email link / token verification + Resend button | No OTP option; custom SMTP unset locally | Integration / Backend |
| **Industry Selection** | Input + 7 preset pills on `/` | `12/13` industry configs are `status="disabled"` in `app/config.py` | Backend Config |
| **Company Size Filtering** | Extracted & scored in S1; filterable in S2 outreach | No filter on System 1 discovery form | Frontend + Backend |
| **Large Search Handling** | Multi-locality campaigns shard `10–5000` targets | Single `/api/scrape` is synchronous w/ `300s` cap (no Redis/Celery) | Infrastructure |
| **In-App Job Notifications** | Live campaign progress updates while tab is open | No persistent notification bell/history | Frontend + Backend |
| **Results Table Search & Sort** | Client-side text search works | Zero column sorting in `app.js` | Frontend |
| **Credit Display & Refresh** | Navbar balance on `/` and `/pricing` | Missing on `/usage`, `/subscription`, `/profile`; not auto-refreshed post-scrape | Frontend |
| **Low-Balance Prompt & Link** | Inline warning strip + `403`/`429` error banners | No low-balance modal; links to `/pricing` instead of credit top-up | Frontend |
| **Razorpay Checkout / Webhooks / Auto-Credit** | Backend SDK order creation, HMAC webhook & idempotency done | No `checkout.js` frontend trigger; live keys empty; untested live | Frontend + Integration |
| **Billing History & GST Invoices** | `payment_transactions` shown; backend `/api/invoices*` + PDF 1.4 ready | Zero invoice download UI or PAYG wallet UI; `COMPANY_GSTIN` unset | Frontend + Config |
| **Export History & Re-Download** | CRM export logs persisted; active-run download links | Past CSV/Excel downloads not saved or linked in `/profile` history | Frontend + Backend |
| **Retry Failed Runs** | Backend `/api/runs/{run_id}/resume` & `MAX_RUN_RETRIES=3` | No Retry button inside `/profile` history table | Frontend |
| **Zero-Result Filter Suggestions** | Clean empty-state banner shown | Lacks specific suggestions to widen filters | Frontend |
| **Duplicate Protection** | DB entity dedupe (`IndexedDeduplicator`) prevents duplicate rows | No per-user billing protection against re-charging unlocked leads | Backend + DB |

---

## Section 5: UI-Only and Placeholder Functionalities (`🔵 UI ONLY / PLACEHOLDER`)

1. **Pricing Page Tiers & Billing Toggle (`app/static/pricing.html:174-176`, `pricing.js`)** — Displays `.billing-toggle-wrap` styled like an interactive toggle, but it is static (`cursor: default`) showing **`dakini-ai.com` voice-agent rates (`₹3.1 / ₹4.5 / ₹7.8 per connected minute`)** rather than actual lead-scraping plan prices (which are `None`/unset in `.env`).
2. **Pricing "Choose Plan" Checkout Button (`app/static/pricing.js:133-164`)** — Appears like a purchase button, but only submits a **pending upgrade request** (`POST /api/subscription/change`) — never launches a Razorpay checkout modal or takes payment.
3. **Support / Help References (`app/static/account.html:187`, `pricing.html:224`)** — Mentions `support@dakini-ai.com` in static policy text, with no FAQ page, searchable Help Center, or in-app ticket form.
4. **Bonus UI-vs-Config Mismatch Caught:** Preset pills on `app/static/index.html:240-250` advertise **`Real Estate`, `Healthcare`, `Software Development`, `IT Services`, `Business Services`, `Travel`** even though `app/config.py` keeps them `disabled` (`1/13` active).

---

## Section 6: Documentation and Reporting Gaps

Comparing actual code against [PRODUCT_FUNCTIONALITY.md](./PRODUCT_FUNCTIONALITY.md) and [COMPLETE_SYSTEM_DOCUMENTATION.md](./COMPLETE_SYSTEM_DOCUMENTATION.md):

1. **Implemented in Code, Missing or Under-Documented in `PRODUCT_FUNCTIONALITY.md`:**
   - Copy-to-clipboard buttons (`app/static/app.js:531,538,902`), password-change/forgot/reset flows (`account.js`, `auth.html`), `hdrCreditsText` navbar badge, and backend `/api/runs/{run_id}/resume` are implemented but not mentioned in the concise 2-page `PRODUCT_FUNCTIONALITY.md`.
   - `app/services/audit_log.py` (SHA-256 hash-chained `audit_chain`) exists and is tested, but omitted from `PRODUCT_FUNCTIONALITY.md`.
2. **Mentioned in Docs, NOT Actually Wired End-to-End for Users:**
   - `PRODUCT_FUNCTIONALITY.md` notes `"GST/PDF invoice generation, PAYG wallet, and dunning logic"` — technically **backend-only** right now; there is **no UI** in `account.html` or `pricing.html` to buy top-ups or download GST PDFs!
   - `COMPLETE_SYSTEM_DOCUMENTATION.md` describes `6-sheet Excel` exports in places; note `/api/export/excel` exports structured multi-sheet/leads workbooks while `app/services/exporter.py` builds a single `Leads` sheet (`export_db_to_excel.py` produces the multi-sheet workbook).
3. **Inaccurate / Outdated Claims in Existing UI & Docs:**
   - `pricing.html` still displays voice-agent per-minute text rather than scraping/CDE credit pricing.
   - `index.html` preset pills imply 7 active industries when only `Digital Marketing` is marked `active` in `app/config.py`.
4. **Newly Discovered Items to Document:**
   - Complete **backend-only** route list (`/api/payments/checkout`, `/api/wallet`, `/api/wallet/topup`, `/api/invoices*`, `/api/subscription/dunning`, `/api/admin/audit*`) clearly tagged **"API ready — UI pending"**.
   - Lack of Google OAuth, onboarding wizard, masked previews, cost confirmation modal, saved lists, bounced-lead reporting, user API keys, and FAQ page.

---

## Section 7: Recommended Implementation Priority

### Priority 1: Critical *(Required for Commercial Revenue & Core Customer Journey)*
1. **Wire Live Frontend Razorpay Checkout + PAYG Top-Up UI** (`pricing.js`, `account.js`, `razorpay checkout.js`) + replace voice-agent placeholder prices with real lead-scraping INR tiers.
2. **Wire Frontend GST Invoice Download Table + Wallet Balance UI** (`/api/invoices*`, `/api/wallet`) and populate live `RAZORPAY_*`, `COMPANY_GSTIN`, `SMTP_*`, and `PLAN_*` env vars.
3. **Add Cost Estimator + Credit Deduction Confirmation Modal** before `/api/scrape` reserves credits (plus auto-refresh navbar balance post-run & add navbar balance to `account.html`).
4. **Add Per-User Duplicate-Unlock Credit Protection** (`user_unlocked_leads`) so customers are never billed twice for the same unlocked lead.
5. **Fix Legal Links & Industry Preset Alignment** (link `/terms` & `/privacy` inside signup checkbox; align `index.html` preset pills with enabled `app/config.py` industries).

### Priority 2: Important *(UX, Retention, Lead Management & Reliability)*
6. **Pre-Scrape Live Preview + Masked Lead Count (`j***@company.com`)**.
7. **Google OAuth Sign-In** via Supabase GoTrue.
8. **Saved Lists / Folders** + **Historical Export Re-Download Links** on `/profile` + **One-Click Retry Button** on failed runs.
9. **Results Table Column Sorting**, **Job Title & Keyword Filters** in System 1, and **Email Verification Gate Before Export**.
10. **Minimal Onboarding Setup + 3-Step Quick-Start Activation Guide** (`Search → Preview → Export`).

### Priority 3: Enhancements *(Post-Launch Conveniences)*
11. **Bounced / Invalid Lead Flagging & Dispute Refund Queue**.
12. **Job Completion Email Notifications & Persistent In-App Notification Center**.
13. **Self-Service User API Key Management** (`generate / list / revoke`).
14. **Dedicated FAQ / Help Center & In-App Support Ticket Form**.
15. **OTP Verification Option** (alongside email-link verification).

---

## Section 8: Final Assessment

- **How Much Requested Functionality Is Present:** Out of **`82`** evaluated sub-requirements, **`30` (`36.6%`) are fully implemented**, **`25` (`30.5%`) are partially implemented**, **`24` (`29.3%`) are completely missing**, **`3` (`3.7%`) are UI-only/placeholder**, and **`0` (`0.0%`) are unverified** *(every item inspected directly in source code; live external Razorpay/SMTP integrations are accurately classified as Partially Implemented because credentials are unconfigured locally)*.
- **Operational Workflows Today:** Signup/login/logout/password reset, location-based scraping, crawling, Gemini/regex extraction, Indian phone/PIN validation, 100-point scoring, results table search + copy-to-clipboard, CSV/Excel export, CRM/webhook sync, credit ledger tracking, and automatic refunds on failed jobs.
- **Incomplete Workflows:** Live paid checkout (backend ready, frontend UI pending), GST invoice download (backend ready, frontend UI pending), email verification enforcement on exports, historical run re-download/retry UI, live navbar balance on `/account` pages, and pricing page copy.
- **Missing Workflows:** Google OAuth, onboarding wizard, masked previews, cost confirmation modal, saved lists, duplicate-unlock credit protection, bounced-lead dispute refunds, completion emails, user API keys, and FAQ/Help Center.
- **Customer Readiness Verdict:** **Not yet ready for self-serve paying customers.** It *is* ready for **guided beta / internal testing** (with live Supabase + Gemini already connected), and becomes commercially viable once **Priority 1** (live Razorpay UI, real scraping prices, invoice/wallet UI, confirmation modal, duplicate-unlock guard, and legal link fixes) is completed.
