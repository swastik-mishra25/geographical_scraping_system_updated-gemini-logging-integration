# Dakini AI — API Limits, Quotas & Credit Policy Documentation

**Last Verified:** `2026-12-22`  
**Source of Truth (Internal Quotas):** `app/services/plans.py` & `subscription_plans` SQLite table (exposed live at `GET /api/plans` and rendered at `/api-docs`)

---

## 1. Introduction

This document describes **both** layers of limits that govern the Dakini AI Geographical Scraping & SaaS Platform:

1. **Internal Application Limits:** Subscription-tier quotas, credit consumption rules, concurrency caps, payload limits, and per-minute / auth rate limits enforced directly by the FastAPI backend (`app/services/auth.py`, `app/services/plans.py`, `app/services/usage.py`, `app/main.py`, `app/cde/api.py`, `app/email_outreach/api.py`).
2. **External Provider Limits:** Officially published quotas, rate limits, batch/result constraints, and policies imposed by third-party APIs and public web services contacted by the backend.

> **Important Distinction:** Subscription plans regulate what a **Dakini AI user account** is permitted to request. Even if a user has remaining credits on an Enterprise or Professional plan, backend calls remain bounded by upstream provider rate limits, availability, and anti-bot policies. Where an external provider does not publish a fixed numeric limit, this document explicitly marks it as **undocumented / variable / policy-governed**.

---

## 2. System API Inventory

Every provider referenced anywhere in the repository was audited directly against `app/` source code. The table below strictly distinguishes **actively implemented** integrations from **optional/uninstalled** adapters and **legacy `.env.example` placeholders** with no HTTP calls in `app/`.

### 2.1 Actively Implemented External Integrations

| Provider / Service | Purpose | Integration Location(s) | Status | Auth Required |
|---|---|---|---|---|
| **Google Gemini REST API** (`generativelanguage.googleapis.com`) | Structured business lead extraction, CDE 6-stage research synthesis, AI email personalization | `app/services/extraction.py`, `app/cde/llm.py`, `app/email_outreach/email_generator.py`, `app/services/env_config.py` | Active (falls back to regex/deterministic mode when key missing) | Yes (`x-goog-api-key`, `GEMINI_API_KEY`; supports `AIza...` and `AQ...` keys) |
| **Bing Public Web Search** (`www.bing.com/search`) | Primary public-web lead URL discovery | `app/services/public_web_discovery.py` (`discover_from_bing_html`) | Active | No (public HTML) |
| **Yahoo India Search** (`in.search.yahoo.com/search`) | Secondary local directory & agency URL discovery | `app/services/public_web_discovery.py` (`discover_from_yahoo_india`) | Active | No (public HTML) |
| **DuckDuckGo HTML & Lite** (`html.duckduckgo.com/html/`, `lite.duckduckgo.com/lite/`) | Fallback public-web discovery engine | `app/services/public_web_discovery.py` (`discover_from_duckduckgo_html`, `discover_from_duckduckgo_lite`) | Active | No (public HTML) |
| **Direct Public Website Crawling** | Extracting phones, emails, services, clients, and `robots.txt` from discovered company domains | `app/services/crawler.py`, `app/services/crawl_policy.py`, `app/cde/client_discovery.py` | Active (SSRF private/loopback IP blocking & `robots.txt` checks enabled) | No (target public sites) |
| **OpenStreetMap Nominatim** (`nominatim.openstreetmap.org/search`) | City bounding-box geocoding helper (`get_city_bounds`) | `app/services/discovery.py` | Legacy adapter (present in code, **not** called by `orchestrator.py`) | No key; custom `User-Agent` required |
| **Tavily Search API** (`api.tavily.com/search`) | Optional live web research provider for CDE | `app/cde/research_providers.py` (`TavilyProvider`) | Optional (`TAVILY_API_KEY`) | Yes (`api_key` in JSON body) |
| **Anthropic Claude API** | Optional LLM provider for CDE & Email Outreach | `app/cde/llm.py` (`AnthropicProvider`) | Optional (`ANTHROPIC_API_KEY`; Python SDK `anthropic` not pinned in `requirements.txt`) | Yes (`ANTHROPIC_API_KEY`) |
| **OpenAI API** | Optional LLM provider for CDE & Email Outreach | `app/cde/llm.py` (`OpenAIProvider`) | Optional (`OPENAI_API_KEY`; Python SDK `openai` not pinned in `requirements.txt`) | Yes (`OPENAI_API_KEY`) |
| **Supabase PostgREST** (`{SUPABASE_URL}/rest/v1/*`) | Optional cloud PostgreSQL mirroring/storage | `app/services/supabase_client.py` | Optional (`USE_SUPABASE=false` by default) | Yes (`SUPABASE_KEY` / service role or anon key) |
| **Customer CRM / Webhooks** (HubSpot schema, Zoho schema, Generic REST) | Outbound lead dispatch & streaming batch delivery | `app/services/crm_service.py`, `app/services/webhook_batch_pipeline.py` | Active (user-configured destination URLs) | Destination-dependent (API key / Bearer token) |
| **SMTP Relay** (e.g., Gmail / Google Workspace / custom SMTP) | Email outreach delivery & auth verification / password-reset emails | `app/email_outreach/smtp_provider.py`, `app/services/auth.py` | Optional (`SMTP_HOST`, `SMTP_USERNAME`, `SMTP_PASSWORD`) | Yes (host credentials / app password) |

