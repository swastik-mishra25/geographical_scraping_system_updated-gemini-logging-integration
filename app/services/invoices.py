"""GST Invoice calculation, persistence, sequential numbering, and printable HTML generation."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import html
import os
from pathlib import Path
from typing import Any, Optional
import uuid

from app.config import DATABASE_PATH, DATA_DIR
from app.services.persistence import _DB_LOCK, _get_connection

_TWO_DP = Decimal("0.01")


def _q2(val: Decimal) -> Decimal:
    return val.quantize(_TWO_DP, rounding=ROUND_HALF_UP)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _fiscal_year_code(dt: datetime) -> str:
    """Indian financial year code (Apr-Mar), e.g., FY2627 for Dec 2026."""
    y = dt.year % 100
    if dt.month >= 4:
        return f"FY{y:02d}{(y + 1) % 100:02d}"
    return f"FY{(y - 1) % 100:02d}{y:02d}"


def _invoice_dir_for_db(db_path: str) -> Path:
    if db_path and Path(db_path).resolve() != Path(DATABASE_PATH).resolve():
        base = Path(db_path).resolve().parent / "invoices"
    else:
        base = Path(DATA_DIR) / "invoices"
    base.mkdir(parents=True, exist_ok=True)
    return base


def ensure_invoice_table(conn) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS gst_invoices (
            invoice_id TEXT PRIMARY KEY,
            invoice_number TEXT UNIQUE NOT NULL,
            transaction_id TEXT UNIQUE NOT NULL,
            user_id TEXT NOT NULL,
            plan_id TEXT NOT NULL,
            billing_cycle TEXT NOT NULL DEFAULT 'monthly',
            currency TEXT NOT NULL DEFAULT 'INR',
            supplier_name TEXT NOT NULL,
            supplier_gstin TEXT NOT NULL,
            supplier_state TEXT NOT NULL,
            customer_name TEXT DEFAULT '',
            customer_email TEXT DEFAULT '',
            customer_state TEXT DEFAULT '',
            place_of_supply TEXT DEFAULT '',
            tax_type TEXT NOT NULL DEFAULT 'cgst_sgst',
            gst_rate_pct REAL NOT NULL DEFAULT 18.0,
            taxable_value REAL NOT NULL DEFAULT 0.0,
            cgst_amount REAL NOT NULL DEFAULT 0.0,
            sgst_amount REAL NOT NULL DEFAULT 0.0,
            igst_amount REAL NOT NULL DEFAULT 0.0,
            tax_amount REAL NOT NULL DEFAULT 0.0,
            total_amount REAL NOT NULL DEFAULT 0.0,
            provider TEXT NOT NULL DEFAULT 'razorpay',
            provider_reference TEXT DEFAULT '',
            file_path TEXT DEFAULT '',
            purchase_type TEXT NOT NULL DEFAULT 'subscription',
            item_description TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'issued',
            issued_at TEXT NOT NULL
        );
    """)
    for col_ddl in (
        "ALTER TABLE gst_invoices ADD COLUMN purchase_type TEXT NOT NULL DEFAULT 'subscription';",
        "ALTER TABLE gst_invoices ADD COLUMN item_description TEXT NOT NULL DEFAULT '';",
    ):
        try:
            conn.execute(col_ddl)
        except Exception:
            pass
    conn.execute("CREATE INDEX IF NOT EXISTS idx_gst_inv_user ON gst_invoices(user_id, issued_at DESC);")


