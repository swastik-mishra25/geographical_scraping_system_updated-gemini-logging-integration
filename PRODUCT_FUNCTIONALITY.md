# Dakini AI — Product Functionality Document

**Product:** Dakini AI Geographical Scraping & B2B Lead Discovery SaaS Platform  
**Basis:** Verified against repository implementation (`2026-12-26`, post-enhancement release)  

---

## A. Product Overview

**Dakini AI** is a multi-tenant B2B lead discovery and account-intelligence web platform. It discovers local businesses by geography and industry, verifies publicly available contact details, scores lead quality, researches priority accounts, and prepares approval-gated outreach emails in one workspace.

- **Problem Solved:** Manual directory prospecting creates duplicate records, inaccurate contacts, cross-city mismatches, and disconnected research and outreach tools.
- **Intended Users:** B2B sales/SDR teams, digital marketing and lead-generation agencies, growth teams, business development analysts, and SaaS operators.
- **Value Proposition:** Unifies India-calibrated locality discovery, evidence-backed lead scoring, optional AI account research, and controlled outreach inside a quota-managed, account-isolated SaaS platform.

---

## B. Core Product Functionalities

**System 1 — Geographical Lead Discovery & CRM**
- **Geo-Targeted Discovery:** Searches public web engines by country, state, city, optional localities, and industry while filtering aggregators and social profiles.
- **Safe Crawling & Extraction:** Crawls official business sites (`robots.txt`-checked, private-IP blocked) to extract company info, services, phones, emails, addresses, and leadership mentions via **Google Gemini AI** with rule-based fallback.
- **Validation & Deduplication:** Normalizes Indian phones (`+91`, mobile, STD landline), 6-digit PINs, email syntax, and HQ vs. branch vs. service-area presence. Merges duplicates while preserving source evidence.
- **100-Point Lead Scoring:** Evaluates **Contact Reachability (35)**, **Geographic Grounding (25)**, **Industry Relevance (20)**, and **Business Authority (20)** with plain-text score reasons.
- **Dashboards, Exports & CRM Sync:** Searchable, sortable web dashboard with optional keywords/job-title/company-size filters, **masked live preview (`j***@company.com`)**, **cost-confirmation modal**, CSV/Excel (`.xlsx`) exports (free re-download history), copy-to-clipboard, **saved lead lists**, **invalid-lead dispute reporting**, and tenant-scoped CRM/webhook pushes.

**System 2A — Customer Discovery Engine (CDE) & Client Finder**
- Optional 6-stage research workflow (`/cde` React workbench or chained after scraping) generating cited dossiers, decision-makers, conflict flags, ICP fit scores, priority bands, and downstream **Client Finder** scans. Contains **no** email-sending logic.

**System 2B — AI Personalized Email Outreach**
- Uses System 2A dossiers to draft grounded outreach emails with eligibility gates, manual approval by default, opt-out suppression, follow-up scheduling, and SMTP dispatch.

**SaaS Access, Quotas, Billing & Monitoring**
- **Auth & Tenant Isolation:** Signup (linked `/terms`, `/privacy`, `/acceptable-use` consent + policy version), login, logout, password change/reset, email verification (optional `AUTH_REQUIRE_VERIFIED_EXPORT` gate), optional Google OAuth redirect, onboarding preferences (with skip), **self-service hashed API keys**, and user-isolated leads, lists, and exports.
- **Credits, Checkout & Billing UI:** Dedicated **Buy Credits (`/credits`)** & **Checkout (`/checkout`)** pages with real GST breakdowns (**no payment simulation / no new Razorpay SDK added**), persistent navbar balance, low-balance prompts, credit ledger, GST invoice HTML/PDF download UI, PAYG wallet card, and reserve-settle-refund accounting with per-user duplicate-unlock tracking (`user_unlocked_leads`).
- **Logging, Support & Policies:** Request-ID tracing, rotating JSONL logs, PII/secret redaction, in-app notification bell, retry button on failed runs, **Support & FAQ (`/help`)**, and policy pages (`/terms`, `/privacy`, `/refund`, `/billing-policy`, `/cookies`, `/acceptable-use`).

---

## C. End-to-End User Workflow