### 2.2 Referenced in Config / Docs / Docker Only (Not Called by `app/`)

These services appear in `.env.example`, `README.md`, or `searxng/docker-compose.yml` from earlier architecture iterations, but **no HTTP/query calls exist in `app/`** as of `2026-12-22`:

- **OpenStreetMap Overpass API** (`OVERPASS_URL` in `.env.example`)
- **Overture Maps / DuckDB** (`OVERTURE_ENABLED` in `.env.example`; `duckdb` is in `requirements.txt` but unused in `app/`)
- **SearXNG** (`SEARXNG_URL` in `.env.example`, `searxng/docker-compose.yml` exists, no Python caller)
- **Wikidata Query Service / API** (`WIKIDATA_ENABLED` in `.env.example`; `wikidata.org` is in `EXCLUDED_DOMAINS` in `app/services/public_web_discovery.py`)
- **India MCA Company Master Data CSV**, **AllThePlaces**, **Wayback Machine CDX**, **Common Crawl Index** (`.env.example` placeholders only)
- **SerpApi** (`SERPAPI_API_KEY` listed in `env_config.py` / `.env.example`, no HTTP call)

---

## 3. External Provider Limits

All limits below were checked against official documentation on **`2026-12-22`**. Limits change frequently — operators should verify live quotas in each provider's console.

### 3.1 Active & Optional Providers

#### Google Gemini API
- **Official Docs:** https://ai.google.dev/gemini-api/docs/rate-limits
- **Verification Date:** `2026-12-22`
- **Auth:** `x-goog-api-key` header (per Google Cloud project).
- **Rate Limit Dimensions:** **RPM** (Requests Per Minute), **TPM** (Tokens Per Minute — combined input/output), **RPD** (Requests Per Day, resets midnight Pacific Time), plus **rolling 10-minute spend-based limits** on paid tiers.
- **Free Tier vs Paid Tiers:**
  - *Free Tier ($0):* Lower per-model RPM/TPM/RPD caps; exact numeric values vary dynamically by model and are published per-project inside Google AI Studio rather than as a single static table. Note: inputs/outputs on Free Tier may be used by Google to improve models.
  - *Paid Tier 1 (billing enabled):* Rolling 10-minute spend cap of $10; expanded model RPM/TPM.
  - *Paid Tier 2 / Tier 3:* Rolling 10-minute spend cap of $200 with higher underlying RPM/TPM unlocked after historical spend thresholds.
- **Scope Rule:** Quotas are enforced **per Google Cloud project**, not per API key.
- **Result Limit / Error:** `HTTP 429 RESOURCE_EXHAUSTED` on limit breach.
- **Dakini Code Timeout / Retry:** `AI_EXTRACTION_TIMEOUT_SECONDS` (default `10.0s`) with up to 2 attempts on primary model and `0.5s` delay on `429/500/502/503/504` (`app/services/extraction.py`); CDE uses `20.0s–30.0s` timeout and `1.5s` backoff (`app/cde/llm.py`).
- **Undocumented / Variable:** Exact numeric RPM/TPM/RPD for `gemini-3.8-flash` (code default) / `gemini-3.5-flash-lite` (verified live in local `.env`) are **model- and account-dependent**; inspect your project's live AI Studio quota page.

#### Bing Public Web Search / Yahoo India Search / DuckDuckGo HTML & Lite
- **Official Docs:** No official public scraping API documentation exists for HTML/Lite SERP endpoints.
- **Verification Date:** `2026-12-22`
- **Auth:** None (public HTTP HTML requests).
- **Published Rate Limits / Quotas:** **Undocumented / Variable / Policy-Governed.** Public search engines actively apply IP-based throttling, CAPTCHAs, empty responses, and bot-protection challenges without fixed public RPM or daily quotas. Commercial/automated scraping may violate provider Terms of Service.
- **Application-Side Request Caps:** `DISCOVERY_MAX_QUERIES` (default `12`), `max_results=25` for Bing & Yahoo India, `max_results=20` for DDG HTML/Lite, `0.05s` sleep between query loops (`app/services/public_web_discovery.py`).
- **Timeouts:** `4.0s` (Bing, DDG HTML/Lite) and `4.5s` (Yahoo India). No automatic CAPTCHA solving or bypass is performed.

#### OpenStreetMap Nominatim *(legacy helper — unused in main orchestrator)*
- **Official Docs:** https://operations.osmfoundation.org/policies/nominatim/
- **Verification Date:** `2026-12-22`
- **Auth:** No API key; valid identifying `User-Agent` or HTTP `Referer` required (default library User-Agents are blocked).
- **Published Rate Limit:** Absolute maximum **1 request per second** across the entire application on the shared public server (`nominatim.openstreetmap.org`).
- **Usage Restrictions:** Heavy/bulk geocoding and autocomplete/search-as-you-type are prohibited; results should be cached; OSM attribution required.
- **Undocumented / Variable:** No published hard monthly cap for compliant light usage; violations result in IP blocking. Self-hosted instances are not bound by the public policy.

