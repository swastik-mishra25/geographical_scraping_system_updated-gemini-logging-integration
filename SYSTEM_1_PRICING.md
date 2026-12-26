# System 1 Pricing Documentation — Dakini AI Geographical Lead Discovery & CRM System

**Product Identified:** System 1 — **Dakini AI Geographical Lead Discovery & CRM System**  
**Repository:** `geographical_scraping_system_updated-gemini-logging-integration`  
**Primary Codebase Scope:** `app/main.py` (`36` system-specific HTTP routes), `app/services/{public_web_discovery,crawler,crawl_policy,extraction,validation,scoring,dedupe,exporter,crm_service,webhook_batch_pipeline}.py`, `app/static/*`  
**Shared Platform Infrastructure Scope (50% Allocation — No Double-Counting):** `app/auth_api.py`, `app/saas_api.py`, `app/services/{supabase_auth,supabase_client,plans,usage,payment,invoices,wallet,dunning,security,observability,audit_log}.py`  
**Pricing Verification Date:** `2026-12-24`  
**Currency:** **INR (`₹`)** for Indian customers *(USD reference shown at transparent assumption **`1 USD = ₹86.00`**)*

> **Independence & Honesty Note:** This document is completely self-contained and covers **only System 1**. System 2 (Customer Discovery Engine, Client Finder & AI Email Outreach) is documented separately in `SYSTEM_2_PRICING.md`. Shared infrastructure and lean fixed operational overhead are split **50% / 50%** between System 1 and System 2 so zero expenses are double-counted. Existing plan prices for `Starter` and `Professional` are currently unset (`None`) in `.env` — all proposed subscription prices below are **new, financially modeled recommendations**, clearly distinguished from verified vendor prices and existing code behavior.

---

## 1. Product Overview & Boundary Identification

The repository houses **two distinct commercial systems** sharing one FastAPI backend and one **Supabase (PostgreSQL + GoTrue Auth)** platform layer:
- **System 1 (this document):** Automated geographical business lead discovery, website crawling, AI/rule contact extraction, Indian geo/phone validation, O(1) deduplication, 100-point lead scoring, CSV/Excel export, and CRM webhook delivery.
- **System 2 (separate product, excluded from cost/revenue here):** 6-stage LangGraph account research (**CDE**), **Client Finder**, and downstream **AI Personalized Email Outreach** (`/cde`, `/api/cde/*`, `/api/email/*`).

### System 1 Purpose, Problem & Target Customers
- **Problem Solved:** Manual prospecting across online directories wastes sales hours and yields duplicates, broken contacts, and cross-city mismatches.
- **Target Customers:** Indian B2B digital marketing agencies, lead-generation agencies, SMB sales/SDR teams, and regional growth teams running repeatable city/locality prospecting campaigns.
- **Core Value Proposition:** Delivers India-calibrated, PIN/STD/evidence-grounded business leads with a 100-point quality rubric and CRM-ready exports at predictable INR pricing.

---

## 2. Functionality, Workflow & Primary Cost Drivers

### End-to-End Workflow
**Sign In & Quota Check → Geo/Industry Input → Public Search (Bing / Yahoo India / DDG) → Aggregator Filtering → SSRF-Safe Website Crawl → Gemini AI / Regex Extraction → Validation & Deduplication → 100-Point Scoring → Storage, CSV/Excel Export & CRM Webhook Sync → Credit Settlement / Auto-Refund**

