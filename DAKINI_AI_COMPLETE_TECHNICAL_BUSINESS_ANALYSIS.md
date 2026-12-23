# Dakini AI — Complete Technical, Operational, Security, FinOps & Competitive Analysis

**Document Type:** Independent Technical & Commercial Assessment Report  
**Companion Master Documentation:** [`COMPLETE_SYSTEM_DOCUMENTATION.md`](./COMPLETE_SYSTEM_DOCUMENTATION.md)  
**Unmodified Backup:** [`COMPLETE_SYSTEM_DOCUMENTATION_BACKUP.md`](./COMPLETE_SYSTEM_DOCUMENTATION_BACKUP.md)  
**Reference GitHub Repository:** `https://github.com/swastik-mishra25/geographical_scraping_system_updated-gemini-logging-integration`  
**Audit Basis:** Direct source-code inspection of the active local workspace (`168` FastAPI HTTP-method routes, `supabase_schema.sql` with `29` unique tables / `62` DDL statements, `156/156` passing offline pytest checks, `8/8` passing CRM live E2E checks) + official vendor/competitor pricing research  
**Analysis Date:** `2026-12-23`  
**Reporting Currency:** INR (`₹`) *(USD-denominated vendor & competitor prices converted at transparent modeling assumption **`1 USD = ₹86.00`**)*

