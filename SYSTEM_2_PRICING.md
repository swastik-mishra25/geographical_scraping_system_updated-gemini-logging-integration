# System 2 Pricing Documentation — Dakini AI Customer Discovery Engine (CDE), Client Finder & AI Personalized Email Outreach

**Product Identified:** System 2 — **Dakini AI Customer Discovery Engine (CDE), Client Finder & AI Personalized Email Outreach**  
**Repository:** `geographical_scraping_system_updated-gemini-logging-integration`  
**Primary Codebase Scope:** **System 2A (`25` routes):** `app/cde/*` + `frontend/` (React 19 SPA at `/cde`) — *zero email-sending logic inside `app/cde/`* | **System 2B (`38` routes):** `app/email_outreach/*` (associated downstream outreach engine) | **Combined: `63` system-specific HTTP routes**  
**Shared Platform Infrastructure Scope (50% Allocation — No Double-Counting):** `app/auth_api.py`, `app/saas_api.py`, `app/services/{supabase_auth,supabase_client,plans,usage,payment,invoices,wallet,dunning,security,observability,audit_log}.py`  
**Pricing Verification Date:** `2026-12-24`  
**Currency:** **INR (`₹`)** for Indian customers *(USD reference shown at transparent assumption **`1 USD = ₹86.00`**)*

> **Independence & Honesty Note:** This document is completely self-contained and covers **only System 2** (CDE, Client Finder, and its associated AI Email Outreach module). System 1 (Geographical Lead Discovery & CRM) is documented separately in `SYSTEM_1_PRICING.md`. Shared infrastructure and lean fixed operational overhead are split **50% / 50%** between System 1 and System 2 so zero expenses are double-counted. Existing plan prices for `Starter` and `Professional` are currently unset (`None`) in `.env` — all proposed subscription prices below are **new, financially modeled recommendations**, clearly distinguished from verified vendor prices and existing code behavior.

---

## 1. Product Overview & Boundary Identification

The repository contains **two distinct commercial systems** running on one shared FastAPI + **Supabase (PostgreSQL + GoTrue Auth)** platform:
- **System 1 (separate product, excluded from cost/revenue here):** Geographical Lead Discovery & CRM (`/`, `/api/scrape`, `/api/campaign/*`, `/api/crm/*`).
- **System 2 (this document):** High-value **account intelligence and outbound personalization** composed of two tightly coupled sub-modules:
  - **2A · Customer Discovery Engine (CDE) & Client Finder:** 6-stage LangGraph research pipeline producing cited account dossiers, decision-maker lists, conflict detection, ICP scoring, priority ranking, and downstream client portfolio scans.
  - **2B · AI Personalized Email Outreach:** Consumes System 2A dossiers to generate grounded outreach drafts with eligibility checks, manual approval default, permanent opt-out suppression, follow-up scheduling, and SMTP sending.

### System 2 Purpose, Problem & Target Customers
- **Problem Solved:** Sales reps and BD analysts spend 30–60 minutes manually researching each high-ticket prospect, hunting for decision-makers, verifying client portfolios, and writing non-generic cold emails.
- **Target Customers:** B2B agencies, enterprise/mid-market sales teams, SaaS outbound teams, and BD analysts qualifying high-ACV accounts where deep evidence-backed research justifies higher per-account spend than bulk lead lists.
- **Core Value Proposition:** Turns raw domains/accounts into cited research briefs and approval-gated, evidence-grounded personalized outreach — with strict separation (`app/cde/` never auto-sends emails) for governance and compliance.

---

## 2. Functionality, Workflow & Primary Cost Drivers

### End-to-End Workflow
**Sign In & Quota Check → Target Domain / Account Input → 6-Stage LangGraph CDE Pipeline (Optional Tavily Search + Gemini Synthesis) → Cited Dossier, Decision-Makers & Conflict Flags → Optional Client Finder Portfolio Scan → Handoff to System 2B → Grounded AI Email Draft → Manual Approval Queue → Opt-Out & Cooldown Check → SMTP Dispatch & Follow-Ups**