### Verified System-Specific Capabilities & Cost Drivers
| Cost Driver | Verified Implementation Constant | Economic Impact |
|---|---|---|
| **Discovery Queries** | `DISCOVERY_MAX_QUERIES = 12`, `DISCOVERY_MAX_URLS = 1000` | Public HTML search has **`₹0` direct API fee** today, but carries blocking/reliability risk |
| **Website Crawling** | `CRAWLER_MAX_CONCURRENCY = 24`, `3` pages/domain, `depth = 1`, `5s` timeout | Drives RAM, CPU, and outbound bandwidth spikes |
| **AI Extraction** | Google Gemini REST API (`gemini-3.5-flash-lite` active in `.env`) with regex fallback | **Primary variable direct cost** (`~85.5%` of direct per-lead cost) |
| **Funnel Attrition** | Unreachable sites, non-business pages, duplicates, failed qualification (`Y_final = 32.5%` modeled) | **`~3.08` candidate URLs** must be crawled & processed per `1` qualified lead |
| **Validation & Scoring** | `+91`/STD/PIN checks, `IndexedDeduplicator`, 4-pillar `0–100` score (`35/25/20/20`) | Pure local compute (negligible incremental cost) |
| **Storage & Exports** | `~10.0 KB`/lead (core + evidence JSON); CSV & `.xlsx` downloads; CRM batch size `10` | Drives Supabase DB size (`1M` leads ≈ `9.54 GB`) & egress |

---

## 3. Complete Operating Cost Analysis (System 1 Attributable)

### 3.1 Shared Infrastructure & Lean Fixed Overhead (50% Allocated to System 1)

| Expense Component | Provider | Full Monthly Pool (`100%`) | Free Tier / Limits | Basis | **System 1 Share (`50%`)** |
|---|---|---:|---|---|---:|
| **Backend Web Service** (`plan: standard`, 1 CPU / 2 GB RAM, `singapore` per `render.yaml`) | Render (Hobby workspace `$0`) | `$25.00` (**₹2,150**) | Hobby `$0` workspace; extra bandwidth `$0.15/GB` | **Verified** (`render.com`, `2026-12-24`) | **₹1,075.00** |
| **Primary Database & Auth** (29 tables, RLS, 8 GB DB, 100k MAUs, 250 GB egress, daily backups) | Supabase Pro | `$25.00` (**₹2,150**) | Free tier exists for dev/testing | **Verified** (`supabase.com`, `2026-12-24`) | **₹1,075.00** |
| **Error Monitoring** (5,000 errors/mo) | Sentry Developer | `$0.00` (**₹0**) | Free Developer tier (Team: `$29/mo` = ₹2,494) | **Verified** (`sentry.io`, `2026-12-24`) | **₹0.00** |
| **Domain, DNS & SSL** | Registrar / DNS | **₹150** | N/A | *Estimated* (`~₹1,800/yr`) | **₹75.00** |
| **Subtotal — Shared Infra** | — | **₹4,450.00** | Zero double-counting (`50% + 50% = 100%`) | — | **₹2,225.00/mo** |
| **Lean Fixed Ops Overhead** (maintenance, GST/accounting tools, monitoring, misc.) | Internal | **₹15,000.00** | Excludes founder salaries & paid ad CAC | *Estimated assumption* | **₹7,500.00/mo** |
| **Total Fixed Attributable Cost (System 1)** | — | — | — | — | **₹9,725.00/mo** |

*Scale-up trigger note:* Moving to Render **Pro workspace** adds `+$25/mo` (**₹2,150/mo** pool → `+₹1,075/mo` S1 share). Moving Sentry to **Team** adds `+$29/mo` (**₹2,494/mo** pool → `+₹1,247/mo` S1 share).

### 3.2 Variable Unit Costs (Per Discovered Candidate & Per Delivered Qualified Lead)

- **Google Gemini 3.5 Flash-Lite (verified `ai.google.dev`, `2026-12-23`):** `$0.30/1M` input (**₹25.80/1M**), `$2.50/1M` output incl. thinking (**₹215.00/1M**).
- **Modeled Call Assumption:** `65%` of crawled candidate sites invoke Gemini extraction (`1,800` input + `350` output tokens avg) + **`+12%` retry/failure buffer**.
- **Public Search (Bing / Yahoo India / DDG):** **`₹0.00`** direct API fee *(risk: IP throttling/DOM changes — budget paid Search API before enterprise SLA commitments)*.
- **Razorpay India (verified `razorpay.com/pricing/`, `2026-12-23`):** `2% + 18% GST on fee` = **`2.36%` of selling price**.
- **Per-Customer Support & Onboarding Share:** **`₹75.00/paying customer/mo`** *(estimated assumption)*.