> [!IMPORTANT]
> **Evidence & Honesty Policy:** Every technical fact in this report is verified against the actual source code in this workspace. Load/throughput figures are **modeled theoretical estimates, not benchmarked production results**. Financial figures separate **direct API/infrastructure costs** from **fixed overheads** and **unverified business expenses** (salaries, marketing, sales, support, taxes). Existing customer counts are **not fabricated** — market segments reflect *target and potential* ICPs, not claimed active revenue.

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Existing System Overview (2-System SaaS Platform)](#2-existing-system-overview-2-system-saas-platform)
3. [Complete User Workflow & Sequence Flow](#3-complete-user-workflow--sequence-flow)
4. [Key Users, Customer Segments & Use Cases](#4-key-users-customer-segments--use-cases)
5. [Third-Party Components, APIs & External Integrations](#5-third-party-components-apis--external-integrations)
6. [Login, User Access & Security Architecture](#6-login-user-access--security-architecture)
7. [API Layer Validation & Data Validation Architecture](#7-api-layer-validation--data-validation-architecture)
8. [Theoretical Load Capacity, Scraping Performance & Data Scalability](#8-theoretical-load-capacity-scraping-performance--data-scalability)
9. [Data Acquisition Cost Analysis (FinOps)](#9-data-acquisition-cost-analysis-finops)
10. [Pricing Strategy, Profit Margins & Recommended INR Plans](#10-pricing-strategy-profit-margins--recommended-inr-plans)
11. [Competitor Analysis & Feature Comparison](#11-competitor-analysis--feature-comparison)
12. [Technical Readiness Assessment](#12-technical-readiness-assessment)
13. [Business & Commercial Readiness Assessment](#13-business--commercial-readiness-assessment)
14. [Risk & Bottleneck Analysis](#14-risk--bottleneck-analysis)
15. [Recommended 4-Phase Engineering & Commercial Roadmap](#15-recommended-4-phase-engineering--commercial-roadmap)
16. [Strategic Recommendations](#16-strategic-recommendations)
17. [References, Official Sources & Calculation Assumptions](#17-references-official-sources--calculation-assumptions)

---

## 1. Executive Summary

Dakini AI is a **single-backend, multi-tenant B2B revenue-intelligence SaaS platform** designed around two tightly integrated systems and **Supabase (PostgreSQL + GoTrue Auth)** as its primary and ultimate database:

- **System 1 — Geographical Lead Discovery & CRM (`app/main.py`, `app/services/*`):** Discovers local commercial businesses by country, state, city, locality, and industry vertical via public-web search harvesting (Bing, Yahoo India, DuckDuckGo HTML/Lite), crawls official websites safely (SSRF-protected), extracts structured contacts using **Google Gemini REST API** with deterministic regex fallback, verifies Indian geography/PIN/STD/phone patterns, deduplicates in O(1), scores leads `0–100`, exports CSV/6-sheet Excel, and streams batches to CRM webhooks.
- **System 2 — Customer Discovery Engine & AI Email Outreach (`app/cde/`, `app/email_outreach/`):**
  - **System 2A (CDE):** 6-stage sequential LangGraph account-research pipeline (`ThreadPoolExecutor(max_workers=2)`, `Semaphore(2)`) producing cited dossiers, decision-makers, conflict flags, ICP fit scores, and downstream **Client Finder** scans. Zero email-sending logic exists inside `app/cde/`.
  - **System 2B (AI Email Outreach):** Downstream outreach engine consuming CDE dossiers with multi-gate eligibility rules, manual approval default, permanent opt-out suppression, follow-up scheduling, and crash-safe SMTP dispatch.

### Key Verified Findings

| Dimension | Verified Snapshot (`2026-12-23`) | Key Implication |
|---|---|---|
| **Codebase & Verification** | `168` FastAPI HTTP-method routes; `156/156` offline pytest tests passing; `8/8` CRM live E2E tests passing | Strong functional & offline regression baseline |
| **Database Architecture** | Supabase PostgreSQL primary schema (`supabase_schema.sql`: `29` unique tables, `62` DDL statements + RLS); local SQLite WAL fallback (`data/dakini_discovery.db`, `761,856` B, `34` tables) | Multi-node SaaS requires cutting runtime reads/writes to live Supabase (`USE_SUPABASE=true`) |
| **Security & Hardening** | Proxy-aware sliding-window rate limiter (`429`), 5 MB payload cap (`413`), security headers (CSP/HSTS/XFO/nosniff), request timeout (`504`), legal routes (`/privacy`, `/terms`, `/refund`, `/cookies`, `/acceptable-use`), HMAC Razorpay webhooks + replay window, SHA-256 hash-chained `audit_chain`, SSRF blocking | Production blockers are **live secrets & infrastructure** (Supabase, Razorpay, SMTP, Sentry, HTTPS cookie flag), **not** missing core code |
| **Modeled Single-Node Capacity** | `CRAWLER_MAX_CONCURRENCY=24` → **~1,737 qualified leads/hr** (search-throttled steady state) / **~13,893 leads per 8-hr day** *(theoretical, unbenchmarked)*; CDE **~225 dossiers/hr** | Adequate for early MVP (1–5 concurrent users); breaks past ~20 concurrent heavy users without Redis/Celery + official search API |
| **Unit Economics (`₹`)** | **₹0.32** direct+infra cost per qualified scraped lead (`₹0.27` Gemini 3.5 Flash-Lite AI + `₹0.05` infra); **₹2.38** per CDE dossier (Gemini only) / **₹6.51** with optional Tavily (6 cr); **₹1.16** Client Finder; **₹0.22** Email draft | Highly profitable for scraping (**65–77% GM**); **critical margin risk** if `PAYG_CREDIT_UNIT_PRICE=₹1.00/cr` or heavy Tavily-backed CDE stays priced at `5` credits! |
| **Competitive Position** | Strong niche in **India-calibrated locality scraping + evidence-backed scoring + integrated 6-stage CDE + INR billing**; behind Apollo/Clay/Bright Data on global verified contact databases & official SLA-backed search | Win India regional B2B agencies & SMB sales teams first; pair with Tavily/official search API before enterprise push |

---

## 2. Existing System Overview (2-System SaaS Platform)

| Layer | Active Modules | Responsibility |
|---|---|---|
| **Presentation** | `app/static/*` (zero-build Vanilla JS/HTML/CSS) & `frontend/dist/` (React `19.1` + TS + Vite `6.3.5` + Tailwind v4 SPA at `/cde`) | Dashboard (`/`), Auth (`/login`, `/signup`, `/forgot-password`, `/reset-password`, `/verify-email`), SaaS (`/pricing`, `/usage`, `/subscription`, `/profile`), Legal (`/privacy`, `/terms`, `/refund`, `/cookies`, `/acceptable-use`), Architecture (`/architecture`, `/architecture.svg`), API Docs (`/api-docs`), CDE Workbench (`/cde`) |
| **Gateway & Middleware** | `app/main.py`, `app/services/security.py`, `app/services/observability.py` | CORS (explicit origins, no `*` with credentials), `SecurityHeadersMiddleware`, `RequestTimeoutMiddleware` (`120s` std / `300s` scrape), `PayloadSizeLimitMiddleware` (`5 MB` `413`), `ProxyAwareRateLimitMiddleware` (`120/20/30` RPM `429`), `PrometheusMetricsMiddleware` (`/metrics`), `ExecutionLoggingMiddleware` (`X-Request-ID` + `user_id`/`tenant_id` binding), `GracefulCancellationMiddleware` |
| **System 1 · Lead Scraper** | `app/services/public_web_discovery.py`, `crawler.py`, `crawl_policy.py`, `extraction.py`, `validation.py`, `scoring.py`, `dedupe.py`, `exporter.py`, `crm_service.py`, `webhook_batch_pipeline.py` | Search harvesting → SSRF/robots-safe crawl → Gemini/regex extraction → geo/phone/email validation → O(1) dedupe → 0–100 scoring → CSV/Excel export & CRM webhook batching |
| **System 2A · CDE & Client Finder** | `app/cde/{supervisor,api,config,research_providers,llm,schemas,store,client_discovery}.py` | 6-stage LangGraph research + ICP scoring + conflict detection + Client Finder portfolio discovery *(strictly decoupled from email sending)* |
| **System 2B · AI Email Outreach** | `app/email_outreach/{api,config,email_service,email_queue,email_templates,smtp_provider}.py` | Grounded email drafting (Gemini/template), eligibility gating, approval queue, opt-out suppression, follow-up scheduler, SMTP dispatch (`EMAIL_DAILY_LIMIT=50`) |
| **SaaS Platform Layer** | `app/auth_api.py`, `app/saas_api.py`, `app/services/{supabase_auth,auth,plans,usage,payment,invoices,wallet,dunning,audit_log}.py` | Supabase GoTrue Auth (local `scrypt` fallback), centralized plan config, atomic reserve/settle/refund quota ledger, Razorpay checkout & webhooks, GST CGST/SGST/IGST PDF invoicing, PAYG wallet, dunning retries, SHA-256 hash-chained audit trail |
| **Database & Storage** | `supabase_schema.sql` (`29` unique tables, `62` DDL statements + RLS), `app/services/supabase_client.py`, `app/services/persistence.py` | **Primary & ultimate DB:** Supabase PostgreSQL. **Current local runtime fallback:** SQLite WAL (`data/dakini_discovery.db`, `PRAGMA journal_mode=WAL`, `synchronous=NORMAL`, `foreign_keys=ON`) when `USE_SUPABASE=false` or credentials absent |

### Verified Route Surface (`168` HTTP-Method Routes)

| Route Group | Count | Notes |
|---|---:|---|
| `/api/email` | 38 | System 2B outreach campaigns, drafts, approvals, opt-out, SMTP worker |
| `/api/cde` | 22 | System 2A account research, batch jobs, dossiers, Client Finder |
| `/api/auth` | 13 | Signup, login, logout, session, profile, password reset, email verification |
| `/api/crm` | 8 | Destinations, connection probe, sync, tenant-scoped export logs |
| `/api/subscription` + `/api/subscriptions` | 7 | Current plan, upgrade/downgrade/cancel, dunning status |
| `/api/data` + `/api/export` | 12 | Leads query/filter/update, CSV/6-sheet Excel generation |
| `/api/admin` | 5 | Operator metrics, user/plan controls, SHA-256 audit chain inspection |
| `/api/invoices` + `/api/payments` + `/api/wallet` | 7 | Razorpay checkout/webhook, GST HTML/PDF invoices, PAYG credit top-ups |
| `/api/runs`, `/api/campaign`, `/api/scrape`, `/api/worker`, `/api/settings`, `/api/usage`, `/api/plans`, `/api/logs`, `/api/database`, `/api/webhook` | 25 | Core System 1 scraping, campaigns, telemetry, config, quota & logs |
| HTML / Legal / Docs / Ops / SPA (`/`, `/cde`, `/login`, `/pricing`, `/privacy`, `/terms`, `/refund`, `/cookies`, `/acceptable-use`, `/metrics`, `/health`, `/architecture*`, `/docs`, `/redoc`, `/openapi.json`, etc.) | 31 | Frontend views, compliance pages, observability & OpenAPI |
| **Total** | **168** | Verified via `app.main.app.routes` inspection (`2026-12-23`) |

---

## 3. Complete User Workflow & Sequence Flow

### 3.1 End-to-End Sequence Diagram (27-Step Lifecycle: System 1 + System 2A + System 2B)

```mermaid
sequenceDiagram
    actor U as User (Browser)
    participant FE as Frontend (Static UI / React CDE)
    participant MW as FastAPI Middleware & Gateway
    participant AUTH as Auth & Subscription Layer
    participant Q as Usage / Credit Ledger
    participant S1 as System 1 (Scraper Pipeline)
    participant SE as Public Search (Bing/Yahoo/DDG)
    participant WEB as Target Business Websites
    participant GEM as Gemini REST API
    participant DB as Supabase PG (SQLite WAL Fallback)
    participant CRM as CSV/Excel & CRM Webhooks
    participant S2A as System 2A (CDE LangGraph)
    participant S2B as System 2B (Email Outreach)

    U->>FE: 1. Open Dakini AI (/, /cde)
    U->>FE: 2. Register or log in
    FE->>MW: POST /api/auth/signup or /login
    MW->>AUTH: 3. Verify credentials (Supabase GoTrue / scrypt) & issue HttpOnly session
    AUTH-->>FE: Session cookie + user profile + plan summary
    U->>FE: 4. Enter country, state, city, industry, limit, phone flag, multi-locality, batch_size, run_cde_top_n
    FE->>MW: 5. POST /api/scrape (or /api/campaign/start)
    MW->>MW: 6. Security headers, CORS, 5MB cap (413), IP rate limit (429), X-Request-ID, timeout (300s)
    MW->>AUTH: 7. Pydantic validation (ScrapeRequest) + auth/plan gate check
    AUTH->>Q: 8. Check daily req limit, RPM, concurrency, max_results, feature flags
    Q->>DB: 9. Atomic BEGIN IMMEDIATE reserve (limit * 1 credit)
    DB-->>Q: Reservation token
    Q->>S1: Start run (campaign shard / sync job)
    S1->>S1: 10. Generate up to 12 geo+industry search queries
    par Concurrent / Batched Discovery
        S1->>SE: 11. Fetch Bing / Yahoo India / DDG HTML/Lite (<=4s timeout)
        SE-->>S1: Raw SERP HTML
    end
    S1->>S1: 12. Filter aggregators/socials, cap <=1,000 URLs
    par Worker Pool (CRAWLER_MAX_CONCURRENCY = 24)
        S1->>WEB: 13. Check robots.txt + SSRF guard, crawl <=3 pages/domain (depth 1, 5s timeout)
        WEB-->>S1: HTML / JSON-LD / mailto / tel
        S1->>GEM: 14. Structured AI extraction (10s timeout) or deterministic regex fallback
        GEM-->>S1: JSON company, contacts, services
    end
    S1->>S1: 15. Classify industry vertical
    S1->>S1: 16. Geographic verification (PIN, STD, HQ vs branch vs service-area)
    S1->>S1: 17. Validate phone (+91/mobile/landline) & email syntax
    S1->>S1: 18. Lead scoring (0-100) & qualification tiering
    S1->>S1: 19. IndexedDeduplicator O(1) merge & provenance preservation
    S1->>DB: 20. Persist leads, evidence & run telemetry (tenant-scoped)
    opt Export / CRM Sync
        S1->>CRM: 21. Stream webhook batches (size 10) / generate CSV or 6-sheet Excel
        CRM-->>DB: Log tenant-scoped crm_export_logs
    end
    opt System 2A (Optional CDE Research)
        S1->>S2A: 22. Queue top_n companies (Semaphore=2)
        S2A->>GEM: 6-stage LangGraph synthesis (+ optional Tavily search)
        GEM-->>S2A: Cited dossier, decision-makers, conflict flags, ICP score
        S2A->>DB: Persist CDE dossiers (+ optional Client Finder scan)
    end
    opt System 2B (Optional AI Email Outreach)
        S2A->>S2B: 23. Pass qualified dossier & decision-maker context
        S2B->>GEM: Draft grounded email (1 cr/draft)
        S2B->>U: 24. Hold for manual approval (default) -> SMTP send w/ suppression & cooldown
    end
    S1->>Q: 25. Idempotent settle delivered leads & refund unused/failed reservations
    Q->>DB: Update credit_ledger & monthly_usage
    MW-->>FE: 26. Return structured JSON response + rate-limit headers + X-Request-ID
    FE-->>U: 27. Refresh dashboard, usage bars, leads table & CDE dossiers
```

### 3.2 How System 1, System 2A, and System 2B Interact

| System | Independence | Consumes From | Produces For | Credit Policy (`app/services/plans.py`) |
|---|---|---|---|---|
| **System 1 (Lead Scraper)** | Standalone via `/api/scrape`, `/api/campaign/*` | User geo/industry inputs + public search + target websites + Gemini | Verified scored leads table, CSV/6-sheet Excel, CRM webhooks, optional `run_cde_top_n` handoff | Reserves `1 cr/requested lead`; settles **delivered** leads only; unused/failed auto-refunded |
| **System 2A (CDE & Client Finder)** | Standalone via `/api/cde/*` & `/cde` React SPA *(zero email code inside `app/cde/`)* | Manual domain list OR System 1 top-N leads + Gemini + optional Tavily | Cited 6-stage dossiers, decision-makers, conflicts, Unified Priority ranking, Client Finder scans | `5 cr/company dossier` (flat across retries); Client Finder `3 cr/scan` |
| **System 2B (AI Email Outreach)** | Associated downstream module in System 2 (`app/email_outreach/*`) | System 2A dossiers, tiers, conflicts, decision-makers | Eligibility-gated drafts, approval queue, follow-ups, SMTP logs, permanent opt-outs | `1 cr/generated draft`; CSV/Excel exports `0 cr` (counted against daily export cap) |

### 3.3 Sequential vs. Concurrent Execution

- **Sequential stages:** Middleware chain → Auth & quota check → Atomic credit reservation → Query generation → Deduplication merge → Scoring finalize → Settlement/refund → Response delivery.
- **Concurrent stages:** Website crawling & Gemini extraction run across **`ThreadPoolExecutor(max_workers=24)`** (`CRAWLER_MAX_CONCURRENCY`); CDE batch research executes under **`ThreadPoolExecutor(max_workers=2)` + `Semaphore(2)`**; CRM webhook batching flushes in chunks of `DEFAULT_WEBHOOK_BATCH_SIZE=10`.
- **Serialized bottlenecks:** SQLite WAL local fallback serializes writes with `BEGIN IMMEDIATE` + `_DB_LOCK` (`RLock()`). Public search engines apply soft throttling between queries (`0.05s` delay).

### 3.4 Key Request / Response Example (`POST /api/scrape`)

```json
// Request (valid example — ScrapeRequest)
{
  "country": "India",
  "state": "Odisha",
  "city": "Bhubaneswar",
  "industry": "Digital Marketing",
  "limit": 25,
  "batch_size": 10,
  "verify_phone": true,
  "run_cde_top_n": 2
}
```

```json
// Error response when exceeding plan or rate limit (HTTP 429)
{
  "detail": {
    "code": "rate_limit_exceeded",
    "message": "Rate limit exceeded (120 requests per 60s for global). Please retry shortly.",
    "bucket": "global",
    "limit": 120,
    "retry_after": 14
  }
}
```

---

## 4. Key Users, Customer Segments & Use Cases

> *Note: No existing paying customer base is claimed. Below is an assessment of **target and potential** segments aligned to implemented features.*

| Customer Segment | Core Pain Point | Primary Dakini AI Systems Used | Business Value | Buyer Role | Willingness to Pay (INR/mo, est.) | Usage Frequency |
|---|---|---|---|---|---|---|
| **B2B Sales & SDR Teams** | Manual prospecting, bounced numbers, disconnected research & emails | System 1 + System 2A + System 2B | Verified local lists + grounded icebreakers in one pipeline | Team Lead / VP Sales | ₹4,999–₹19,999 | Daily / Weekly |
| **Digital Marketing & Lead-Gen Agencies** | Repetitive city/locality list building across client verticals + CRM handoff | System 1 (Multi-locality campaigns, Excel, CRM webhooks) | Repeatable, white-labelable regional lead supply | Agency Owner | ₹1,999–₹19,999 | Weekly campaigns |
| **Growth & Acquisition Teams** | Scaling outbound experiments in Tier-1/2/3 Indian cities without costly US-centric tools | System 1 + Client Finder (2A) + Outreach (2B) | Lower CAC per qualified Indian SMB lead | Head of Growth | ₹7,999–₹25,000 | Weekly / Bi-weekly |
| **BD Analysts & Market Researchers** | Gathering cited company profiles, services & conflicts across fragmented sites | System 2A (CDE 6-stage dossier + citations) | Evidence-backed dossiers cutting manual desk research | Analyst / Manager | ₹1,999–₹7,999 | Per-project / Weekly |
| **SaaS Operators & Agencies (Internal Platform)** | Monetizing scraping workflows securely across users/tenants | SaaS Auth + Plans + Razorpay + GST Invoices + Usage Ledger | Built-in metering, isolation, billing & audit trail | Founder / Admin | Custom / Enterprise | Continuous |
| **Enterprise Revenue Ops** | High-volume multi-city enrichment, custom SLAs, CRM integration & compliance | Full Platform + API + Custom webhooks + Dedicated Supabase | Governed pipeline with audit logs & SLA guarantees | RevOps / CTO | ₹49,999+ (Custom) | Continuous / API |

- **Primary Target Customer (ICP #1):** **Indian B2B digital marketing / lead-generation agencies and SMB sales teams (5–50 employees)** targeting regional metros/Tier-2 cities, needing INR billing, GST invoices, `+91`/PIN-verified businesses, and CRM-ready exports without paying USD enterprise seat pricing (`$49–$495/seat`).
- **Secondary Target Customers:** Growth teams and BD analysts using System 2A (CDE) for high-ticket agency/SaaS account research.
- **Highest-Value Features Today:** Multi-locality India-calibrated discovery + 6-sheet Excel & CRM webhook export + evidence-backed CDE dossiers + GST-compliant Razorpay invoicing architecture.
- **Gap vs. Segment Expectations:** Only **1 of 13 industries** (`Digital Marketing`) is marked `active` by default in `app/config.py`; expanding active vertical presets unlocks immediate TAM.

---

## 5. Third-Party Components, APIs & External Integrations

Classification definitions: **ACTIVE** (called by default runtime), **OPTIONAL** (implemented, requires env credentials), **PARTIAL** (abstraction/stub or SDK not pinned), **LEGACY/INACTIVE** (referenced in config/docs/manifest only), **PLANNED** (not yet implemented).

| Component / API | Category | Purpose | Actual Implementation | Authentication | Data Exchanged | Cost Model | Status |
|---|---|---|---|---|---|---|---|
| **Bing Search (HTML)** | Search | Public web URL discovery | `app/services/public_web_discovery.py` (≤4s timeout, 25 res) | None (public HTML) | Query strings → SERP HTML | Free (no SLA; ban risk) | **ACTIVE** |
| **Yahoo India Search (HTML)** | Search | Regional Indian business discovery | `app/services/public_web_discovery.py` (≤4.5s timeout, 25 res) | None (public HTML) | Query strings → SERP HTML | Free (no SLA; ban risk) | **ACTIVE** |
| **DuckDuckGo HTML / Lite** | Search | Fallback public discovery | `app/services/public_web_discovery.py` (≤4s timeout, 20 res) | None (public HTML) | Query strings → SERP HTML | Free (no SLA; CAPTCHA risk) | **ACTIVE** |
| **Google Gemini REST API** | AI / LLM | Structured extraction, CDE synthesis, email drafting | `requests`/`httpx` REST `v1beta` (`app/services/extraction.py`, `app/cde/llm.py`, `app/email_outreach/email_generator.py`) | `x-goog-api-key` (`GEMINI_API_KEY`) | Page text/prompts → JSON/Markdown | Pay-per-token (`$0.30` in / `$2.50` out per 1M for 3.5 Flash-Lite) | **ACTIVE** *(key set locally)* |
| **Tavily Search API** | AI Search | Optional CDE web-research enrichment | `app/cde/research_providers.py` (`31` `tavily` refs across `app/`) | API key (`TAVILY_API_KEY`) | Research queries → snippets/URLs | `$0.008`/credit PAYG (1,000 free/mo) | **OPTIONAL** |
| **Anthropic / OpenAI Adapters** | AI / LLM | Optional CDE LLM backends | Referenced in `app/cde/llm.py` (`1` import ref each); **NOT in `requirements.txt`** | `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` | Prompts → text | Pay-per-token | **PARTIAL** |
| **LangGraph & LangChain Core** | Orchestration | 6-stage stateful CDE DAG | `app/cde/supervisor.py` (`requirements.txt`: `>=0.2.0` / `>=0.3.0`) | Local library | Internal state dict | Free (OSS) | **ACTIVE** |
| **Supabase Auth / GoTrue** | Auth | Primary JWT/session auth, signup, reset, verify | `app/services/supabase_auth.py` via `httpx` | `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SERVICE_ROLE_KEY` | Credentials/JWTs → user session | Free tier / Pro `$25/mo` | **OPTIONAL** *(provider code active; creds empty locally)* |
| **Supabase PostgreSQL / PostgREST** | Database | **Primary & ultimate database** (`29` unique tables, RLS) | `app/services/supabase_client.py` + `supabase_schema.sql` | `SUPABASE_KEY` / `SERVICE_ROLE_KEY` | Lead/SaaS/CDE JSON rows | Free tier / Pro `$25/mo` | **OPTIONAL** *(unconfigured locally; `USE_SUPABASE=false`)* |
| **SQLite 3 (WAL) / SQLAlchemy** | Database | Local runtime fallback / cache (`data/dakini_discovery.db`) | `app/services/persistence.py` (`PRAGMA journal_mode=WAL`) | Local file permissions | All runtime tables | Free (embedded) | **ACTIVE** *(fallback)* |
| **Razorpay** | Payments | Checkout order creation + HMAC webhook + INR billing | `app/services/payment.py` (`RazorpayPaymentProvider`, `41` refs) | `RAZORPAY_KEY_ID`, `SECRET`, `WEBHOOK_SECRET` | Order amount (paise) / webhook events | `2% + 18% GST = 2.36%` effective | **OPTIONAL** *(SDK added to `requirements.txt`; creds empty)* |
| **Stripe Abstraction** | Payments | Legacy/alternate provider env refs | `app/services/payment.py` (`9` refs; no Stripe SDK in `requirements.txt`) | `STRIPE_SECRET_KEY`, `WEBHOOK_SECRET` | Webhook payloads | N/A | **PARTIAL** |
| **SMTP Server** | Email | Password resets, dunning, System 2B outreach dispatch | `app/email_outreach/smtp_provider.py` + stdlib `smtplib` (15s timeout) | `SMTP_HOST`, `USERNAME`, `PASSWORD` | MIME emails | Provider-dependent (SES/Brevo/Workspace) | **OPTIONAL** *(creds empty locally)* |
| **HubSpot / Zoho / Generic Webhook** | CRM | Tenant-scoped lead batch push | `app/services/crm_service.py`, `webhook_batch_pipeline.py` | Destination token / API key | Batched lead JSON (`size=10`) | Customer's own CRM | **OPTIONAL** |
| **Sentry SDK / Prometheus** | Observability | Error tracking + `/metrics` scraping | `app/services/observability.py` (`requirements.txt` updated) | `SENTRY_DSN`, optional `METRICS_TOKEN` | Stack traces (PII-scrubbed), counters | Free tier / self-hosted | **OPTIONAL** *(creds empty locally)* |
| **FastAPI / Uvicorn / Gunicorn / Pydantic** | Framework | API server & request validation | `app/main.py`, `Dockerfile`, `Procfile` | N/A | HTTP / ASGI | Free (OSS) | **ACTIVE** |
| **BeautifulSoup / Pandas / OpenPyXL** | Parsing / Export | HTML extraction & CSV/6-sheet Excel | `crawler.py`, `exporter.py`, `export_db_to_excel.py` | N/A | HTML → DataFrames → `.xlsx`/`.csv` | Free (OSS) | **ACTIVE** |
| **React 19 / TS / Vite / Tailwind v4** | Frontend | CDE Workbench SPA (`/cde`) | `frontend/package.json` → `frontend/dist/` | N/A | JSON over `/api/cde/*` | Free (OSS) | **ACTIVE** |
| **Overpass / Overture / SearXNG / Wikidata / SerpApi / DuckDB** | Legacy Data | Referenced in docs / `searxng/` / `requirements.txt` | `0` runtime calls for Overpass/SearXNG/DuckDB in `app/` | N/A | None actively | N/A | **LEGACY/INACTIVE** |
| **Redis / Celery / Official Search SLA** | Infra | Distributed queues, multi-node rate limits, resilient discovery | Not present in repo | N/A | N/A | Future vendor cost | **PLANNED** |

### Integration Risks & Retry Behavior
- **Search Scraping Volatility:** Public HTML parsing (Bing, Yahoo India, DDG) has **no commercial SLA**, can return HTTP `429`/CAPTCHA or changed DOM selectors without notice.
- **Retry Strategy:** Current integrations use fixed/linear sleeps (e.g., `0.5s`, `1.5s`, `EMAIL_RETRY_BASE_SECONDS=30.0`, `MAX_RUN_RETRIES=3`) rather than full jittered exponential backoff respecting `Retry-After`.
- **Single Provider Dependency:** Only Google Gemini is pinned and actively configured for AI tasks; OpenAI/Anthropic SDKs are missing from `requirements.txt`.

---

## 6. Login, User Access & Security Architecture

### 6.1 Access-Control Matrix

| Role / Caller | Public Pages & Legal | Auth Endpoints | Scrape / Export / Data | CDE & Client Finder | Email Outreach | Billing / Invoices / Wallet | Admin & Audit Chain |
|---|---|---|---|---|---|---|---|
| **Guest (Unauthenticated)** | Allowed (`200`) | Signup/Login/Reset (`20` RPM) | Denied (`401`) | Denied (`401`) | Denied (`401`) | Webhook only (HMAC) | Denied (`401`) |
| **Authenticated (`free`)** | Allowed | Own profile/logout | Own tenant only (`10/d`, `25/req`, CSV only) | `1` CDE/run; no Client Finder | Denied (`403`) | View plans / own invoices | Denied (`403`) |
| **Authenticated (`starter`)** | Allowed | Own profile/logout | Own tenant + Excel + CRM + multi-locality | `5` CDE/run + Client Finder | Denied (`403`) | Checkout, wallet, invoices | Denied (`403`) |
| **Authenticated (`professional`)** | Allowed | Own profile/logout | Own tenant + advanced filters + priority flag | `20` CDE/run + Client Finder | Allowed (`50`/day default) | Checkout, wallet, invoices | Denied (`403`) |
| **Authenticated (`enterprise`)** | Allowed | Own profile/logout | Custom quotas + `365d` retention | `100` CDE/run + Client Finder | Allowed | Custom invoicing / SLA | Denied (`403`) |
| **Admin (`AUTH_ADMIN_EMAILS`)** | Allowed | Full self | Tenant-scoped / admin views | Full | Full | Plan & dunning ops | Allowed (`/api/admin/*`, SHA-256 audit) |
| **External Webhook / Scraper** | N/A | N/A | N/A | N/A | N/A | Razorpay HMAC + replay window (`300s`) | `/metrics` gated by optional `METRICS_TOKEN` |

### 6.2 Security Implementation Audit (Implemented vs. Partial vs. Missing)

| Security Control | Status | Verification Evidence |
|---|---|---|
| **Password Hashing** | **Implemented** | Supabase GoTrue bcrypt/argon2 remotely; stdlib `hashlib.scrypt` in `app/services/auth.py` for offline fallback |
| **JWT & Session Verification** | **Implemented** | `app/services/supabase_auth.py` verifies tokens via GoTrue REST; passwordless shadow profiles in DB |
| **HttpOnly Cookies & Expiration** | **Implemented** *(dev flag active)* | Cookie flag controlled by `AUTH_COOKIE_SECURE` (`false` in local `.env`; must be `true` on HTTPS prod) |
| **Proxy-Aware Per-IP Rate Limiting** | **Implemented** *(in-memory)* | `ProxyAwareRateLimitMiddleware` (`120` global / `20` auth / `30` outreach RPM, `429` + `Retry-After`) — single-node memory only |
| **Payload Size Cap (`413`) & Timeouts (`504`)** | **Implemented** | `PayloadSizeLimitMiddleware` (`5 MB`, header + streamed) & `RequestTimeoutMiddleware` (`120s` / `300s`) |
| **CORS Policy** | **Implemented** | `get_cors_origins()` — explicit origins from `APP_PUBLIC_BASE_URL` & `CORS_ALLOWED_ORIGINS`, rejects `*` with credentials |
| **Security Headers (CSP, HSTS, XFO, nosniff)** | **Implemented** | `SecurityHeadersMiddleware` in `app/services/security.py` |
| **Webhook HMAC & Replay Protection** | **Implemented** | `X-Razorpay-Signature` HMAC-SHA256 + `verify_webhook_timestamp()` (`300s` max age) in `app/services/payment.py` |
| **SSRF / Private-IP / `robots.txt` Protection** | **Implemented** | `app/services/crawl_policy.py` blocks private/loopback/metadata IPs & honors `robots.txt` (`2s` timeout) |
| **Tenant Isolation & Audit Trail** | **Implemented** | `tenant_id` / `owner_user_id` scoping (CRM broadcast leak fixed in `app/main.py` & `crm_service.py`); SHA-256 hash-chained `audit_chain` |
| **Secret & PII Redaction in Logs** | **Implemented** | `app/logging_config.py` (`LOG_REDACT_PII=true`) + Sentry scrubber (`app/services/observability.py`) |
| **Legal Compliance Routes** | **Implemented** | `/privacy`, `/terms`, `/refund`, `/cookies`, `/acceptable-use` (`app/services/legal_pages.py`) |
| **Supabase Auth Live Integration & RLS Runtime** | **Partially Implemented** | Schema defines RLS on `29` unique tables; local `.env` has `USE_SUPABASE=false` & empty keys |
| **CSRF Token / Origin Check** | **Partially Implemented** | `SameSite` cookies + CORS enforced; no dedicated synchronizer CSRF token for all state-changing endpoints |
| **Distributed Rate Limiting (Redis)** | **Missing** | Current sliding-window store (`_RL_WINDOWS`) is process-local; resets on restart & doesn't share across workers |
| **MFA / 2FA & SSO (SAML/OIDC)** | **Missing** | Not implemented (can be enabled later via Supabase Auth MFA) |
| **Automated Backups, WAF, DDoS & Secret Manager** | **Missing** | Requires cloud platform setup (Supabase Pro backups, Cloudflare WAF, Vault/Render/AWS secrets) |
| **Penetration Test & CVE Dependency Scan** | **Missing** | Not yet executed; CI runs offline tests + syntax checks |

### 6.3 Recommended Production Security Architecture
1. Enable **HTTPS everywhere** with `AUTH_COOKIE_SECURE=true`, `TRUST_PROXY_HEADERS=true` (only behind trusted load balancer), and Cloudflare/WAF edge protection.
2. Cut runtime auth & DB fully to **Supabase PostgreSQL (`USE_SUPABASE=true`)** with verified RLS policies and least-privilege DB roles.
3. Move secrets to a managed **secret store** (never `.env` files on shared hosts) and rotate `EMAIL_OUTREACH_API_KEY` and webhook secrets periodically.
4. Add **Redis-backed rate limiting**, **CSRF double-submit/Origin checks** on cookie-authenticated mutations, **MFA for admin accounts**, and **automated `pip-audit` / Trivy CVE scanning** in `.github/workflows/ci.yml`.

---

## 7. API Layer Validation & Data Validation Architecture

### 7.1 Inbound API Validation (Pydantic + Quota Gate)
- **`ScrapeRequest` (`app/models.py`):** `limit >= 1` (default `25`, further capped by plan's `max_results_per_request`), `batch_size >= 1` (default `10`), `run_cde_top_n` constrained `0..100`.
- **`CampaignStartRequest`:** `target_limit` constrained `10..5000` (default `250`), checked against plan's `max_cities_per_job` and `multi_locality_enabled`.
- **Middleware Pre-Validation:** Rejects oversized JSON/streams (`>5 MB`) with **`413`** before Pydantic deserialization; enforces per-IP RPM limits with **`429`**.
- **Invalid Example:** `{"city": "Mumbai", "limit": -5, "run_cde_top_n": 500}` → **`422 Unprocessable Entity`** with field-level Pydantic error array.

### 7.2 Lead Data Validation & Quality Classification
| Field / Check | Validation Rule (Actual Code) | Syntactic vs. Independently Verified |
|---|---|---|
| **Company Name** | Non-empty normalization, legal-suffix stripping for dedupe (`IndexedDeduplicator`) | Syntactic + source-evidence matched |
| **Website / Domain** | Valid `http/https` URL, aggregator/social blocklist, SSRF/private-IP guard (`crawl_policy.py`), reachable HTTP check | Live HTTP reachability checked |
| **Phone Numbers (India)** | `+91` / 10-digit Indian mobile (`6-9` prefix) & STD landline validation | **Syntactic/format validated** (no live telecom HLR/OTP ping) |
| **Email Addresses** | Syntax regex + junk/role/image-extension filter + domain extraction from HTML/`mailto:` | **Syntactic & page-extracted** (no paid SMTP mailbox ping) |
| **PIN & STD Codes** | 6-digit Indian PIN prefix & STD-to-city matching (`validation.py`) | **Rule-table verified** |
| **HQ / Branch / Service Area** | Page text evidence classification distinguishing HQ vs branch vs service-area mentions | Evidence-backed text heuristic |
| **Industry & Contact Person** | Active vertical keyword + Gemini JSON classification; CDE decision-maker citation checks | Evidence-backed heuristic / AI |
| **Lead Scoring (`0–100`)** | Weighted reachability, geo match, industry fit, authority & data quality → qualification tiers | Computed deterministic rubric |

- **Verified vs. Partially Verified vs. Unverified:** A record is *verified* only when multi-signal contact + city/PIN/domain evidence exists from its crawled official site; *partially verified* lacks either direct phone/email or strong city proof; *unverified* fails reachability or contact extraction and is excluded or flagged lower-tier.

### 7.3 HTTP Error-Handling Matrix

| Status Code | Meaning | Triggered By (Actual Code) | Frontend Handling |
|---|---|---|---|
| **400** | Bad Request | Malformed params, unsupported export/plan transition, invalid state | Inline toast / form error banner |
| **401** | Unauthorized | Missing/expired session cookie or invalid login credentials | Redirect to `/login` / re-auth prompt |
| **403** | Forbidden / Plan Restriction | Feature locked on current plan (`email_outreach`, `client_finder`, Excel, CRM), non-admin on `/api/admin/*`, quota exhausted | Upgrade CTA modal linking to `/pricing` |
| **404** | Not Found | Unknown run ID, lead, dossier, invoice, or tenant-isolated record | Empty/not-found state card |
| **413** | Payload Too Large | Body exceeds `MAX_REQUEST_BODY_BYTES` (`5 MB`) via header or stream | Error banner advising smaller upload |
| **422** | Validation Error | Pydantic schema constraint failure (e.g., `limit < 1`, `run_cde_top_n > 100`) | Field-level validation message |
| **429** | Rate Limit Exceeded | Per-IP sliding-window cap (`120/20/30` RPM) or plan RPM cap; includes `Retry-After` | Retry countdown notification |
| **500** | Internal Server Error | Unhandled backend exception (logged w/ `X-Request-ID`, sent to Sentry if configured) | Generic safe error + request ID |
| **503** | Service Unavailable | Missing external credentials (e.g., unconfigured Razorpay/Supabase/SMTP) | Setup-required notice |
| **504** | Gateway Timeout | Request exceeded `120s` standard or `300s` scrape deadline | Suggest smaller `limit` / batch run |

---

## 8. Theoretical Load Capacity, Scraping Performance & Data Scalability

> [!WARNING]
> **All capacity, throughput, latency, and storage numbers below are modeled theoretical estimates derived from source-code constants — NOT measured production load benchmarks.** Never run aggressive load tests against public search engines or third-party websites; benchmark only against mocks or authorized staging environments.

### 8.1 Configured Single-Node Limits (Verified in Code)
- `CRAWLER_MAX_CONCURRENCY = 24` worker threads (`app/config.py`)
- `CRAWLER_MAX_PAGES_PER_DOMAIN = 3`, `CRAWLER_MAX_DEPTH = 1`, `CRAWLER_TIMEOUT_SECONDS = 5.0`, `CRAWLER_REQUEST_DELAY_SECONDS = 0.05`
- `DISCOVERY_MAX_QUERIES = 12`, `DISCOVERY_MAX_URLS = 1000`, search timeouts `≤4.0–4.5s`
- `AI_EXTRACTION_TIMEOUT_SECONDS = 10.0`, `DEFAULT_WEBHOOK_BATCH_SIZE = 10`, `MAX_RUN_RETRIES = 3`
- CDE: `ThreadPoolExecutor(max_workers=2)` + `Semaphore(2)` (`app/cde/supervisor.py`)
- Email Outreach: `EMAIL_DAILY_LIMIT = 50` messages/day default, `EMAIL_SEND_DELAY_SECONDS = 2.0`
- Local SQLite WAL: `PRAGMA journal_mode=WAL`, `synchronous=NORMAL`, `BEGIN IMMEDIATE` + `_DB_LOCK` (`RLock`)

### 8.2 Transparent Throughput Formulas & Assumptions
- **Time per candidate site:** $T_{\text{site}} = P \times (t_{\text{page}} + d) + s_{\text{AI}} \times t_{\text{AI}} = 3 \times (1.8 + 0.05) + 0.65 \times 1.4 = \mathbf{6.46\text{ s}}$
- **Raw candidate rate (24 threads):** $24 / 6.46 = \mathbf{3.72\text{ cand/s}}$ (**222.9 cand/min**, **13,375 cand/hr**)
- **Funnel yield:** $Y_{\text{final}} = 0.72\text{ (reachable)} \times 0.78\text{ (extracted)} \times 0.85\text{ (non-dup)} \times 0.68\text{ (qualified)} = \mathbf{32.5\%}$ *(~3.08 candidate URLs needed per 1 qualified lead)*
- **Raw theoretical qualified leads/hr:** $13,375 \times 0.325 = \mathbf{4,341\text{ leads/hr}}$
- **Search-throttled steady state (×0.40 public-SERP factor):** **~1,737 qualified leads/hr**
  - **8-hour active day:** **~13,893 qualified leads/day** (24-hr ceiling: **~41,678**)
  - **30-day active month (8 hrs/day):** **~416,781 qualified leads/month** *(single-node upper model before IP bans)*
- **CDE throughput (`Semaphore(2)`, ~32s/company across 6 stages):** **~225 dossiers/hr**
- **Email Outreach ceiling:** **50 msgs/day** default cap (`2s` inter-send delay; max 30 msgs/min burst).

### 8.3 Single-Node Concurrent Load Scenarios (Modeled)

| Scenario | Concurrent Users | Target Leads / User | Total Target Leads | Candidate URLs Needed | Est. Completion Time | Leads Deliverable Within 30 Min |
|---|---:|---:|---:|---:|---:|---:|
| **Small** | 1 | 25 | 25 | 77 | **0.8 min** | 25 |
| **Medium** | 5 | 50 | 250 | 770 | **6.5 min** | 250 |
| **Heavy** | 20 | 100 | 2,000 | 6,161 | **67.8 min** *(exceeds 300s HTTP cap!)* | ~885 |
| **Enterprise** | 50 | 100 | 5,000 | 15,403 | **264.8 min (~4.4 hrs)** | ~566 |
| **Large Scale** | 100 | 100 | 10,000 | 30,807 | **848.4 min (~14.1 hrs)** | ~353 |

*Takeaway:* Single-node execution handles **1–5 concurrent users comfortably** inside the `300s` HTTP scrape timeout, whereas **20+ concurrent users** require async job queues (Celery/RQ/Temporal + Redis) and multi-node horizontal workers.

### 8.4 Storage Growth Model

| Volume | Assumed Size / Unit | Total Storage |
|---|---:|---:|
| **10,000 Leads** (core + evidence JSON) | `10.0 KB` (`3.5 KB` core + `6.5 KB` evidence) | **97.7 MB (0.095 GB)** |
| **100,000 Leads** | `10.0 KB` | **976.6 MB (0.954 GB)** |
| **1,000,000 Leads** | `10.0 KB` | **9.537 GB** *(exceeds Supabase Pro 8 GB included DB!)* |
| **10,000 CDE Dossiers** (6-stage JSON + MD + citations) | `45.0 KB` | **439.5 MB (0.429 GB)** |
| **1,000-lead 6-sheet Excel export** | `420 KB`/file | `420 MB` per 1,000 cached exports |

*(Local SQLite snapshot `data/dakini_discovery.db` currently occupies `761,856` bytes ≈ `0.73 MB` with `371` export logs and `21` research runs.)*

### 8.5 Scaling Architecture Blueprint

| Scale Tier | Target Concurrency | Required Architecture Upgrades |
|---|---|---|
| **MVP / Early** | `1–10` users | 1× Gunicorn/Uvicorn container + live **Supabase Pro** (8 GB PG) + `USE_SUPABASE=true` + Sentry/Prometheus |
| **Growth** | `10–50` users | Decouple scrapes into **Redis + Celery/ARQ worker pool** + Redis rate-limit store + **official Search API** (Tavily/Brave/SerpApi) |
| **Scale** | `50–100` users | Horizontally autoscaled stateless API pods (`2–4`) + dedicated crawler workers (`4–8`) + Supabase PG read replica + object storage (S3/R2) for exports |
| **Enterprise** | `500+` users | Multi-region queues, per-tenant priority lanes (`priority_processing=True` enforced), rotating residential/datacenter proxies (where legal), token-level cost guardrails & PG partitioning |

---

## 9. Data Acquisition Cost Analysis (FinOps)

### 9.1 Official Vendor Pricing Baseline (Verified `2026-12-23`, FX `1 USD = ₹86.00`)
- **Google Gemini 3.5 Flash-Lite:** `$0.30`/1M input tokens (**`₹25.80`/1M**), `$2.50`/1M output tokens incl. thinking (**`₹215.00`/1M**) — *Source:* `https://ai.google.dev/gemini-api/docs/pricing`
- **Tavily API (optional CDE search):** `$0.008`/credit PAYG (**`₹0.69`/cr**; 1,000 free/mo) — *Source:* `https://tavily.com/pricing`
- **Razorpay India:** Standard domestic `2% + 18% GST on fee` = **`2.36%` effective** — *Source:* `https://razorpay.com/pricing/`
- **Supabase Pro:** `$25/mo` (**`₹2,150/mo`** incl. 8 GB DB, 100k MAUs, 250 GB egress, daily backups) — *Source:* `https://supabase.com/pricing`
- **Hosting Baseline (1× 2 vCPU / 4 GB prod container):** ~`$25/mo` (**`₹2,150/mo`** modeled assumption) → **Total Fixed Monthly Infra Baseline: `₹4,300/mo`** *(excludes salaries, support, sales, marketing, legal/CA, taxes)*.
- **Direct Infra Allocation per Candidate:** **`₹0.015`/candidate** (compute/bandwidth share at 150k cand/mo).
- **Retry / Failure Overhead Buffer:** **`+12%`** applied to all AI token calls.

### 9.2 Cost per Operation (INR `₹`)

| Operation | Token / Call Assumptions (Modeled) | Gemini AI (+12% retry) | Optional Tavily | Infra Share | Total Direct Cost | Credits Charged (`plans.py`) | Cost / Credit |
|---|---|---:|---:|---:|---:|---:|---:|
| **1 Discovered Candidate** | 65% AI share × (1,800 in / 350 out) | ₹0.0886 | ₹0.00 | ₹0.0150 | **₹0.1036** | — | — |
| **1 Qualified Scraped Lead** | ÷ `32.5%` funnel yield (`3.08` cands) | ₹0.2729 | ₹0.00 | ₹0.0462 | **₹0.3191** | `1 cr` | **₹0.319** |
| **1 CDE 6-Stage Dossier (No Tavily)** | 28,000 in / 5,500 out across 6 stages | ₹2.13 | ₹0.00 | ₹0.25 | **₹2.38** | `5 cr` | **₹0.477** |
| **1 CDE 6-Stage Dossier (With Tavily)** | Same + 6 basic Tavily credits | ₹2.13 | ₹4.13 | ₹0.25 | **₹6.51** | `5 cr` | **₹1.302** |
| **1 Client Finder Scan** | 14,000 in / 2,500 out | ₹1.01 | ₹0.00 | ₹0.15 | **₹1.16** | `3 cr` | **₹0.386** |
| **1 AI Email Draft** | 2,200 in / 450 out + SMTP share | ₹0.17 | ₹0.00 | ₹0.05 | **₹0.22** | `1 cr` | **₹0.222** |

### 9.3 Candidate-Volume Acquisition Cost Table

| Discovered Candidates | Est. Qualified Leads (`32.5%`) | Gemini AI Cost (+12% retry) | Infra Share | Total Direct Cost (`₹`) |
|---:|---:|---:|---:|---:|
| **100** | ~32 | ₹8.86 | ₹1.50 | **₹10.36** |
| **500** | ~162 | ₹44.30 | ₹7.50 | **₹51.80** |
| **1,000** | ~325 | ₹88.59 | ₹15.00 | **₹103.59** |
| **5,000** | ~1,623 | ₹442.95 | ₹75.00 | **₹517.95** |
| **10,000** | ~3,246 | ₹885.90 | ₹150.00 | **₹1,035.90** |

*Note:* Public search engines (Bing/Yahoo/DDG) carry **`₹0` direct API fees** today, but create indirect proxy/blocking/engineering reliability costs. Replacing them with a paid Search API (e.g., Tavily at `₹0.69`/search) changes scraping unit cost materially and must be priced separately.

---

## 10. Pricing Strategy, Profit Margins & Recommended INR Plans

### 10.1 Existing Code-Level Pricing State (`app/services/plans.py`, `wallet.py`, `invoices.py`)
- **Configured Defaults:** `free` (`₹0`, `100 cr/mo`), `starter` (`None`/TBD price, `1,000 cr/mo`), `professional` (`None`/TBD price, `5,000 cr/mo`), `enterprise` (`Custom`, `25,000 cr/mo`).
- **Reference Pricing (`REFERENCE_PRICING`):** Mirrors `dakini-ai.com` voice-agent rates (`Mini ₹3.1`, `Standard ₹4.5`, `Apex ₹7.8` per connected minute, `Enterprise Custom`) — *used as brand reference, not active scraping subscription prices*.
- **Billing Controls Implemented:** `GST_RATE_PCT=18`, `COMPANY_STATE=Karnataka`, `GST_PRICES_INCLUSIVE=true`, `PAYG_CREDIT_UNIT_PRICE=1.0` (`₹1.00/cr`), `DUNNING_RETRY_DAYS=(1,3,7)`, `DUNNING_GRACE_DAYS=7`, `PAYMENT_WEBHOOK_MAX_AGE_SECONDS=300`.

### 10.2 Target Gross-Margin Selling Prices (`50%`, `60%`, `70%`, `80%`)

Formula used (accounting for **`2.36%`** Razorpay fee and **`+15%`** API headroom buffer):
$$\text{Gross Profit} = \text{Revenue} - \text{Direct Cost} - \text{Gateway Fee}, \qquad \text{Price} = \frac{\text{Direct Cost} \times 1.15}{1 - 0.0236 - \text{Target GM}}$$

*(Blended credit mix assumption: `55%` scrape, `25%` CDE w/ Tavily, `10%` Client Finder, `10%` email → **`₹0.562`/cr** with Tavily; **`₹0.355`/cr** without Tavily.)*

| Target Gross Margin | Scrape-Only `1,000` Qual Leads (`₹`) | Per Scraped Lead (`₹`) | Blended `1,000` Credits w/ Tavily (`₹`) | Per Blended Credit (`₹`) |
|---:|---:|---:|---:|---:|
| **50%** | ₹770.35 | ₹0.77 | ₹1,356.24 | ₹1.36 |
| **60%** | ₹975.02 | ₹0.98 | ₹1,716.56 | ₹1.72 |
| **70%** | ₹1,327.77 | ₹1.33 | ₹2,337.61 | ₹2.34 |
| **80%** | ₹2,080.48 | ₹2.08 | ₹3,662.78 | ₹3.66 |

> [!CAUTION]
> **Critical Margin Alert Found in Code:** `app/services/wallet.py` defaults **`PAYG_CREDIT_UNIT_PRICE=1.0` (`₹1.00/credit`)**. At 100% Tavily-heavy CDE utilization (`₹0.562 × 1.15 = ₹0.646` cost/cr + `₹0.0236` Razorpay fee), `₹1.00/cr` leaves only **`33.0%` gross margin** (`56.8%` without Tavily)! **Fix:** Either raise `PAYG_CREDIT_UNIT_PRICE` to **`₹1.98–₹2.20/cr`** *(65%+ GM worst-case)* OR re-price Tavily-backed CDE runs at **`10 credits/dossier`** instead of `5`.

### 10.3 Proposed Sustainable INR Subscription Plans (5-Tier Model)

*Prices below are **ex-GST** (GST-inclusive `×1.18` shown for transparency because `GST_PRICES_INCLUSIVE=true` is the code default). Variable cost reflects **100% credit utilization** with `+15%` API headroom + `2.36%` Razorpay fee.*

| Plan | Monthly Price (ex-GST / incl. 18% GST) | Annual (-20%) | Monthly Credits | Daily Req / Conc. | Feature Allocation | Var. Cost (`100%`, Tavily) | Var. Cost (`100%`, No Tavily) | Razorpay Fee | GM (`100%`, T) | GM (`100%`, noT) | GM (`65%` Avg, T) | Break-Even Subs (`₹4,300` infra) |
|---|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|
| **Free** | ₹0 | ₹0 | 100 | 10 / 1 | Eval only, CSV, 7d history | ₹64.61 | ₹40.88 | ₹0 | CAC subsidy | CAC subsidy | CAC subsidy | — |
| **Starter** | **₹1,999** (₹2,359) | ₹19,190/yr | 1,000 | 50 / 2 | Multi-loc, Excel, CRM, ≤200 CDE cr, 0 Email | ₹646.11 | ₹408.75 | ₹47.18 | **65.3%** | **77.2%** | **76.6%** | **4** |
| **Professional** *(Rec.)* | **₹7,999** (₹9,439) | ₹76,790/yr | 5,000 | 250 / 5 | +Outreach (≤1,500), ≤1,000 CDE cr, 180d history | ₹3,230.57 | ₹2,043.77 | ₹188.78 | **57.3%** | **72.1%** | **71.4%** | **1** |
| **Business** | **₹19,999** (₹23,599) | ₹191,990/yr | 15,000 | 750 / 10 | +Team SLA, ≤3,000 CDE cr, ≤5,000 Email | ₹9,691.72 | ₹6,131.32 | ₹471.98 | **49.2%** | **67.0%** | **66.1%** | **1** |
| **Enterprise** | **₹49,999** (₹58,999) | ₹479,990/yr | 40,000 | 2,000 / 20 | Custom SLA, SSO/RBAC, dedicated support | ₹25,844.60 | ₹16,350.20 | ₹1,179.98 | **45.9%** | **64.9%** | **64.0%** | **1** |

*Important Financial Distinction:* These figures represent **Gross Margin** (revenue minus direct AI/Tavily/infra/gateway costs). **Net Profit** requires deducting fixed overheads not verifiable from code: founder/engineering salaries, sales/marketing CAC, customer support, office/legal/CA compliance, and corporate taxes.

---

## 11. Competitor Analysis & Feature Comparison

*All competitor pricing checked `2026-12-23` via official pricing summaries (USD converted at `1 USD = ₹86.00` for comparison).*

### 11.1 Competitor Overview (6 Relevant Competitors)

| Competitor | Positioning & Target Users | Pricing Model (Verified `2026-12-23`) | Approx. INR (`₹86/$`) | Key Strengths | Key Limitations vs. Dakini AI |
|---|---|---|---|---|---|
| **Apollo.io** | All-in-one global B2B contact database + sequences | Per-seat: Free (`~75 cr`), Basic `$49/mo` annual (`$65` mo, `2,500 cr`), Pro `$79/mo` annual (`$99` mo, `4,000 cr`); mobile `8 cr` | ₹4,214–₹8,514/seat | Huge pre-verified global DB, built-in dialer & sequences | USD per-seat cost; thinner Indian hyper-local SMB coverage |
| **Clay** | Programmable waterfall enrichment & GTM AI orchestration | Dual-credit: Free, Flex `$50/mo`, Launch `$185/mo` (`$167` ann, `2.5k` Data/`15k` Actions), Growth `$495/mo` | ₹4,300–₹42,570/mo | 75+ data providers, extreme flexibility, AI research agents | Steep learning curve; expensive for regional SMB teams |
| **Outscraper** | PAYG Google Maps & local business scraper API | First 500 free; **`$3/1k` places** + **`$3/1k` emails/contacts** (~`$6/1k` combined) | ~₹516/1k combined | Cheap, reliable Maps coverage, simple API | No deep 6-stage AI research, outreach workflow, or GST/INR SaaS |
| **Bright Data** | Enterprise web scraping infra & Scraper APIs | `5,000` free cr; Google Maps Scraper **`$1.50/1k`** records (Scale `$499/mo` ~ `$1.30/1k`) | ~₹129/1k raw records | Massive proxy scale, legal compliance, 99.9%+ SLA | Developer-centric infra; no sales UI, scoring, CDE, or email |
| **Hunter.io** | Domain-level email finder & verifier (pooled team) | Free (`50 cr`), Starter `$49/mo` (`$34` ann, `2k cr`), Growth `$149/mo` (`10k cr`), Scale `$299/mo` | ₹2,924–₹25,714/mo | Clean pooled pricing, accurate SMTP email verification | Narrow scope (email only; no geo discovery or CDE) |
| **Lusha** | Sales rep direct-dial & verified B2B contact finder | Per-seat: Free (`40 cr`), Starter `~$49.90/mo` (`400 cr`), Pro `~$69.90/mo`, Premium `~$399.90/mo`; phone `5 cr` | ₹4,291–₹34,391/seat | High-intent Chrome extension, verified phone dials | Expensive per-lead for high-volume Indian locality lists |

### 11.2 17-Row Feature Comparison Matrix

| Feature | Dakini AI | Apollo.io | Clay | Outscraper | Bright Data | Hunter.io | Lusha |
|---|---|---|---|---|---|---|---|
| **Geographic discovery** | Available | Available | Partially Available | Available | Available | Not Available | Partially Available |
| **City/locality filtering** | Available | Partially Available | Partially Available | Available | Available | Not Available | Partially Available |
| **Industry filtering** | Partially Available *(1/13 active)* | Available | Available | Available | Available | Partially Available | Available |
| **Phone extraction** | Available *(India regex/site)* | Available *(verified DB)* | Available *(waterfall)* | Available | Available | Not Available | Available *(verified DB)* |
| **Email extraction** | Available *(syntax/site)* | Available *(verified)* | Available *(waterfall)* | Available | Available | Available *(verified)* | Available *(verified)* |
| **Geographic verification** | Available *(PIN/STD/HQ)* | Partially Available | Partially Available | Partially Available | Not Available | Not Available | Partially Available |
| **Deduplication** | Available (`IndexedDeduplicator`) | Available | Available | Partially Available | Not Verified | Available | Available |
| **Lead scoring** | Available (`0–100`) | Available | Available *(custom)* | Not Available | Not Available | Not Available | Partially Available |
| **Evidence-backed validation** | Available *(citations)* | Not Available | Available *(custom)* | Not Available | Not Available | Partially Available | Not Available |
| **AI company research** | Available *(System 2A CDE)* | Partially Available | Available *(Claygent)* | Not Available | Not Available | Not Available | Not Available |
| **Decision-maker discovery** | Partially Available *(CDE web)* | Available | Available | Not Available | Not Available | Partially Available | Available |
| **Client Finder** | Available *(System 2A)* | Not Available | Partially Available | Not Available | Not Available | Not Available | Not Available |
| **AI email generation** | Available *(System 2B)* | Available | Available | Not Available | Not Available | Partially Available | Not Available |
| **CRM integrations** | Available *(HubSpot/Zoho/Webhook)* | Available | Available | Partially Available | Partially Available | Available | Available |
| **CSV/Excel exports** | Available *(CSV + 6-sheet xlsx)* | Available | Available | Available | Available | Available | Available |
| **API access** | Available *(168 routes)* | Available | Available | Available | Available | Available | Available |
| **Multi-tenant SaaS** | Partially Available *(Supabase pending live)* | Available | Available | Available | Available | Available | Available |

### 11.3 Competitive Positioning Summary
- **Dakini AI Strengths:** End-to-end **India-calibrated locality discovery + PIN/STD geo-proof + 6-stage cited CDE + approval-gated outreach + Razorpay/INR/GST billing** at lower entry cost than Clay/Apollo/Lusha.
- **Major Weaknesses:** No proprietary pre-verified global contact DB, no live SMTP mailbox verification or phone HLR ping, public HTML search fragility, only `1/13` active industries, and unverified live Supabase prod runtime.
- **Best Strategic Wedge:** Do **not** compete head-on with Apollo's US/EU enterprise database or Bright Data's proxy infra. Own **Indian regional SMB & agency B2B revenue intelligence** with INR/GST billing, verified locality targeting, and evidence-backed account dossiers.

---

## 12. Technical Readiness Assessment

| Area | Status | Evidence / Justification |
|---|---|---|
| **Architecture** | **Production Ready** | Clean modular separation: System 1, System 2A (`app/cde/`), System 2B (`app/email_outreach/`), SaaS layer |
| **Frontend** | **Partially Ready** | Zero-build static UI + React 19 CDE SPA built; interactive browser QA & mobile polish pending |
| **Backend** | **Production Ready** | `168` routes, Pydantic schemas, `GracefulCancellationMiddleware`, `RequestTimeoutMiddleware` |
| **Database** | **Partially Ready** | `supabase_schema.sql` (`29` unique tables, RLS) ready; live runtime still defaults to SQLite WAL (`USE_SUPABASE=false`) |
| **Authentication** | **Partially Ready** | Supabase GoTrue + local `scrypt` fallback tested offline; live Supabase project creds unset |
| **Security** | **Partially Ready** | Strong code controls (429/413/CORS/CSP/HSTS/HMAC/SSRF/audit chain); missing Redis RL, MFA, live WAF & CVE scan |
| **API Reliability** | **Needs Improvement** | Public HTML search has no SLA; retries use fixed/linear sleeps rather than jittered exponential backoff |
| **Scraping Pipeline** | **Partially Ready** | Works well for India Digital Marketing; `12/13` industries disabled; no live SMTP/HLR ping |
| **AI Integration** | **Production Ready** *(Gemini)* | Gemini REST + deterministic regex fallback thoroughly tested; OpenAI/Anthropic SDKs unpinned |
| **Monitoring & Logging** | **Partially Ready** | JSON stdout, PII redaction, rotating JSONL, Sentry & Prometheus wired; `SENTRY_DSN`/`METRICS_TOKEN` unset |
| **Deployment & CI/CD** | **Production Ready** *(config)* | `Dockerfile`, `docker-compose.yml`, `Procfile`, `render.yaml`, `.github/workflows/ci.yml` present; not yet run live on cloud |
| **Testing** | **Production Ready** *(offline)* | `156/156` pytest + `8/8` CRM E2E passed; no live staging smoke or load tests yet |
| **Scalability** | **Needs Improvement** | Single-node `ThreadPoolExecutor` + SQLite lock + in-memory rate limits break past ~20 concurrent heavy users |

---

## 13. Business & Commercial Readiness Assessment

| Area | Status | Evidence / Justification |
|---|---|---|
| **Target Market** | **Production Ready** | Clear niche: Indian B2B agencies, SMB sales teams, Tier-1/2/3 locality discovery |
| **Differentiation** | **Partially Ready** | Strong integrated workflow (Scrape → CDE → Outreach → GST); needs active vertical expansion (`1/13` → `13/13`) |
| **Pricing Configuration** | **Needs Improvement** | `PLAN_STARTER_*` and `PLAN_PRO_*` unset in `.env`; `PAYG_CREDIT_UNIT_PRICE=₹1.00` creates margin risk on Tavily CDE |
| **Unit Economics** | **Partially Ready** | Scraping margins healthy (`65–77%`); Tavily CDE credit pricing must be raised to protect `60%+` GM |
| **Subscriptions & Billing** | **Partially Ready** | Code complete (dunning, wallet, GST PDF invoices, cancel/downgrade); awaiting live Razorpay credentials & GSTIN |
| **Payment Confirmation** | **Not Verified** | Zero live Razorpay sandbox/production transactions completed yet |
| **Customer Onboarding** | **Partially Ready** | Auth/signup/pricing/usage/legal pages exist; lacks guided first-campaign wizard & live SMTP emails |
| **Competitive Readiness** | **Needs Improvement** | Must add official search API + email verification + more active industries to retain paying agencies |
| **Commercial Launch Readiness** | **Partially Ready** | Codebase passes offline L1 checks; blocked strictly by live secrets, staging test, GST/legal placeholders & pricing activation |

---

## 14. Risk & Bottleneck Analysis

| ID | Risk / Bottleneck | Likelihood | Impact | Severity | Mitigation |
|---|---|---|---|---|---|
| **R1** | **Public HTML search bans / DOM breakage** (Bing/Yahoo/DDG) | High | High | **Critical** | Add official Search API adapter (Tavily/Brave/SerpApi) with circuit breaker |
| **R2** | **Tavily-backed CDE margin erosion** (`5 cr` / `₹1.00` PAYG) | High | High | **Critical** | Re-price Tavily CDE to `10 cr/dossier` or raise PAYG floor to `₹1.98–₹2.20/cr` |
| **R3** | **SQLite WAL write contention & lost in-memory state** | High *(at scale)* | High | **High** | Complete runtime cutover to **Supabase PostgreSQL** + Redis for RL/locks |
| **R4** | **Unconfigured live prod secrets / `AUTH_COOKIE_SECURE=false`** | Certain *(pre-launch)* | Critical | **Critical** | Populate live env via secret manager; enforce `verify_l1_launch_gate.py` in CD |
| **R5** | **Legal / compliance gaps** (placeholder GSTIN, Grievance Officer, DPDP Act 2023) | Medium | High | **High** | Fill legal placeholders in `.env` + review Indian DPDP/IT Rules & scraping ToS |
| **R6** | **Cold-email deliverability & spam blacklisting** | Medium | High | **High** | Enforce SPF/DKIM/DMARC guidance, warmup caps, bounce webhooks & suppression |
| **R7** | **300s HTTP timeout on large multi-user scrapes** | High *(>20 users)* | Medium | **High** | Convert `/api/scrape` heavy runs to async queue + polling/SSE |
| **R8** | **Single-industry preset (`1/13` active)** limits TAM | Medium | Medium | **Medium** | Enable & calibrate top 5 B2B verticals (Real Estate, Healthcare, SaaS, EdTech, Logistics) |

---

## 15. Recommended 4-Phase Engineering & Commercial Roadmap

| Phase | Initiative | Current Problem | Proposed Solution | Business Value | Complexity | Priority | Dependencies |
|---|---|---|---|---|---|---|---|
| **Phase 1** *(Weeks 1–3)* | **Live Prod Cutover & Launch Gate** | Empty Supabase, Razorpay, SMTP, Sentry, GSTIN, pricing env vars | Provision Supabase Pro (`USE_SUPABASE=true`), Razorpay live/sandbox webhook, SMTP, Sentry, fill legal placeholders, set `AUTH_COOKIE_SECURE=true`, run `scripts/verify_l1_launch_gate.py` | Unblocks commercial revenue & 55-check L1 Launch Gate | Medium | **P0** | Vendor accounts & merchant KYC |
| **Phase 1** *(Weeks 1–3)* | **Margin-Safe Pricing & PAYG Fix** | `PAYG=₹1.00/cr` risks `33%` GM on Tavily CDE | Set `PLAN_STARTER/PRO` INR prices, raise PAYG to `₹1.98–₹2.20/cr` or charge `10 cr` for Tavily-backed CDE | Protects `55–75%+` gross margin from Day 1 | Low | **P0** | Founder sign-off |
| **Phase 2** *(Weeks 4–8)* | **Async Queue, Redis & Official Search API** | Single-node `ThreadPoolExecutor`, in-memory RL, HTML search fragility | Add Redis (RL + Celery/ARQ workers), Tavily/Brave/SerpApi primary adapter, jittered exponential backoff w/ `Retry-After` | Scales from `5` to `50–100` concurrent users with SLA stability | High | **P1** | Cloud Redis + Search API key |
| **Phase 2** *(Weeks 4–8)* | **Synthetic Load Testing & CVE CI** | Zero measured benchmarks or automated security scans | Benchmark mock-server pipelines (`10/50/100` users); add `pip-audit`/Trivy + staging smoke test to GitHub Actions | Proves true throughput before enterprise SLAs | Medium | **P1** | Staging environment |
| **Phase 3** *(Weeks 9–12)* | **Onboarding, Billing UX & Active Verticals** | Only `1/13` industries active; no guided onboarding | Enable top 5–8 Indian B2B industry presets, first-run wizard, plan-usage alerts, annual discount toggle | Increases activation, trial→paid conversion & TAM | Medium | **P1** | Phase 1 live billing |
| **Phase 4** *(Months 4–6)* | **Verification, Enrichment & Global Scale** | Regex-only email/phone checks; India-only formats; basic CRM | Add live SMTP/MX verification, optional HLR phone check, HubSpot/Zoho OAuth sync, global country formats, token-level cost caps | Positions against Apollo/Clay for mid-market & enterprise | High | **P2** | Partner APIs & paying cohort feedback |

---

## 16. Strategic Recommendations

1. **Launch Narrow & Profitable First (India Agencies + SMB Sales):** Lock initial GTM on Indian Digital Marketing & B2B agencies needing multi-locality `+91`/PIN-verified leads with Razorpay INR billing and GST PDF invoices — before spending to fight Apollo globally.
2. **Fix Unit Economics Before Turning On Payments:** Immediately guard Tavily-backed CDE credit consumption (`10 cr` or separate `research_credits` bucket) and raise `PAYG_CREDIT_UNIT_PRICE` above `₹1.98/cr`.
3. **Never Promise Unlimited Scraping:** Always enforce **credit-metered tiers**, explicit daily caps, and async job queues for runs `>50` leads.
4. **Add One SLA-Backed Search Provider Before Paid Scale:** Keep Bing/Yahoo/DDG as low-cost fallback, with an optional paid API toggle for `Professional`/`Enterprise` tiers to protect reliability without blowing up `Free` tier margins.
5. **Leverage System 2A + 2B Separation as a Governance Moat:** Enterprise buyers value that `app/cde/` contains zero auto-sending code and System 2B requires explicit approval + opt-out suppression — highlight this in sales collateral and security questionnaires.

---

## 17. References, Official Sources & Calculation Assumptions

### 17.1 Official Vendor & Competitor References (Checked `2026-12-23`)
*Note: Figures below reflect official indexed pricing pages verified on `2026-12-23`. Always confirm live enterprise quotes before contract signing.*

| Source | Canonical Official URL | What Was Verified |
|---|---|---|
| Google Gemini API Pricing | `https://ai.google.dev/gemini-api/docs/pricing` | Gemini 3.5 Flash-Lite: `$0.30/1M` input, `$2.50/1M` output (incl. thinking) |
| Razorpay India Pricing | `https://razorpay.com/pricing/` | Standard domestic `2% + 18% GST on fee = 2.36%` effective; ₹0 setup/AMC |
| Supabase Pricing | `https://supabase.com/pricing` | Pro `$25/mo` (8 GB DB, 100k MAUs, 250 GB egress, daily backups 7d) |
| Tavily API Pricing | `https://tavily.com/pricing` | Free 1,000 cr/mo; PAYG `$0.008/credit` (basic 1 cr, advanced 2 cr) |
| Apollo.io Pricing | `https://www.apollo.io/pricing` | Free, Basic `$49` ann (`$65` mo), Pro `$79` ann (`$99` mo) per seat |
| Clay Pricing | `https://www.clay.com/pricing` | Free, Flex `$50`, Launch `$185` (`$167` ann), Growth `$495` (`$446` ann) |
| Outscraper Pricing | `https://outscraper.com/pricing/` | Maps `$3/1k` (first 500 free) + Emails & Contacts `$3/1k` |
| Bright Data Web Scraper Pricing | `https://brightdata.com/pricing/web-scraper` | 5k free cr; Google Maps Scraper `$1.50/1k` records PAYG |
| Hunter.io Pricing | `https://hunter.io/pricing` | Free, Starter `$49` (`$34` ann), Growth `$149`, Scale `$299` pooled |
| Lusha Pricing | `https://www.lusha.com/pricing/` | Free, Starter `~$49.90`, Pro `~$69.90`, Premium `~$399.90` per seat |
| Dakini AI Reference Pricing | `https://dakini-ai.com/` | Voice-agent brand reference (`Mini ₹3.1`, `Standard ₹4.5`, `Apex ₹7.8`/min) verified `2026-12-22` |

### 17.2 Transparent Calculation Assumptions Summary

| Parameter | Value Used | Basis / Status |
|---|---|---|
| USD → INR Exchange Rate | **`₹86.00 / USD`** | Transparent modeling assumption (adjust if FX shifts) |
| Funnel Yield (`Y_final`) | **`32.5%`** (`0.72 × 0.78 × 0.85 × 0.68`) | Modeled estimate (not benchmarked live) |
| AI Extraction Share (`AI_SHARE`) | **`65%`** of candidate sites | Modeled estimate (remaining handled by regex/unreachable) |
| Avg Site Latency (`T_site`) | **`6.46s`** (`3×(1.8+0.05)+0.65×1.4`) | Derived from `app/config.py` constants + assumed HTTP/AI latency |
| Retry / Failure Buffer | **`+12%`** on Gemini token cost | Conservative operational buffer |
| API Price/Token Headroom | **`+15%`** on variable costs | Protection against prompt drift / token spikes |
| Blended Credit Mix | `55%` scrape, `25%` CDE, `10%` CF, `10%` email | Assumed typical multi-system SaaS customer usage |
| Fixed Infra Baseline | **`₹4,300/mo`** (Supabase Pro `₹2,150` + VPS `₹2,150`) | Excludes salaries, sales, marketing, support, legal, CA, taxes |