### Verified System-Specific Capabilities & Cost Drivers
| Cost Driver | Verified Implementation Constant | Economic Impact |
|---|---|---|
| **CDE 6-Stage LLM Pipeline** | LangGraph DAG, `max_workers = 2`, `Semaphore(2)`, `default_max_retries = 2` | **Major AI token driver** (`~28k` input / `~5.5k` output tokens modeled per dossier) |
| **Optional Tavily Web Search** | `app/cde/research_providers.py` (`TAVILY_API_KEY`, currently empty in `.env`) | **Largest cost multiplier** when enabled (`+$0.048`/dossier = **`+₹4.13`/dossier**) |
| **Client Finder Scans** | `app/cde/client_discovery.py` (`3` credits in `plans.py`) | Moderate LLM driver (`~14k` input / `~2.5k` output tokens modeled) |
| **AI Email Drafting** | `app/email_outreach/email_generator.py` (`1` credit in `plans.py`) | Low per-draft LLM cost (`~2.2k` input / `~450` output tokens modeled) |
| **SMTP Email Dispatch** | `EMAIL_DAILY_LIMIT = 50` default, `2s` delay, `EMAIL_MAX_RETRIES = 3`, `30d` cooldown | Very low delivery cost (`₹0.0086–₹0.0138`/email via Amazon SES) |
| **Storage & React Workbench** | `~45 KB`/CDE dossier (JSON + MD + citations); React 19 SPA at `/cde` | Larger per-record storage than simple leads (`10k` dossiers ≈ `439.5 MB`) |

*(Code gap note: `app/cde/config.py` has `price_in_per_mtok = 0.0` and `price_out_per_mtok = 0.0` — internal cost telemetry is wired, waiting for operator token-rate configuration. Anthropic/OpenAI adapter SDKs are **not** pinned in `requirements.txt`.)*

---

## 3. Complete Operating Cost Analysis (System 2 Attributable)

### 3.1 Shared Infrastructure & Lean Fixed Overhead (50% Allocated to System 2)

| Expense Component | Provider | Full Monthly Pool (`100%`) | Free Tier / Limits | Basis | **System 2 Share (`50%`)** |
|---|---|---:|---|---|---:|
| **Backend Web Service** (`plan: standard`, 1 CPU / 2 GB RAM, `singapore` per `render.yaml`) | Render (Hobby workspace `$0`) | `$25.00` (**₹2,150**) | Hobby `$0` workspace; extra bandwidth `$0.15/GB` | **Verified** (`render.com`, `2026-12-24`) | **₹1,075.00** |
| **Primary Database & Auth** (29 tables, RLS, 8 GB DB, 100k MAUs, 250 GB egress, daily backups) | Supabase Pro | `$25.00` (**₹2,150**) | Free tier exists for dev/testing | **Verified** (`supabase.com`, `2026-12-24`) | **₹1,075.00** |
| **Error Monitoring** (5,000 errors/mo) | Sentry Developer | `$0.00` (**₹0**) | Free Developer tier (Team: `$29/mo` = ₹2,494) | **Verified** (`sentry.io`, `2026-12-24`) | **₹0.00** |
| **Domain, DNS & SSL** | Registrar / DNS | **₹150** | N/A | *Estimated* (`~₹1,800/yr`) | **₹75.00** |
| **Subtotal — Shared Infra** | — | **₹4,450.00** | Zero double-counting (`50% + 50% = 100%`) | — | **₹2,225.00/mo** |
| **Lean Fixed Ops Overhead** (maintenance, GST/accounting tools, email reputation monitoring) | Internal | **₹15,000.00** | Excludes founder salaries & paid ad CAC | *Estimated assumption* | **₹7,500.00/mo** |
| **Total Fixed Attributable Cost (System 2)** | — | — | — | — | **₹9,725.00/mo** |

### 3.2 Variable Unit Costs (Verified Vendor Rates + Modeled Token Assumptions)