| Variable Unit Metric | Calculation Basis | Estimated Cost (`₹`) | Status |
|---|---|---:|---|
| **Gemini AI Cost / Candidate** | `0.65 × (1,800/1M × ₹25.80 + 350/1M × ₹215.00) × 1.12` | **₹0.0886** | Derived from verified rates + modeled tokens |
| **Gemini AI Cost / Qualified Lead** | `₹0.0886 ÷ 0.3246` (`Y_final = 72% × 78% × 85% × 68%`) | **₹0.2729** | Modeled |
| **Bandwidth / Crawl Compute / Lead** | `~₹0.015/candidate ÷ 0.3246` | **₹0.0462** | Estimated |
| **Total Direct Variable Cost / Lead (pre-gateway)** | `₹0.2729 + ₹0.0462` | **₹0.3191** | Modeled baseline |
| **Min. Variable Price for 25% Margin (excl. fixed)** | `₹0.3191 ÷ (1 − 0.25 − 0.0236)` = `₹0.3191 ÷ 0.7264` | **₹0.4393/lead** | Exact algebra |

---

## 4. Recommended Pricing Model & Subscription Plans

### Why Tiered Monthly Subscription + Metered Lead Credits + PAYG Overage?
- **Pure unlimited** destroys margins (heavy users trigger runaway Gemini & bandwidth bills).
- **Pure PAYG** creates volatile cash flow against `₹9,725/mo` fixed attributable overhead.
- **Recommended Model:** **4-Tier Monthly Subscription (with 15% Annual Discount) + Metered Qualified-Lead Credits + PAYG Top-Ups**, matching the repository's existing reserve-settle-refund credit architecture (`1 credit = 1 delivered qualified lead`; failed/unused reservations auto-refund). *(Optional capped Free evaluation tier: `100` credits/mo, CSV only, `7`-day history, treated as CAC subsidy.)*

### Recommended System 1 Plans (All Prices Ex-GST; 18% GST Shown for India Compliance)

| Plan | Target Customer | Monthly Leads | Daily / Conc. | Monthly Price (ex-GST / incl. 18% GST) | USD Ref. (`₹86/$`) | Annual (-15%) | Eff. Price / Lead | Var. + Support Cost (`100%` Util) | RZP Fee (`2.36%`) | Gross Margin* | Contrib. Margin† | **Min. Price for 25% Unit Margin** | Customers for 25% **OpM**‡ |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Starter** | Solo founders, small agencies | 1,000 | 50 / 2 | **₹999** (₹1,179) | `$12` | ₹10,190/yr | ₹1.00 | ₹394.12 | ₹23.58 | **65.7%** | **58.2%** | ₹542.56 | **30** |
| **Professional** *(Rec.)* | Growing B2B sales / agencies | 5,000 | 250 / 5 | **₹2,999** (₹3,539) | `$35` | ₹30,590/yr | ₹0.60 | ₹1,670.59 | ₹70.78 | **44.4%** | **41.9%** | ₹2,299.82 | **20** |
| **Business** | Established multi-city agencies | 15,000 | 750 / 10 | **₹8,499** (₹10,029) | `$99` | ₹86,690/yr | ₹0.57 | ₹4,861.76 | ₹200.58 | **41.3%** | **40.4%** | ₹6,692.95 | **8** |
| **Enterprise** | High-volume RevOps / custom SLA | 50,000 | 2,500 / 20 | **₹27,999** (₹33,039) | `$326` | ₹285,590/yr | ₹0.56 | ₹16,030.87 | ₹660.78 | **40.7%** | **40.4%** | ₹22,068.93 | **3** |

*\*Gross Margin = `(Price − Direct Lead Variable − RZP Fee) / Price`. †Contribution Margin = `(Price − Direct Lead Variable − ₹75 Support − RZP Fee) / Price`. ‡Customers needed so Operating Profit (`Total Rev − Total Var − Total Support − RZP − ₹9,725 Fixed`) ≥ `25%` of revenue at **100% credit utilization**.*