**Sign In & Quota Check → User Input → Search & Filtering → Safe Crawling → AI/Rule Extraction → Validation & Deduplication → 100-Point Scoring → Storage, Export & CRM → Optional CDE → Optional Outreach**

1. User signs in, sets geography, industry, lead limit, phone preference, batch size, and optional CDE count.
2. System enforces auth/plan/rate limits and reserves credits atomically.
3. Public search gathers candidate URLs; non-company sites are filtered and official sites are crawled (up to 3 pages/domain).
4. Gemini AI (or regex fallback) extracts details; records are validated, deduplicated, and scored (`0–100`).
5. Results save to the user workspace for viewing, CSV/Excel download, CRM sync, and optional CDE/outreach; unused or failed credit reservations auto-refund.

---

## D. Inputs and Outputs

| Category | Details |
|---|---|
| **User Inputs** | Country, state, city, optional localities, industry, lead limit, batch size, phone-verification toggle, CDE top-N count, or manual domains. |
| **Collected Data** | Public SERP results, official website HTML/metadata, contact/about excerpts, source URLs, and optional CDE research snippets. |
| **Key Output Fields** | `company_name`, `sector`, `industry_subcategory`, `country`, `state`, `city`, `locality`, `website`, `phone`, `email`, `contact_person`, `contact_role`, `company_size`, `company_age`, `services`, `location_type`, `source`, `contact_validation`, `verification_status`, `lead_quality_score`, `score_reason`, `cde_score`, `cde_tier`, `bda_status`, `unified_priority_score`, `priority_band`, `priority_reason`, `cde_run_id`. |
| **Result Delivery** | Main dashboard (`/`), CDE workbench (`/cde`), outreach workspace, CSV/Excel downloads, REST API JSON, and CRM webhooks. |

---

## E. Integrations and Supporting Components

| Component / Service | Role | Status |
|---|---|---|
| **Bing, Yahoo India, DuckDuckGo** | Public-web business URL discovery | **Active** (no SLA) |
| **Google Gemini REST API** | Extraction, CDE research & email drafting | **Active** (key set) |
| **Supabase (PostgreSQL + Auth)** | Primary schema (`29` tables, RLS) & user auth | **Connected** (local) |
| **SQLite (WAL)** | Embedded local fallback storage | **Active** (fallback) |
| **LangGraph / FastAPI / React 19** | CDE orchestration, API backend & `/cde` UI | **Active** |
| **Tavily Search API** | Optional enriched CDE web search | **Optional** (unset) |
| **Razorpay / SMTP / Sentry / Prometheus** | Payments, emails, errors & metrics | **Optional** (unset) |
| **HubSpot / Zoho / Webhooks** | Optional CRM synchronization | **Optional** |
| **Overpass / Overture / SearXNG / Wikidata / SerpApi** | Legacy config/doc references | **Not Active** |

---

## F. Current Limitations

- **Industry Scope:** Only **1 of 13** presets (`Digital Marketing`) is active by default; 12 are disabled.
- **India-Calibrated Validation:** Phone, STD, and PIN checks target Indian formats using syntactic/evidence rules (no live HLR telecom or SMTP mailbox ping).
- **Public Search Volatility:** Discovery relies on public HTML search without a commercial SLA.
- **Unconfigured External Services:** Live payment gateway checkout (`/checkout` displays order summaries only — zero fake payments), custom SMTP, Google OAuth (`AUTH_GOOGLE_OAUTH_ENABLED`), `TAVILY_API_KEY`, `SENTRY_DSN`, `COMPANY_GSTIN`, final commercial `CREDIT_PACKAGES_JSON` / `PLAN_*` pricing, and HTTPS prod cookies.
- **Single-Node Runtime & New Tables:** Background jobs and rate limits run on one node; the 8 new enhancement SQLite tables (`user_preferences`, `saved_lists`, `saved_list_items`, `export_history`, `user_unlocked_leads`, `lead_disputes`, `user_api_keys`, `user_notifications`) still require mirroring as a Supabase Postgres migration during full DB cutover.
- **Partial Integrations:** Anthropic/OpenAI SDKs are not in `requirements.txt`, Stripe is a stub only, and email outreach defaults to 50 sends/day with manual approval.
