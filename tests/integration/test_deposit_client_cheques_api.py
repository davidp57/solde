"""Only client cheques go on a deposit slip: a supplier cheque is refused (BIZ-275)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models.contact import Contact, ContactType
from backend.models.invoice import Invoice, InvoiceStatus, InvoiceType
from backend.models.payment import Payment, PaymentMethod
from backend.models.user import User


async def _cheque_payment(
    db_session: AsyncSession, *, invoice_type: InvoiceType, number: str, cheque_number: str
) -> int:
    contact_type = (
        ContactType.CLIENT if invoice_type == InvoiceType.CLIENT else ContactType.FOURNISSEUR
    )
    contact = Contact(type=contact_type, nom=f"Contact {number}")
    db_session.add(contact)
    await db_session.flush()
    invoice = Invoice(
        number=number,
        type=invoice_type,
        contact_id=contact.id,
        date=date(2026, 11, 1),
        total_amount=Decimal("90.00"),
        paid_amount=Decimal("0"),
        status=InvoiceStatus.SENT,
    )
    db_session.add(invoice)
    await db_session.flush()
    payment = Payment(
        invoice_id=invoice.id,
        contact_id=contact.id,
        amount=Decimal("90.00"),
        date=date(2026, 11, 7),
        method=PaymentMethod.CHEQUE,
        cheque_number=cheque_number,
        deposited=False,
    )
    db_session.add(payment)
    await db_session.commit()
    return payment.id


async def _in_deposit(db_session: AsyncSession, payment_id: int) -> bool:
    payment = await db_session.get(Payment, payment_id)
    assert payment is not None
    await db_session.refresh(payment)
    return payment.in_deposit


@pytest.mark.asyncio
async def test_a_supplier_cheque_cannot_be_put_on_a_new_slip(
    client: AsyncClient, db_session: AsyncSession, admin_user: User, auth_headers: dict
) -> None:
    client_cheque = await _cheque_payment(
        db_session, invoice_type=InvoiceType.CLIENT, number="F-2026-950", cheque_number="C-1"
    )
    supplier_cheque = await _cheque_payment(
        db_session, invoice_type=InvoiceType.FOURNISSEUR, number="FF-2026-950", cheque_number="S-1"
    )

    response = await client.post(
        "/api/bank/deposits",
        json={
            "date": "2026-11-10",
            "type": "cheques",
            "payment_ids": [client_cheque, supplier_cheque],
        },
        headers=auth_headers,
    )

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "DEPOSIT_NOT_CLIENT_CHEQUE"
    assert not await _in_deposit(db_session, client_cheque)
    assert not await _in_deposit(db_session, supplier_cheque)


@pytest.mark.asyncio
async def test_a_supplier_cheque_cannot_be_added_to_a_slip(
    client: AsyncClient, db_session: AsyncSession, admin_user: User, auth_headers: dict
) -> None:
    client_cheque = await _cheque_payment(
        db_session, invoice_type=InvoiceType.CLIENT, number="F-2026-951", cheque_number="C-2"
    )
    supplier_cheque = await _cheque_payment(
        db_session, invoice_type=InvoiceType.FOURNISSEUR, number="FF-2026-951", cheque_number="S-2"
    )
    created = await client.post(
        "/api/bank/deposits",
        json={"date": "2026-11-10", "type": "cheques", "payment_ids": [client_cheque]},
        headers=auth_headers,
    )
    assert created.status_code == 201
    deposit_id = created.json()["id"]

    response = await client.patch(
        f"/api/bank/deposits/{deposit_id}",
        json={"payment_ids": [client_cheque, supplier_cheque]},
        headers=auth_headers,
    )

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "DEPOSIT_NOT_CLIENT_CHEQUE"
    assert not await _in_deposit(db_session, supplier_cheque)
    fetched = await client.get(f"/api/bank/deposits/{deposit_id}", headers=auth_headers)
    assert fetched.json()["payment_ids"] == [client_cheque]