#### Tavily Search API *(optional CDE provider)*
- **Official Docs:** https://docs.tavily.com/ (Rate Limits & Credits sections)
- **Verification Date:** `2026-12-22`
- **Auth:** `TAVILY_API_KEY` (shared account-level quota across API keys).
- **Credit Quota (Free "Researcher" Plan):** **1,000 API credits/month** (resets 1st of each month). Basic search = **1 credit/request**; Advanced search = **2 credits/request**.
- **Rate Limits (RPM):**
  - Free ("Researcher"): **100 RPM**
  - PAYGO / Project / Bootstrap / Startup: **1,000 RPM**
  - Growth / Scale: **1,500 RPM**
  - Endpoint-specific caps regardless of plan: `/crawl` **100 RPM**, `/map` **100 RPM**, `/research` **20 RPM**, Usage endpoint **10 req / 10 min**.
- **Result Limit:** `max_results` up to **20 results per call**.
- **Error:** `HTTP 429 Too Many Requests` with `Retry-After` header.
- **Dakini Code Timeout:** `30s`, no automatic retry (`app/cde/research_providers.py`).

#### Anthropic Claude API *(optional adapter; package not pinned)*
- **Official Docs:** https://platform.claude.com/docs/en/api/rate-limits
- **Verification Date:** `2026-12-22`
- **Auth:** `ANTHROPIC_API_KEY` (organization-level quota).
- **Rate Limit Dimensions:** **RPM**, **ITPM** (input tokens/min), **OTPM** (output tokens/min), enforced via a continuous token bucket per model family.
- **Tiers:** Evaluation, Start, Build, Scale, and Custom tiers assigned automatically by spend/account history. Exact per-model numbers are account-dependent and viewable via Console or `GET /v1/organizations/rate_limits`.
- **Error:** `HTTP 429 Too Many Requests`.

#### OpenAI API *(optional adapter; package not pinned)*
- **Official Docs:** https://platform.openai.com/settings/organization/limits
- **Verification Date:** `2026-12-22`
- **Auth:** `OPENAI_API_KEY` (organization-level quota).
- **Rate Limit Dimensions:** **RPM**, **TPM**, **RPD**, **TPD** (plus endpoint-specific metrics such as IPM).
- **Tiers:** Free (basic limits, restricted monthly cap), Build, Launch, Grow (upgraded automatically by cumulative credit purchases). Exact numeric per-model limits are organization-specific and **variable**.
- **Error:** `HTTP 429 Too Many Requests`.

#### Supabase PostgREST *(optional cloud DB)*
- **Official Docs:** https://supabase.com/docs/guides/api
- **Verification Date:** `2026-12-22`
- **Auth:** `SUPABASE_KEY` (`service_role` or `anon`).
- **Result / Row Limit:** Default PostgREST **`max_rows` = 1,000 rows per query response** (configurable in Dashboard > Project Settings > API or local `config.toml`). Rows beyond `max_rows` are silently truncated unless paginated via `Range`.
- **API Request Volume:** Supabase Free Tier does not enforce a fixed hard API request cap, though compute, egress, database size, and connection limits apply per plan.
- **Dakini Code Behavior:** Upserts companies and evidence in chunks of **200 rows/request**, timeout `12s` (`24s` for batch POST) (`app/services/supabase_client.py`).

#### HubSpot Companies Batch API *(schema target for CRM dispatch)*
- **Official Docs:** https://developers.hubspot.com/docs/guides/api/crm/objects/companies
- **Verification Date:** `2026-12-22`
- **Auth:** Customer Private App token / OAuth token (`api_key`).
- **Batch / Payload Limit:** Maximum **100 records per batch request** for standard CRM objects (Companies `0-2`).
- **Throughput / Daily Limits:**
  - *Rolling 10s burst:* ~**100 req / 10s** (Free/Starter), **190 req / 10s** (Professional/Enterprise), **110 req / 10s** (Marketplace OAuth apps).
  - *Daily:* **250,000/day** (Free/Starter), **625,000/day** (Pro), **1,000,000/day** (Enterprise).
- **Error:** `HTTP 429 Too Many Requests` (`Retry-After` header).

#### Zoho CRM Insert Leads API *(schema target for CRM dispatch)*
- **Official Docs:** https://www.zoho.com/crm/developer/docs/api/v6/api-limits.html
- **Verification Date:** `2026-12-22`
- **Auth:** Customer OAuth / API key (`api_key`).
- **Batch / Payload Limit:** Maximum **100 records per API call** (insert/update/upsert).
- **Credit Cost:** **1 API credit per 10 records** (max **10 credits per 100-record call**); rolling 24-hour credit budget varies by Zoho edition.
- **Concurrency:** Edition-based **5–25** simultaneous requests; sub-concurrency cap of **10 concurrent requests** for bulk writes (>10 records).

#### SMTP Relay (Gmail / Google Workspace Reference)
- **Official Docs:** https://support.google.com/a/answer/166852
- **Verification Date:** `2026-12-22`
- **Auth:** SMTP username + password / 16-char App Password (`SMTP_*`).
- **Daily Sending Limits (Gmail/Workspace):**
  - Free Gmail / Trial / new Workspace: **500 messages/recipients per day**.
  - Established paid Google Workspace (after $100+ cumulative payment & 60 days): **2,000 messages/day** (1,500/day mail merge).
  - External SMTP POP/IMAP clients: typically **100 recipients per message**.