- **Google Gemini 3.5 Flash-Lite (verified `ai.google.dev`, `2026-12-23`):** `$0.30/1M` input (**₹25.80/1M**), `$2.50/1M` output incl. thinking (**₹215.00/1M**), **`+12%` retry buffer**.
- **Tavily Search API (optional, verified `tavily.com/pricing`, `2026-12-23`):** **`$0.008`/credit PAYG (`₹0.688`/cr)**; 1,000 free credits/mo.
- **Amazon SES Outbound Email (verified `aws.amazon.com`, `2026-12-24`):** À la carte **`$0.10/1,000` emails (`₹0.0086`/msg)**; Essentials bundle **`$0.16/1,000` (`₹0.0138`/msg)**, `$0` base fee.
- **Razorpay India (verified `razorpay.com/pricing/`, `2026-12-23`):** **`2.36%`** effective (`2% + 18% GST on fee`).
- **Per-Customer Support Share:** **`₹100.00/paying customer/mo`** *(estimated — higher than System 1 due to outreach deliverability/SPF/DKIM & CDE prompt support)*.

| System 2 Operation | Modeled Usage / Tokens | Gemini (+12% retry) | Optional Tavily | Infra / SES | **Total Direct Cost** | **Min. Unit Price for 25% Margin** (`÷ 0.7264`) |
|---|---|---:|---:|---:|---:|---:|
| **CDE Dossier (Gemini only)** | `28,000` in / `5,500` out | ₹2.13 | ₹0.00 | ₹0.25 | **₹2.38** | **₹3.28** |
| **CDE Dossier (With Tavily)** | Same + `6` basic Tavily cr | ₹2.13 | ₹4.13 | ₹0.25 | **₹6.51** | **₹8.96** |
| **Client Finder Scan** | `14,000` in / `2,500` out | ₹1.01 | ₹0.00 | ₹0.15 | **₹1.16** | **₹1.59** |
| **AI Email Draft + Send** | `2,200` in / `450` out + SES Essentials | ₹0.17 | ₹0.00 | ₹0.054 | **₹0.226** | **₹0.311** |

---

## 4. Critical Finding: Existing Credit Pricing Loses Money on Tavily-Backed CDE!

In existing code (`app/services/plans.py` + `app/services/wallet.py`):
- `cde_per_company = 5 credits`
- `PAYG_CREDIT_UNIT_PRICE = ₹1.00/credit`
- **Loss Calculation:** `5 cr × ₹1.00 = ₹5.00` revenue vs. `₹6.51` direct cost + `₹0.12` Razorpay fee = **`₹6.63` attributable cost** → **`-₹1.63` net loss (`-32.6%` margin!) per Tavily-backed CDE dossier.**

**Mandatory Pricing Fix:** Move System 2 to **separate, explicit monthly feature allowances** (**CDE Dossiers / Client Finder Scans / Email Drafts**) and unit-priced PAYG add-ons (below) — *or* re-price Tavily-backed CDE runs at **`10 credits` (`₹1.50/cr` = `₹15.00`)** inside the shared credit wallet.

---

## 5. Recommended Pricing Model & Subscription Plans

### Why Bundled Tiered Subscriptions + Separate Feature Allowances + Unit Add-Ons?
System 2's three actions differ by **29×** in direct cost (`₹6.51` Tavily CDE vs. `₹0.226` email draft). Pooling them into flat cheap credits invites adverse-selection losses. Separate monthly buckets guarantee **high, predictable margins (74%–90% GM)** across every customer usage pattern.

### Recommended System 2 Plans (All Prices Ex-GST; 18% GST Shown for India Compliance)

| Plan | Target Customer | Monthly Allowances (`CDE / CF / Email`) | Monthly Price (ex-GST / incl. 18% GST) | USD Ref. (`₹86/$`) | Annual (-15%) | Var. + Support (`100%` Util, **w/ Tavily**) | RZP Fee (`2.36%`) | GM (**noT / w/T**)* | CM (**w/T**)† | Min. Price for 25% Unit Margin (**w/T**) | Customers for 25% **OpM**‡ |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Starter** | Small agencies, solo BD | `40 / 20 / 300` | **₹2,499** (₹2,949) | `$29` | ₹25,490/yr | ₹451.30 | ₹58.98 | **90.2% / 83.6%** | **79.6%** | ₹621.28 | **8** |
| **Professional** *(Rec.)* | Growing B2B outbound teams | `120 / 60 / 1,000` | **₹5,999** (₹7,079) | `$70` | ₹61,190/yr | ₹1,176.46 | ₹141.58 | **88.0% / 79.7%** | **78.0%** | ₹1,619.58 | **4** |
| **Business** | Established sales orgs | `350 / 150 / 3,000` | **₹14,999** (₹17,699) | `$174` | ₹152,990/yr | ₹3,229.58 | ₹353.98 | **86.4% / 76.8%** | **76.1%** | ₹4,446.00 | **2** |
| **Enterprise** | Large multi-team RevOps | `1,000 / 400 / 10,000` | **₹39,999** (₹47,199) | `$465` | ₹407,990/yr | ₹9,331.02 | ₹943.98 | **84.9% / 74.6%** | **74.3%** | ₹12,845.56 | **1** |

