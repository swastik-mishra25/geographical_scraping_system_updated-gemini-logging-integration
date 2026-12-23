# Dakini AI — Complete System Documentation (Geographical Scraping & SaaS Platform)

**Document Version:** `2.1` (Full Repository Audit + Phase 1–6 L1 Hardening + Technical & Business Analysis)  
**Verified Against Local Workspace:** `d:\geographical_scraping_system_updated-gemini-logging-integration\geographical_scraping_system_updated-gemini-logging-integration`  
**Reference GitHub Repository:** `https://github.com/swastik-mishra25/geographical_scraping_system_updated-gemini-logging-integration` *(Note: local workspace contains `.git` metadata and additional SaaS upgrades including Supabase Auth, `dakini-ai.com` pricing, quota enforcement, Phase 1–6 L1 security/billing/observability hardening, `168` FastAPI HTTP-method routes, and verified `156/156` offline pytest + `8/8` CRM live E2E test runs.)*  
**Companion Standalone Report:** [`DAKINI_AI_COMPLETE_TECHNICAL_BUSINESS_ANALYSIS.md`](./DAKINI_AI_COMPLETE_TECHNICAL_BUSINESS_ANALYSIS.md)  
**Unmodified Pre-Update Backup:** [`COMPLETE_SYSTEM_DOCUMENTATION_BACKUP.md`](./COMPLETE_SYSTEM_DOCUMENTATION_BACKUP.md)  
**Last Verified:** `2026-12-23`

---

## Table of Contents