- **Dakini Internal Cap:** `EMAIL_DAILY_LIMIT` defaults to **50/day** with `EMAIL_SEND_DELAY_SECONDS=2.0` (configurable). Other SMTP relays (SendGrid, Postmark, SES, etc.) enforce account-specific quotas.

#### Target Public Websites (Direct Crawling)
- **Limits:** **Undocumented / site-specific.** Governed by target site `robots.txt` `Crawl-delay`, WAF/CDN rate limits, and server capacity.
- **Dakini Crawler Caps:** `CRAWLER_MAX_PAGES_PER_DOMAIN=3`, `CRAWLER_MAX_DEPTH=1`, `CRAWLER_TIMEOUT_SECONDS=5.0` (connect `2.5s`), `CRAWLER_REQUEST_DELAY_SECONDS=0.05`, `CRAWLER_MAX_CONCURRENCY=24`, SSRF private/loopback blocking (`app/services/crawler.py`, `app/services/crawl_policy.py`).

### 3.2 Reference Limits for Legacy / Placeholder Integrations (Not Currently Called in `app/`)

| Placeholder | Official Docs | Key Published Limits (Verified `2026-12-22`) |
|---|---|---|
| **Overpass API** | https://wiki.openstreetmap.org/wiki/Overpass_API/Wording | Public instances enforce **per-IP slots** (e.g., 3 slots) holding runtime + cool-down; default query timeout typically 180s; returns `Too Many Requests` or `504 Gateway Timeout` under load. |
| **Wikidata Query Service** | https://www.wikidata.org/wiki/Wikidata:SPARQL_query_service/limits | Hard **60-second** query timeout; **~5 concurrent queries/IP**; ~60s cumulative SPARQL processing/minute; descriptive `User-Agent` required. |
| **SerpApi** | https://serpapi.com/pricing | Free Plan: **250 successful searches/month**, **50 searches/hour**. Paid tiers scale higher. |
| **Overture Maps / MCA / AllThePlaces / Wayback / Common Crawl / SearXNG** | Variable / self-hosted | Not currently called by `app/`. Self-hosted SearXNG has operator-defined limits; public dumps have no per-query quota beyond hosting bandwidth/policies. |

---

## 4. Internal Backend API Limits

All backend endpoints are served by FastAPI (`app/main.py`, `app/auth_api.py`, `app/saas_api.py`, `app/cde/api.py`, `app/email_outreach/api.py`).

### 4.1 Authentication & Security Rate Limits (`app/services/auth.py`)

Persisted in SQLite table `auth_rate_limits` (survives restarts):

| Scope | Default Limit | Window | Env Override |
|---|---|---|---|
| Login attempts (per IP + email) | **10 attempts** | 900s (15 min) | `AUTH_RATE_LIMIT_MAX_ATTEMPTS`, `AUTH_RATE_LIMIT_WINDOW_SECONDS` |
| Signup requests (per IP) | **10 requests** | 3600s (1 hr) | `AUTH_SIGNUP_RATE_LIMIT_MAX`, `AUTH_SIGNUP_RATE_LIMIT_WINDOW_SECONDS` |
| Forgot-password requests | **10 requests** | 900s (15 min) | Shares `AUTH_RATE_LIMIT_*` |
| Session TTL (standard / Remember Me) | **24 hours / 30 days** | — | `AUTH_SESSION_TTL_HOURS`, `AUTH_REMEMBER_TTL_DAYS` |
| Password minimum length | **8 characters** | — | `AUTH_PASSWORD_MIN_LENGTH` (floor: 8) |
| Reset / Verification token TTL | **30 min / 24 hr** | — | `AUTH_RESET_TOKEN_TTL_MINUTES`, `AUTH_VERIFICATION_TOKEN_TTL_HOURS` |

### 4.2 Core Endpoint Inventory & Access Controls