### Additional Usage / PAYG Top-Ups (When Plan Allowance Runs Out)
| Top-Up Rate | Direct Cost + RZP Fee | Net Unit Profit | Unit Margin | Recommendation |
|---|---:|---:|---:|---|
| ₹0.45 / lead | ₹0.3297 | ₹0.1203 | **26.7%** | Hard minimum floor (never discount below this) |
| **₹0.65 / lead** | ₹0.3344 | ₹0.3155 | **48.5%** | Bulk agency top-up pack (`5,000+` leads) |
| **₹1.00 / lead** *(existing `wallet.py` default)* | ₹0.3427 | ₹0.6573 | **65.7%** | Standard PAYG overage rate (**already safe for System 1!**) |

---

## 5. Exact 25% Profit Margin Audit (Including Rejected Pricing Traps!)

**Formulas Used (25% Profit Margin ≠ 25% Markup!):**
$$\text{Profit Margin (\%)} = \frac{\text{Selling Price} - \text{Total Attributable Cost}}{\text{Selling Price}} \times 100$$
$$\text{Required Price (incl. gateway)} = \frac{\text{Total Attributable Cost}}{0.75} = \frac{\text{Pre-Gateway Cost}}{1 - 0.25 - 0.0236} = \frac{\text{Pre-Gateway Cost}}{0.7264}$$

**Worked Verification — Rejected Draft vs. Recommended Enterprise Tier (`50,000` leads, 100% utilized):**
- **Rejected Draft (`₹19,999/mo` = `₹0.40/lead`):** Pre-gateway cost = `50,000 × ₹0.3191 + ₹75` = **`₹16,030.87`**. Gateway = **`₹471.98`**. Total = **`₹16,502.85`**. Contribution Margin = **`17.5%`** (**FAILS 25% target!** Even with `1,000` customers, 25% OpM is *mathematically impossible* because `₹16,030.87 / 0.7264 = ₹22,068.93`!). Annual (-15% → `₹16,999/mo`) collapses to **`3.3%` CM**!
- **Rejected Draft Business (`₹6,999/mo`, `15,000` leads):** Monthly CM = `28.2%`, **BUT** Annual (-15% → `₹5,949/mo`) falls to **`15.9%` CM** — **fails 25% on annual plans!**
- **Recommended Annual (-15%) Check — ALL 4 Tiers PASS:**
  - Starter Annual (`₹10,190/yr` ≈ `₹849/mo`): **51.2% CM**
  - Professional Annual (`₹30,590/yr` ≈ `₹2,549/mo`): **32.1% CM**
  - Business Annual (`₹86,690/yr` ≈ `₹7,224/mo`): **30.3% CM**
  - Enterprise Annual (`₹285,590/yr` ≈ `₹23,799/mo`): **30.3% CM**

---

## 6. How Pricing Works (Customer Journey & Billing Status)

**Customer Selects Plan → Razorpay Checkout Payment → Verified Webhook Activation → Quota-Checked Scraping → Atomic Credit Reserve/Settle/Refund → GST Invoice (PDF) → Monthly/Annual Renewal, Upgrade, or PAYG Top-Up**

- **Existing (Implemented in Code):** Centralized plan config (`app/services/plans.py`), atomic reserve-settle-refund ledger (`usage.py`), quota/concurrency/rate-limit enforcement (`429`/`403`), PAYG credit wallet (`wallet.py`), Razorpay order & HMAC webhook handler (`payment.py`), GST CGST/SGST/IGST PDF invoice generator (`invoices.py`), dunning retry schedule `(1, 3, 7)` days with `7`-day grace (`dunning.py`), pricing/usage/subscription UI pages.
- **When Limits Are Exceeded:** Requests past daily/monthly caps or concurrency return structured HTTP `403`/`429` prompting upgrade to a higher tier or PAYG credit purchase. Unused/failed lead reservations refund automatically.
- **Proposed / Not Yet Live:** Populate `PLAN_STARTER_*` / `PLAN_PRO_*`, live Razorpay keys, `COMPANY_GSTIN`, SMTP for invoice/dunning emails, and annual `-15%` billing toggle checkout flow.