def calculate_gst_breakdown(
    amount: float | Decimal,
    *,
    currency: str = "INR",
    gst_rate_pct: float | None = None,
    supplier_state: str | None = None,
    customer_state: str = "",
    prices_include_gst: bool | None = None,
) -> dict[str, Any]:
    """Calculate exact Indian GST split (CGST+SGST intra-state or IGST inter-state) using Decimal rounding."""
    curr = (currency or "INR").strip().upper()
    sup_state = (supplier_state if supplier_state is not None else os.getenv("COMPANY_STATE", "Karnataka")).strip()
    cust_state = (customer_state or "").strip() or sup_state
    rate_env = os.getenv("GST_RATE_PCT", "18")
    rate = Decimal(str(gst_rate_pct if gst_rate_pct is not None else (rate_env or "18")))
    inclusive = (
        prices_include_gst
        if prices_include_gst is not None
        else os.getenv("GST_PRICES_INCLUSIVE", "true").strip().lower() in {"1", "true", "yes", "on"}
    )
    raw_amt = _q2(Decimal(str(amount or 0)))

    if curr != "INR" or rate <= Decimal("0"):
        return {
            "currency": curr,
            "supplier_state": sup_state,
            "place_of_supply": cust_state,
            "tax_type": "export_zero_rated",
            "gst_rate_pct": 0.0,
            "taxable_value": float(raw_amt),
            "cgst_amount": 0.0,
            "sgst_amount": 0.0,
            "igst_amount": 0.0,
            "tax_amount": 0.0,
            "total_amount": float(raw_amt),
            "prices_include_gst": inclusive,
        }

    divisor = Decimal("1") + (rate / Decimal("100"))
    if inclusive:
        total = raw_amt
        taxable = _q2(total / divisor)
        tax = _q2(total - taxable)
    else:
        taxable = raw_amt
        tax = _q2(taxable * rate / Decimal("100"))
        total = _q2(taxable + tax)

    if cust_state.lower() == sup_state.lower():
        cgst = _q2(tax / Decimal("2"))
        sgst = _q2(tax - cgst)
        igst = Decimal("0.00")
        tax_type = "cgst_sgst"
    else:
        cgst = Decimal("0.00")
        sgst = Decimal("0.00")
        igst = tax
        tax_type = "igst"

    return {
        "currency": curr,
        "supplier_state": sup_state,
        "place_of_supply": cust_state,
        "tax_type": tax_type,
        "gst_rate_pct": float(rate),
        "taxable_value": float(taxable),
        "cgst_amount": float(cgst),
        "sgst_amount": float(sgst),
        "igst_amount": float(igst),
        "tax_amount": float(tax),
        "total_amount": float(total),
        "prices_include_gst": inclusive,
    }