| Group | Routes | Auth Requirement | Validation / Caps / Quotas |
|---|---|---|---|
| **Public Pages & Health** | `GET /`, `/login`, `/signup`, `/register`, `/forgot-password`, `/reset-password`, `/verify-email`, `/pricing`, `/api-docs`, `/api/docs/api-limits.md`, `/api/health`, `/api/cde/health`, `/api/cde/icp`, `/api/industries`, `/api/plans`, `/api/plans/{plan_id}`, `/api/auth/config` | None | `/cde` redirects unauthenticated browsers to `/login?next=/cde` (HTTP `302`). |
| **Auth API** | `POST /api/auth/{signup,login,logout,forgot-password,reset-password,verify-email,resend-verification,change-password}`, `GET/PUT /api/auth/me`, `GET /api/auth/history` | Session cookie/Bearer on `me`, `history`, `change-password`, `resend-verification` | Persistent brute-force limits (`429`); CSRF Origin/Referer check on cookie unsafe methods; `HttpOnly` + `SameSite=Lax`. |
| **Subscription & Usage API** | `GET /api/subscription`, `POST /api/subscription/{change,cancel}`, `GET /api/subscription/{requests,transactions}`, `GET /api/usage`, `GET /api/usage/ledger` | Authenticated user | Never activates paid plans without verified webhook. |
| **Payment Webhook** | `POST /api/subscriptions/webhook/{provider_name}` | Provider HMAC-SHA256 signature | Returns `503` if unconfigured, `401` on invalid signature; idempotent activation. |
| **Admin Endpoints** | `GET/PUT /api/admin/plans[/{plan_id}]`, `POST /api/admin/usage/reset/{user_id}`, `GET /api/logs/recent`, `GET /api/database/status`, `GET/POST /api/worker/*`, `GET/PUT/POST /api/settings/*` | Admin session **OR** `X-Outreach-API-Key` | Secrets masked in `/api/settings/env` and redacted in execution logs. |
| **Scraping & Campaigns** | `POST /api/scrape`, `POST /api/runs`, `POST /api/runs/{id}/resume`, `POST /api/campaign/start`, `GET /api/campaign/status`, `POST /api/campaign/stop`, `GET /api/runs[/{id}]` | Authenticated user (tenant-isolated) | Atomic quota reservation (`reserve_job_quota`): checks RPM, concurrency, daily requests, monthly credits, AI estimate, `max_results_per_request`, `multi_locality_enabled`, `max_cde_per_run`. |
| **Data & Exports** | `GET /api/data/{counts,phone-leads,qualified,qualified-companies,discovery,discovery-candidates}`, `GET /api/stats/phone`, `GET /api/export/{phone-leads,companies,discovery,discovery/csv,discovery/excel,excel}`, `GET /api/download` | Authenticated user (tenant-isolated) | `limit` clamped per query; `/api/export/*` enforces `max_exports_per_day` & `export_excel_enabled` (`403`/`429`). `/api/download` enforces `DATA_DIR` containment, `.csv`/`.xlsx` allowlist, and ownership check. |
| **CRM & Webhooks** | `GET/POST/PUT/DELETE /api/crm/destinations[/{id}]`, `POST /api/crm/test`, `POST /api/crm/export`, `GET /api/crm/logs`, `POST /api/webhook/stream-batch` | Authenticated user (tenant-isolated) | `POST /api/crm/destinations` and `POST /api/crm/export` require `crm_sync_enabled` (`403`). |
| **CDE API (`/api/cde/*`)** | `GET /companies`, `GET/POST /icps`, `GET/POST /runs`, `POST /batch`, `GET /runs/{id}[/detail|/evidence|/trace|/issues|/report|/metrics]`, `POST /runs/{id}/sync-crm`, `POST /clients/discover`, `GET/DELETE /clients`, `GET /clients/export`, `POST /clients/{id}/enrich` | Authenticated user (tenant-isolated; `404` on cross-tenant ID) | `limit` `1–500` (`/companies`), `1–20` (`/batch`), `1–1000` (`/clients`), `max_pages` `1–15` (`/clients/discover`). `/runs` & `/batch` charge **5 credits/company**; `/clients/discover` requires `client_finder_enabled` & charges **3 credits/scan**. |
| **Email Outreach (`/api/email/*`)** | `GET /config`, `GET /leads/eligible`, CRUD `/sender-profiles`, CRUD `/campaigns` + `generate/approve/send/pause/resume/cancel/export/analytics`, `/messages/*`, `/followups/*`, `/automations`, `/suppressions`, `/logs`, `GET/POST /unsubscribe/{token}`, `POST /worker/process` | User session **OR** `X-Outreach-API-Key` (`DELETE /suppressions/*` & `POST /worker/process` admin/key only) | `email_outreach_enabled` gate on campaign create/send (`403`); `generate` reserves **1 credit/draft** + AI estimate. |

---

## 5. Subscription-Based Limits & Reference Pricing

### 5.0 Reference Pricing (`https://dakini-ai.com/`, Verified `2026-12-22`)

Operated by **White Mountain Techsoft Private Limited** · Currency: **INR (`₹`)** · Gateway: **Razorpay** · Support: **`support@dakini-ai.com`**

| Tier | Rate | Unit | Included Capabilities (Verbatim) |
|---|---:|---|---|
| **Dakini Mini** | **₹3.1** | per connected minute | Core natural voices, core speech recognition, call recordings & transcripts, core analytics, batch calling |
| **Dakini Standard** *(Recommended)* | **₹4.5** | per connected minute | Professional voices, standard speech recognition, call recordings & transcripts, advanced call analytics, lead qualification, voicemail detection, batch calling, priority support |
| **Dakini Apex** | **₹7.8** | per connected minute | Premium voices, premium speech recognition, call recordings & transcripts, advanced call analytics, lead qualification, voicemail detection, batch calling, priority support |
| **Dakini Enterprise** | **Custom** | custom volume pricing | Everything in Apex + custom volume pricing, webhook support, custom tools, CRM & Shopify integrations, WhatsApp support, automatic rescheduling, dedicated solution architect, enterprise onboarding, custom SLAs |

**Billing & Refund Policies (`dakini-ai.com`):**
- **Cancel Anytime:** Zero lock-ins or cancellation fees; access remains active through the end of the current cycle.
- **14-Day Money-Back Guarantee:** Full refund on initial subscription plan within 14 calendar days if operational expectations are not met (subject to Acceptable Use Policy).
- **Downtime Credits:** Verified outages exceeding 24 continuous hours qualify for proportional credits or prorated refund.
- **Duplicate / Erroneous Charges:** Refunded in full via `support@dakini-ai.com` (include Organization Name & Transaction ID).