---

## 7. Monthly Usage, Revenue & Scalability Scenarios

*Assumptions: **70–75%** average monthly credit utilization; fixed infra/ops scales up with customer count (Render/Supabase upgrades + Redis queue at 100+ customers).*

| Financial Metric | **Low** (`10` cust, Starter mix) | **Average** (`35` cust, blended) | **High** (`100` cust, scaled infra) | **Burst** (`200` cust, dedicated + queue) |
|---|---:|---:|---:|---:|
| **Customers** | 10 | 35 | 100 | 200 |
| **Average Selling Price (ASP/mo)** | ₹1,499 | ₹2,999 | ₹3,699 | ₹4,499 |
| **Total Monthly Revenue** | **₹14,990** | **₹104,965** | **₹369,900** | **₹899,800** |
| **Annualized Revenue (`×12`)** | ₹179,880 | ₹1,259,580 | ₹4,438,800 | ₹10,797,600 |
| Infrastructure Costs (S1 alloc + scale) | ₹2,225 | ₹2,225 | ₹4,375 | ₹8,675 |
| API & Direct Variable Costs (AI + BW) | ₹3,574 | ₹39,092 | ₹167,537 | ₹430,809 |
| Ops Overhead + Per-Cust Support | ₹8,250 | ₹10,125 | ₹20,000 | ₹37,500 |
| Razorpay Gateway Fee (`2.36%`) | ₹354 | ₹2,477 | ₹8,730 | ₹21,235 |
| **Total Attributable Cost** | **₹14,403** | **₹53,919** | **₹200,641** | **₹498,219** |
| **Operating Profit / Month** | **₹587** | **₹51,046** | **₹169,259** | **₹401,581** |
| **Operating Profit Margin (%)** | **3.9%** *(Below 25%!)* | **48.6%** | **45.8%** | **44.6%** |
| *Min. Monthly Revenue for 25% OpM* | *₹19,341* | *₹70,818* | *₹264,196* | *₹656,640* |

*Key Insight:* At **10 customers**, System 1 is profitable (**+₹587/mo**) but sits at **3.9% OpM** because fixed overhead (`₹9,725/mo`) absorbs most margin. Crossing **~20 blended customers** flips System 1 comfortably past **25% OpM** and toward **45–49% OpM**.

---

## 8. Commercial Risks, Cost Optimizations & Recommendations

1. **Public Search API Risk (`Critical`):** Today's `₹0` Bing/Yahoo/DDG scraping has no SLA. If switching to a paid Search API (e.g., Tavily at **`₹0.69`/search**), add a **separate per-search surcharge or raise lead prices** — do not absorb paid SERP fees into `₹0.56/lead` tiers.
2. **Enforce `≥₹0.45/lead` Floor:** Never discount bulk enterprise deals below `₹0.45/lead` without contractual volume commitments or cheaper regex-first extraction.
3. **Cost Optimization Levers:** Cache domain extractions for 30 days (cuts repeat Gemini costs across customers in the same city), tighten HTML pruning before LLM prompts (cuts input tokens 20–30%), and activate all `13` industry presets (`1/13` active today) to grow revenue without extra fixed infra.
4. **Missing Cost Data Requiring Confirmation:** Founder/engineering salaries, paid marketing CAC, GST filing/CA retainer, corporate tax, and eventual dedicated proxy / paid Search API pricing.

### Official External Pricing Sources (Verified `2026-12-23` / `2026-12-24`)
- Google Gemini API (`gemini-3.5-flash-lite`): `https://ai.google.dev/gemini-api/docs/pricing`
- Render Cloud Hosting: `https://render.com/pricing`
- Supabase Pro: `https://supabase.com/pricing`
- Razorpay India: `https://razorpay.com/pricing/`
- Sentry Monitoring: `https://sentry.io/pricing/`
