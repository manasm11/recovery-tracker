"""Feature 6 statement PDF / WhatsApp share — agent D."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from fpdf import FPDF
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app import whatsapp
from app.config import get_settings
from app.database import get_db
from app.deps import get_current_user
from app.marg_utils import phone10, phone_keys
from app.models import Customer, OpenBill, Reminder, User
from app.services import today_ist

router = APIRouter(prefix="/api", tags=["statements"])


class StatementText(BaseModel):
    text: str


class StatementSend(BaseModel):
    phone: str


def _customer(customer_id: int, db: Session) -> Customer:
    c = db.get(Customer, customer_id)
    if c is None or c.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Customer not found")
    return c


def _bills(customer_id: int, db: Session) -> list[OpenBill]:
    return (
        db.query(OpenBill)
        .filter(OpenBill.customer_id == customer_id)
        .order_by(OpenBill.bill_date, OpenBill.id)
        .all()
    )


def _t(v: str) -> str:
    """Core PDF fonts are latin-1 only; replace anything else."""
    return v.encode("latin-1", "replace").decode("latin-1")


def _money(v: float | None) -> str:
    return f"{(v or 0):,.2f}"


def _dmy(d: date | None) -> str:
    return d.strftime("%d-%m-%Y") if d else ""


def _total(customer: Customer, bills: list[OpenBill]) -> float:
    if bills:
        return sum(b.balance for b in bills)
    return customer.balance or 0


def build_pdf(customer: Customer, bills: list[OpenBill], today: date) -> bytes:
    s = get_settings()
    pdf = FPDF(format="A4")
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    if s.shop_name:
        pdf.set_font("Helvetica", "B", 15)
        pdf.cell(0, 8, _t(s.shop_name), new_x="LMARGIN", new_y="NEXT")
    if s.shop_phone:
        pdf.set_font("Helvetica", "", 9)
        pdf.cell(0, 5, f"Phone: {s.shop_phone}", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)
    pdf.set_font("Helvetica", "B", 13)
    pdf.cell(0, 8, _t(customer.name), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, f"Statement of outstanding as on {_dmy(today)}", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

    total = _total(customer, bills)
    if bills:
        widths = [40, 35, 40, 40, 25]
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_fill_color(235, 235, 235)
        heads = ["Bill no", "Date", "Amount (Rs.)", "Balance (Rs.)", "Days"]
        for w, h in zip(widths, heads, strict=True):
            pdf.cell(w, 7, h, border=1, fill=True, align="C")
        pdf.ln()
        pdf.set_font("Helvetica", "", 10)
        for b in bills:
            row = [_t(b.bill_no), _dmy(b.bill_date), _money(b.amount), _money(b.balance),
                   str(max((today - b.bill_date).days, 0))]
            for i, (w, v) in enumerate(zip(widths, row, strict=True)):
                pdf.cell(w, 6, v, border=1, align="R" if i >= 2 else "L")
            pdf.ln()
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(sum(widths[:3]), 7, "Total outstanding", border=1)
        pdf.cell(widths[3], 7, _money(total), border=1, align="R")
        pdf.cell(widths[4], 7, "", border=1)
        pdf.ln()
    else:
        pdf.set_font("Helvetica", "B", 11)
        pdf.cell(0, 8, f"Total outstanding: Rs. {_money(total)}", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 9)
        pdf.cell(0, 6, "Bill-wise details are not available.", new_x="LMARGIN", new_y="NEXT")

    buckets = [
        ("0-30 days", customer.aging_0_30), ("31-60 days", customer.aging_31_60),
        ("61-90 days", customer.aging_61_90), ("Over 90 days", customer.aging_90_plus),
    ]
    if any(v is not None for _, v in buckets):
        pdf.ln(5)
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(0, 6, "Ageing", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 10)
        for label, v in buckets:
            pdf.cell(40, 6, label, border=1)
            pdf.cell(40, 6, _money(v), border=1, align="R")
            pdf.ln()
    if customer.last_receipt_date:
        pdf.ln(4)
        pdf.set_font("Helvetica", "", 10)
        last = customer.last_receipt_amount
        amt = f" of Rs. {_money(last)}" if last else ""
        line = f"Last receipt: {_dmy(customer.last_receipt_date)}{amt}"
        pdf.cell(0, 6, line, new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())


def build_text(customer: Customer, bills: list[OpenBill], today: date) -> str:
    total = _total(customer, bills)
    lines = [f"Dear {customer.name}, your outstanding as on {_dmy(today)} is Rs. {total:,.0f}."]
    if bills:
        lines.append("")
        lines.append("Oldest bills:")
        for b in bills[:10]:
            lines.append(f"{b.bill_no} | {_dmy(b.bill_date)} | Rs. {b.balance:,.0f}")
        if len(bills) > 10:
            lines.append(f"... and {len(bills) - 10} more bills")
    lines.append("")
    lines.append("Kindly arrange payment at the earliest.")
    return "\n".join(lines)


@router.get("/customers/{customer_id}/statement.pdf")
def statement_pdf(
    customer_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> Response:
    c = _customer(customer_id, db)
    data = build_pdf(c, _bills(customer_id, db), today_ist())
    return Response(
        content=data,
        media_type="application/pdf",
        headers={"Content-Disposition": 'inline; filename="statement.pdf"'},
    )


@router.get("/customers/{customer_id}/statement-text", response_model=StatementText)
def statement_text(
    customer_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> StatementText:
    c = _customer(customer_id, db)
    return StatementText(text=build_text(c, _bills(customer_id, db), today_ist()))


@router.post("/customers/{customer_id}/statement/send")
def statement_send(
    customer_id: int,
    req: StatementSend,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    c = _customer(customer_id, db)
    known = phone_keys(c.phone)
    for ct in c.contacts:
        if ct.deleted_at is None:
            known |= phone_keys(ct.phone)
    if phone10(req.phone) not in known:
        raise HTTPException(400, "Send only to one of this customer's numbers")
    if not whatsapp.is_connected():
        raise HTTPException(503, "WhatsApp not connected")
    today = today_ist()
    data = build_pdf(c, _bills(customer_id, db), today)
    ok = whatsapp.send_document(
        req.phone, data, f"statement-{today.isoformat()}.pdf", "Statement of outstanding"
    )
    if not ok:
        raise HTTPException(502, "Failed to send the statement")
    db.add(
        Reminder(
            customer_id=customer_id,
            reminder_date=today,
            notes=f"[WhatsApp] Statement sent to {req.phone}",
            created_by=user.id,
        )
    )
    db.commit()
    return {"success": True, "detail": "Statement sent"}