> **Backend Note:** Paid platform upgrades are never activated without verified Razorpay/Stripe HMAC webhook confirmation. Internal scraping/CDE/email quotas continue to be enforced from `subscription_plans` below (`GET /api/plans`).

### 5.1 Application-Enforced Plan Comparison (`app/services/plans.py`)

| Dimension | Free | Starter | Professional *(Recommended)* | Enterprise |
|---|---:|---:|---:|---:|
| **Monthly Price** | `$0` | Env-configured (`null` = TBD) | Env-configured (`null` = TBD) | Custom / Contact Sales |
| **Monthly Scraping Credits** | **100** | **1,000** | **5,000** | **25,000** *(default, configurable)* |
| **Daily Requests Limit (UTC)** | **10** | **50** | **250** | **2,000** |
| **Max Results / Request** | **25** | **100** | **500** | **2,000** |
| **Max Concurrent Jobs** | **1** | **2** | **5** | **15** |
| **Max Auto-CDE Runs / Scrape** | **1** | **5** | **20** | **100** |
| **Max Cities / Job** | **1** | **1** | **5** | **20** |
| **Max AI Requests / Month** | **20** | **250** | **1,500** | **10,000** |
| **Max Exports / Day (UTC)** | **2** | **20** | **100** | **1,000** |
| **Requests / Minute (RPM)** | **15** | **30** | **60** | **180** |
| **History Retention (Days)** | **7** | **30** | **180** | **365** |
| **Multi-Locality Campaigns** | No (`403`) | Yes | Yes | Yes |
| **CSV Export** | Yes | Yes | Yes | Yes |
| **Excel (`.xlsx`) Export** | No (`403`) | Yes | Yes | Yes |
| **CRM & Webhook Sync** | No (`403`) | Yes | Yes | Yes |
| **Client Finder Discovery** | No (`403`) | Yes | Yes | Yes |
| **AI Email Outreach** | No (`403`) | No (`403`) | Yes | Yes |
| **Advanced ICP Filters** | No | No | Yes | Yes |
| **Priority Processing Flag** | No | No | Yes *(flag only; single-node runtime)* | Yes |
| **Dedicated Support** | No | No | No | Yes |

### 5.2 Application vs. External Limits

Even on Enterprise plans, every downstream request remains subject to Section 3 external provider limits (e.g., Gemini project RPM/TPM/RPD, HubSpot 100 records/batch, Zoho 100 records/call, Gmail 500–2,000 emails/day, and search engine bot protections).

---

## 6. Usage Calculation, Credit Policy & Resets

### 6.1 Credit Costs (`CREDIT_COSTS` in `app/services/plans.py`)

One user action **never** multiplies credits just because the backend contacts multiple internal providers (e.g., Bing + Yahoo + DuckDuckGo + website crawl + Gemini extraction still counts as the single action cost below):

| Action | Credit Cost | Billing Model |
|---|---:|---|
| Geographical Scrape Lead (`scrape`, `campaign`, `run_resume`) | **1 credit / lead** | Reserves `requested_limit` upfront; settles **strictly for actual delivered leads**. |
| CDE 6-Stage Research (`cde_run`, `cde_batch`) | **5 credits / company** | Flat fee across all 6 stages & internal retries; **0 credits** if run is deduplicated. |
| Client Finder Discovery (`client_discovery`) | **3 credits / scan** | Flat fee per parent company scan. |
| AI Email Draft Generation (`email_generate`) | **1 credit / draft** | Charged per generated message draft. |
| CSV / Excel Export | **0 credits** | Counts toward `max_exports_per_day` allowance instead. |

### 6.2 Atomic Reserve → Settle → Refund Lifecycle

1. **Reserve (`BEGIN IMMEDIATE` SQLite transaction):** Inside `reserve_job_quota()` (`app/services/usage.py`), the backend atomically:
   - Cleans up crashed jobs older than `SAAS_STALE_JOB_MINUTES` (default `60` min) and releases their reserved credits.
   - Checks per-minute rate limit (`api_request_windows`).
   - Verifies feature flags (`multi_locality_enabled`, `client_finder_enabled`, `crm_sync_enabled`, `email_outreach_enabled`, `export_excel_enabled`).
   - Checks `active_jobs` count < `max_concurrent_jobs`.
   - Checks `daily_requests` < `daily_request_limit`.
   - Checks `credits_used + credits_reserved + required_credits` ≤ `monthly_credits`.
   - Checks `ai_requests_count + estimate` ≤ `max_ai_requests_per_month`.
   - Writes `active_jobs` row + `usage_ledger` reservation entry (unique `idempotency_key`).
2. **Settle / Refund:** `settle_job_quota()` runs idempotently upon completion, partial delivery, cancellation, or error:
   - **Success:** Commits `actual_credits` (capped at reserved), increments `jobs_succeeded`, refunds any unused difference (`reserved - actual`).
   - **Partial Job:** Charges only for actual leads/dossiers delivered and refunds all unused reserved credits.
   - **Failure / Unhandled Exception:** Charges **0 credits**, increments `jobs_failed`, releases the full reservation immediately.

### 6.3 Resets & Expiration

