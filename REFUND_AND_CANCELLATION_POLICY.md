# Refund & Cancellation Policy — Dakini AI

> **Legal Review Notice:** Operational baseline reflecting current software logic and existing `dakini-ai.com` reference notices. Replace `[PLACEHOLDER]` values and obtain legal/finance approval before commercial launch.

**Operator:** `[COMPANY_LEGAL_NAME_PLACEHOLDER]` *(configured default in app env: `White Mountain Techsoft Private Limited`)*  
**GSTIN:** `[GSTIN_PLACEHOLDER]`  
**Policy Version:** `2026-12-26`  
**Support Contact:** `support@dakini-ai.com`

---

## 1. Credit Purchase Conditions
- Credit packages and Pay-As-You-Go top-ups are issued **only** after verified payment confirmation from a connected payment gateway. Clicking a checkout button does **not** charge your card or add credits.
- Commercial refund eligibility windows for standalone credit top-up packs must be finalized prior to live launch (`[TOPUP_REFUND_WINDOW_PLACEHOLDER]`).

## 2. Failed Searches & Automatic Processing Refunds
- When a geographical scraping job reserves credits and subsequently **fails, times out, or delivers fewer leads than requested**, the backend atomically settles only delivered qualified leads and **automatically refunds** unused or failed credit reservations back to your balance.
- Safe retries do **not** double-charge the same completed reservation.

## 3. Invalid or Inaccurate Lead Reporting
- Users can flag an inaccurate email address or phone number directly from the results table (`POST /api/leads/{company_id}/flag`).
- Every reported lead is recorded with a reason and status (`open` → `approved_refund` / `rejected`).
- Refund credits are issued **only** after operator/admin verification against configured policy rules (`[DISPUTE_SLA_PLACEHOLDER]`), preventing abuse while protecting customers from verifiably bad data.

## 4. Subscription Cancellation & Refund Eligibility
- Existing account settings allow cancelling recurring plans with **no lock-in penalties**; access continues through the end of the current paid period.
- Reference `dakini-ai.com` policies note:
  - **14-Day Money-Back Guarantee** on initial subscription plans (subject to Acceptable Use Policy compliance).
  - **Downtime Credits** for verified continuous outages exceeding 24 hours.
  - **Duplicate or Erroneous Charges** refunded in full upon verification.
- Confirm final commercial applicability of these guarantees for scraping subscriptions prior to launch (`[FINAL_REFUND_TERMS_CONFIRMATION_PLACEHOLDER]`).

## 5. How to Request a Refund
Email `support@dakini-ai.com` with your registered email address, Organization Name, Invoice / Order Reference, and reason (or use the in-app **Report Invalid Lead** button for lead-data disputes). Approved monetary refunds result in corresponding GST invoice adjustments per applicable tax law.