def render_invoice_html(invoice: dict[str, Any]) -> str:
    """Render a clean printable HTML GST tax invoice."""
    esc = lambda v: html.escape(str(v or ""))
    curr = esc(invoice.get("currency", "INR"))
    sym = "₹" if invoice.get("currency", "INR").upper() == "INR" else f"{curr} "
    tax_rows = ""
    if invoice.get("tax_type") == "cgst_sgst":
        half_rate = float(invoice.get("gst_rate_pct", 18.0)) / 2.0
        tax_rows = (
            f"<tr><td>CGST ({half_rate:g}%)</td><td class='num'>{sym}{invoice['cgst_amount']:.2f}</td></tr>"
            f"<tr><td>SGST ({half_rate:g}%)</td><td class='num'>{sym}{invoice['sgst_amount']:.2f}</td></tr>"
        )
    elif invoice.get("tax_type") == "igst":
        tax_rows = f"<tr><td>IGST ({float(invoice.get('gst_rate_pct', 18.0)):g}%)</td><td class='num'>{sym}{invoice['igst_amount']:.2f}</td></tr>"
    else:
        tax_rows = "<tr><td>Tax (Export / Zero-Rated)</td><td class='num'>0.00</td></tr>"

    line_item = str(invoice.get("item_description") or "").strip() or (
        f"Dakini AI Subscription — {str(invoice.get('plan_id', '')).title()} ({invoice.get('billing_cycle', '')})"
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>Tax Invoice {esc(invoice['invoice_number'])}</title>
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; color: #0f172a; margin: 0; padding: 32px; background: #f8fafc; }}
    .inv {{ max-width: 760px; margin: 0 auto; background: #fff; border: 1px solid #e2e8f0; border-radius: 12px; padding: 32px; }}
    .top {{ display: flex; justify-content: space-between; border-bottom: 2px solid #ede9fe; padding-bottom: 16px; margin-bottom: 20px; }}
    h1 {{ margin: 0; font-size: 22px; }}
    .meta {{ font-size: 13px; color: #475569; }}
    .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-bottom: 24px; font-size: 13px; }}
    table {{ width: 100%; border-collapse: collapse; margin-top: 12px; }}
    th, td {{ padding: 10px 12px; border-bottom: 1px solid #e2e8f0; font-size: 13.5px; text-align: left; }}
    th {{ background: #f8fafc; font-weight: 700; }}
    .num {{ text-align: right; font-variant-numeric: tabular-nums; }}
    .total td {{ font-weight: 700; font-size: 15px; background: #f5f3ff; }}
    .foot {{ margin-top: 24px; font-size: 12px; color: #64748b; }}
  </style>
</head>
<body>
  <div class="inv">
    <div class="top">
      <div>
        <h1>TAX INVOICE</h1>
        <div class="meta">Invoice #: <strong>{esc(invoice['invoice_number'])}</strong></div>
        <div class="meta">Issued: {esc(invoice['issued_at'][:19])} UTC</div>
      </div>
      <div style="text-align:right">
        <strong>{esc(invoice['supplier_name'])}</strong>
        <div class="meta">GSTIN: {esc(invoice['supplier_gstin'])}</div>
        <div class="meta">State: {esc(invoice['supplier_state'])}</div>
      </div>
    </div>
    <div class="grid">
      <div>
        <strong>Billed To</strong><br/>
        {esc(invoice.get('customer_name') or 'Subscriber')}<br/>
        {esc(invoice.get('customer_email'))}<br/>
        Place of Supply: {esc(invoice.get('place_of_supply'))}
      </div>
      <div style="text-align:right">
        <strong>Payment Details</strong><br/>
        Transaction ID: {esc(invoice['transaction_id'])}<br/>
        Provider: {esc(invoice['provider']).upper()}<br/>
        Ref: {esc(invoice.get('provider_reference') or '-')}
      </div>
    </div>
    <table>
      <thead><tr><th>Description (SAC 998314)</th><th class="num">Amount ({curr})</th></tr></thead>
      <tbody>
        <tr><td>{esc(line_item)}</td><td class="num">{sym}{invoice['taxable_value']:.2f}</td></tr>
        {tax_rows}
        <tr class="total"><td>Total Paid</td><td class="num">{sym}{invoice['total_amount']:.2f}</td></tr>
      </tbody>
    </table>
    <div class="foot">Computer-generated invoice; no signature required. Queries: support@dakini-ai.com</div>
  </div>
</body>
</html>
"""


def _pdf_escape(text: str) -> str:
    safe = str(text or "").encode("latin-1", "replace").decode("latin-1")
    return safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def render_invoice_pdf(invoice: dict[str, Any]) -> bytes:
    """Render a standards-compliant PDF 1.4 tax invoice with zero external dependencies."""
    curr = str(invoice.get("currency", "INR")).upper()
    prefix = "INR " if curr == "INR" else f"{curr} "

    line_item = str(invoice.get("item_description") or "").strip() or (
        f"Dakini AI Subscription - {str(invoice.get('plan_id', '')).title()} ({invoice.get('billing_cycle', '')})"
    )

    lines: list[tuple[bool, int, str]] = [
        (True, 18, "TAX INVOICE"),
        (True, 12, str(invoice.get("supplier_name") or "Dakini AI")),
        (False, 10, f"GSTIN: {invoice.get('supplier_gstin', '')}   |   State: {invoice.get('supplier_state', '')}"),
        (False, 10, f"Invoice #: {invoice.get('invoice_number', '')}   |   Issued: {str(invoice.get('issued_at', ''))[:19]} UTC"),
        (False, 10, "-" * 86),
        (True, 11, "Billed To:"),
        (False, 10, f"Customer: {invoice.get('customer_name') or 'Subscriber'} ({invoice.get('customer_email') or ''})"),
        (False, 10, f"Place of Supply: {invoice.get('place_of_supply', '')}"),
        (False, 10, f"Transaction ID: {invoice.get('transaction_id', '')}   |   Provider: {str(invoice.get('provider', '')).upper()}"),
        (False, 10, f"Reference: {invoice.get('provider_reference') or '-'}"),
        (False, 10, "-" * 86),
        (True, 11, "Line Item Summary (SAC 998314)"),
        (False, 10, line_item),
        (False, 10, f"Taxable Value: {prefix}{float(invoice.get('taxable_value', 0.0)):.2f}"),
    ]
    tax_type = invoice.get("tax_type")
    rate = float(invoice.get("gst_rate_pct", 18.0))
    if tax_type == "cgst_sgst":
        lines.append((False, 10, f"CGST ({rate / 2.0:g}%): {prefix}{float(invoice.get('cgst_amount', 0.0)):.2f}"))
        lines.append((False, 10, f"SGST ({rate / 2.0:g}%): {prefix}{float(invoice.get('sgst_amount', 0.0)):.2f}"))
    elif tax_type == "igst":
        lines.append((False, 10, f"IGST ({rate:g}%): {prefix}{float(invoice.get('igst_amount', 0.0)):.2f}"))
    else:
        lines.append((False, 10, "Tax (Export / Zero-Rated): 0.00"))
    lines.append((False, 10, "-" * 86))
    lines.append((True, 13, f"TOTAL PAID: {prefix}{float(invoice.get('total_amount', 0.0)):.2f}"))
    lines.append((False, 9, "Computer-generated invoice; no signature required. Support: support@dakini-ai.com"))

    stream_cmds = ["BT"]
    y = 775
    for bold, size, txt in lines:
        font = "/F2" if bold else "/F1"
        stream_cmds.append(f"{font} {size} Tf")
        stream_cmds.append(f"1 0 0 1 50 {y} Tm ({_pdf_escape(txt)}) Tj")
        y -= (size + 10)
    stream_cmds.append("ET")
    stream_data = "\n".join(stream_cmds).encode("latin-1")

    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 842] /Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>\nendobj\n",
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>\nendobj\n",
        f"6 0 obj\n<< /Length {len(stream_data)} >>\nstream\n".encode("ascii") + stream_data + b"\nendstream\nendobj\n",
    ]

    buf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(buf))
        buf.extend(obj)
    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    buf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(buf)


def create_gst_invoice_for_transaction(
    *,
    transaction_id: str,
    user_id: str,
    plan_id: str,
    billing_cycle: str,
    amount: float | None,
    currency: str = "INR",
    provider: str = "razorpay",
    provider_reference: str = "",
    customer_name: str = "",
    customer_email: str = "",
    customer_state: str = "",
    purchase_type: str = "subscription",
    item_description: str = "",
    prices_include_gst: Optional[bool] = None,
    db_path: str = DATABASE_PATH,
) -> dict[str, Any]:
    """Create (idempotently per transaction_id) a GST invoice record and HTML artifact."""
    now = _utcnow()
    now_iso = now.isoformat()
    fy = _fiscal_year_code(now)
    sup_name = os.getenv("COMPANY_LEGAL_NAME", "White Mountain Techsoft Private Limited")
    sup_gstin = os.getenv("COMPANY_GSTIN", "[GSTIN_PLACEHOLDER]")
    sup_state = os.getenv("COMPANY_STATE", "Karnataka")

    breakdown = calculate_gst_breakdown(
        amount if amount is not None else 0.0,
        currency=currency or "INR",
        supplier_state=sup_state,
        customer_state=customer_state,
        prices_include_gst=prices_include_gst,
    )

    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            ensure_invoice_table(conn)
            existing = conn.execute(
                "SELECT * FROM gst_invoices WHERE transaction_id = ?",
                (transaction_id,),
            ).fetchone()
            if existing:
                return dict(existing)

            # Determine customer metadata from users table if omitted
            if not customer_email or not customer_name:
                try:
                    urow = conn.execute(
                        "SELECT full_name, email FROM users WHERE user_id = ?",
                        (user_id,),
                    ).fetchone()
                    if urow:
                        customer_name = customer_name or str(urow["full_name"] or "")
                        customer_email = customer_email or str(urow["email"] or "")
                except Exception:
                    pass

            seq_row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM gst_invoices WHERE invoice_number LIKE ?",
                (f"INV-{fy}-%",),
            ).fetchone()
            seq = int(seq_row["cnt"] if seq_row else 0) + 1
            inv_id = f"inv_{uuid.uuid4().hex[:12]}"
            inv_num = f"INV-{fy}-{seq:04d}"

            inv_dir = _invoice_dir_for_db(db_path) / user_id
            inv_dir.mkdir(parents=True, exist_ok=True)
            file_path = inv_dir / f"{inv_num}.html"

            ptype = "credit_topup" if str(purchase_type or "").strip().lower() == "credit_topup" else "subscription"
            desc = (item_description or "").strip()
            if not desc:
                if ptype == "credit_topup":
                    desc = f"Dakini AI Credit Package - {plan_id}"
                else:
                    desc = f"Dakini AI Subscription - {str(plan_id).title()} ({billing_cycle})"

            record = {
                "invoice_id": inv_id,
                "invoice_number": inv_num,
                "transaction_id": transaction_id,
                "user_id": user_id,
                "plan_id": plan_id,
                "billing_cycle": billing_cycle,
                "currency": breakdown["currency"],
                "supplier_name": sup_name,
                "supplier_gstin": sup_gstin,
                "supplier_state": breakdown["supplier_state"],
                "customer_name": customer_name,
                "customer_email": customer_email,
                "customer_state": customer_state or breakdown["place_of_supply"],
                "place_of_supply": breakdown["place_of_supply"],
                "tax_type": breakdown["tax_type"],
                "gst_rate_pct": breakdown["gst_rate_pct"],
                "taxable_value": breakdown["taxable_value"],
                "cgst_amount": breakdown["cgst_amount"],
                "sgst_amount": breakdown["sgst_amount"],
                "igst_amount": breakdown["igst_amount"],
                "tax_amount": breakdown["tax_amount"],
                "total_amount": breakdown["total_amount"],
                "provider": provider,
                "provider_reference": provider_reference,
                "file_path": str(file_path),
                "purchase_type": ptype,
                "item_description": desc,
                "status": "issued",
                "issued_at": now_iso,
            }
            file_path.write_text(render_invoice_html(record), encoding="utf-8")

            with conn:
                conn.execute(
                    """
                    INSERT INTO gst_invoices (
                        invoice_id, invoice_number, transaction_id, user_id, plan_id, billing_cycle,
                        currency, supplier_name, supplier_gstin, supplier_state, customer_name,
                        customer_email, customer_state, place_of_supply, tax_type, gst_rate_pct,
                        taxable_value, cgst_amount, sgst_amount, igst_amount, tax_amount,
                        total_amount, provider, provider_reference, file_path,
                        purchase_type, item_description, status, issued_at
                    ) VALUES (
                        ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                    )
                    """,
                    tuple(record.values()),
                )
            return record
        finally:
            conn.close()


def list_user_invoices(user_id: str, limit: int = 50, db_path: str = DATABASE_PATH) -> list[dict[str, Any]]:
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            ensure_invoice_table(conn)
            rows = conn.execute(
                "SELECT * FROM gst_invoices WHERE user_id = ? ORDER BY issued_at DESC LIMIT ?",
                (user_id, max(1, min(200, int(limit)))),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def get_user_invoice(invoice_id: str, user_id: str, db_path: str = DATABASE_PATH) -> Optional[dict[str, Any]]:
    with _DB_LOCK:
        conn = _get_connection(db_path)
        try:
            ensure_invoice_table(conn)
            row = conn.execute(
                "SELECT * FROM gst_invoices WHERE invoice_id = ? AND user_id = ?",
                (invoice_id, user_id),
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()