1. [Section 1: Project Overview](#section-1-project-overview)
2. [Section 2: Technology Stack](#section-2-technology-stack)
3. [Section 3: Complete Project Architecture](#section-3-complete-project-architecture)
4. [Section 4: Frontend Architecture](#section-4-frontend-architecture)
5. [Section 5: Backend Architecture](#section-5-backend-architecture)
   - [5.3 System 1 — Geographical Lead Scraper Architecture](#53-system-1--geographical-lead-scraper-architecture)
   - [5.4 System 2 — Customer Discovery Engine (CDE) & AI Email Outreach Architecture](#54-system-2--customer-discovery-engine-cde--ai-email-outreach-architecture)
6. [Section 6: Data Sources and External Integrations](#section-6-data-sources-and-external-integrations)
7. [Section 7: Complete Data Processing Pipeline](#section-7-complete-data-processing-pipeline)
8. [Section 8: Lead Data Structure](#section-8-lead-data-structure)
9. [Section 9: Lead Scoring and Qualification](#section-9-lead-scoring-and-qualification)
10. [Section 10: Gemini AI Integration](#section-10-gemini-ai-integration)
11. [Section 11: Logging and Monitoring Architecture](#section-11-logging-and-monitoring-architecture)
12. [Section 12: API Documentation](#section-12-api-documentation)
13. [Section 13: Database and Data Storage](#section-13-database-and-data-storage)
14. [Section 14: Error Handling and Reliability](#section-14-error-handling-and-reliability)
15. [Section 15: Security and Configuration](#section-15-security-and-configuration)
16. [Section 16: Installation and Local Setup](#section-16-installation-and-local-setup)
17. [Section 17: Execution Workflow](#section-17-execution-workflow)
18. [Section 18: Deployment Architecture](#section-18-deployment-architecture)
19. [Section 19: Testing and Validation](#section-19-testing-and-validation)
20. [Section 20: Limitations and Future Improvements](#section-20-limitations-and-future-improvements)
21. [Section 21: Glossary and Technical Terminology](#section-21-glossary-and-technical-terminology)
22. [Section 22: Post-v2.0 Implementation Delta & Production Hardening Update](#section-22-post-v20-implementation-delta--production-hardening-update)
23. [Section 23: Complete End-to-End User Workflow & Sequence Flow](#section-23-complete-end-to-end-user-workflow--sequence-flow)
24. [Section 24: Key Users, Customer Segments & Use Cases](#section-24-key-users-customer-segments--use-cases)
25. [Section 25: Complete Third-Party API & Integration Inventory](#section-25-complete-third-party-api--integration-inventory)
26. [Section 26: Login, User Access Control & Security Assessment](#section-26-login-user-access-control--security-assessment)
27. [Section 27: API Layer Validation & Data Validation Deep Dive](#section-27-api-layer-validation--data-validation-deep-dive)
28. [Section 28: Theoretical Load Capacity, Throughput & Scalability Model](#section-28-theoretical-load-capacity-throughput--scalability-model)
29. [Section 29: Pricing Architecture & Data Acquisition Costs (FinOps)](#section-29-pricing-architecture--data-acquisition-costs-finops)
30. [Section 30: Profit Margin Analysis & Proposed INR Subscription Plans](#section-30-profit-margin-analysis--proposed-inr-subscription-plans)
31. [Section 31: Competitor Analysis & Feature Comparison](#section-31-competitor-analysis--feature-comparison)
32. [Section 32: Technical & Business Readiness Assessment](#section-32-technical--business-readiness-assessment)
33. [Section 33: Risk Assessment & 4-Phase Engineering Roadmap](#section-33-risk-assessment--4-phase-engineering-roadmap)
34. [Section 34: Strategic Recommendations, References & Calculation Assumptions](#section-34-strategic-recommendations-references--calculation-assumptions)

---

## Section 1: Project Overview

### 1.1 System Definition
The **Dakini AI Geographical Scraping System** is a multi-tenant, FastAPI-based B2B revenue intelligence and SaaS platform that discovers local commercial businesses by city, state, locality, and industry vertical, safely crawls their official public websites, extracts and validates verified contact attributes (using Google Gemini REST API with deterministic regex fallback), deduplicates and scores every record on calibrated 0–100 rubrics, runs optional 6-stage LangGraph account research (**Customer Discovery Engine / CDE**), drafts evidence-grounded personalized outreach emails, and enforces user authentication, subscription plans, and atomic usage quotas.

### 1.2 Problem Statement
Sales and business-development teams targeting regional B2B markets (e.g., Digital Marketing agencies across Indian metros such as Bhubaneswar, Mumbai, Bengaluru, Delhi, Hyderabad, Pune, Kolkata, and Chennai) face four recurring issues:
1. Manual discovery across search engines and directories yields noisy aggregators, social profiles, and stale/duplicate entries.
2. Unverified phone numbers, guessed emails, and cross-city mentions create high bounce rates and wasted outreach effort.
3. Lead generation, deep account research, and outbound email workflows live in disconnected tools without shared evidence provenance.
4. Commercializing scraping workflows requires strict multi-tenant data isolation, authentication, configurable plan quotas, and reliable credit accounting.

### 1.3 Proposed Solution & Primary Objectives
A unified single-backend **2-System SaaS Platform** backed by **Supabase (PostgreSQL + GoTrue Auth)** as its primary and ultimate database:
- **System 1 — Geographical Lead Discovery & CRM (`/`):** Automated query generation, public-web search harvesting, SSRF-safe website crawling, PIN/STD geographic verification, AI/regex extraction, O(1) indexed deduplication, 100-point lead scoring, CSV/6-sheet Excel exports, and CRM/webhook batch streaming.
- **System 2 — Customer Discovery Engine (CDE) & AI Personalized Email Outreach (`/cde` + `/?section=outreach`):**
  - **2A · CDE Research Pipeline & Client Finder (`app/cde/`):** 6-stage LangGraph research workflow producing cited Executive Summaries, decision-maker lists, conflict detection, ICP fit scoring, Unified Priority ranking, and downstream **Client Finder** portfolio discovery *(strict isolation: zero email-sending code inside `app/cde/`)*.
  - **2B · AI Personalized Email Outreach (`app/email_outreach/`):** Associated downstream outreach module inside System 2 consuming CDE dossiers, tiers, decision-makers, and conflict flags — multi-gate eligibility checks, grounded draft generation (Gemini or deterministic template), manual review/approval default, permanent opt-out suppression, follow-up scheduling, and crash-safe SMTP dispatch.
- **SaaS Platform Layer (Shared Infrastructure):** Supabase Auth (GoTrue REST API) with passwordless shadow profiles, `dakini-ai.com` reference pricing (INR `₹`, Razorpay policies), atomic reserve/settle/refund quota & credit ledger, pricing/account UIs, and centralized secret-redacted JSONL execution logging.

### 1.4 Target Users & Use Cases
- B2B sales and growth teams building verified metro-level prospect lists.
- Marketing/lead-gen agencies running multi-locality discovery campaigns with CRM webhook sync.
- Business development analysts qualifying high-value accounts with evidence-backed CDE dossiers.
- SaaS operators offering tiered, quota-enforced geographical scraping and research capabilities.

### 1.5 Scope & High-Level Limitations
- Active industry configuration (`app/config.py`) marks **1 of 13** industries (`Digital Marketing`) as `status="active"` by default; the remaining 12 (`Real Estate`, `Healthcare`, etc.) exist in configuration as `disabled` metadata.
- Phone and PIN/STD validation rules are calibrated specifically for **Indian formats** (`+91`, 6-digit PIN prefixes, STD codes).
- Several external sources cited in legacy `.env.example` / `README.md` (Overpass, Overture Maps, SearXNG, Wikidata, MCA CSV, AllThePlaces, Wayback, Common Crawl, SerpApi) are **not actively called** in `app/` code (detailed in [Section 6](#section-6-data-sources-and-external-integrations)).
- Real email sending, Supabase Auth runtime calls, and Razorpay checkout activation require operator credentials in `.env`.

---

## Section 2: Technology Stack

Only technologies **verified directly in `requirements.txt`, `frontend/package.json`, `searxng/docker-compose.yml`, and `app/` imports** are listed below.

| Category | Technology / Library | Version / Spec (`manifest`) | Actual Purpose in This Repository |
|---|---|---|---|
| **Backend Language** | Python | 3.12+ (tested on `3.14.5`) | Core API, crawler, AI adapters, auth, quota ledger, tests |
| **Web Framework** | FastAPI | `0.119.0` | REST API routing (152 routes), OpenAPI Swagger (`/docs`), static HTML serving |
| **ASGI Server** | Uvicorn (`standard`) | `0.38.0` | Runs `app.main:app` via `run.py` with optional auto-reload |
| **Schema Validation** | Pydantic / `pydantic-settings` | `2.12.5` / `>=2.0.0` | Request/response schemas (`app/models.py`), CDE settings (`app/cde/config.py`) |
| **Env Management** | `python-dotenv` | `1.2.1` | Loads `.env` at import and hot-reloads via `app/services/env_config.py` |
| **HTTP Clients** | `requests` / `httpx` | `2.32.5` / `>=0.27.0` | `requests` for crawling, public search, Gemini extraction, Supabase PostgREST, CRM; `httpx` for Supabase Auth, CDE Gemini/Tavily, and `TestClient` |
| **HTML Parsing** | `beautifulsoup4` | `4.14.2` | Parsing crawled pages, Schema.org JSON-LD, search result HTML |
| **Data / Export** | `pandas` / stdlib `csv` / `openpyxl`* | `2.3.3` | DataFrames & CSV/Excel export (`export_db_to_excel.py`, `app/services/exporter.py`) |
| **AI Orchestration** | `langgraph` / `langchain-core` | `>=0.2.0` / `>=0.3.0` | 6-stage sequential stateful CDE workflow (`app/cde/supervisor.py`) |
| **Databases** | **Supabase (PostgreSQL)** + SQLAlchemy + SQLite 3 (WAL local fallback) | `supabase_schema.sql` / `>=2.0.0` / stdlib | **Primary & ultimate database platform:** Supabase PostgreSQL (29 tables, RLS, PostgREST sync via `app/services/supabase_client.py`). Local embedded SQLite (`data/dakini_discovery.db`) serves as the runtime cache/fallback when `USE_SUPABASE=false` or credentials are unconfigured. |
| **Unused Manifest Pkg** | `duckdb` | `>=1.1.0` | Listed in `requirements.txt` for legacy Overture Maps reference; **not imported in `app/`** |
| **Authentication** | Supabase Auth (GoTrue REST) / stdlib `hashlib.scrypt` | Built-in `httpx` / stdlib | Primary `AUTH_PROVIDER=supabase` JWT validation + shadow profiles; optional `AUTH_PROVIDER=local` offline `scrypt` fallback |
| **AI / LLM Providers** | Google Gemini REST API (+ optional Anthropic / OpenAI adapters) | REST `v1beta` (`x-goog-api-key`) | Scraper structured extraction, CDE research synthesis, Email personalization (`anthropic` and `openai` SDKs are **not** in `requirements.txt`) |
| **Logging** | Python stdlib `logging` + `RotatingFileHandler` + `ContextVar` + `deque` | stdlib | Console logs, rotating JSONL file (`data/logs/dakini_execution.jsonl`), 500-entry ring buffer, `X-Request-ID` tracing, secret redaction |
| **Dashboard Frontend** | Vanilla HTML5, CSS3, ES6 JavaScript | Zero build step | Scraper Dashboard (`/`), Email Outreach, `.env` Modal, Auth UI, Pricing, Account Console, API Docs (`app/static/`) |
| **CDE Frontend** | React `19.1`, TypeScript `~5.8.3`, Vite `6.3.5`, Tailwind CSS v4, `lucide-react`, `react-markdown`, `remark-gfm` | `frontend/package.json` | Single-page Workbench served at `/cde` from prebuilt `frontend/dist/` |
| **Testing** | `pytest` (`>=8.0.0`) & stdlib `unittest` + `httpx.MockTransport` | `tests/` | Unit, integration, concurrency, auth, quota, and loopback SMTP tests |
| **Optional Container** | Docker Compose (`searxng/searxng`, `valkey/valkey:9-alpine`) | `searxng/docker-compose.yml` | Legacy optional local SearXNG config (**not** currently called by Python code) |

---

## Section 3: Complete Project Architecture

### 3.1 Overall System Architecture Diagram

```mermaid
flowchart TB
    subgraph Client["Presentation Layer"]
        STATIC["Static HTML/CSS/JS UI<br/>(app/static/*: /, /login, /pricing,<br/>/usage, /subscription, /profile, /api-docs)"]
        REACT["React 19 CDE SPA<br/>(frontend/src -> frontend/dist: /cde)"]
    end

    subgraph Edge["FastAPI Gateway & Middleware (app/main.py)"]
        MW["ExecutionLoggingMiddleware (X-Request-ID)<br/>GracefulCancellationMiddleware"]
        AUTHAPI["Auth Router (/api/auth/*)<br/>app/auth_api.py"]
        SAASAPI["SaaS Router (/api/plans, /subscription,<br/>/usage, /admin/*) app/saas_api.py"]
        COREAPI["Scraper / Data / Export / CRM /<br/>Settings / Logs Endpoints"]
        CDEAPI["CDE Router (/api/cde/*)<br/>app/cde/api.py"]
        EMAILAPI["Email Router (/api/email/*)<br/>app/email_outreach/api.py"]
    end

    subgraph Services["Business Logic & Service Layers"]
        SBAUTH["Supabase Auth Adapter<br/>(app/services/supabase_auth.py)<br/>+ Local scrypt (app/services/auth.py)"]
        QUOTA["Plans, Usage Ledger & Payment<br/>(plans.py, usage.py, payment.py)"]
        ORCH["Orchestrator & Autonomous Worker<br/>(orchestrator.py, autonomous_worker.py)"]
        PIPE["Discovery, Safe Crawl, Extract,<br/>Classify, Verify, Validate, Dedupe, Score"]
        CDEENG["6-Stage LangGraph CDE Engine<br/>(app/cde/supervisor.py + agents/*)<br/>+ Client Finder"]
        MAIL["Email Eligibility, Generator,<br/>Queue & SMTP Worker"]
        ENV["Live .env Config Manager<br/>(app/services/env_config.py)"]
        LOG["Structured JSONL Logging<br/>& Redaction (app/logging_config.py)"]
    end

    subgraph Data["Persistence & Files"]
        SQLITE[("Supabase PostgreSQL<br/>(Primary & Ultimate DB · 29 Tables)<br/>+ Local SQLite WAL Fallback")]
        JSONL["Rotating Log File<br/>data/logs/dakini_execution.jsonl<br/>+ 500-Entry Ring Buffer"]
        EXPORTS["Per-User Exports<br/>data/exports/user_id/*.csv|xlsx"]
        CORPUS["Local Evidence Corpus<br/>data/evidence/sarvam/*"]
    end

    subgraph External["External Services"]
        SB["Supabase Auth GoTrue<br/>(/auth/v1/*) & PostgREST (/rest/v1/*)"]
        WEB["Bing HTML · Yahoo India ·<br/>DuckDuckGo HTML/Lite · Target Websites"]
        GEM["Google Gemini REST API<br/>(v1beta generateContent)"]
        TAV["Optional Tavily / Anthropic / OpenAI"]
        CRM["Customer CRM / Webhook Endpoints"]
        SMTP["SMTP Relay (STARTTLS/SSL)"]
        PAY["Razorpay / Stripe Webhooks"]
    end

    STATIC --> MW
    REACT --> MW
    MW --> AUTHAPI & SAASAPI & COREAPI & CDEAPI & EMAILAPI
    AUTHAPI --> SBAUTH
    SAASAPI --> QUOTA
    COREAPI --> ORCH & ENV & LOG
    COREAPI --> QUOTA
    CDEAPI --> CDEENG & QUOTA
    EMAILAPI --> MAIL & QUOTA

    ORCH --> PIPE
    PIPE --> WEB & GEM
    CDEENG --> CORPUS & WEB & GEM & TAV
    MAIL --> GEM & SMTP
    SBAUTH --> SB
    QUOTA --> PAY
    COREAPI --> CRM

    SBAUTH & QUOTA & ORCH & CDEENG & MAIL --> SQLITE
    COREAPI --> EXPORTS
    MW & PIPE & CDEENG & MAIL & SBAUTH --> LOG
    LOG --> JSONL
```

### 3.2 Major Component Responsibilities
- **Gateway & Middleware (`app/main.py`):** Mounts all routers, initializes SQLite on startup, manages lifespan recovery and background `EmailOutreachWorker`, attaches `X-Request-ID`, logs HTTP timing/errors, and serves HTML pages + `frontend/dist/`.
- **Authentication Layer (`app/auth_api.py`, `app/services/supabase_auth.py`, `app/services/auth.py`):** Enforces session verification via Bearer token or `HttpOnly` cookie, CSRF Origin/Referer checks, admin/API-key checks (`require_admin_or_api_key`), and mirrors Supabase users into passwordless SQLite shadow rows.
- **SaaS Quota Layer (`app/saas_api.py`, `app/services/plans.py`, `app/services/usage.py`, `app/services/payment.py`):** Holds centralized plan quotas, `dakini-ai.com` reference pricing, HMAC-verified webhook activation, and atomic `BEGIN IMMEDIATE` credit reserve/settle/refund transactions.
- **Data Collection & Processing (`app/services/*`):** Orchestrates query generation, public-web URL discovery, SSRF-safe crawling, Gemini/regex extraction, industry classification, PIN/STD location verification, contact validation, indexed deduplication, 100-point scoring, persistence, and CSV/Excel/CRM export.
- **System 2 — CDE & Associated Email Outreach (`app/cde/*` + `app/email_outreach/*`):** Combines the isolated LangGraph research workflow (zero outbound email code inside `app/cde/`) producing audited dossiers, conflict caps, Unified Priority scores, and Client Finder records with the associated downstream email outreach module (eligibility filtering, grounded draft synthesis, manual approval, suppression registry, follow-up scheduling, and crash-safe SMTP worker).
- **Logging & Live Config (`app/logging_config.py`, `app/services/env_config.py`):** Cross-cutting observability with secret redaction and hot-reloadable allowlisted `.env` updates.

---

## Section 4: Frontend Architecture

The repository implements **two co-located frontends** sharing the same FastAPI origin and `HttpOnly` session cookies (`credentials: "same-origin"`).

### 4.1 Directory Structure
```text
app/static/                       # Vanilla HTML5/CSS3/ES6 JS (no build step)
├── index.html                    # Main Dashboard: Scraper + Email Outreach + .env Modal + Quota Strip
├── styles.css                    # Design system (white/black/light-violet palette, responsive grids)
├── auth_client.js                # Shared fetch wrapper, global 401 redirect, header nav & quota strip sync
├── app.js                        # Scraper form, presets, campaign polling, tables, CRM & CDE handoff
├── email_outreach.js             # 4-step Email Outreach workspace controller
├── env_settings.js               # Live .env configuration & Gemini test modal controller
├── auth.html & auth.js           # Unified /login, /signup, /register, /forgot-password, /reset-password, /verify-email
├── pricing.html & pricing.js     # /pricing: verbatim dakini-ai.com cards, policies, quota table, Enterprise modal
├── account.html & account.js     # Unified /usage, /subscription, and /profile console
└── api_docs.html                 # Public /api-docs viewer fetching /api/plans & /api/docs/api-limits.md

frontend/                         # React 19 + TypeScript + Vite 6 + Tailwind v4 SPA (/cde)
├── index.html
├── vite.config.ts
├── package.json
└── src/
    ├── main.tsx                  # React DOM root mount
    ├── index.css                 # Tailwind v4 styles
    ├── types.ts                  # TypeScript API contracts
    ├── api.ts                    # Typed /api/cde fetch client with 401 redirect & structured error parsing
    ├── App.tsx                   # Top navbar (Pricing/Usage/Profile links), run list, tab switcher
    └── components/
        ├── NewRunPanel.tsx       # Launch CDE run from scraped company or custom URL
        ├── PipelineStepper.tsx   # Visual 6-stage progress indicator
        ├── ReportOverviewTab.tsx # Cited executive summary & CRM sync action
        ├── QualificationTab.tsx  # 6-criterion ICP rubric breakdown & tier badge
        ├── DecisionMakersTab.tsx # Extracted leadership profiles & evidence
        ├── ClientDiscoveryPanel.tsx # Client Finder scan, list, enrich & CSV export
        ├── ClaimsEvidenceTab.tsx # Auditable FACT/INFERENCE claims & raw docs
        ├── TraceStagesTab.tsx    # Stage retry trace & event log
        └── StatusBadge.tsx       # Run/tier status pill component
```

### 4.2 Frontend-Backend Communication Flow

```mermaid
sequenceDiagram
    participant Browser as Browser (JS / React SPA)
    participant AuthCli as auth_client.js / api.ts
    participant API as FastAPI Backend
    participant Auth as Supabase Auth / Local

    Browser->>AuthCli: Page Load (/, /cde, /usage, /profile)
    AuthCli->>API: GET /api/auth/me (credentials: same-origin)
    API->>Auth: Validate dakini_session JWT
    alt 401 Unauthorized
        API-->>AuthCli: HTTP 401
        AuthCli-->>Browser: window.location.replace("/login?next=...")
    else 200 OK
        API-->>AuthCli: {user, subscription, usage, warnings}
        AuthCli-->>Browser: Render Header Badges + Quota Strip
    end
    Browser->>API: POST /api/scrape (or /api/cde/runs, /api/email/*)
    alt 403 / 429 Quota or Feature Gate
        API-->>Browser: {detail: {code, message, upgrade_url: "/pricing"}}
        Browser-->>Browser: Error Banner + "Upgrade Plan →" Link
    else 200 OK
        API-->>Browser: JSON payload (leads / run / status)
        Browser-->>Browser: Update Counters, Table & Refresh Quota Strip
    end
```

### 4.3 Main User Interface Controls & State (`app/static/index.html`, `app/static/app.js`)
- **Search Form (`#scrapeForm`):** Target City (`#city`), State (`#state`), Industry Vertical (`#category`), Target Lead Limit (`#limit`, `min="1" max="10000"`), optional Webhook URL (`#webhookUrl`), Batch Size `N` (`#batchSize`).
- **Quick-Pick Presets:** 8 metros (`Bhubaneswar`, `Mumbai`, `Bengaluru`, `Delhi`, `Hyderabad`, `Pune`, `Kolkata`, `Chennai`) and 7 verticals (`Digital Marketing`, `Real Estate`, `Healthcare`, `Software Development`, `IT Services`, `Business Services`, `Travel`).
- **Filters & Orchestration Toggles:** Phone-verified priority (`#phoneRequired`), Multi-locality deep campaign (`#multiLocalityCampaign`), Auto-CDE Top-N (`#runCdeTopN`, `#runCdeTopNCount`), Auto-redirect to `/cde` (`#autoRedirectCde`).
- **Scope Switcher:** `Desired Location View` (`scopeMode = "location"`) vs `All Metros Aggregate` (`scopeMode = "all"`).
- **Results Tabs & Search:** `Phone Leads`, `Qualified Leads`, `All Discovery`, live client-side filtering (`#tableSearchInput`), CSV/Excel export links, and row-level actions (`Deep Discovery` → `/api/cde/runs`, `Email Outreach`).
- **Campaign Progress Panel:** Polls `GET /api/campaign/status` every `1000 ms`, refreshing DB counters every 3rd poll and offering `Stop Campaign` (`POST /api/campaign/stop`).
- **Loading / Error States:** Inline status banners (`.status-banner`, `.error`, `.success`), structured parsing of `{detail: {message}}` on 403/429 responses with clickable `Upgrade Plan →` link to `/pricing`.
- **State Management:** Plain module-level caches in `app.js` (`cachedPhoneLeads`, `cachedQualifiedLeads`, `cachedDiscoveryData`, `cdeRunsByCompanyId`, `cdeRunsByDomain`); React `useState` / `useCallback` hooks in `frontend/src/App.tsx`.
- **Auth Handling (`auth.js`):** Supports `/login`, `/signup`, `/register`, `/forgot-password`, `/reset-password`, `/verify-email`, including Supabase URL hash fragment tokens (`#access_token=...` and `?token_hash=...`), plus setup banner if `AUTH_PROVIDER=supabase` without configured credentials.

---

## Section 5: Backend Architecture

### 5.1 Application Entrypoint & Startup (`run.py`, `app/main.py`)
1. `run.py` parses `--port`, `--host`, `--kill`, and `--no-reload`, checks port availability, initializes SQLite (`init_db()`, `reset_city_scrape_state()`), and starts `uvicorn.run("app.main:app", ...)`.
2. `app/main.py` calls `configure_execution_logging()`, registers the `lifespan` handler (recovers stale in-flight email messages and starts `EmailOutreachWorker` daemon thread), attaches `ExecutionLoggingMiddleware` and `GracefulCancellationMiddleware`, wires Stage 1/2 hooks (`set_on_user_created_hook`, `set_account_summary_builder`), and mounts:
   - `/api/auth` → `build_auth_router()` (`app/auth_api.py`)
   - `/api` → `build_saas_router()` (`app/saas_api.py`)
   - `/api/cde` → `build_cde_router(get_cde_engine(), require_auth=True)` (`app/cde/api.py`)
   - `/api/email` → `build_email_router(get_email_service(), require_user_auth=True)` (`app/email_outreach/api.py`)
   - `/static` → `StaticFiles(directory=STATIC_DIR)` and `/cde/assets` → `StaticFiles(directory=CDE_FRONTEND_DIST / "assets")`.

### 5.2 Key Service Modules (`app/`)

| Module Path | Key Classes / Functions | Responsibility |
|---|---|---|
| `app/config.py` | `BASE_DIR`, `DATA_DIR`, `DATABASE_PATH`, `INDUSTRY_CONFIG`, `get_industry_config()` | Env defaults, paths, 13-industry keyword/service matrix |
| `app/models.py` | `ScrapeRequest`, `Lead`, `ScrapeResponse`, `CampaignStartRequest`, `CampaignStatusResponse`, `CRM*`, `Webhook*` | Pydantic v2 API contracts |
| `app/services/query_generator.py` | `generate_discovery_queries()` | Generates targeted industry + city/locality search queries |
| `app/services/public_web_discovery.py` | `PublicWebDiscoveryGateway`, `discover_from_bing_html`, `discover_from_yahoo_india`, `discover_from_duckduckgo_html`, `discover_from_duckduckgo_lite` | **Active** public-web URL discovery + domain noise filtering |
| `app/services/discovery.py` | `get_city_bounds()` | **Legacy** Nominatim geocoding helper (not invoked by `orchestrator.py`) |
| `app/services/url_frontier.py` | `UrlFrontier` | Priority URL queue per run |
| `app/services/crawl_policy.py` | `is_safe_public_url()`, `PRIVATE_NETWORKS`, `CAPTCHA_SIGNATURES` | SSRF blocking, extension filter, `robots.txt` cache, politeness delay |
| `app/services/crawler.py` | `crawl_website()` | Crawls homepage, contact, about pages (`max_pages=3`, `depth=1`) |
| `app/services/extraction.py` | `extract_business_data()`, `_extract_with_ai()`, `_build_ai_prompt()` | Gemini REST extraction + Schema.org/regex fallback |
| `app/services/industry_classifier.py` | `classify_industry()`, `SUBCATEGORY_MATCHERS` | Maps leads into subcategories (e.g., SEO, PPC, SMM) |
| `app/services/location_verifier.py` | `verify_location()`, `CITY_PIN_PREFIXES`, `CITY_STD_CODES` | HQ/branch/service-area grounding via PIN, STD, and address indicators |
| `app/services/validation.py` | `validate_lead()`, `INDIAN_PHONE_RE`, `EMAIL_FORMAT_RE` | Syntax validation & `verification_status` (`verified`/`partial`/`unverified`) |
| `app/services/dedupe.py` | `IndexedDeduplicator`, `merge_record()`, `deduplicate()` | O(1) hash-indexed merge by CIN → domain → 10-digit phone → `(name, city)` → distinctive name |
| `app/services/scoring.py` | `score_lead()` | Calibrated 100-pt 4-pillar lead quality scorer |
| `app/services/orchestrator.py` | `execute_autonomous_run()`, `execute_multi_locality_campaign()` | End-to-end single-city and multi-locality campaign execution |
| `app/services/pipeline.py` | `run_pipeline()` | Backward-compatible wrapper calling `execute_autonomous_run()` |
| `app/services/autonomous_worker.py` | `AutonomousScraperEngine` | Background campaign thread manager + cancellation + telemetry |
| `app/services/persistence.py` | `init_db()`, `save_companies_batch()`, `create_research_run()`, CRM/ICP/client CRUD | Local SQLite WAL cache/fallback store (`threading.RLock()`) mirroring the primary Supabase schema |
| `app/services/exporter.py` | `export_csv()`, `export_discovery_csv()`, `export_excel()` | Per-user CSV and workbook exports |
| `app/services/crm_service.py` | CRM formatting & POST dispatch (`webhook`, `hubspot`, `zoho`, `generic_rest`) | Destination management, ping test, retry dispatch, audit logs |
| `app/services/webhook_batch_pipeline.py` | `WebhookBatchCollector`, `process_items_through_batch_pipeline()` | Deduplicated streaming batch delivery of size `N` |
| `app/services/supabase_auth.py` | `supabase_signup()`, `supabase_login()`, `supabase_get_user_from_token()`, `sync_supabase_user_shadow()` | Supabase GoTrue REST integration |
| `app/services/auth.py` | `register_user()`, `authenticate_user()`, `check_and_increment_rate_limit()` | Local `scrypt` fallback, rate limits, profile/history helpers |
| `app/services/plans.py` | `REFERENCE_PRICING`, `CREDIT_COSTS`, `list_plans()`, `update_plan_config()` | Single source of truth for plans, `dakini-ai.com` pricing & quotas |
| `app/services/usage.py` | `reserve_job_quota()`, `settle_job_quota()`, `apply_verified_payment_activation()`, `get_usage_summary()` | Atomic credit ledger, RPM, concurrency, resets, warnings |
| `app/services/payment.py` | `PaymentProvider`, `UnconfiguredPaymentProvider`, `HmacWebhookPaymentProvider` | Extensible webhook-verified payment abstraction |
| `app/services/env_config.py` | `ENV_FIELDS`, `get_env_config_status()`, `update_env_config()`, `reload_runtime_environment()`, `test_gemini_connection()` | Masked `.env` UI management & zero-restart hot reload |
| `app/services/supabase_client.py` | `SupabaseClient` | PostgREST client for Supabase PostgreSQL primary/target DB (`USE_SUPABASE=false` locally until credentials are set) |
| `app/worker.py` | CLI worker (`--once`, `--run`) | Standalone batch runner outside HTTP server |

*(Note: `app/services/pipeline.py` simply delegates directly to `app/services/orchestrator.py:execute_autonomous_run()` — there is only one active scraping pipeline.)*

### 5.3 System 1 — Geographical Lead Scraper Architecture

The Geographical Lead Scraper (`app/services/`) runs both on-demand requests (`POST /api/scrape`) and background multi-locality campaigns (`POST /api/campaign/start` via `AutonomousScraperEngine`).

```mermaid
flowchart TD
    REQ["API / Worker Trigger<br/>POST /api/scrape · /api/campaign/start<br/>AutonomousScraperEngine (autonomous_worker.py)"] --> QG["Query Generation<br/>generate_discovery_queries()<br/>(query_generator.py)"]
    QG --> GW["PublicWebDiscoveryGateway<br/>(public_web_discovery.py)<br/>Bing HTML · Yahoo India · DDG HTML/Lite<br/>+ harvest_listicle_domains + curated seeds"]
    GW --> UF["Priority URL Queue<br/>UrlFrontier (url_frontier.py)<br/>+ research_runs / crawl_frontier"]
    UF --> POOL["Parallel Worker Pool (ThreadPoolExecutor)<br/>max_workers <= CRAWLER_MAX_CONCURRENCY (24)"]

    subgraph Worker["Per-Candidate Processing Pipeline"]
        direction TB
        POL["crawl_policy.py<br/>is_safe_public_url() · SSRF block<br/>robots.txt · anti-bot · politeness delay"] --> CRL["crawl_website() (crawler.py)<br/>Homepage / Contact / About (max 3 pages, depth 1)"]
        CRL --> EXT["extract_business_data() (extraction.py)<br/>Gemini REST API + Regex/JSON-LD Fallback"]
        EXT --> CLS["classify_industry() (industry_classifier.py)"]
        CLS --> LOC["verify_location() (location_verifier.py)<br/>PIN / STD / HQ / Branch / Service Area"]
        LOC --> VAL["validate_lead() (validation.py)<br/>INDIAN_PHONE_RE · EMAIL_FORMAT_RE"]
        VAL --> SCR["score_lead() (scoring.py)<br/>Reachability 35 + Geo 25 + Industry 20 + Authority 20"]
    end

    POOL --> Worker
    Worker --> CHK["Incremental Checkpointing<br/>save_companies_batch() (persistence.py)"]
    CHK --> DED["IndexedDeduplicator (dedupe.py)<br/>CIN -> Domain -> 10-Digit Phone -> Name+City -> Name"]
    DED --> OUT["Outputs & Downstream Handoffs"]
    OUT --> EXP["CSV / Excel Export<br/>(exporter.py -> data/exports/user_id/)"]
    OUT --> CRM["CRM / Webhook Batch Stream<br/>(crm_service.py · webhook_batch_pipeline.py)"]
    OUT --> CDEH["Optional Auto-CDE Top-N<br/>(run_cde_top_n -> app/cde/supervisor.py)"]
    OUT --> MAILH["Eligible Lead Feed<br/>(companies + company_evidence -> Email Outreach)"]
```

- **Orchestration & Background Campaigns:** `execute_autonomous_run()` handles single-city runs; `execute_multi_locality_campaign()` shards large targets (`limit > 100` or `multi_locality=True`) across commercial hubs inside `AutonomousScraperEngine` (also managing periodic background sweeps with `DEFAULT_AUTONOMOUS_TARGETS`).
- **Safety & Politeness:** `crawl_policy.py` enforces private/loopback/metadata IP SSRF blocks, `robots.txt` checks, anti-bot/CAPTCHA detection, and per-domain politeness delays before `crawler.py` fetches up to 3 pages at depth 1.
- **Persistence & Streaming Delivery:** Leads and provenance snippets persist incrementally to `companies`, `company_evidence`, `discovered_urls`, `crawl_frontier`, `research_runs`, and `research_checkpoints` in SQLite WAL (`threading.RLock()`). `WebhookBatchCollector` (`webhook_batch_pipeline.py`) streams deduplicated batches of size `N`.
- **SaaS Integration:** Quota reservation/settlement (`reserve_job_quota` / `settle_job_quota`) wraps execution so unused credits are refunded if fewer leads are delivered or a run fails.

### 5.4 System 2 — Customer Discovery Engine (CDE) & AI Email Outreach Architecture

System 2 unifies deep account intelligence (**2A: `app/cde/`**) and associated personalized outreach (**2B: `app/email_outreach/`**). Email outreach consumes CDE outputs (tiers, evidence-backed decision-makers, opportunities, and conflict flags) and reuses `app/cde/llm.py`, while `app/cde/` itself contains **zero email-sending code** (enforced by `tests/cde/test_agents_unit.py::test_no_outreach_code_exists_in_package`).

#### 5.4.1 Part 2A — CDE LangGraph State-Machine & Orchestration (`app/cde/supervisor.py`)

```mermaid
flowchart TD
    START_CALL["Engine.start()<br/>POST /api/cde/runs · /batch · Auto-CDE"] --> ICP["resolve_icp_profile() +<br/>compute_icp_hash() (icp.py)"]
    ICP --> DEDUP{"!force_refresh &<br/>find_latest_run(<br/>company_id, website,<br/>icp_hash, tenant_id)?"}
    DEDUP -->|Hit| REUSE["Return Cached Run<br/>_deduplicated = True (0 credits)"]
    DEDUP -->|Miss| MODE{"async_mode?"}
    MODE -->|Yes| BG["Emit RUN_QUEUED -> _executor<br/>ThreadPoolExecutor(max_workers=2)<br/>_run_background(run_id)"]
    MODE -->|No| SEM["Acquire _rate_sem (Semaphore(2))<br/>_run_graph(wf)"]
    BG --> SEM

    subgraph LG["LangGraph StateGraph (GraphState.wf)"]
        direction TB
        S0(("START")) --> SUP["n_supervisor(state)<br/>Load EvidenceStore (once)<br/>Log CDE_RUN_STARTED<br/>_advance() / _decide() / save()"]
        SUP -->|"route == 'end'<br/>(SourceUnavailable /<br/>FAILED / COMPLETED)"| END_N(("END"))
        SUP -->|"route == 'work'<br/>next incomplete stage"| WRK["n_work(state)<br/>Run WorkingAgent.run(ctx, feedback)<br/>Validate STAGE_SCHEMAS[stage]<br/>Record Attempt + latency + trace"]
        WRK -->|"route = 'work_done'"| SUP
        SUP -.->|"AGENT_ERROR &<br/>used <= max_retries (default 2)<br/>RETRY_SCHEDULED"| WRK
        SUP -.->|"retries exhausted -> _halt_failed()<br/>STAGE_FAILED / RUN_FAILED"| END_N
    end

    SEM --> S0
    END_N --> POST["Token/Cost Accounting<br/>+ _sync_company_link()<br/>(update_company_cde_status -> unified_priority_score)<br/>+ Store.save() (cde_runs / cde_events)<br/>+ Log CDE_RUN_FINISHED"]
```

- **Sequential 6-Stage Execution (`STAGES`):** `discovery` → `research` → `decision_makers` → `qualification` → `verification` → `reporting`.
- **Retry & Recursion Controls:** Each stage defaults to `default_max_retries = 2` (`app/cde/config.py`, overridable per stage via `retries_for()`). Any execution exception or Pydantic `STAGE_SCHEMAS[stage]` validation failure attaches `Issue(code="AGENT_ERROR", severity="critical")` to `st.pending_feedback` and retries up to `max_retries`; exhaustion calls `_halt_failed()`. `recursion_limit = 20 * (len(STAGES) * (2 + max_retries * 2) + 10)`.
- **Concurrency & Resume:** `Engine` caps active graph invocations with `threading.Semaphore(2)` and runs async jobs on `ThreadPoolExecutor(max_workers=2, thread_name_prefix="cde-worker")`. Interrupted `RUNNING` workflows can continue via `Engine.resume(run_id)`.
- **Token/Cost & Company Sync:** `_run_graph()` captures deltas of `llm_calls`, `llm_input_tokens`, `llm_output_tokens`, and `estimated_cost_usd` (when pricing per MTok is configured), then `_sync_company_link()` updates the linked `companies` row (`cde_run_id`, `bda_status`, `cde_score`, `cde_tier`, top decision-maker, `open_conflicts_count`) and recomputes `unified_priority_score` / `priority_band`.

#### 5.4.2 The Six Working Agents (`app/cde/agents/`)

All agents inherit `WorkingAgent(name, stage)` (`app/cde/agents/base.py`) and receive an `AgentContext` containing `store` (`EvidenceStore`), `llm` (`LLMProvider`), `prior` approved stage outputs, `icp_profile`, and `tenant_id`.

| # | Stage (`STAGES`) | Class & Agent Name | Source File | Core Logic, Rules & LLM Usage | Output Schema |
|---|---|---|---|---|---|
| 1 | `discovery` | `DiscoveryAgent` (`company_discovery_agent`) | `app/cde/agents/discovery.py` + `extract.py` | Extracts baseline `FACT` claims via `build_pool()`, `run_rules()`, `select()`, `to_opportunity()`, using `PRODUCT_NAMES` / `GENERAL_OFFERING_CANDIDATES` and `REQUIRED_TOPICS` (12 Sarvam topics) or `GENERAL_REQUIRED_TOPICS` (6 B2B topics); drops flagged claims via `drop_flagged()`. | `DiscoveryOutput` |
| 2 | `research` | `ResearchAgent` (`company_research_agent`) | `app/cde/agents/research.py` | Collects multi-topic `FACT` / `INFERENCE` claims, detects source conflicts via `all_conflicts()`, drops flagged claims via `drop_flagged()`, and optionally invokes evidence-gated `_llm_synthesize_opportunities()` (skipped when `ctx.llm` is `NullProvider`). | `ResearchOutput` |
| 3 | `decision_makers` | `DecisionMakerAgent` (`decision_maker_discovery_agent`) | `app/cde/agents/decision_makers.py` | Extracts **only** source-evidenced employees (`EMPLOY` + `GENERAL_EMPLOY` regexes — **never** guesses contacts), flags title contradictions via `detect_role_conflicts()`, and assigns role priority via `relevance_for()`. | `DecisionMakerOutput` |
| 4 | `qualification` | `QualificationAgent` (`lead_qualification_agent`) | `app/cde/agents/qualification.py` | Deterministic `0–5` rubric across 6 weighted criteria (`industry_fit 10`, `business_fit 15`, `technical_fit 15`, `use_case_fit 25 [capped 3.0 without explicit RFP/vendor demand]`, `commercial_relevance 10`, `buy_vs_build_headroom 25`); `total_score = round(sum(weight * score / 5), 2)` → `HIGH_PRIORITY >= 75`, `MEDIUM_QUALIFIED_WITH_CAVEATS >= 55`, `LOW_PRIORITY >= 35`, `NOT_QUALIFIED < 35`. | `QualificationOutput` |
| 5 | `verification` | `VerificationAgent` (`information_verification_agent`) | `app/cde/agents/verification.py` | Cross-checks every `FACT` claim with `corroborating_sources()` (token overlap ≥ `0.5` with numeric/named anchors), runs `CRITICAL_FACTS` (12 checks) or `general_critical_patterns()` (6 dynamic B2B checks), and attaches `all_conflicts()`. | `VerificationOutput` |
| 6 | `reporting` | `ReportingAgent` (`reporting_agent`) | `app/cde/agents/reporting.py` | Renders **13 `REQUIRED_SECTIONS`** (`Executive Summary` through `Recommended Next Steps`) with inline claim/opportunity markers (`[C-...]`, `[OPP-...]`), `LABEL` provenance tags, conflict callouts, and `next_steps` (including `NS-CRM`). | `ReportOutput` |

**Verification Status & Confidence Map (`app/cde/agents/verification.py`):**

| Status | Confidence | Meaning |
|---|---:|---|
| `CONFIRMED` | `0.9` | Corroborated by 2+ independent sources |
| `SINGLE_SOURCE_OFFICIAL` | `0.7` | Supported solely by the target company's official page |
| `SINGLE_SOURCE_PRESS` | `0.5` | Supported solely by one external/press/aggregator source |
| `CONFLICTING` | `0.4` | Involved in an unresolved contradiction (e.g., CEO/CTO role clash) |
| `INFERRED` | `0.4` | Business inference / opportunity derived from cited facts |
| `POSSIBLY_OUTDATED` | `0.3` | Older official figure contradicted by a later larger round |
| `UNVERIFIED` | `0.0` | No backing evidence source |

#### 5.4.3 Client Finder & Enrichment Flow (`app/cde/client_discovery.py`)

```mermaid
flowchart LR
    API["POST /api/cde/clients/discover<br/>(3 credits / scan)"] --> CRAWL["Crawl Target Website<br/>(max_pages=8, bounded 1-15)<br/>/clients · /portfolio · /case-studies<br/>/testimonials · /work · /about"]
    CRAWL --> DOM["_extract_dom_signals()<br/>Logo img metadata + outbound links<br/>+ client-section text blocks"]
    DOM --> FILT["_is_noise_or_self()<br/>Strip NOISE_BRAND_TOKENS & NOISE_DOMAINS"]
    FILT --> LLM["_llm_extract_clients()<br/>(Optional, evidence-gated Gemini)"]
    LLM --> MRG["_merge_client_records()<br/>-> save_discovered_clients()<br/>(company_clients table)"]
    MRG --> ENR["POST /api/cde/clients/{id}/enrich<br/>enrich_discovered_client()<br/>_resolve_client_website() + crawl(max_pages=4)<br/>-> companies table"]
    ENR -.->|"Optional Chained Run"| CDE["cde_engine.start()<br/>(New 6-stage run for client)"]
```

#### 5.4.4 Supporting CDE Submodules

- **`app/cde/evidence.py`:** `EvidenceDoc` (`OFFICIAL`, `PRESS`, `AGGREGATOR`, `OTHER`) and `EvidenceStore` (`from_dir()`, `url_known()`, `has_quote()` normalized substring check requiring ≥ 10 chars, `official()`, `restricted()`), raising `SourceUnavailable` when evidence cannot be loaded.
- **`app/cde/checks.py`:** Shared deterministic detectors — `detect_role_conflicts()` (CEO/CTO/COO/CFO clashes), `detect_funding_staleness()` (official total raised < later Series B press figure), `all_conflicts()`, `corroborating_sources()`, `CRITICAL_FACTS` (12 checks), and `general_critical_patterns()` (6 dynamic B2B checks).
- **`app/cde/store.py`:** SQLAlchemy `Store` persisting `cde_runs` (`RunRow`) and `cde_events` (`EventRow`) in the unified SQLite DB (or PostgreSQL via `CDE_DATABASE_URL`/`DATABASE_URL`), auto-migrating SaaS/cost columns via `_ensure_sqlite_columns()`, plus `JsonFormatter` stderr logger.
- **`app/cde/research_providers.py`:** Pluggable evidence loaders — `LocalCorpusProvider` (`data/evidence/sarvam/`), `DakiniCrawlerProvider` (DB + live SSRF-safe crawl), `TavilyProvider` (optional `TAVILY_API_KEY`), and `AutoResearchProvider`.
- **`app/cde/crm_sync.py`:** `sync_run_to_crm()` merges company attributes with CDE score, tier, top decision-maker, and a 1,500-character report summary, dispatching to active CRM destinations (`trigger_type="cde_crm_sync"`).
- **`app/cde/metrics.py`:** `qualification_consistency()` (shuffles upstream claims/opportunities `n=5` times to verify zero score variance) and `compute_metrics()` (`agent_task_success_rate`, `total_retries`, `attempts_per_stage`, `unsupported_claim_rate`, `fact_claims_reverified`, corroboration & topic coverage, latency, tokens/cost).
- **`app/cde/prioritization.py`:** `compute_unified_priority()` blends Scraper (`0.35`) + CDE (`0.65`) and caps accounts with open conflicts at `69.9` (`CONFLICT_CHECK`).

#### 5.4.5 Part 2B — Associated AI Personalized Email Outreach Architecture (`app/email_outreach/`)

Mounted at `/api/email/*` and UI `/?section=outreach`, the Email Outreach module operates downstream of CDE inside System 2 — consuming `cde_tier`, `priority_band`, verified decision-makers, inferred opportunities, and unresolved `conflicts` from `app/cde/`, while reusing `app/cde/llm.py` for Gemini generation. It delivers manually approved outbound emails through a crash-safe persistent SMTP queue.

```mermaid
flowchart TD
    SRC["Qualified Leads<br/>companies + company_evidence<br/>+ optional CDE dossier"] --> ELIG["query_leads_for_outreach() &<br/>assess_company_eligibility()<br/>(email_validation.py)<br/>1. Syntax / placeholder / no-reply filter<br/>2. company_evidence provenance<br/>3. Suppression registry<br/>4. Batch + 30-day cooldown dedupe<br/>5. Qualification / CDE / geo filters"]
    ELIG --> CTX["build_personalization_context()<br/>(personalization.py)"]
    CTX --> GEN["generate_personalized_email()<br/>(email_generator.py)<br/>Reuses app/cde/llm.py Gemini adapter"]
    GEN --> VAL{"_validate_generated_sections()<br/>No placeholders / hype /<br/>unverified greeting; company &<br/>sender names present?"}
    VAL -->|Pass| DRAFT["email_messages<br/>(approval_status = pending)"]
    VAL -->|Fail / NullProvider| FB["generate_deterministic_email()<br/>(email_templates.py)"] --> DRAFT
    DRAFT --> APPR["Manual Review / Edit / Regenerate<br/>approve_or_reject_message()<br/>(email_campaign.py)"]
    APPR -->|"approval_status = approved"| ENQ["enqueue_approved_messages()<br/>(email_queue.py -> email_status = queued)"]
    ENQ --> WRK["EmailOutreachWorker Daemon<br/>(email_scheduler.py)<br/>process_one_queued_message()"]

    subgraph Guards["6 Pre-Send Guards"]
        G1["1. Provider configured<br/>2. Syntax valid<br/>3. Not suppressed<br/>4. Still qualified (not NOT_QUALIFIED/REJECTED)<br/>5. Duplicate-send check<br/>6. Campaign not paused/cancelled"]
    end

    WRK --> Guards
    Guards --> LOCK["Set dispatch_phase = 'transmitting_smtp'<br/>(before network send for crash safety)"]
    LOCK --> SMTP["SMTPProvider.send_email()<br/>(smtp_provider.py: starttls / ssl / none)"]
    SMTP -->|accepted| SENT["sent + followups.py +<br/>email_tracking.py analytics"]
    SMTP -->|transient_error| RETRY["retry_scheduled<br/>Exponential backoff:<br/>retry_base_seconds * 2^(retries - 1)"]
    RETRY -.-> WRK
    SMTP -->|ambiguous / crash mid-DATA| AMB["ambiguous (NO auto-retry)<br/>Verify manually before resend"]
    SMTP -->|permanent_error| FAIL["failed"]
    UNSUB["GET/POST /api/email/unsubscribe/{token}"] --> SUP["email_suppressions<br/>(permanent opt-out)"]
    SUP -.-> ELIG
    SUP -.-> Guards
```

- **Eligibility & Evidence Gate (`email_validation.py`):** Validates syntax (rejecting asset extensions, `NON_OUTREACH_PREFIXES` such as `noreply`/`postmaster`, and `PLACEHOLDER_EMAIL_DOMAINS`), requires `company_evidence` provenance (`require_email_evidence=True`), blocks suppressed addresses, deduplicates within the batch/campaign and across `EMAIL_COOLDOWN_DAYS=30`, and checks verification status, `cde_tier != NOT_QUALIFIED`, `priority_band`, score thresholds, city, industry, and size filters.
- **Grounded Generation & Safety Validation (`email_generator.py`, `email_templates.py`):** Reuses `app/cde/llm.py` (`EMAIL_LLM_PROVIDER=auto`, inheriting `GEMINI_MODEL` when `EMAIL_LLM_MODEL` is blank) with strict anti-hallucination instructions. `_validate_generated_sections()` rejects unfilled placeholders (`UNSAFE_PLACEHOLDER_RE`), exaggerated hype (`ABSOLUTE_HYPE_RE`), unverified personal greetings (enforcing company-level greetings if decision-maker is unverified or conflicted), and missing company/sender names — falling back automatically to `generate_deterministic_email()`.
- **Crash-Safe Queue & Restart Recovery (`email_queue.py`, `email_scheduler.py`):** On server startup, `EmailOutreachWorker.start()` calls `recover_stale_in_flight_messages()`. Messages left in `sending` **before** `transmitting_smtp` are reset to `queued`; messages interrupted **at** `dispatch_phase='transmitting_smtp'` are marked **`ambiguous`** (`ambiguous_after_restart`) so they are never double-sent automatically. Transient SMTP errors schedule retries with exponential backoff (`retry_base_seconds * (2 ** (retries_used - 1))`) up to `max_retries`.
- **Campaign Lifecycle, Follow-ups & Tracking:** `email_campaign.py` manages creation, editing, approval, pause/resume/cancel, and optional scrape-completion hooks (`schedule_scrape_completion_hook`). `followups.py` handles follow-up scheduling, reply detection (`mark_reply_detected`), and drafts. `email_tracking.py` logs events (`email_events`), analytics, and CSV exports. `email_suppression.py` enforces permanent opt-out tokens (`/api/email/unsubscribe/{token}`).

---

## Section 6: Data Sources and External Integrations

### 6.1 Data-Source Integration Architecture Diagram

```mermaid
flowchart LR
    GW["PublicWebDiscoveryGateway<br/>(app/services/public_web_discovery.py)"]
    GW --> BING["Bing HTML Search<br/>www.bing.com/search<br/>(ACTIVE)"]
    GW --> YAHOO["Yahoo India Search<br/>in.search.yahoo.com/search<br/>(ACTIVE)"]
    GW --> DDG["DuckDuckGo HTML / Lite<br/>html/lite.duckduckgo.com<br/>(ACTIVE)"]
    BING & YAHOO & DDG --> FILTER["Domain Exclusion &<br/>URL Normalization"]
    FILTER --> CRAWL["Safe Website Crawler<br/>(crawler.py + crawl_policy.py)"]
    CRAWL --> GEM["Google Gemini REST API<br/>(extraction.py · ACTIVE)"]
    CRAWL --> REGEX["Regex & Schema.org<br/>Fallback Extractor"]

    CDE["CDE Research Providers<br/>(app/cde/research_providers.py)"]
    CDE --> CORPUS["Local Corpus<br/>data/evidence/sarvam/"]
    CDE --> DCRAWL["DakiniCrawlerProvider<br/>(DB + live crawl)"]
    CDE --> TAVILY["Tavily Search API<br/>(OPTIONAL: TAVILY_API_KEY)"]

    LEGACY["Legacy / Env-Only (NO active HTTP calls in app/)<br/>Overpass · Overture · SearXNG · Wikidata ·<br/>MCA CSV · AllThePlaces · Wayback · CommonCrawl · SerpApi"]
```

### 6.2 Active & Optional Integrations

#### 1. Bing Public Web Search *(Active)*
- **What / Why:** Primary public HTML search engine (`app/services/public_web_discovery.py:discover_from_bing_html`) yielding fast regional Indian business URLs.
- **Request / Params:** `GET https://www.bing.com/search` with query string, `Referer: https://www.bing.com/`, `timeout=min(4.0, DISCOVERY_TIMEOUT_SECONDS)`, `max_results=25`, decodes `bing.com/ck/a?...&u=` redirects.
- **Normalization / Failure:** Strips social/aggregator hosts via `EXCLUDED_DOMAINS`; returns `[]` on error/timeout/empty response and continues to Yahoo/DDG.
- **Limitations:** Undocumented HTML structure; vulnerable to anti-bot challenges, CAPTCHAs, and IP throttling.

#### 2. Yahoo India Search *(Active)*
- **What / Why:** Secondary discovery engine (`discover_from_yahoo_india`) improving local agency/directory recall.
- **Request / Params:** `GET https://in.search.yahoo.com/search`, `Referer: https://in.search.yahoo.com/`, `timeout=min(4.5, DISCOVERY_TIMEOUT_SECONDS)`, `max_results=25`.
- **Failure / Limitations:** Skips `yahoo.com` links; returns `[]` cleanly on timeout or block. Subject to anti-bot/HTML changes.

#### 3. DuckDuckGo HTML & Lite *(Active)*
- **What / Why:** Fallback public-web engines (`discover_from_duckduckgo_html`, `discover_from_duckduckgo_lite`).
- **Request / Params:** `POST/GET https://html.duckduckgo.com/html/` (falls back to `https://lite.duckduckgo.com/lite/` if empty), `timeout=min(4.0, self.timeout)`, `max_results=20`, `0.05s` delay between query loops.
- **Failure / Limitations:** Catches `ConnectTimeout`/`ConnectionError` cleanly; no CAPTCHA bypass.

#### 4. Direct Public Website Crawling *(Active)*
- **What / Why:** Ground-truth contact and service extraction from discovered business domains (`app/services/crawler.py`).
- **Request / Params:** `requests.Session` with `urllib3.Retry(total=1, backoff_factor=0.2, status_forcelist=[500,502,503,504])`, timeout `(2.5s connect, 5.0s read)`, `CRAWLER_MAX_PAGES_PER_DOMAIN=3`, `CRAWLER_MAX_DEPTH=1`, `0.05s` delay, `robots.txt` check (`ROBOTS_TIMEOUT_SECONDS=2.0`), SSRF blocking (`PRIVATE_NETWORKS`, `BLOCKED_HOSTNAMES`).
- **Failure:** Stops on disallowed extensions, SSRF blocks, `robots.txt` disallow, or CAPTCHA signatures (`CAPTCHA_SIGNATURES`). SSL errors trigger a fallback `verify=False` retry.

#### 5. Google Gemini REST API *(Active — Configured & Verified Live)*
- **What / Why:** Structured entity extraction (`extraction.py`), CDE synthesis (`app/cde/llm.py`), and email draft generation (`app/email_outreach/email_generator.py`).
- **Request / Auth:** `POST https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent` with `x-goog-api-key` header (supports `AQ.` & `AIza` keys). Detailed in [Section 10](#section-10-gemini-ai-integration).

#### 6. Tavily Search API *(Optional CDE Provider)*
- **File:** `app/cde/research_providers.py` (`TavilyProvider`).
- **Request:** `POST https://api.tavily.com/search` (`timeout=30s`, `api_key` in JSON body). Only invoked when `TAVILY_API_KEY` is configured and selected. Raises `SourceUnavailable` on missing key, non-2xx, or empty results.

#### 7. Anthropic Claude & OpenAI *(Optional CDE/Email Adapters)*
- **File:** `app/cde/llm.py` (`AnthropicProvider`, `OpenAIProvider`).
- **Status:** Conditional SDK imports; **`anthropic` and `openai` packages are not pinned in `requirements.txt`**.

#### 8. OpenStreetMap Nominatim *(Legacy Adapter — Unused in Main Orchestrator)*
- **File:** `app/services/discovery.py` (`get_city_bounds`, `NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"`, `timeout=5`).
- **Status:** Present in codebase but **not called** by `orchestrator.py`. Official OSMF policy limits public Nominatim to `1 req/sec` with identifying `User-Agent`.

#### 9. Supabase Auth (GoTrue) & PostgREST *(Active Auth / Optional DB Mirror)*
- **Auth (`app/services/supabase_auth.py`):** `{SUPABASE_URL}/auth/v1/*` via `httpx` (`timeout=10s`). Enabled via `AUTH_PROVIDER=supabase`.
- **PostgREST (`app/services/supabase_client.py`):** `{SUPABASE_URL}/rest/v1/*` in chunks of `200` rows (`timeout=12s`/`24s`). Disabled by default (`USE_SUPABASE=false`).

#### 10. Customer CRM / Webhooks & SMTP Relay *(Active on Configuration)*
- **CRM (`crm_service.py`, `webhook_batch_pipeline.py`):** Formats leads for HubSpot Companies (`100/batch`), Zoho Leads (`100/call`), Generic REST, or Universal Webhooks (`timeout=15s`, retries `429/502/503/504`).
- **SMTP (`smtp_provider.py`):** Connects via `starttls`/`ssl`/`none` (`timeout=15s`). Suppresses blind auto-retry on ambiguous post-`DATA` drops.

### 6.3 Verification Status of Integrations Mentioned in Prompt / `.env.example`

| Integration | Actually Implemented in `app/`? | Notes |
|---|---|---|
| **OpenStreetMap / Overpass API** | **No** | `OVERPASS_URL` exists in `.env.example` only; zero Python calls. *(Nominatim helper exists in `discovery.py` but is unused by `orchestrator.py`.)* |
| **Overture Maps** | **No** | `OVERTURE_ENABLED` in `.env.example` & `duckdb` in `requirements.txt`; zero Python calls. |
| **SearXNG** | **No** | `searxng/docker-compose.yml` exists; zero Python callers in `app/`. |
| **Wikidata** | **No** | `WIKIDATA_ENABLED` in `.env.example`; `wikidata.org` is excluded in `public_web_discovery.py`. |
| **MCA Data / Datasets** | **No** | `MCA_ENABLED` in `.env.example`; no CSV loader calls exist in `app/`. |
| **AllThePlaces / Wayback / Common Crawl / SerpApi** | **No** | Placeholders only in `.env.example` / `env_config.py`. |
| **Google Gemini API** | **Yes (Active)** | Verified live in local `.env` using `gemini-3.5-flash-lite` (`1711.6 ms`). |

---

## Section 7: Complete Data Processing Pipeline

### 7.1 Pipeline Flowchart (Sequential vs. Concurrent)

```mermaid
flowchart TD
    A["1. User Search Input<br/>(city, state, category, limit, phone_required,<br/>multi_locality, webhook_url, run_cde_top_n)"] --> B["2. Pydantic Validation + Auth +<br/>Atomic Quota Reserve (reserve_job_quota)"]
    B --> C{"multi_locality OR<br/>limit > 100 w/o locality?"}
    C -->|Yes| MULTI["execute_multi_locality_campaign<br/>(Sharded Commercial Hub Loops)"]
    C -->|No| D["3. Create research_runs Row +<br/>UrlFrontier Init (Sequential)"]
    MULTI --> D
    D --> E["4. Generate Focused Search Queries<br/>(query_generator.py: 4-8 queries/shard)"]
    E --> F["5. PublicWebDiscoveryGateway<br/>Bing -> Yahoo India -> DDG HTML/Lite<br/>(Sequential w/ 0.05s loop pause)"]
    F --> G["6. Parallel Candidate Processing<br/>ThreadPoolExecutor(max_workers=concurrency)<br/>(crawl_website -> extract_business_data -> classify_industry<br/>-> verify_location -> validate_lead -> score_lead)"]
    G --> H["7. Incremental DB Checkpointing<br/>save_companies_batch (tenant-scoped)"]
    H --> I["8. IndexedDeduplicator Merge<br/>(CIN -> Domain -> 10-digit Phone -> Name+City -> Name)"]
    I --> J["9. Rank, Phone Filter & Slice to limit"]
    J --> K["10. Persist Final Leads, CSV Exports,<br/>Optional Webhook Batch Stream"]
    K --> L{"run_cde_top_n > 0?"}
    L -->|Yes| M["trigger_cde_for_top_leads<br/>(Sync <=3 or Async >3)"]
    L -->|No| N["11. settle_job_quota<br/>(Charge Delivered Leads, Refund Unused)"]
    M --> N
    N --> O["12. JSON ScrapeResponse -> Frontend UI<br/>(+ Optional /cde?run_id=... Redirect)"]
```

### 7.2 Stage-by-Stage Execution Semantics
- **Sequential Stages:** Input validation (`ScrapeRequest`), auth/quota reservation (`BEGIN IMMEDIATE`), query generation (`generate_discovery_queries`), public-web search calls (`Bing → Yahoo → DDG` per query with `0.05s` pause), final deduplication/ranking (`IndexedDeduplicator`), CSV exports, optional webhook batch flush, and quota settlement (`settle_job_quota`).
- **Concurrent Stage (`ThreadPoolExecutor`):** Inside `orchestrator.py:420`, candidate URLs are processed concurrently (`max_workers=concurrency`, bounded by `CRAWLER_MAX_CONCURRENCY=24`). Each worker independently runs:
  1. `crawl_website()` (safe public URL, `robots.txt`, max 3 pages)
  2. `extract_business_data()` (Gemini REST with regex/Schema.org fallback)
  3. `classify_industry()` (`SUBCATEGORY_MATCHERS`)
  4. `verify_location()` (HQ / branch / service_area + PIN/STD/address grounding)
  5. `validate_lead()` (regex syntax checks, sets `verification_status`)
  6. `score_lead()` (4-pillar 100-point ICP readiness score)
- **Deduplication Precedence (`app/services/dedupe.py`):** `IndexedDeduplicator.add_or_merge()` sorts higher-scored/more-complete leads first and matches in strict O(1) hash order:
  1. Normalized 21-char **CIN**
  2. Canonical **domain** (excluding 29 `NON_COMPANY_DOMAINS`)
  3. Last **10 digits** of verified phone number
  4. `(normalized_name, normalized_city)` (excluding 19 `GENERIC_NAME_TERMS`)
  5. Distinctive `normalized_name` (≥4 chars on lookup, indexed ≥6 chars) across cities
  Matches are **merged in place** (`merge_record`): preserving non-empty fields, preferring `https://` and longer addresses, combining `source` tokens (`; `), appending unique `evidence`, concatenating `_relevance_text` (up to `4000` chars), and keeping the highest score/reason.
- **Note on Missing Features:** `validate_lead()` clears malformed `phone`/`email` values while preserving raw strings in `_raw_phone` / `_raw_email`. There is **no** AI-generated "potential voice-agent use case" field in `Lead`.

---

## Section 8: Lead Data Structure

Based directly on `app/models.py` (`Lead`) and `companies` table in `supabase_schema.sql`:

| Field | Data Type | Mandatory? | Primary Source | Purpose / Missing-Value Handling |
|---|---|---|---|---|
| `company_id` | `str` | Auto-generated | `persistence.py` | Tenant-namespaced primary key (avoids cross-tenant collision) |
| `company_name` | `str` | **Yes** | Crawl title / Gemini / JSON-LD | Official business name |
| `sector` / `industry_category` | `str` | Default `"Digital Marketing"` | Request / Classifier | Top-level vertical |
| `industry_subcategory` | `str` | Optional (`""`) | `industry_classifier.py` | e.g., `SEO Agencies`, `Performance Marketing`, `PPC Management` |
| `country` / `state` / `city` / `locality` | `str` | `city` required in req | Request / `location_verifier.py` | Geographic hierarchy (`country` defaults `"India"`) |
| `website` | `str` | Optional (`""`) | Search Engine / Crawl | Canonical business URL (HTTPS preferred on merge) |
| `phone` | `str` | Optional (`""`) | Crawl / Gemini / Regex | Validated Indian phone (`+91...` / `1800...`); invalid raw saved to `_raw_phone` |
| `has_phone` | `bool` | Default `False` | `validate_lead()` | Flag for quick phone filtering |
| `phone_type` | `str` | Default `"none"` | `validate_lead()` | `"mobile"` \| `"landline"` \| `"toll_free"` \| `"none"` |
| `email` | `str` | Optional (`""`) | Crawl / Gemini / Regex | Public business email; invalid raw saved to `_raw_email` |
| `contact_person` / `contact_role` | `str` | Optional (`""`) | Crawl / Gemini / CDE | Extracted leadership contact (never fabricated) |
| `company_size` / `company_age` | `str` | Optional (`""` / `"unknown"`) | Crawl / Gemini | Profile maturity indicators |
| `services` | `List[str]` | Optional (`[]`) | Crawl / Gemini | Extracted commercial service tags |
| `location_type` | `str` | Default `"unverified"` | `location_verifier.py` | `"headquarters"` \| `"branch"` \| `"service_area"` \| `"unverified"` |
| `source` | `str` | Default `"Public Web Discovery"` | Discovery gateway | Semicolon-joined attribution list |
| `contact_validation` | `str` | Auto-generated | `validate_lead()` | Human-readable checks passed |
| `verification_status` | `str` | Default `"verified"` | `validate_lead()` | `"verified"` (site + phone/email) \| `"partial"` (site only) \| `"unverified"` |
| `lead_quality_score` | `int` (0–100) | Auto-generated | `score_lead()` | 4-pillar scraper readiness score |
| `score_reason` | `str` | Auto-generated | `score_lead()` | Semicolon-joined audit justification |
| `evidence` | `List[str]` | Optional (`[]`) | Crawler / DB | Source URLs & excerpts (`company_evidence` table) |
| `cde_run_id` / `bda_status` | `str` | Optional (`""`) | CDE sync | Linked CDE run ID & status (`COMPLETED`, `FAILED`, etc.) |
| `cde_score` / `cde_tier` | `float?` / `str` | Optional (`None`/`""`) | CDE qualification | 0–100 evidence-grounded ICP fit score & tier |
| `unified_priority_score` / `priority_band` / `priority_reason` | `float?` / `str` | Optional (`None`/`""`) | `prioritization.py` | Composite rank & conflict-check guardrail |
| `tenant_id` / `owner_user_id` | `str` | Auto-set | Auth layer | Strict per-user data isolation (`"default"` in legacy mode) |

*(Note: A "potential voice-agent use case" field is **not** part of the current `Lead` schema.)*

---

## Section 9: Lead Scoring and Qualification

> **Important Correction vs. Generic Prompt Template:** This repository does **not** use a `Fit 60% / Intent 25% / Reachability 10% / Data Quality 5%` model or `Tier A / Tier B / Tier C / Reject` labels. Instead, it implements **three exact, code-verified scoring stages** below.

### 9.1 Lead Scoring Workflow Diagram

```mermaid
flowchart LR
    L["Validated Lead Dict"] --> S1["System 1: score_lead() (0-100)<br/>Reachability 35 + Geo 25 +<br/>Industry 20 + Authority 20"]
    CDE["CDE 6-Stage Research<br/>(FACT Claims)"] --> S2["System 2: QualificationAgent<br/>sum(weight_i * score_i / 5)<br/>6 Criteria, Rubric 0-5"]
    S2 --> T["CDE Tier Thresholds:<br/>HIGH_PRIORITY >= 75<br/>MEDIUM_QUALIFIED_WITH_CAVEATS >= 55<br/>LOW_PRIORITY >= 35<br/>NOT_QUALIFIED < 35"]
    S1 --> U["Unified Priority (prioritization.py)<br/>0.35 * scraper + 0.65 * cde"]
    S2 --> U
    U --> C{"open_conflicts > 0?"}
    C -->|Yes| CC["Cap at 69.9<br/>CONFLICT_CHECK"]
    C -->|No| B["P1_IMMEDIATE (>=70, cde>=65, s>=55)<br/>P2_PROMISING (>=50)<br/>P3_NURTURE (<50)"]
```

### 9.2 System 1 — Scraper Lead Quality Score (`app/services/scoring.py`)
Maximum exactly **`35 + 25 + 20 + 20 = 100` points** (mutually exclusive sub-items inside each bracket):

| Pillar | Max | Sub-Criterion & Exact Points |
|---|---:|---|
| **1. Contact Reachability** | **35** | **1A Phone (max 20):** mobile `+20`, landline `+15`, other valid `+15`, toll-free `+10` · **1B Email (max 10):** valid format `+10` · **1C Website (max 5):** valid domain `+5` |
| **2. Geographic & Physical Grounding** | **25** | **2A Office (max 15):** `headquarters` `+15`, `branch` `+10`, `service_area` or `city` `+5` · **2B Address Depth (max 10):** 6-digit PIN or street address indicator `+10`, else commercial `locality` (>2 chars) `+5` |
| **3. Industry & Semantic Relevance** | **20** | **3A Core Match (max 12):** category keywords/service terms/synonyms `+12`, else `_industry_match` `+6` · **3B Depth (max 8):** subcategory or ≥2 service terms `+8`, else 1 term or non-empty `services` `+4` |
| **4. Business Authority & Authenticity** | **20** | **4A Decision Maker (max 10):** named `contact_person` (>3 chars) `+10`, else leadership role regex `+5` · **4B Maturity/MCA (max 5):** `cin` (≥15 chars) `+5` OR known `company_age`/`company_size` `+5` · **4C Audit Proofs (max 5):** ≥2 evidence excerpts `+5`, 1 excerpt `+3` |

### 9.3 System 2 — CDE ICP Qualification Score (`app/cde/icp.py`, `app/cde/agents/qualification.py`)
Each criterion is scored deterministically **`0–5`** from cited `FACT` claims and combined by:

$$
\text{total\_score} = \operatorname{round}\!\left(\sum_{i=1}^{6} \frac{\text{weight}_i \times \text{score}_i}{5},\; 2\right)
$$

Default weights (customizable via campaign ICP API provided they sum to `100`):
- `industry_fit`: **10%** · `business_fit`: **15%** · `technical_fit`: **15%** · `use_case_fit`: **25%** *(capped at `3.0/5` unless explicit RFP/procurement evidence exists!)* · `commercial_relevance`: **10%** · `buy_vs_build_headroom`: **25%** *(starts at `5.0` for Sarvam or `3.5–4.0` baseline for general B2B, subtracting build-in-house penalties & `-1.5` per exclusion signal)*

**Qualification Tiers (`TIERS`):**
- `>= 75`: **`HIGH_PRIORITY`**
- `>= 55`: **`MEDIUM_QUALIFIED_WITH_CAVEATS`**
- `>= 35`: **`LOW_PRIORITY`**
- `< 35`: **`NOT_QUALIFIED`**

### 9.4 Unified Priority Composite (`app/cde/prioritization.py`)
- If `bda_status == "FAILED"` → `round(scraper_score * 0.4, 2)` (**`RESEARCH_FAILED`**)
- If unresearched / `RUNNING` / `PENDING` → `round(scraper_score * 0.4, 2)` (**`UNRESEARCHED`**)
- Otherwise:
  $$\text{raw\_composite} = \operatorname{round}(0.35 \times s\_score + 0.65 \times c\_score,\; 2)$$
  - If `open_conflicts_count > 0` → `min(raw_composite, 69.9)` (**`CONFLICT_CHECK`**)
  - Else if `raw_composite >= 70.0` AND `c_score >= 65.0` AND `s_score >= 55.0` → **`P1_IMMEDIATE`**
  - Else if `raw_composite >= 50.0` → **`P2_PROMISING`**
  - Else → **`P3_NURTURE`**

### 9.5 Worked Numerical Example
Suppose **Acme Digital** (Mumbai, Digital Marketing) has:
- **System 1 (`score_lead`):**
  - Pillar 1: mobile `+919820112233` (`+20`), valid email (`+10`), valid website (`+5`) = **`35`**
  - Pillar 2: `headquarters` (`+15`), PIN `400053` (`+10`) = **`25`**
  - Pillar 3: matches `"digital marketing"` (`+12`), 2 services `["SEO", "PPC"]` (`+8`) = **`20`**
  - Pillar 4: named founder (`+10`), `company_age="unknown"` & no CIN (`+0`), 2 evidence proofs (`+5`) = **`15`**
  - **`lead_quality_score` = `35 + 25 + 20 + 15 = 95 / 100`**
- **System 2 (`QualificationAgent`):** Suppose criterion scores are `industry_fit=5`, `business_fit=3.5`, `technical_fit=3.5`, `use_case_fit=2.5` (capped ≤3.0), `commercial_relevance=3.5`, `buy_vs_build_headroom=4.0`:
  - $\frac{10(5) + 15(3.5) + 15(3.5) + 25(2.5) + 10(3.5) + 25(4.0)}{5} = \frac{50 + 52.5 + 52.5 + 62.5 + 35 + 100}{5} = \frac{352.5}{5} = \mathbf{70.50}$ → **`MEDIUM_QUALIFIED_WITH_CAVEATS`**
- **Unified Priority (`compute_unified_priority`):**
  - Without conflicts: $0.35(95) + 0.65(70.50) = 33.25 + 45.825 = \mathbf{79.08}$ → **`P1_IMMEDIATE`** (since `79.08 >= 70`, `70.50 >= 65`, `95 >= 55`).
  - With `1` open conflict: capped at **`69.9`** → **`CONFLICT_CHECK`**.

---

## Section 10: Gemini AI Integration

### 10.1 Gemini Integration Flow Diagram

```mermaid
flowchart TD
    IN["Crawled Pages (max 5 pages,<br/>3000 chars/page, 12000 total)<br/>OR CDE Claims / Email Context"] --> CHK{"GEMINI_API_KEY set &<br/>starts with AIza / AQ.<br/>& not failed-cache?"}
    CHK -->|No| FB["Deterministic Fallback<br/>(Regex / JSON-LD / NullProvider /<br/>Template Email Draft)"]
    CHK -->|Yes| REQ["POST generativelanguage.googleapis.com<br/>/v1beta/models/{model}:generateContent<br/>Header: x-goog-api-key"]
    REQ --> OK{"HTTP 200 &<br/>Valid JSON Schema?"}
    OK -->|Yes| LOGOK["Log GEMINI_*_SUCCESS<br/>(latency_ms, tokens)"]
    OK -->|401/403 Auth Error| REJ["Cache Failed Key<br/>Log GEMINI_AUTH_REJECTED"] --> FB
    OK -->|Timeout / 429 / 5xx| RETRY["Retry up to 2x on primary model<br/>(sleep 0.5s extraction / 1.5s CDE)<br/>Then try fallback model<br/>(gemini-3.5-flash-lite / gemini-3.8-flash)"]
    RETRY -->|Exhausted| FB
    OK -->|Token Limit| TRIM["Trim Prompt & Retry Once<br/>(GEMINI_TOKEN_LIMIT_RETRY / TOKEN_TRIM)"] --> REQ
```

### 10.2 Where AI Runs vs. Deterministic Logic
| Operation | Uses Gemini? | Deterministic Fallback |
|---|---|---|
| URL Discovery, SSRF/Robots Check, Crawling | No | Pure programmatic logic |
| Business Profile Extraction (`app/services/extraction.py`) | **Yes** (if key valid) | Regex + Schema.org JSON-LD (`GEMINI_FALLBACK_TO_REGEX`) |
| Industry Classification, Geo PIN/STD Verification, Validation, Dedupe, Lead Scoring | No | Deterministic rules/regex |
| CDE 6-Stage Research & Synthesis (`app/cde/llm.py`) | **Yes** (when `CDE_LLM_PROVIDER=gemini`) | `NullProvider` rule-based synthesis |
| Email Personalization (`app/email_outreach/email_generator.py`) | **Yes** (`EMAIL_LLM_PROVIDER=auto` or `gemini`) | `generate_deterministic_email()` templates |

- **Model Configuration:** Code default is `gemini-3.8-flash`; active local `.env` is configured and **live-verified** on **`gemini-3.5-flash-lite`** (`1711.6 ms`, `gemini-3.8-flash` timed out after `12406.3 ms`). `EMAIL_LLM_MODEL` is left blank so it inherits `GEMINI_MODEL`.
- **Auth Header:** Always passed in `x-goog-api-key` header (never URL query strings), supporting both Google Auth Keys (`AQ.`) and classic API keys (`AIza`).
- **Prompt & Output Guards:** `extraction.py` requests strict JSON (`official_business_name`, `direct_phones`, `verified_emails`, `primary_services`, `physical_address`), skipping synthetic catalog URLs. `email_generator.py` runs anti-placeholder (`UNSAFE_PLACEHOLDER_RE`), anti-hype (`ABSOLUTE_HYPE_RE`), and unverified-greeting checks before accepting an LLM draft.

---

## Section 11: Logging and Monitoring Architecture

### 11.1 Logging Architecture Diagram

```mermaid
flowchart LR
    SRC["Log Emitters (43 Events)<br/>main.py · orchestrator.py · extraction.py<br/>cde/supervisor.py · cde/llm.py · auth.py<br/>supabase_auth.py · usage.py · email_generator.py"] --> LE["log_execution()<br/>(app/logging_config.py)"]
    CTX["ContextVar: request_id_var<br/>(X-Request-ID header)"] --> LE
    LE --> RED["redact_secrets() & _sanitize_value()<br/>Masks AQ.*, AIza*, sk-*, Bearer,<br/>api_key/password/secret/token keys"]
    RED --> CON["StreamHandler<br/>(Human-readable UTC Console)"]
    RED --> FILE["RotatingFileHandler<br/>data/logs/dakini_execution.jsonl<br/>(5 MB max, 3 backups, UTF-8)"]
    RED --> RING["_RingBufferHandler<br/>(In-memory deque, maxlen=500)"]
    RING --> EP["GET /api/logs/recent<br/>(Admin Session / X-Outreach-API-Key)"]
```

### 11.2 Configuration & Outputs (`app/logging_config.py`)
- **Logger Tree:** `dakini` root logger (`dakini.api`, `dakini.orchestrator`, `dakini.extraction`, `dakini.cde.supervisor`, `dakini.auth`, `dakini.auth.supabase`, `dakini.email.generator`, etc.), default level `logging.INFO`.
- **Correlation:** `ExecutionLoggingMiddleware` reads incoming `X-Request-ID` (or generates a 12-char UUID hex), stores it in `request_id_var`, echoes `x-request-id` in the HTTP response, and skips noisy `/static/` and `/cde/assets/` paths.
- **Secret Redaction:** Regexes mask `AQ.*`, `AIza*`, `sk-*`, and `Bearer ...`; dict sanitizer masks any key containing `api_key`, `apikey`, `password`, `secret`, or `token` (excluding `tokens` counts).
- **Verified JSONL Log Samples (from `data/logs/dakini_execution.jsonl`):**
```json
{"timestamp": "2026-12-21T19:50:35.832328+00:00", "level": "INFO", "logger": "dakini.api", "request_id": "aa9f3192a15f", "event": "HTTP_REQUEST", "message": "GET /api/settings/env -> HTTP 200", "details": {"method": "GET", "path": "/api/settings/env", "status_code": 200, "duration_ms": 2.62}}
{"timestamp": "2026-12-22T06:11:45.790526+00:00", "level": "ERROR", "logger": "dakini.api", "request_id": "5d8da381f1d8", "event": "HTTP_REQUEST", "message": "POST /api/auth/login -> HTTP 503", "details": {"method": "POST", "path": "/api/auth/login", "status_code": 503, "duration_ms": 2.06}}
```

### 11.3 All 43 Verified `log_execution` Events
- **HTTP (`app/main.py`):** `HTTP_REQUEST`, `HTTP_REQUEST_ERROR`
- **Scraper (`orchestrator.py`, `extraction.py`):** `SCRAPE_RUN_STARTED`, `SCRAPE_CRAWL_BATCH_START`, `SCRAPE_RUN_COMPLETED`, `GEMINI_EXTRACTION_START`, `GEMINI_EXTRACTION_SUCCESS`, `GEMINI_EXTRACTION_TIMEOUT`, `GEMINI_AUTH_REJECTED`, `GEMINI_RATE_OR_SERVER_LIMIT`, `GEMINI_TOKEN_LIMIT_RETRY`, `GEMINI_FALLBACK_TO_REGEX`, `EXTRACTION_COMPLETE`
- **CDE (`supervisor.py`, `llm.py`, `client_discovery.py`):** `CDE_RUN_STARTED`, `CDE_STAGE_STARTED`, `CDE_STAGE_FINISHED`, `CDE_RUN_FINISHED`, `GEMINI_LLM_START`, `GEMINI_LLM_SUCCESS`, `GEMINI_LLM_RETRY`, `GEMINI_LLM_TOKEN_TRIM`, `GEMINI_LLM_ERROR`, `GEMINI_LLM_FAILED`, `CLIENT_DISCOVERY_STARTED`, `CLIENT_DISCOVERY_COMPLETE`
- **Email (`email_generator.py`):** `EMAIL_GENERATION_COMPLETE`
- **Auth (`auth.py`, `supabase_auth.py`):** `AUTH_SIGNUP_SUCCESS`, `AUTH_LOGIN_SUCCESS`, `AUTH_LOGIN_FAILED`, `AUTH_PASSWORD_CHANGED`, `AUTH_PASSWORD_RESET_REQUESTED`, `AUTH_PASSWORD_RESET_COMPLETED`, `AUTH_EMAIL_VERIFIED`, `AUTH_VERIFICATION_EMAIL_PENDING_CONFIG`, `AUTH_EMAIL_DISPATCH_ERROR`, `SUPABASE_SIGNUP_SUCCESS`, `SUPABASE_LOGIN_SUCCESS`, `SUPABASE_AUTH_NETWORK_ERROR`, `USER_PROVISION_HOOK_ERROR`
- **SaaS / Usage (`usage.py`):** `SUBSCRIPTION_ACTIVATED_VERIFIED`, `SUBSCRIPTION_DOWNGRADED`, `SUBSCRIPTION_PAYMENT_REQUIRED`, `USAGE_JOB_SETTLED`

*(Honest Note: There is **no** Prometheus/Grafana dashboard, persistent SQL log table, or automated alerting service implemented — only console output, 5 MB × 3 rotating JSONL files, and the 500-entry ring buffer endpoint.)*

---

## Section 12: API Documentation

The live FastAPI app registers **152 total routes** (exact output of `app.main:app.routes`, excluding `HEAD`/`OPTIONS`). Interactive Swagger UI is served at `/docs` and OpenAPI JSON at `/openapi.json`.

### 12.1 HTML Pages & Docs Routes (Public except `/cde`)
`GET /`, `/login`, `/signup`, `/register`, `/forgot-password`, `/reset-password`, `/verify-email`, `/pricing`, `/usage`, `/subscription`, `/profile`, `/api-docs`, `/docs`, `/redoc`, `/openapi.json`, `/docs/oauth2-redirect`, `/health`, `/api/health`, `/api/industries`, `/api/docs/api-limits.md`, `/cde`, `/cde/`, `/cde/{full_path:path}` *(302 → `/login?next=/cde` unauth)*, `/architecture`, `/architecture.svg`, `/api/architecture/diagram` *(last 3 return `404` due to missing diagram assets in zip)*.

### 12.2 Core Functional Endpoints Summary

| Endpoint | Method(s) | Purpose | Auth | Key Input / Response / Errors |
|---|---|---|---|---|
| `/api/auth/config` | `GET` | Auth provider & TTL config | Public | Returns `{auth_provider, supabase_configured, ...}` |
| `/api/auth/signup` | `POST` | Register account + provision Free plan | Public | `SignupRequest` → `201` `{user, subscription, usage, access_token?}` · `400/409/429/503` |
| `/api/auth/login` | `POST` | Login & set `HttpOnly` cookie | Public | `LoginRequest` → `200` `{access_token, refresh_token?, user}` · `401/403/429/503` |
| `/api/auth/refresh` | `POST` | Refresh Supabase JWT | Public/cookie | `{refresh_token?}` → `200` new tokens · `400/401/503` |
| `/api/auth/logout` | `POST` | Revoke session & clear cookies | Public/cookie | `{success, session_revoked}` |
| `/api/auth/me` | `GET`, `PUT` | Profile + subscription/usage; update name | User | `{user, subscription, usage}` · `401` |
| `/api/auth/change-password` | `POST` | Verify old password & update | User | `ChangePasswordRequest` · `400/401` |
| `/api/auth/history` | `GET` | User's own scraping runs (`limit` 1–500) | User | `{count, runs}` |
| `/api/auth/{forgot-password,reset-password,verify-email,resend-verification}` | `POST` | Password recovery & email confirmation | Public (user on resend) | Proxies Supabase GoTrue or SMTP hooks · `400/429/503` |
| `/api/plans`, `/api/plans/{plan_id}` | `GET` | Live plans + `dakini-ai.com` `reference_pricing` | Public | `{plans, reference_pricing, credit_costs, credit_policy, payment_gateway}` |
| `/api/subscription`, `/requests`, `/transactions` | `GET` | Current sub, requests & payment logs | User | Tenant-scoped subscription details |
| `/api/subscription/change` | `POST` | Free downgrade / Enterprise inquiry / paid pending request | User | Never activates paid plan w/o webhook |
| `/api/subscription/cancel` | `POST` | Schedule cancel at period end | User | `{subscription}` |
| `/api/subscriptions/webhook/{provider_name}` | `POST` | HMAC-SHA256 verified activation | Webhook sig | `503` unconfigured · `401` bad sig · idempotent `200` |
| `/api/usage`, `/api/usage/ledger` | `GET` | Monthly/daily meters, warnings, ledger | User | Includes 80%/100% warning flags |
| `/api/admin/plans[/{plan_id}]`, `/api/admin/usage/reset/{user_id}` | `GET`, `PUT`, `POST` | Manage plans & reset usage | Admin / Key | `401/403` |
| `/api/scrape` | `POST` | Execute discovery + optional Auto-CDE | User | `ScrapeRequest` → `ScrapeResponse` · `403/429` quota |
| `/api/runs`, `/api/runs/{run_id}`, `/api/runs/{run_id}/resume` | `GET`, `POST` | List/queue/inspect/resume runs | User | Tenant-isolated (`404` on foreign run) |
| `/api/campaign/start`, `/status`, `/stop` | `POST`, `GET` | Multi-locality background campaign | User | `CampaignStartRequest` / `CampaignStatusResponse` |
| `/api/data/{counts,phone-leads,qualified,qualified-companies,discovery,discovery-candidates}`, `/api/stats/phone` | `GET` | Tenant-scoped dataset queries | User | Filtered by `city`, `limit` |
| `/api/export/{phone-leads,companies,discovery,discovery/csv,discovery/excel,excel}` | `GET` | CSV/XLSX downloads | User | Daily export cap (`429`) & Excel gate (`403`) |
| `/api/download?path=...` | `GET` | Download generated export file | User | `DATA_DIR` containment + `.csv`/`.xlsx` + owner check (`403/404`) |
| `/api/crm/destinations[/{id}]`, `/test`, `/export`, `/logs` | `GET`, `POST`, `PUT`, `DELETE` | CRM/webhook hub | User | `crm_sync_enabled` gate on POST/export (`403`) |
| `/api/webhook/stream-batch` | `POST` | Deduplicated batch webhook dispatch | User | `WebhookStreamBatchRequest` / `Response` |
| `/api/settings/{env,reload,test-gemini}` | `GET`, `PUT`, `POST` | Masked `.env` CRUD & live Gemini test | Admin / Key | Rejects unknown keys & control chars (`422`) |
| `/api/logs/recent`, `/api/database/status`, `/api/worker/{status,start,stop}` | `GET`, `POST` | Logs buffer, DB health, worker control | Admin / Key | `401/403` |
| `/api/cde/*` (22 routes) | Mixed | `health`, `icp`, `icps`, `companies`, `runs`, `runs/{id}/*`, `batch`, `clients/*` | User (health/icp public) | 5 credits/company; 3 credits/client scan; `404` cross-tenant |
| `/api/email/*` (38 routes) | Mixed | `config`, `test-connection`, `sender-profiles`, `leads/eligible`, `campaigns/*`, `messages/*`, `followups/*`, `automations`, `suppressions`, `logs`, `worker/*`, `unsubscribe/{token}` | User or Key (unsub public) | `email_outreach_enabled` gate; 1 credit/draft; `DELETE /suppressions` & `POST /worker/process` admin/key only |

**Representative Request (`POST /api/scrape`):**
```json
{
  "country": "India",
  "state": "Odisha",
  "city": "Bhubaneswar",
  "category": "Digital Marketing",
  "limit": 10,
  "phone_required": true,
  "multi_locality": false,
  "batch_size": 10,
  "run_cde_top_n": 1
}
```

---

## Section 13: Database and Data Storage

- **Primary & Ultimate Database — Supabase (PostgreSQL):** Defined in `supabase_schema.sql` (702 lines) with **29 tables**, indexes, and **service-role-only RLS** enabled on Auth/SaaS tables (19–29). Supabase PostgreSQL (paired with Supabase GoTrue Auth) is the primary and target canonical database of the platform (`app/services/supabase_client.py` syncs rows over PostgREST when `USE_SUPABASE=true`).
- **Local Embedded Runtime Fallback (SQLite WAL):** In the current local development workspace (`USE_SUPABASE=false` / missing Supabase credentials), `app/services/persistence.py` persists locally to SQLite 3 in **WAL mode** (`data/dakini_discovery.db`) with `threading.RLock()` synchronization and safe additive `ALTER TABLE` migrations inside `init_db()`.

| Group | Tables |
|---|---|
| **Core Scraper & Evidence (1–7)** | `companies`, `company_evidence`, `domain_policy`, `discovered_urls`, `crawl_frontier`, `research_runs`, `research_checkpoints` |
| **CDE & Campaigns (8–12)** | `cde_runs`, `cde_events`, `campaign_icps`, `campaign_companies`, `company_clients` |
| **Email Outreach (13–18)** | `email_sender_profiles`, `email_campaigns`, `email_messages`, `email_suppressions`, `email_events`, `email_followups` *(plus `email_automation_rules`, `crm_destinations`, `crm_export_logs` in SQLite)* |
| **Auth (19–21)** | `users` *(UUID PK; passwordless shadow rows for Supabase Auth)*, `user_sessions`, `auth_rate_limits` |
| **SaaS Billing & Quotas (22–29)** | `subscription_plans`, `user_subscriptions`, `usage_periods`, `usage_ledger`, `active_jobs`, `api_request_windows`, `payment_transactions`, `plan_change_requests` |

- **File-Based Storage:** Per-user exports (`data/exports/<user_id>/`), CDE run artifacts (`data/cde_runs/`), static evidence corpus (`data/evidence/sarvam/`), rotating JSONL logs (`data/logs/dakini_execution.jsonl`).
- **In-Memory Only:** `_RECENT_LOGS` (`deque(maxlen=500)`), `_ROBOTS_CACHE`, `_FAILED_GEMINI_KEYS`, `_DOMAIN_ACCESS_TIMESTAMPS`.

---

## Section 14: Error Handling and Reliability

| Failure Scenario | Implemented Handling |
|---|---|
| Invalid input / malformed schema | FastAPI / Pydantic returns `422`; explicit domain checks return `400` |
| Missing Supabase / payment / CDE dist config | Honest `503` (never fakes login, payment success, or UI) |
| External search engine failure / block | Skips engine and falls through `Bing → Yahoo India → DDG HTML → DDG Lite`; returns `[]` |
| Target site timeout / SSRF / CAPTCHA / `robots.txt` | Blocked cleanly in `crawl_policy.py` / `crawler.py` (1 retry on `5xx`, **no** retry on `429`) |
| Gemini `401/403` / `429` / timeout / invalid JSON | Caches rejected key, retries up to `2×`, trims oversized prompts once, tries fallback model, then falls back cleanly to regex / `NullProvider` / template emails |
| Partial / crashed scrape or CDE job | `settle_job_quota()` charges only delivered leads and refunds unused credits; stale jobs auto-release after `SAAS_STALE_JOB_MINUTES=60` |
| Ambiguous SMTP post-`DATA` disconnect | Marked `ambiguous`; automatic retry suppressed to avoid double-sending |
| CRM / webhook `429` / `5xx` / timeout | Linear retry (`0.5s * (attempt + 1)`, `max_retries=2` CRM, `1` batch/ping) |
| Unhandled backend exception | Caught by `ExecutionLoggingMiddleware`, logged as `HTTP_REQUEST_ERROR` with `X-Request-ID`, returns `500` without leaking secrets |
| Session expiry (`401`) on frontend | `auth_client.js` and `frontend/src/api.ts` redirect cleanly to `/login?next=...` |

---

## Section 15: Security and Configuration

- **Secret Hygiene:** Secrets stay exclusively in `.env` (already excluded by `.gitignore`). `env_config.py` masks values (`••••••••XXXX`), `logging_config.py` redacts keys/tokens in logs, and Gemini keys travel in `x-goog-api-key` headers.
- **CORS:** Main FastAPI app (`app/main.py`) does **not** attach `CORSMiddleware` (same-origin default). Standalone `app/cde/api.py:create_app()` allows `origins=["*"]` with `allow_credentials=False`.
- **Auth & Access Controls:** `AUTH_PROVIDER=supabase` validates JWTs directly with Supabase GoTrue; `HttpOnly` + `SameSite=Lax` + configurable `AUTH_COOKIE_SECURE`; Origin/Referer CSRF check on cookie unsafe methods; persistent brute-force rate limiting (`auth_rate_limits` in local mode); strict `tenant_id` isolation (`404` on cross-tenant IDs); admin/API-key gating (`hmac.compare_digest`).
- **SSRF & Path Traversal Protection:** `crawl_policy.py` blocks private/loopback/metadata IP ranges; `/api/download` strictly restricts paths inside `DATA_DIR` to `.csv`/`.xlsx` files owned by the caller.
- **Security Limitations:** No secret vault/KMS integration; `AUTH_COOKIE_SECURE=false` for local HTTP (must be `true` in HTTPS prod); SSL `verify=False` fallback on broken cert sites in `crawler.py`; previously shared `GEMINI_API_KEY` should be rotated before public deployment.

### Safe `.env.example` Template (Placeholders Only)
```env
# AI (shared by Scraper, CDE & Email)
GEMINI_API_KEY=your-gemini-api-key-here
GEMINI_MODEL=gemini-3.8-flash
CDE_LLM_PROVIDER=gemini
CDE_GEMINI_MODEL=gemini-3.8-flash
EMAIL_LLM_PROVIDER=auto
EMAIL_LLM_MODEL=

# Supabase Auth & Optional Cloud DB
AUTH_PROVIDER=supabase
SUPABASE_URL=https://your-project-id.supabase.co
SUPABASE_ANON_KEY=your-supabase-anon-key
SUPABASE_SERVICE_ROLE_KEY=your-supabase-service-role-key
SUPABASE_KEY=your-supabase-service-role-or-anon-key
USE_SUPABASE=false

# Database & Security
DATABASE_PATH=data/dakini_discovery.db
APP_PUBLIC_BASE_URL=http://127.0.0.1:8000
AUTH_COOKIE_SECURE=false
AUTH_COOKIE_SAMESITE=lax
AUTH_ADMIN_EMAILS=
EMAIL_OUTREACH_API_KEY=

# Pricing & Payment (dakini-ai.com: INR + Razorpay)
SAAS_BILLING_CURRENCY=INR
PAYMENT_PROVIDER=razorpay
RAZORPAY_KEY_ID=
RAZORPAY_WEBHOOK_SECRET=

# SMTP (Email Outreach & Local Auth Emails)
SMTP_HOST=
SMTP_PORT=587
SMTP_SECURITY=starttls
SMTP_USERNAME=
SMTP_PASSWORD=
EMAIL_FROM_ADDRESS=
EMAIL_DAILY_LIMIT=50
```

*(See [.env.example](.env.example) for the complete variable list including crawler, discovery, auth TTL, and per-plan quota overrides.)*

---

## Section 16: Installation and Local Setup

**Prerequisites:** Python `3.10+` (tested on `3.14.5`), Node.js `18+` (only to rebuild `frontend/`).

```powershell
# 1. Clone (if setting up fresh)
git clone https://github.com/swastik-mishra25/geographical_scraping_system_updated-gemini-logging-integration.git
cd geographical_scraping_system_updated-gemini-logging-integration

# 2. Virtual environment & backend dependencies
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt

# 3. Frontend build (dist/ already built locally; rebuild only after frontend/src edits)
Set-Location frontend; npm install; npm run build; Set-Location ..

# 4. Environment configuration
Copy-Item .env.example .env
# Populate GEMINI_API_KEY, SUPABASE_URL, SUPABASE_ANON_KEY (and optional SMTP_* / RAZORPAY_*)

# 5. Start server (auto-initializes SQLite DB)
.\.venv\Scripts\python.exe run.py
# Production stability mode: .\.venv\Scripts\python.exe run.py --no-reload --port 8000
```

**Access URLs:** `/` (Dashboard), `/login`, `/signup`, `/pricing`, `/usage`, `/subscription`, `/profile`, `/api-docs`, `/cde`, `/docs`.

**Common Setup Issues:**
- *Port 8000 busy:* Use `--port 8001` or `--kill`.
- *HTTP `503` on `/api/auth/login`:* `AUTH_PROVIDER=supabase` requires `SUPABASE_URL` + `SUPABASE_ANON_KEY` (or set `AUTH_PROVIDER=local` for offline dev).
- *HTTP `503` on `/cde`:* Run `cd frontend; npm run build` so `frontend/dist/index.html` exists.
- *Gemini read timeout on `gemini-3.8-flash`:* Set `GEMINI_MODEL=gemini-3.5-flash-lite` and `CDE_GEMINI_MODEL=gemini-3.5-flash-lite`.

---

## Section 17: Execution Workflow

```mermaid
sequenceDiagram
    actor User
    participant UI as Browser (/ or /cde)
    participant Auth as auth_api.py + Supabase
    participant Quota as usage.py (SQLite)
    participant Orch as orchestrator.py
    participant Ext as Search / Target Sites / Gemini
    participant DB as Supabase PostgreSQL / SQLite Cache
    participant Log as logging_config.py

    User->>UI: 1. Open app, enter City + Category + Limit
    UI->>Auth: 2. Verify session (GET /api/auth/me)
    Auth-->>UI: User + Plan + Remaining Credits
    User->>UI: 3. Click "Start Geographical Scrape"
    UI->>Orch: 4. POST /api/scrape (with X-Request-ID)
    Orch->>Quota: 5. reserve_job_quota() [BEGIN IMMEDIATE]
    Quota->>DB: Lock active_jobs + usage_ledger
    Orch->>Log: Emit SCRAPE_RUN_STARTED
    Orch->>Ext: 6. Search (Bing -> Yahoo -> DDG)
    par Concurrent ThreadPoolExecutor
        Orch->>Ext: 7. Crawl public sites (SSRF + robots)
        Orch->>Ext: 8. Gemini extract (or Regex fallback)
        Orch->>Orch: 9. Classify, Verify PIN/STD, Validate, Score
    end
    Orch->>Orch: 10. IndexedDeduplicator Merge & Rank
    Orch->>DB: 11. save_companies_batch (tenant-isolated) + CSV export
    opt run_cde_top_n > 0
        Orch->>DB: 12. Trigger 6-stage LangGraph CDE runs
    end
    Orch->>Quota: 13. settle_job_quota() (refund unused credits)
    Orch->>Log: Emit SCRAPE_RUN_COMPLETED & HTTP_REQUEST
    Orch-->>UI: 14. ScrapeResponse JSON (+ optional /cde redirect)
    UI-->>User: Render counts, scored table, exports & updated credits
```

---

## Section 18: Deployment Architecture

- **No PaaS / Kubernetes / Main App Dockerfile Found:** The repository does **not** include a root `Dockerfile`, `Procfile`, `render.yaml`, or CI/CD workflow.
- **Included Container Config:** Only `searxng/docker-compose.yml` (`searxng/searxng` + `valkey/valkey:9-alpine` on port `8080`), which is **not currently integrated** into `app/`.
- **Production Run Commands:**
  - Frontend build: `cd frontend && npm install && npm run build`
  - Backend start: `.venv/Scripts/python.exe run.py --host 0.0.0.0 --port 8000 --no-reload` (or `uvicorn app.main:app --host 0.0.0.0 --port 8000`)
- **Required Production Settings:** `AUTH_COOKIE_SECURE=true`, HTTPS reverse proxy (Nginx/Caddy), `APP_PUBLIC_BASE_URL` & `EMAIL_PUBLIC_BASE_URL` set to `https://your-domain`, `SUPABASE_URL` / `SUPABASE_ANON_KEY`, `GEMINI_API_KEY`, strong `EMAIL_OUTREACH_API_KEY`, and Supabase Dashboard redirect URLs.

---

## Section 19: Testing and Validation

### 19.1 Test Files Present in Repository (`tests/`)
- **SaaS & Auth:** `test_supabase_auth.py`, `test_auth.py`, `test_subscriptions_usage.py`, `test_saas_integration.py`
- **Core Scraper & API:** `test_api.py`, `test_scoring.py`, `test_phone_extraction.py`, `test_ai_extraction.py`, `test_gemini_fallback.py`, `test_campaign_telemetry.py`, `test_webhook_batch_pipeline.py`, `test_crm_service.py`, `test_env_config.py`, `test_execution_logging.py`
- **CDE Subsystem:** `test_cde_integration.py`, `test_client_discovery.py`, `test_post_scrape_cde_flow.py`, `tests/cde/{conftest,test_agents_unit,test_metrics,test_providers_api,test_supervisor_state}.py`
- **Email Outreach:** `test_email_outreach.py` (uses loopback RFC 5321 SMTP server)
- **Live / Network-Dependent:** `test_autonomous_system.py`, `test_autonomous_worker.py`, `test_backend.py`

### 19.2 Execution Command & Latest Verified Status
```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_supabase_auth.py tests/test_auth.py tests/test_subscriptions_usage.py tests/test_saas_integration.py tests/test_env_config.py tests/test_post_scrape_cde_flow.py tests/test_email_outreach.py tests/test_ai_extraction.py tests/test_client_discovery.py tests/test_cde_integration.py tests/test_api.py tests/test_execution_logging.py tests/cde/ -v
```
- **Latest Verified Offline Results:** `test_supabase_auth.py` (**2/2**), `test_auth.py` + `test_subscriptions_usage.py` + `test_saas_integration.py` (**16/16**), `test_cde_integration.py` (**10/10**), `test_api.py` (**8/9** — only `test_architecture_endpoints` fails because `docs/architecture_diagram.html` & `architecture_diagram.svg` are missing from the source zip), plus passing `test_env_config`, `test_email_outreach`, `test_ai_extraction`, `test_client_discovery`, `test_post_scrape_cde_flow`, `test_execution_logging`, and `tests/cde/`.
- **Recommended Additional Tests (Not Yet Present):** Live end-to-end Supabase Auth smoke tests against a staging project, Razorpay checkout webhook sandbox test, and load testing for concurrent SQLite writes.

---

## Section 20: Limitations and Future Improvements

### Existing Limitations (Verified in Code)
1. **Public HTML Search Volatility:** Bing, Yahoo India, and DuckDuckGo HTML parsing has no SLA and can break or trigger CAPTCHAs.
2. **India-Calibrated Validation:** Phone, PIN, and STD rules target Indian formats only.
3. **Local SQLite Runtime Fallback:** Currently `app/services/persistence.py` writes to SQLite WAL (`data/dakini_discovery.db`) when `USE_SUPABASE=false`; `BEGIN IMMEDIATE` and `RLock()` serialize single-node writes until full Supabase PostgreSQL runtime switching is wired.
4. **Fixed/Linear Retry Delays:** External APIs retry with fixed (`0.5s`, `1.5s`) or linear sleeps rather than jittered exponential backoff honoring `Retry-After`.
5. **Unconfigured Credentials & Missing Assets:** `SUPABASE_URL`/`SUPABASE_ANON_KEY`, `SMTP_*`, `RAZORPAY_*`, and missing diagram assets (`docs/architecture_diagram.html`, `architecture_diagram.svg`) require operator action.
6. **Payment Checkout SDK Wiring:** Hosted checkout session creation (Razorpay Orders / Stripe Checkout) is stubbed pending merchant credentials.
7. **Unpinned Optional SDKs:** `anthropic` and `openai` are not in `requirements.txt`.
8. **No Built-in Monitoring / Alerting Stack:** Only console logs, rotating JSONL files, and an in-memory 500-entry ring buffer exist.

### Proposed Future Improvements
- Add official Search API adapter (Tavily / Brave / SerpApi) as primary discovery engine.
- Upgrade retries to jittered exponential backoff respecting `Retry-After`.
- Complete full read/write runtime cutover from the local SQLite WAL fallback to the primary **Supabase (PostgreSQL)** database (+ Redis for distributed rate-limiting/locks) for multi-node scaling.
- Implement weighted priority job queues for `priority_processing=True` tiers.
- Add live Razorpay Orders / Stripe Checkout SDK integration.
- Expand phone/PIN validation beyond India for global geographical scraping.
- Add token-based cost guardrails aligned to plan margins alongside flat action credits.

---

## Section 21: Glossary and Technical Terminology

- **Geographical Scraping:** Automated discovery and extraction of business profiles tied to specific countries, states, cities, and localities.
- **Lead Generation:** Identifying qualified prospective B2B companies with verified contact details.
- **API / Endpoint:** Structured HTTP route (e.g., `POST /api/scrape`) exposing backend functionality via JSON.
- **Data Normalization:** Standardizing raw strings (phone numbers to `+91...`, domains without `www.`, legal suffixes stripped from names) for consistent comparison.
- **Data Enrichment:** Augmenting discovered URLs with crawled page content, emails, services, decision makers, and CDE research briefs.
- **Deduplication (`IndexedDeduplicator`):** Hash-indexed O(1) detection and attribute merging so repeated entities appear once without losing evidence.
- **Lead Scoring:** Calibrated numeric ranking (`0–100`) evaluating contact reachability, geography, industry fit, and authority.
- **Pydantic:** Python library enforcing runtime type validation and JSON schema generation for FastAPI requests/responses.
- **LLM (Large Language Model):** AI model (here Google Gemini) used to extract structured fields, synthesize evidence, and draft personalized outreach text.
- **Prompt Engineering / Structured Output:** Constructing strict JSON-schema instructions so LLM output parses reliably into typed Python objects.
- **Logging (`dakini_execution.jsonl`):** Structured event recording (`INFO`/`ERROR` + `request_id` + redacted details) for debugging and traceability.
- **Exception Handling & Fallback:** Catching failures (timeouts, `429`, bad keys) and degrading gracefully to regex/deterministic alternatives without crashing.
- **Concurrent Processing (`ThreadPoolExecutor`):** Running multiple independent website crawls/extractions in parallel threads to cut total run latency.
- **Supabase (PostgreSQL):** The platform's **primary and ultimate database** (`supabase_schema.sql`, 29 tables + RLS) paired with Supabase GoTrue Auth; currently mirrored over PostgREST when `USE_SUPABASE=true`, with SQLite WAL serving as the embedded local runtime fallback.
- **Shadow Profile:** Passwordless local SQLite `users` record keyed by Supabase UUID to maintain foreign keys for subscriptions, quotas, and tenant isolation.
- **Atomic Reserve → Settle → Refund:** Transaction pattern (`BEGIN IMMEDIATE`) locking credits before work starts and refunding unused/failed allowances idempotently on completion.
- **SSRF (Server-Side Request Forgery):** Attack where a crawler is tricked into fetching private/internal/metadata IPs; blocked by `crawl_policy.py`.
- **WAL (Write-Ahead Logging):** SQLite journaling mode improving concurrent read/write throughput.
- **RLS (Row Level Security):** PostgreSQL policy restricting table rows by role (`service_role` in `supabase_schema.sql`).

---

## Section 22: Post-v2.0 Implementation Delta & Production Hardening Update

> **Preservation Note:** Sections 1–21 above are preserved verbatim from Version `2.0`. This section documents verified changes added after `2026-12-22` (Phases 1–6 L1 Launch Gate hardening & QA defect fixes) so that every architectural detail matches the current workspace on `2026-12-23`.

| Area | Verified Change / Current State (`2026-12-23`) | Key Files |
|---|---|---|
| **Route Count** | Increased from `152` → **`168` HTTP-method routes** (added legal routes, `/metrics`, `/api/payments/checkout`, `/api/invoices*`, `/api/wallet*`, `/api/subscription/dunning`, `/api/admin/audit*`) | `app/main.py`, `app/saas_api.py` |
| **Diagram Assets** | Created missing `docs/architecture_diagram.html` & `architecture_diagram.svg` (`test_api.py` now **9/9**) | `docs/architecture_diagram.html`, `architecture_diagram.svg` |
| **Deployment & CI/CD** | Added multi-stage non-root `Dockerfile`, `docker-compose.yml`, `Procfile`, `render.yaml`, `.github/workflows/ci.yml` (`--cov=app`); added `gunicorn`, `psycopg[binary]`, `razorpay`, `slowapi`, `sentry-sdk[fastapi]`, `prometheus-fastapi-instrumentator`, `pytest-cov` to `requirements.txt` | `requirements.txt`, `Dockerfile`, `.github/workflows/ci.yml` |
| **Security Middleware & Legal Routes** | Added `ProxyAwareRateLimitMiddleware` (`429` + `Retry-After`, `120/20/30` RPM), `PayloadSizeLimitMiddleware` (`5 MB` `413`), `SecurityHeadersMiddleware` (CSP/HSTS/XFO/nosniff/Referrer/Permissions), `RequestTimeoutMiddleware` (`120s`/`300s` `504`), explicit CORS via `get_cors_origins()`, and 5 legal HTML pages (`/privacy`, `/terms`, `/refund`, `/cookies`, `/acceptable-use`) | `app/services/security.py`, `app/services/legal_pages.py` |
| **Billing, GST, Wallet & Dunning** | Live `RazorpayPaymentProvider` (lazy SDK orders + `X-Razorpay-Signature` HMAC + `PAYMENT_WEBHOOK_MAX_AGE_SECONDS=300` replay guard), GST CGST/SGST/IGST/export HTML + pure-Python PDF 1.4 invoicing (`GST_RATE_PCT=18`, `COMPANY_STATE=Karnataka`, `GST_PRICES_INCLUSIVE=true`), PAYG `credit_wallets`/`credit_topups` (`PAYG_CREDIT_UNIT_PRICE=1.0`), `dunning_events` (`(1, 3, 7)`d retry, `7`d grace) | `app/services/payment.py`, `app/services/invoices.py`, `app/services/wallet.py`, `app/services/dunning.py` |
| **Observability & Audit Trail** | Conditional `init_sentry()` with PII/secret scrubbing, `/metrics` Prometheus `0.0.4` (optional `METRICS_TOKEN`), `LOG_FORMAT=json` stdout + `LOG_REDACT_PII=true`, SHA-256 hash-chained `audit_chain` | `app/services/observability.py`, `app/logging_config.py`, `app/services/audit_log.py` |
| **QA & Tenant-Isolation Fixes** | Fixed `webhook_batch_pipeline.py` bugs, placeholder URL check in `supabase_client.py`, cross-tenant CRM export scoping (`tenant_id` / `owner_user_id` in `app/main.py` & `crm_service.py`), threadpool `ContextVar` logging (`scope["state"]["user"]`), added `scripts/verify_l1_launch_gate.py` | `app/services/crm_service.py`, `app/services/webhook_batch_pipeline.py`, `scripts/verify_l1_launch_gate.py` |
| **Schema & Test Verification** | `supabase_schema.sql`: **`29` unique tables** (`62` DDL `CREATE TABLE IF NOT EXISTS` statements + RLS). Local SQLite fallback `data/dakini_discovery.db`: `761,856` bytes, `34` tables. Latest verified runs: **`156/156` offline pytest passed** + **`8/8` CRM live E2E passed** | `supabase_schema.sql`, `tests/` |

*(Note: `app/config.py` code default for `GEMINI_MODEL` is `gemini-3.8-flash`; the local `.env` overrides it to `gemini-3.5-flash-lite`.)*

---

## Section 23: Complete End-to-End User Workflow & Sequence Flow

This sequence traces the complete 27-step SaaS lifecycle across **System 1 (Geographical Lead Scraper)**, **System 2A (CDE 6-Stage LangGraph Pipeline — zero email code inside `app/cde/`)**, and **System 2B (AI Personalized Email Outreach)**, backed by **Supabase PostgreSQL** as the primary & ultimate database (with local SQLite WAL as runtime fallback when `USE_SUPABASE=false`).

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

### Interaction Summary & Execution Mode

- **Sequential Path:** Middleware chain → Pydantic/quota validation → Atomic credit reservation → Query generation → Deduplication → Scoring → Credit settlement/refund → Final JSON response.
- **Concurrent Path:** System 1 website crawling & Gemini extraction (`ThreadPoolExecutor`, `CRAWLER_MAX_CONCURRENCY=24`); System 2A CDE research (`ThreadPoolExecutor(max_workers=2)`, `Semaphore(2)`); CRM webhook flushing (`DEFAULT_WEBHOOK_BATCH_SIZE=10`).
- **Credit Coupling (`app/services/plans.py`):** System 1 = `1 cr/delivered lead` (unused/failed auto-refunded); System 2A = `5 cr/company dossier` (flat across retries) & Client Finder = `3 cr/scan`; System 2B = `1 cr/draft`; CSV/Excel = `0 cr` (counted against daily export cap).

---

## Section 24: Key Users, Customer Segments & Use Cases

> *Note: Reflects **target and potential** segments aligned to implemented features. No existing paying customer base is claimed.*

| Customer Segment | Core Pain Point | Primary Systems Used | Business Value | Buyer Role | Est. Willingness to Pay (INR/mo) | Usage Frequency |
|---|---|---|---|---|---|---|
| **B2B Sales & SDR Teams** | Manual prospecting, bounced numbers, disconnected tools | System 1 + 2A + 2B | Verified local lists + grounded icebreakers | Team Lead / VP Sales | ₹4,999–₹19,999 | Daily / Weekly |
| **Digital Marketing & Lead-Gen Agencies** | Repetitive city/locality list building + CRM handoff | System 1 (campaigns, Excel, CRM) | Repeatable regional lead pipeline | Agency Owner | ₹1,999–₹19,999 | Weekly |
| **Growth & Acquisition Teams** | Scaling outbound in Tier-1/2/3 Indian cities affordably | System 1 + Client Finder + 2B | Lower CAC per qualified SMB lead | Head of Growth | ₹7,999–₹25,000 | Weekly / Bi-weekly |
| **BD Analysts & Researchers** | Collecting cited company profiles across fragmented sites | System 2A (CDE dossier) | Evidence-backed account briefs | Analyst / Manager | ₹1,999–₹7,999 | Per-project / Weekly |
| **SaaS Operators** | Monetizing scraping workflows with strict tenant isolation | Auth + Plans + Razorpay + GST | Metering, billing & audit trail built-in | Founder / Admin | Custom / Enterprise | Continuous |
| **Enterprise RevOps** | High-volume enrichment, SLAs, CRM sync & governance | Full Platform + API + Webhooks | Governed pipeline w/ audit chain | RevOps / CTO | ₹49,999+ (Custom) | Continuous / API |

- **Primary ICP:** Indian B2B digital marketing / lead-gen agencies and SMB sales teams (5–50 seats) needing INR/GST billing, `+91`/PIN-verified regional leads, and CRM-ready exports without USD per-seat enterprise software pricing.
- **Secondary ICP:** Growth teams and BD analysts leveraging System 2A CDE dossiers.

---

## Section 25: Complete Third-Party API & Integration Inventory

Classifications: **ACTIVE** (default runtime), **OPTIONAL** (implemented, requires env credentials), **PARTIAL** (stub/adapter missing pinned SDK), **LEGACY/INACTIVE** (referenced only in config/docs/manifest), **PLANNED** (not yet implemented).

| Component / API | Purpose | Actual Implementation | Authentication | Data Exchanged | Cost Model | Status |
|---|---|---|---|---|---|---|
| **Bing / Yahoo India / DDG HTML** | Public web discovery | `app/services/public_web_discovery.py` | None | Queries → SERP HTML | Free (no SLA; ban/CAPTCHA risk) | **ACTIVE** |
| **Google Gemini REST API** | Extraction, CDE, email drafting | `requests`/`httpx` `v1beta` (`app/services/extraction.py`, `app/cde/llm.py`) | `GEMINI_API_KEY` | Prompts/text → JSON/MD | `$0.30` in / `$2.50` out per 1M (`3.5 Flash-Lite`) | **ACTIVE** *(key set)* |
| **Tavily Search API** | Optional CDE web research | `app/cde/research_providers.py` (`31` `tavily` refs across `app/`) | `TAVILY_API_KEY` | Queries → snippets/URLs | `$0.008`/cr PAYG (1k free/mo) | **OPTIONAL** |
| **Anthropic / OpenAI** | Optional CDE LLM adapters | `app/cde/llm.py` (`1` import ref each; **not in `requirements.txt`**) | API key | Prompts → text | Pay-per-token | **PARTIAL** |
| **LangGraph / LangChain Core** | 6-stage CDE workflow | `app/cde/supervisor.py` | Local OSS | State dict | Free (OSS) | **ACTIVE** |
| **Supabase Auth (GoTrue)** | Primary JWT/session auth | `app/services/supabase_auth.py` | `SUPABASE_URL`, `ANON_KEY`, `SERVICE_ROLE_KEY` | Credentials/JWT → session | Free / Pro `$25/mo` | **OPTIONAL** *(creds empty locally)* |
| **Supabase PostgreSQL / PostgREST** | **Primary & ultimate DB** (`29` unique tables, RLS) | `app/services/supabase_client.py`, `supabase_schema.sql` | `SUPABASE_KEY` / `SERVICE_ROLE_KEY` | JSON rows | Free / Pro `$25/mo` | **OPTIONAL** *(`USE_SUPABASE=false` locally)* |
| **SQLite 3 (WAL) / SQLAlchemy** | Local runtime fallback DB | `app/services/persistence.py` | File perms | All runtime tables | Free (embedded) | **ACTIVE** *(fallback)* |
| **Razorpay** | INR checkout + HMAC webhooks | `app/services/payment.py` (`41` refs) | `RAZORPAY_KEY_ID`/`SECRET`/`WEBHOOK_SECRET` | Paise orders / webhook events | `2% + 18% GST = 2.36%` | **OPTIONAL** *(creds empty)* |
| **Stripe Abstraction** | Alternate webhook stub | `app/services/payment.py` (`9` refs; no SDK) | `STRIPE_*` | Webhook JSON | N/A | **PARTIAL** |
| **SMTP** | Resets, dunning, System 2B outreach | `app/email_outreach/smtp_provider.py` (stdlib `smtplib`, `15s` timeout) | `SMTP_HOST`/`USERNAME`/`PASSWORD` | MIME emails | Provider-dependent | **OPTIONAL** *(creds empty)* |
| **HubSpot / Zoho / Webhook** | CRM lead batch sync | `app/services/crm_service.py`, `webhook_batch_pipeline.py` | Destination token/key | Batched lead JSON (`10`/batch) | Customer CRM | **OPTIONAL** |
| **Sentry / Prometheus** | Error tracking + `/metrics` | `app/services/observability.py` | `SENTRY_DSN`, optional `METRICS_TOKEN` | Scrubbed errors, counters | Free tier / OSS | **OPTIONAL** *(creds empty)* |
| **FastAPI / Uvicorn / Gunicorn / Pydantic** | API & ASGI server | `app/main.py`, `Dockerfile`, `Procfile` | N/A | HTTP / JSON | Free (OSS) | **ACTIVE** |
| **BeautifulSoup / Pandas / OpenPyXL** | Parsing & CSV/Excel | `crawler.py`, `exporter.py`, `export_db_to_excel.py` | N/A | HTML / `.csv` / `.xlsx` | Free (OSS) | **ACTIVE** |
| **React 19 / TS / Vite / Tailwind v4** | CDE SPA (`/cde`) | `frontend/package.json` → `frontend/dist/` | N/A | JSON over `/api/cde/*` | Free (OSS) | **ACTIVE** |
| **Overpass / Overture / SearXNG / Wikidata / SerpApi / DuckDB** | Legacy manifest/doc refs | `0` runtime calls for Overpass/SearXNG/DuckDB in `app/` | N/A | None | N/A | **LEGACY/INACTIVE** |
| **Redis / Celery / Paid Search SLA** | Distributed queues & rate limits | Not yet present | N/A | N/A | Future vendor cost | **PLANNED** |

---

## Section 26: Login, User Access Control & Security Assessment

### Access-Control Matrix

| Role / Caller | Public & Legal | Auth API | Scrape / Export / Data | CDE & Client Finder | Email Outreach | Billing / Invoices / Wallet | Admin & Audit Chain |
|---|---|---|---|---|---|---|---|
| **Guest** | `200` | Login/Signup (`20` RPM) | `401` | `401` | `401` | HMAC webhook only | `401` |
| **Free** | `200` | Own profile | Own tenant (`10/d`, `25/req`, CSV) | `1`/run; no CF | `403` | Plans / own invoices | `403` |
| **Starter** | `200` | Own profile | +Excel, CRM, multi-locality | `5`/run + CF | `403` | Checkout, wallet, invoices | `403` |
| **Professional** | `200` | Own profile | +Adv. filters, priority flag | `20`/run + CF | Allowed (`50/d` def.) | Checkout, wallet, invoices | `403` |
| **Enterprise** | `200` | Own profile | Custom quotas, `365d` history | `100`/run + CF | Allowed | Custom invoicing / SLA | `403` |
| **Admin (`AUTH_ADMIN_EMAILS`)** | `200` | Full self | Tenant-scoped / admin | Full | Full | Plan & dunning ops | `/api/admin/*` + `audit_chain` |

### Controls Summary
- **Implemented:** Password hashing (GoTrue + `hashlib.scrypt`), HttpOnly cookies, proxy-aware sliding-window rate limiter (`429` + `Retry-After`), `5 MB` payload cap (`413`), request timeout (`120s`/`300s` `504`), explicit CORS, security headers (CSP/HSTS/XFO/nosniff/Referrer/Permissions), HMAC Razorpay webhook + `300s` replay guard, SSRF/private-IP/`robots.txt` guard (`crawl_policy.py`), tenant-scoped CRM exports, SHA-256 hash-chained `audit_chain`, PII-redacted logs & Sentry scrubber, and 5 legal HTML pages.
- **Partially Implemented:** Live Supabase Auth/RLS runtime (`USE_SUPABASE=false` locally), CSRF protection (`SameSite` + CORS; no synchronizer token on all mutations), `AUTH_COOKIE_SECURE=false` in dev `.env`.
- **Missing / Recommended for Production:** Redis-backed distributed rate limiting, MFA/SSO, managed secret store, Cloudflare/WAF, automated backups, and CI CVE scanning (`pip-audit`/Trivy).

---

## Section 27: API Layer Validation & Data Validation Deep Dive

- **Request Schemas (`app/models.py`):** `ScrapeRequest` enforces `limit >= 1`, `batch_size >= 1`, `run_cde_top_n` `0..100` (further capped by plan `max_results_per_request`). `CampaignStartRequest` enforces `target_limit` `10..5000` (default `250`). Oversized bodies return **`413`** before parsing.
- **Syntactic vs. Independently Verified:**
  - *Live checked:* Website HTTP reachability + SSRF/private-IP check.
  - *Rule-table / syntactic only:* Indian mobile (`+91`, 10 digits) & STD/PIN prefix matching, email regex/junk filtering (no paid HLR phone ping or live SMTP mailbox verification).
  - *Evidence-backed heuristic:* HQ vs. branch vs. service-area classification, industry vertical, CDE decision-maker citations.
- **HTTP Status Matrix:** `400` (invalid state/param), `401` (unauthenticated), `403` (plan-locked / non-admin / quota), `404` (missing/other-tenant resource), `413` (`>5 MB`), `422` (Pydantic error), `429` (`rate_limit_exceeded` + `Retry-After`), `500` (unhandled exception w/ `X-Request-ID`), `503` (unconfigured external provider), `504` (`120s`/`300s` timeout).

---

## Section 28: Theoretical Load Capacity, Throughput & Scalability Model

> **All figures below are modeled theoretical estimates derived from source constants — NOT benchmarked results.** Never load-test live search engines or third-party websites.

- **Key Formulas (`app/config.py`):**
  - $T_{\text{site}} = 3 \times (1.8 + 0.05) + 0.65 \times 1.4 = \mathbf{6.46\text{ s}}$
  - Raw throughput (`CRAWLER_MAX_CONCURRENCY=24`): $24 / 6.46 = \mathbf{3.72\text{ cand/s}}$ (**13,375 cand/hr**)
  - Funnel yield $Y_{\text{final}} = 0.72 \times 0.78 \times 0.85 \times 0.68 = \mathbf{32.5\%}$ (`3.08` candidate URLs per qualified lead)
  - Raw qualified leads/hr: **~4,341** | Search-throttled steady state (`×0.40`): **~1,737 leads/hr** (**~13,893 per 8-hr day**; **~416,781 per 30-day active month**)
  - CDE (`Semaphore(2)`, ~32s/company): **~225 dossiers/hr** | Email Outreach: **`50 msgs/day`** default (`2s` inter-send delay)

| Scenario (Single-Node) | Concurrent Users | Target Leads / User | Total Leads | Candidates Needed | Est. Completion Time | Leads in 30 Min |
|---|---:|---:|---:|---:|---:|---:|
| **Small** | 1 | 25 | 25 | 77 | **0.8 min** | 25 |
| **Medium** | 5 | 50 | 250 | 770 | **6.5 min** | 250 |
| **Heavy** | 20 | 100 | 2,000 | 6,161 | **67.8 min** *(>300s HTTP cap)* | ~885 |
| **Enterprise** | 50 | 100 | 5,000 | 15,403 | **264.8 min (~4.4 hrs)** | ~566 |
| **Large Scale** | 100 | 100 | 10,000 | 30,807 | **848.4 min (~14.1 hrs)** | ~353 |

- **Storage Model:** `10.0 KB`/lead (`3.5 KB` core + `6.5 KB` evidence) → `10k` leads = **97.7 MB**, `100k` = **976.6 MB**, `1M` = **9.537 GB** *(exceeds Supabase Pro 8 GB included DB)*. `10k` CDE dossiers (`45 KB` each) = **0.429 GB**.
- **Scaling Path:** `1–10` users (1× container + live Supabase Pro) → `10–50` users (Redis + Celery/ARQ + official Search API) → `50–100` users (autoscaled API pods + worker pool + PG replica + S3/R2 exports) → `500+` users (multi-region priority queues + partitioning).

---

## Section 29: Pricing Architecture & Data Acquisition Costs (FinOps)

- **Official Vendor Baseline (`2026-12-23`, FX assumption **`1 USD = ₹86.00`**):**
  - Gemini 3.5 Flash-Lite: `$0.30`/1M in (`₹25.80`), `$2.50`/1M out (`₹215.00`)
  - Tavily PAYG: `$0.008`/cr (`₹0.69`/cr)
  - Razorpay India: `2% + 18% GST on fee = 2.36%` effective
  - Supabase Pro: `$25/mo` (`₹2,150/mo`) + assumed prod VPS (`₹2,150/mo`) = **`₹4,300/mo` fixed infra baseline** *(excl. salaries, CAC, support, legal, taxes)*
  - Direct infra share: `₹0.015`/candidate; Retry/failure buffer: **`+12%`** on AI tokens.

| Operation | Gemini (+12% retry) | Optional Tavily | Infra | Total Direct Cost | Credits | Cost / Credit |
|---|---:|---:|---:|---:|---:|---:|
| **1 Candidate** (`65%` AI share) | ₹0.0886 | ₹0.00 | ₹0.0150 | **₹0.1036** | — | — |
| **1 Qualified Lead** (`÷ 32.5%`) | ₹0.2729 | ₹0.00 | ₹0.0462 | **₹0.3191** | `1 cr` | **₹0.319** |
| **1 CDE Dossier (No Tavily)** | ₹2.13 | ₹0.00 | ₹0.25 | **₹2.38** | `5 cr` | **₹0.477** |
| **1 CDE Dossier (With Tavily, 6 cr)** | ₹2.13 | ₹4.13 | ₹0.25 | **₹6.51** | `5 cr` | **₹1.302** |
| **1 Client Finder Scan** | ₹1.01 | ₹0.00 | ₹0.15 | **₹1.16** | `3 cr` | **₹0.386** |
| **1 AI Email Draft** | ₹0.17 | ₹0.00 | ₹0.05 | **₹0.22** | `1 cr` | **₹0.222** |

| Candidate Volume | Est. Qual Leads | AI Cost | Infra | Total Direct Cost (`₹`) |
|---:|---:|---:|---:|---:|
| `100` | ~32 | ₹8.86 | ₹1.50 | **₹10.36** |
| `500` | ~162 | ₹44.30 | ₹7.50 | **₹51.80** |
| `1,000` | ~325 | ₹88.59 | ₹15.00 | **₹103.59** |
| `5,000` | ~1,623 | ₹442.95 | ₹75.00 | **₹517.95** |
| `10,000` | ~3,246 | ₹885.90 | ₹150.00 | **₹1,035.90** |

---

## Section 30: Profit Margin Analysis & Proposed INR Subscription Plans

Formula (`+15%` API headroom + `2.36%` Razorpay fee):
$$\text{Price} = \frac{\text{Direct Cost} \times 1.15}{1 - 0.0236 - \text{Target GM}}$$

| Target Gross Margin | Scrape-Only `1,000` Leads (`₹`) | Per Lead (`₹`) | Blended `1,000` Credits w/ Tavily (`₹`) | Per Credit (`₹`) |
|---:|---:|---:|---:|---:|
| **50%** | ₹770.35 | ₹0.77 | ₹1,356.24 | ₹1.36 |
| **60%** | ₹975.02 | ₹0.98 | ₹1,716.56 | ₹1.72 |
| **70%** | ₹1,327.77 | ₹1.33 | ₹2,337.61 | ₹2.34 |
| **80%** | ₹2,080.48 | ₹2.08 | ₹3,662.78 | ₹3.66 |

> **Margin Warning (`app/services/wallet.py`):** Default `PAYG_CREDIT_UNIT_PRICE=1.0` (`₹1.00/cr`) produces only **`33.0%` GM** on a 100% Tavily-heavy mix (`56.8%` without Tavily). Raise PAYG floor to **`₹1.98–₹2.20/cr`** OR price Tavily-backed CDE runs at **`10 credits/dossier`**.

| Proposed Plan | Monthly (ex-GST / incl. 18% GST) | Annual (-20%) | Credits | Daily / Conc. | Var. Cost (`100%`, T / noT) | RZP Fee | GM (`100%` T / noT) | GM (`65%` Avg, T) | Break-Even Subs (`₹4,300` infra) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Free** | ₹0 | ₹0 | 100 | 10 / 1 | ₹64.61 / ₹40.88 | ₹0 | CAC subsidy | CAC subsidy | — |
| **Starter** | **₹1,999** (₹2,359) | ₹19,190/yr | 1,000 | 50 / 2 | ₹646.11 / ₹408.75 | ₹47.18 | **65.3% / 77.2%** | **76.6%** | **4** |
| **Professional** | **₹7,999** (₹9,439) | ₹76,790/yr | 5,000 | 250 / 5 | ₹3,230.57 / ₹2,043.77 | ₹188.78 | **57.3% / 72.1%** | **71.4%** | **1** |
| **Business** | **₹19,999** (₹23,599) | ₹191,990/yr | 15,000 | 750 / 10 | ₹9,691.72 / ₹6,131.32 | ₹471.98 | **49.2% / 67.0%** | **66.1%** | **1** |
| **Enterprise** | **₹49,999** (₹58,999) | ₹479,990/yr | 40,000 | 2,000 / 20 | ₹25,844.60 / ₹16,350.20 | ₹1,179.98 | **45.9% / 64.9%** | **64.0%** | **1** |

*(Gross Margin excludes unverified fixed overheads: salaries, sales/marketing CAC, support, legal/CA compliance, and taxes.)*

---

## Section 31: Competitor Analysis & Feature Comparison

*Pricing checked `2026-12-23` (FX `1 USD = ₹86.00`).*

- **Apollo.io:** Free, Basic `$49/mo` ann (`$65` mo), Pro `$79/mo` ann (`$99` mo) per seat (`₹4,214–₹8,514`). Global B2B DB + sequences; weaker India hyper-local SMB depth.
- **Clay:** Flex `$50`, Launch `$185` (`$167` ann), Growth `$495` (`$446` ann). 75+ waterfall providers + AI research; steep cost & learning curve for SMBs.
- **Outscraper:** `$3/1k` Google Maps places + `$3/1k` emails/contacts (`~₹516/1k` combined). Cheap raw data; no 6-stage CDE, outreach, or INR/GST SaaS.
- **Bright Data:** Google Maps Scraper `$1.50/1k` records (`~₹129/1k`). Enterprise proxy SLA; developer infra only.
- **Hunter.io:** Starter `$49` (`$34` ann), Growth `$149`, Scale `$299` pooled. Strong email verification; no geo discovery or CDE.
- **Lusha:** Starter `~$49.90`, Pro `~$69.90`, Premium `~$399.90`/seat. Verified direct dials; costly per lead for bulk regional lists.

*(Full 17-row Feature Comparison Matrix comparing Dakini AI vs. all 6 competitors is included in [`DAKINI_AI_COMPLETE_TECHNICAL_BUSINESS_ANALYSIS.md`](./DAKINI_AI_COMPLETE_TECHNICAL_BUSINESS_ANALYSIS.md#112-17-row-feature-comparison-matrix).)*

---

## Section 32: Technical & Business Readiness Assessment

| Domain | Technical Readiness | Business Readiness | Key Justification |
|---|---|---|---|
| **Core Architecture / Backend / AI** | **Production Ready** | **Partially Ready** | Clean 2-system modularity, `168` routes, Gemini + regex fallback; needs `12/13` remaining industries activated |
| **Database & Auth** | **Partially Ready** | **Partially Ready** | `supabase_schema.sql` (`29` unique tables, RLS) & GoTrue code complete; live creds unset (`USE_SUPABASE=false`) |
| **Security & Observability** | **Partially Ready** | **Partially Ready** | Strong app-layer controls (`429`/`413`/`CSP`/`HMAC`/`audit_chain`); missing Redis RL, MFA, live Sentry & CVE CI |
| **Pricing & Payments** | **Partially Ready** | **Needs Improvement** | Razorpay + GST PDF + wallet + dunning wired; `PLAN_STARTER/PRO` unset & `PAYG=₹1.00/cr` risk; **0 live payments verified** |
| **Reliability & Scalability** | **Needs Improvement** | **Needs Improvement** | Public HTML search volatility, fixed retries, single-node SQLite lock past ~20 heavy users |
| **Testing & Deployment Config** | **Production Ready** *(offline)* | **Not Verified** *(live)* | `156/156` pytest + `8/8` CRM E2E + Docker/CI ready; live staging smoke & load benchmarks pending |

---

## Section 33: Risk Assessment & 4-Phase Engineering Roadmap

- **Top Risks:** **R1 (Critical):** Public HTML search bans/DOM breakage → add Tavily/Brave/SerpApi adapter. **R2 (Critical):** Tavily CDE margin erosion at `5 cr`/`₹1.00` PAYG → raise PAYG to `₹1.98–₹2.20/cr` or `10 cr/dossier`. **R3 (High):** SQLite lock & in-memory state → cut over to live **Supabase PostgreSQL** + Redis. **R4 (Critical pre-launch):** Empty prod secrets / `AUTH_COOKIE_SECURE=false` → enforce `scripts/verify_l1_launch_gate.py`. **R5 (High):** Legal/GSTIN/DPDP placeholders. **R6 (High):** Email deliverability/warmup. **R7 (High):** `300s` HTTP timeout on `>20`-user scrapes. **R8 (Medium):** Only `1/13` industries active.
- **4-Phase Roadmap:**
  1. **Phase 1 (Weeks 1–3, P0):** Live Supabase/Razorpay/SMTP/Sentry/GSTIN cutover, `AUTH_COOKIE_SECURE=true`, launch gate pass, margin-safe INR pricing & PAYG floor fix.
  2. **Phase 2 (Weeks 4–8, P1):** Redis + Celery/ARQ async queue, SLA-backed Search API adapter, jittered exponential backoff w/ `Retry-After`, synthetic load tests & `pip-audit`/Trivy CI.
  3. **Phase 3 (Weeks 9–12, P1):** Activate top 5–8 Indian B2B industry presets, guided onboarding wizard, annual billing toggle & usage alerts.
  4. **Phase 4 (Months 4–6, P2):** Live SMTP/MX & HLR phone verification, HubSpot/Zoho OAuth, global country validation, token-level cost guardrails.

---

## Section 34: Strategic Recommendations, References & Calculation Assumptions

### Strategic Recommendations
1. Focus initial GTM on **Indian B2B agencies & SMB sales teams** needing `+91`/PIN-verified regional leads with INR/GST billing — avoid competing head-on with Apollo's US/EU enterprise database first.
2. Protect unit economics **before** activating Razorpay live charges (re-price Tavily CDE or raise `PAYG_CREDIT_UNIT_PRICE` ≥ `₹1.98/cr`).
3. Maintain strict metered quotas and move heavy scrapes (`>50` leads) to async background jobs.
4. Pair public search fallback with one official SLA-backed Search API for paid tiers.
5. Market **System 2A / 2B governance separation** (zero auto-send in `app/cde/`, mandatory approval + permanent suppression) as an enterprise trust advantage.

### Official References (Verified `2026-12-23`)
- Google Gemini API Pricing: `https://ai.google.dev/gemini-api/docs/pricing`
- Razorpay India Pricing: `https://razorpay.com/pricing/`
- Supabase Pricing: `https://supabase.com/pricing`
- Tavily API Pricing: `https://tavily.com/pricing`
- Apollo.io Pricing: `https://www.apollo.io/pricing`
- Clay Pricing: `https://www.clay.com/pricing`
- Outscraper Pricing: `https://outscraper.com/pricing/`
- Bright Data Web Scraper Pricing: `https://brightdata.com/pricing/web-scraper`
- Hunter.io Pricing: `https://hunter.io/pricing`
- Lusha Pricing: `https://www.lusha.com/pricing/`
- Dakini AI Reference Pricing: `https://dakini-ai.com/`

### Key Calculation Assumptions
- **FX:** `1 USD = ₹86.00` *(modeling assumption)*.
- **Throughput:** `T_site = 6.46s`, `Y_final = 32.5%`, `AI_SHARE = 65%`, public-SERP throttle `×0.40` *(theoretical, not benchmarked)*.
- **Costs:** `+12%` retry buffer on Gemini tokens, `+15%` API headroom, blended credit mix (`55%` scrape / `25%` CDE / `10%` CF / `10%` email), fixed infra baseline `₹4,300/mo` *(excl. salaries, CAC, support, legal, CA, taxes)*.