- **Daily Resets:** Keyed by UTC date `YYYY-MM-DD`. Daily request and daily export counters automatically roll over at **`00:00:00 UTC`**.
- **Monthly Resets:** Keyed by UTC month `YYYY-MM`. Monthly credit and AI request usage reset at **`00:00:00 UTC` on the 1st of each calendar month**.
- **Subscription Expiration:** If a paid subscription's `current_period_end` passes without renewal (or `cancel_at_period_end=true` reaches period end), `ensure_user_subscription()` automatically falls back to enforcing `free` plan quotas immediately on the next request.
- **Usage Warnings:** `GET /api/usage` and `/api/auth/me` emit warning flags at **80%** (`level: "warning"`) and **100%** (`level: "critical"`) for both monthly credits and daily requests.

---

## 7. Error Handling (HTTP Status Codes)

| Status | Meaning | Where Returned |
|---|---|---|
| **400 Bad Request** | Invalid request payload or malformed auth/subscription action | Validation errors in `auth_api.py`, `saas_api.py`, `main.py` |
| **401 Unauthorized** | Missing/expired session cookie or Bearer token; invalid login credentials; invalid payment webhook HMAC signature | Protected endpoints, `POST /api/auth/login`, `POST /api/subscriptions/webhook/{provider}` |
| **403 Forbidden** | Authenticated user lacks required role (non-admin on `/api/admin/*`, `/api/settings/*`, `/api/logs/recent`) OR plan restricts feature (`multi_locality_enabled`, `export_excel_enabled`, `crm_sync_enabled`, `client_finder_enabled`, `email_outreach_enabled`) | `auth_api.py`, `saas_api.py`, `main.py`, `cde/api.py`, `email_outreach/api.py` (structured `{detail: {code, message, upgrade_url: "/pricing", ...}}`) |
| **404 Not Found** | Resource does not exist OR belongs to a different tenant (prevents resource enumeration) | Cross-tenant `/api/runs/{id}`, `/api/cde/runs/{id}`, `/api/crm/destinations/{id}`, `/api/email/campaigns/{id}`, `/api/download` |
| **409 Conflict** | Duplicate email signup, duplicate state conflict, or CDE report requested before run reaches `COMPLETED` | `POST /api/auth/signup`, `GET /api/cde/runs/{id}/report`, `POST /api/cde/runs/{id}/sync-crm` |
| **422 Unprocessable Entity** | Pydantic validation failure (e.g., invalid `criteria_weights` sum, malformed URL/email, out-of-range `limit`) | FastAPI validation layer, `POST /api/cde/icps`, `POST /api/cde/clients/discover` |
| **429 Too Many Requests** | Auth brute-force lockout, per-minute RPM limit, concurrent job cap, daily request cap, daily export cap, monthly credit exhaustion, or AI monthly cap | `auth_api.py` (with `Retry-After` header), `saas_api.py` (`quota_error_to_http`) |
| **500 Internal Server Error** | Unexpected unhandled server error (logged with `X-Request-ID`, never leaks raw secrets) | Global FastAPI exception handler & `ExecutionLoggingMiddleware` |
| **502 / 503 Service Unavailable** | Unconfigured payment webhook provider (`503`), missing built `frontend/dist` (`503`), or upstream provider outage / timeout propagated by integration | `POST /api/subscriptions/webhook/{provider}`, `/cde`, upstream calls |

---

## 8. Rate-Limit and Retry Strategy

| Layer / Integration | Timeout | Retries | Backoff / Cooldown | HTTP 429 Handling |
|---|---|---|---|---|
| **Gemini Extraction** (`app/services/extraction.py`) | `AI_EXTRACTION_TIMEOUT_SECONDS` (default `10.0s`) | Up to 2 attempts on primary model + fallback models | Fixed `0.5s` sleep | Retries on `429, 500, 502, 503, 504`; falls back to regex extraction on exhaustion |
| **CDE LLM** (`app/cde/llm.py`) | `20.0s` (primary w/ fallback) / `30.0s` (single) | Model fallback loop + schema parse retries (`max_parse_retries=2`) | Fixed `1.5s` sleep | Retries/falls back on `429, 500, 502, 503, 504` |
| **Public Website Crawler** (`app/services/crawler.py`) | `(2.5s connect, 5.0s read)` | `urllib3.Retry(total=1)` | `backoff_factor=0.2` | Retries only `500, 502, 503, 504` (does **not** hammer `429` sites); respects `robots.txt` + `0.05s` delay |
| **Public Web Discovery** (`app/services/public_web_discovery.py`) | `4.0s–4.5s` | 0 (engine fallback: Bing → Yahoo India → DDG HTML → DDG Lite) | `0.05s` between queries | Skips blocked/empty engine and continues to next engine |
| **CRM Dispatch** (`app/services/crm_service.py`) | `15.0s` (`10.0s` ping) | `max_retries=2` (`1` ping) | Linear `0.5s * (attempt + 1)` | Retries on `429, 502, 503, 504`, `ConnectionError`, `Timeout` |
| **Webhook Batch Pipeline** (`app/services/webhook_batch_pipeline.py`) | `15.0s` | `max_retries=1` | Linear `0.5s * (attempt + 1)` | Retries on `429, 502, 503, 504`, `ConnectionError`, `Timeout` |
| **SMTP Outreach** (`app/email_outreach/smtp_provider.py`) | `15.0s` (`SMTP_TIMEOUT_SECONDS`) | Worker retries up to `EMAIL_MAX_RETRIES=3` on pre-send errors | Base `30.0s` (`EMAIL_RETRY_BASE_SECONDS`) | Deliberately **suppresses automatic retry** on post-DATA disconnect/timeout to prevent duplicate emails |
| **Internal SaaS RPM & Auth** (`usage.py`, `auth.py`) | Immediate SQLite check | Client-managed | Returns `429` with `retry_after` seconds | Fixed 60s rolling bucket (`api_request_windows`) / configurable auth lockout window |