*\*Gross Margin = `(Price − Direct API/SES/Infra Variable − RZP Fee) / Price`. †Contribution Margin includes `₹100/customer/mo` support. ‡Customers needed for ≥ `25%` Operating Profit Margin (covering `₹9,725/mo` fixed attributable cost) at **100% Tavily-enabled allowance utilization**.*

### Recommended PAYG Add-On Prices (When Monthly Bucket Runs Out)
| Add-On Pack / Unit | Price (`₹`) | Direct Cost + RZP Fee | Net Unit Profit | Unit Margin |
|---|---:|---:|---:|---:|
| **CDE Dossier (with Tavily)** | **₹15.00** | ₹6.865 | ₹8.135 | **54.2%** |
| **CDE Dossier (Gemini only)** | **₹8.00** | ₹2.572 | ₹5.428 | **67.8%** |
| **Client Finder Scan** | **₹4.00** | ₹1.251 | ₹2.749 | **68.7%** |
| **AI Email Draft + Send** | **₹1.00** | ₹0.250 | ₹0.751 | **75.1%** |

---

## 6. Exact 25% Profit Margin Evaluation

**Formulas Used:**
$$\text{Profit Margin (\%)} = \frac{\text{Selling Price} - \text{Total Attributable Cost}}{\text{Selling Price}} \times 100, \qquad P_{25\%} = \frac{\text{Total Attributable Cost}}{0.75} = \frac{\text{Pre-Gateway Cost}}{0.7264}$$

- **Monthly Margin Health (w/ Tavily, 100% utilization):** Every tier delivers **74.3%–79.6% Contribution Margin** — **~3× the 25% target**, leaving generous room for annual discounts, CAC, and token spikes.
- **Annual (-15%) Margin Check (w/ Tavily, 100% utilization):**
  - Starter Annual (`₹25,490/yr` ≈ `₹2,124/mo`): **76.4% CM**
  - Professional Annual (`₹61,190/yr` ≈ `₹5,099/mo`): **74.6% CM**
  - Business Annual (`₹152,990/yr` ≈ `₹12,749/mo`): **72.3% CM**
  - Enterprise Annual (`₹407,990/yr` ≈ `₹33,999/mo`): **70.2% CM**
- **Low-Volume Exception:** Below **8 Starter** (or **4 Pro**) customers, `₹9,725/mo` fixed overhead drags operating margin below 25% (e.g., 6 Starter customers = **18.9% OpM**).

---

## 7. How Pricing Works (Customer Journey & Billing Status)

**Customer Selects Plan → Razorpay Checkout Payment → Verified Webhook Activation → Separate Bucket Check (`CDE / CF / Email`) → Research / Approval-Gated Outreach → GST Invoice (PDF) → Renewal, Upgrade, or Unit Add-On**

- **Existing (Implemented in Code):** Plan/quota gating (`app/services/plans.py`, `usage.py`), approval-default outreach queue & permanent opt-out suppression (`app/email_outreach/`), `EMAIL_DAILY_LIMIT = 50` safety cap, Razorpay HMAC webhook (`payment.py`), GST PDF invoicing (`invoices.py`), wallet (`wallet.py`), and dunning `(1, 3, 7)` days (`dunning.py`).
- **Proposed / Not Yet Live:** Splitting `subscription_plans` into explicit `cde_dossiers` / `cf_scans` / `email_drafts` buckets (instead of one flat `monthly_credits` pool), populating `PLAN_STARTER_*`/`PLAN_PRO_*`, live Razorpay/SMTP/`TAVILY_API_KEY` credentials, `COMPANY_GSTIN`, and enabling `price_in_per_mtok`/`price_out_per_mtok` telemetry inside `app/cde/config.py`.

---

## 8. Monthly Usage, Revenue & Scalability Scenarios (Tavily Enabled, 75–80% Utilization)

