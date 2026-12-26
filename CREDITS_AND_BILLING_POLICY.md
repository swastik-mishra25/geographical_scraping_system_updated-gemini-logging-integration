# Credits & Billing Policy — Dakini AI

> **Legal Review Notice:** Operational documentation reflecting actual backend credit accounting. Final commercial package prices, tax-inclusive vs. exclusive presentation, and credit expiry terms require business/legal confirmation before launch.

**Operator:** `[COMPANY_LEGAL_NAME_PLACEHOLDER]` *(configured default in app env: `White Mountain Techsoft Private Limited`)*  
**Currency:** INR (`₹`) *(configurable via `SAAS_BILLING_CURRENCY`)*  
**Tax Configuration:** `GST_RATE_PCT` default `18%` (`COMPANY_STATE` default `Karnataka`; `GST_PRICES_INCLUSIVE` default `true` in `app/services/invoices.py`)  
**Policy Version:** `2026-12-26`  
**Contact:** `support@dakini-ai.com`

---

## 1. How the Credit System Works
Dakini AI uses **server-side, atomic credit accounting** to meter resource-intensive operations without charging multiple times for internal upstream calls:

| Action | Default Credit Cost (`app/services/plans.py`) | Notes |
|---|---:|---|
| Geographical Scrape (per delivered qualified lead) | **1 credit** | Reserves requested count; unused/failed leads auto-refund |
| CDE 6-Stage Account Research Dossier | **5 credits** | Flat per company across retries *(review pricing before enabling paid Tavily search)* |
| Client Finder Portfolio Scan | **3 credits** | Flat per scan |
| AI Email Draft Generation | **1 credit** | Per generated draft |
| CSV / Excel Export | **0 credits** | Subject to daily export count cap |

## 2. Credit Deduction, Pre-Run Confirmation & Duplicate Protection
- Users can **preview** matching cached leads (with masked emails/phones) and see the **estimated credit cost vs. available balance** before starting a scrape.
- Credits are reserved atomically (`BEGIN IMMEDIATE` transaction) **on the backend**. Frontend requests cannot edit or fabricate balances, and balances cannot go negative.
- **Duplicate-Unlock Protection:** When a user has already unlocked a business record (`user_unlocked_leads`), repeated unlocking of that same lead avoids duplicate credit charges.
- **Re-Download Protection:** Re-downloading previously exported CSV/Excel files consumes **0 scraping credits**.

## 3. Credit Reset & Expiry
- **Subscription Monthly Credits:** Reset according to the active plan's monthly billing period (`monthly_usage.reset_at` UTC).
- **Purchased Top-Up / Wallet Credits:** Kept separately in `credit_wallets`. Commercial expiry policy for unused purchased top-up credits must be finalized before launch (`[TOPUP_CREDIT_EXPIRY_PLACEHOLDER]`).

## 4. Top-Up Packages & Checkout Flow
- The **Buy Credits (`/credits`)** page displays backend-configured credit packages (using `PAYG_CREDIT_UNIT_PRICE` fallback where commercial packages are unconfigured — marked clearly until final pricing is approved).
- The **Checkout (`/checkout`)** page shows the selected package, credit quantity, base price, configured GST breakdown, total payable amount, and account details.
- **No credits are added until a payment provider confirms the transaction via verified server-side webhook.** This checkout UI intentionally does **not** simulate successful payment or integrate a new Razorpay SDK module.

## 5. Transaction History, Invoices & Failed Transactions
- Every credit reserve, commit, refund, and verified purchase is logged in `usage_ledger` / `credit_topups` / `payment_transactions` with UTC timestamps and action descriptions, visible in `/usage` and `/subscription`.
- **GST Invoices:** Where company GST details (`COMPANY_GSTIN`, legal name, address) are configured and a verified payment exists, HTML/PDF tax invoices are downloadable from `/subscription`.
- **Failed Transactions:** Unpaid, pending, cancelled, or failed checkout attempts do **not** add credits and leave wallet balances unchanged. Duplicate webhook events are ignored idempotently (`provider_event_id`).