> **Note:** Currently, external retries use **fixed or linear** delays (`0.5s`, `1.5s`, `0.5s*(attempt+1)`) rather than full exponential backoff with jitter. See Section 10.

---

## 9. Configuration

All limits and credentials are configured via `.env` (see `.env.example` for safe placeholder templates — **never commit real keys or passwords**):

- **Authentication (`AUTH_*`):** `AUTH_SESSION_TTL_HOURS`, `AUTH_REMEMBER_TTL_DAYS`, `AUTH_PASSWORD_MIN_LENGTH`, `AUTH_RESET_TOKEN_TTL_MINUTES`, `AUTH_VERIFICATION_TOKEN_TTL_HOURS`, `AUTH_RATE_LIMIT_MAX_ATTEMPTS`, `AUTH_RATE_LIMIT_WINDOW_SECONDS`, `AUTH_SIGNUP_RATE_LIMIT_MAX`, `AUTH_SIGNUP_RATE_LIMIT_WINDOW_SECONDS`, `AUTH_COOKIE_SECURE`, `AUTH_COOKIE_SAMESITE`, `AUTH_REQUIRE_EMAIL_VERIFICATION`, `AUTH_ADMIN_EMAILS`, `APP_PUBLIC_BASE_URL`.
- **SaaS Billing & Plans (`SAAS_*`, `PLAN_*`):** `SAAS_BILLING_CURRENCY`, `SAAS_STALE_JOB_MINUTES`, `SAAS_PLANS_CONFIG_JSON`, `PLAN_STARTER_MONTHLY_PRICE`, `PLAN_STARTER_ANNUAL_PRICE`, `PLAN_PRO_MONTHLY_PRICE`, `PLAN_PRO_ANNUAL_PRICE`, and per-tier `PLAN_{FREE,STARTER,PRO,ENTERPRISE}_{MONTHLY_CREDITS,DAILY_REQUESTS,MAX_RESULTS,MAX_CONCURRENT_JOBS,MAX_CDE_PER_RUN,MAX_AI_REQUESTS,MAX_EXPORTS_PER_DAY,RPM}`.
- **Payment Gateway (`PAYMENT_*`, `STRIPE_*`, `RAZORPAY_*`):** `PAYMENT_PROVIDER` (`none` | `stripe` | `razorpay`), `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`, `RAZORPAY_KEY_ID`, `RAZORPAY_WEBHOOK_SECRET`.
- **External Providers & Core Controls:** `GEMINI_API_KEY`, `GEMINI_MODEL`, `AI_EXTRACTION_TIMEOUT_SECONDS`, `TAVILY_API_KEY`, `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `USE_SUPABASE`, `SUPABASE_URL`, `SUPABASE_KEY`, `SMTP_*`, `EMAIL_*`, `DISCOVERY_*`, `CRAWLER_*`, `WEBHOOK_*`, `DATABASE_PATH`.

---

## 10. Limitations and Future Improvements

1. **Single-Node SQLite Concurrency:** Rate limits, sessions, and `BEGIN IMMEDIATE` quota reservations run against SQLite. This provides strong single-node atomicity, but multi-instance horizontal scaling will require migrating to PostgreSQL/Supabase with row-level locks or Redis-backed rate limiters.
2. **Priority Processing Flag:** `priority_processing=True` on Professional/Enterprise plans is stored and surfaced in plan configs, but the single-node worker does not yet run separate weighted priority job queues.
3. **Public Search Engine Volatility:** Relying on HTML parsing of Bing/Yahoo India/DuckDuckGo exposes discovery to layout changes, CAPTCHAs, and IP blocking. Adding an official paid Search API adapter (e.g., Tavily, Brave Search, or SerpApi) is recommended for commercial SLA reliability.
4. **Exponential Backoff with Jitter:** Upgrading fixed/linear retry sleeps in `extraction.py`, `cde/llm.py`, `crm_service.py`, and `webhook_batch_pipeline.py` to jittered exponential backoff honoring `Retry-After` headers will improve resilience against upstream `429` bursts.
5. **Payment Checkout SDK Wiring:** `app/services/payment.py` implements HMAC-SHA256 webhook verification and blocks unverified activation, but live hosted checkout session creation (`stripe.checkout.Session.create` / Razorpay order creation) must be wired once real merchant credentials are provisioned.
6. **Optional LLM SDKs:** `AnthropicProvider` and `OpenAIProvider` in `app/cde/llm.py` require installing `anthropic` / `openai` manually because they are not pinned in `requirements.txt`.
7. **Token-Level Cost Tracking vs. Action Credits:** CDE tracks `llm_input_tokens`/`llm_output_tokens`, while user quotas currently bill flat credits per company dossier. Aligning dynamic token ceilings per plan would protect margin on very large crawls.