| Financial Metric | **Low** (`6` cust, Starter) | **Average** (`20` cust, blended) | **High** (`60` cust, scaled infra) | **Burst** (`120` cust, dedicated + SES) |
|---|---:|---:|---:|---:|
| **Customers** | 6 | 20 | 60 | 120 |
| **Average Selling Price (ASP/mo)** | ₹2,499 | ₹5,999 | ₹7,499 | ₹9,999 |
| **Total Monthly Revenue** | **₹14,994** | **₹119,980** | **₹449,940** | **₹1,199,880** |
| **Annualized Revenue (`×12`)** | ₹179,928 | ₹1,439,760 | ₹5,399,280 | ₹14,398,560 |
| Infrastructure Costs (S2 alloc + scale) | ₹2,225 | ₹2,225 | ₹4,375 | ₹8,675 |
| API & Direct Variable (Gemini + Tavily + SES) | ₹1,475 | ₹16,147 | ₹72,141 | ₹217,265 |
| Ops Overhead + Per-Cust Support | ₹8,100 | ₹9,500 | ₹18,500 | ₹34,500 |
| Razorpay Gateway Fee (`2.36%`) | ₹354 | ₹2,832 | ₹10,619 | ₹28,317 |
| **Total Attributable Cost** | **₹12,154** | **₹30,703** | **₹105,634** | **₹288,757** |
| **Operating Profit / Month** | **₹2,840** | **₹89,277** | **₹344,306** | **₹911,123** |
| **Operating Profit Margin (%)** | **18.9%** *(Below 25%!)* | **74.4%** | **76.5%** | **75.9%** |
| *Min. Monthly Revenue for 25% OpM* | *₹16,245* | *₹38,370* | *₹130,804* | *₹358,535* |

*Note on Throughput Scaling:* Current CDE concurrency (`Semaphore(2)`, ~32s/company) caps a single node at **~225 dossiers/hr**. Supporting **60–120+ concurrent paying orgs** requires moving CDE jobs to Redis + async worker queues and scaling past Render Standard (`$25/mo` → `$85/mo` for 2 CPU / 4 GB RAM).

---

## 9. Commercial Risks, Cost Optimizations & Recommendations

1. **Fix `PAYG = ₹1.00/cr` Immediately (`Critical`):** Do not enable live Razorpay wallet top-ups with Tavily active while `cde_per_company = 5` and `PAYG = ₹1.00/cr`, or every dossier loses **`-32.6%`**.
2. **Deliverability & Domain Reputation (`High`):** If offering managed SMTP sending instead of customer-owned SMTP, budget dedicated IPs / SES Pro (`$105/mo` = `₹9,030/mo`!) and strict SPF/DKIM/DMARC + bounce webhooks.
3. **LLM Model Drift Risk (`Medium`):** Upgrading CDE from `gemini-3.5-flash-lite` to heavier reasoning models or Anthropic/OpenAI increases token bills **3×–10×** — tie higher-tier models to `Business`/`Enterprise` only and populate `price_in_per_mtok`/`price_out_per_mtok` in `app/cde/config.py`.
4. **Cost Optimization Levers:** Cache company dossiers for 14–30 days across repeated lookups, default lower tiers to Gemini-only web summaries (making Tavily a paid add-on or `Pro+` feature), and keep `EMAIL_DAILY_LIMIT = 50` enforced per tenant.
5. **Missing Cost Data Requiring Confirmation:** Founder/engineering salaries, paid marketing CAC, GST/CA retainer, corporate tax, optional SES Pro dedicated IP fee (`$105/mo`), and live customer-measured CDE token averages.

### Official External Pricing Sources (Verified `2026-12-23` / `2026-12-24`)
- Google Gemini API (`gemini-3.5-flash-lite`): `https://ai.google.dev/gemini-api/docs/pricing`
- Tavily Search API: `https://tavily.com/pricing`
- Amazon SES Pricing: `https://aws.amazon.com/ses/pricing/`
- Render Cloud Hosting: `https://render.com/pricing`
- Supabase Pro: `https://supabase.com/pricing`
- Razorpay India: `https://razorpay.com/pricing/`
- Sentry Monitoring: `https://sentry.io/pricing/`
