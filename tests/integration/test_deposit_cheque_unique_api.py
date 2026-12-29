"""A cheque that settles several invoices is one cheque on a deposit slip (BIZ-271)."""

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

CHEQUE = "20261107.01"


async def _cheque_payment(
    db_session: AsyncSession,
    *,
    nom: str,
    number: str,
    amount: str,
    cheque_number: str | None,
) -> int:
    contact = Contact(type=ContactType.CLIENT, nom=nom)
    db_session.add(contact)
    await db_session.flush()
    invoice = Invoice(
        number=number,
        type=InvoiceType.CLIENT,
        contact_id=contact.id,
        date=date(2026, 11, 1),
        total_amount=Decimal(amount),
        paid_amount=Decimal("0"),
        status=InvoiceStatus.SENT,
    )
    db_session.add(invoice)
    await db_session.flush()
    payment = Payment(
        invoice_id=invoice.id,
        contact_id=contact.id,
        amount=Decimal(amount),
        date=date(2026, 11, 7),
        method=PaymentMethod.CHEQUE,
        cheque_number=cheque_number,
        deposited=False,
    )
    db_session.add(payment)
    await db_session.commit()
    return payment.id


async def _split_cheque(db_session: AsyncSession) -> tuple[int, int]:
    """The real case: one 180 € cheque for two children on two contact records."""
    first = await _cheque_payment(
        db_session, nom="Enfant A", number="F-2026-901", amount="128.00", cheque_number=CHEQUE
    )
    second = await _cheque_payment(
        db_session,
        nom="Enfant B",
        number="F-2026-902",
        amount="52.00",
        cheque_number=f" {CHEQUE} ",
    )
    return first, second


async def _in_deposit(db_session: AsyncSession, payment_id: int) -> bool:
    payment = await db_session.get(Payment, payment_id)
    assert payment is not None
    await db_session.refresh(payment)
    return payment.in_deposit


@pytest.mark.asyncio
async def test_a_whole_cheque_makes_one_cheque_on_the_slip(
    client: AsyncClient, db_session: AsyncSession, admin_user: User, auth_headers: dict
) -> None:
    first, second = await _split_cheque(db_session)

    response = await client.post(
        "/api/bank/deposits",
        json={"date": "2026-11-10", "type": "cheques", "payment_ids": [first, second]},
        headers=auth_headers,
    )

    assert response.status_code == 201
    data = response.json()
    assert data["cheque_count"] == 1
    assert Decimal(data["total_amount"]) == Decimal("180.00")

    listed = await client.get("/api/bank/deposits", headers=auth_headers)
    assert [d["cheque_count"] for d in listed.json()] == [1]
    fetched = await client.get(f"/api/bank/deposits/{data['id']}", headers=auth_headers)
    assert fetched.json()["cheque_count"] == 1


@pytest.mark.asyncio
async def test_half_a_cheque_cannot_be_put_on_a_new_slip(
    client: AsyncClient, db_session: AsyncSession, admin_user: User, auth_headers: dict
) -> None:
    first, second = await _split_cheque(db_session)

    response = await client.post(
        "/api/bank/deposits",
        json={"date": "2026-11-10", "type": "cheques", "payment_ids": [first]},
        headers=auth_headers,
    )

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "DEPOSIT_PARTIAL_CHEQUE"
    assert not await _in_deposit(db_session, first)
    assert not await _in_deposit(db_session, second)


@pytest.mark.asyncio
async def test_half_a_cheque_cannot_be_added_to_a_slip(
    client: AsyncClient, db_session: AsyncSession, admin_user: User, auth_headers: dict
) -> None:
    other = await _cheque_payment(
        db_session, nom="Autre", number="F-2026-903", amount="40.00", cheque_number="OTHER-1"
    )
    first, _second = await _split_cheque(db_session)
    created = await client.post(
        "/api/bank/deposits",
        json={"date": "2026-11-10", "type": "cheques", "payment_ids": [other]},
        headers=auth_headers,
    )
    assert created.status_code == 201
    deposit_id = created.json()["id"]

    response = await client.patch(
        f"/api/bank/deposits/{deposit_id}",
        json={"payment_ids": [other, first]},
        headers=auth_headers,
    )

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "DEPOSIT_PARTIAL_CHEQUE"
    unchanged = await client.get(f"/api/bank/deposits/{deposit_id}", headers=auth_headers)
    assert unchanged.json()["payment_ids"] == [other]
    assert not await _in_deposit(db_session, first)


@pytest.mark.asyncio
async def test_half_a_cheque_cannot_be_removed_from_a_slip(
    client: AsyncClient, db_session: AsyncSession, admin_user: User, auth_headers: dict
) -> None:
    first, second = await _split_cheque(db_session)
    created = await client.post(
        "/api/bank/deposits",
        json={"date": "2026-11-10", "type": "cheques", "payment_ids": [first, second]},
        headers=auth_headers,
    )
    deposit_id = created.json()["id"]

    response = await client.patch(
        f"/api/bank/deposits/{deposit_id}",
        json={"payment_ids": [first]},
        headers=auth_headers,
    )

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "DEPOSIT_PARTIAL_CHEQUE"
    assert await _in_deposit(db_session, second)


@pytest.mark.asyncio
async def test_a_sibling_already_on_another_slip_does_not_block(
    client: AsyncClient, db_session: AsyncSession, admin_user: User, auth_headers: dict
) -> None:
    """Older data may already hold half a cheque on a slip: the other half stays depositable."""
    first, second = await _split_cheque(db_session)
    payment = await db_session.get(Payment, first)
    assert payment is not None
    payment.in_deposit = True
    await db_session.commit()

    response = await client.post(
        "/api/bank/deposits",
        json={"date": "2026-11-10", "type": "cheques", "payment_ids": [second]},
        headers=auth_headers,
    )

    assert response.status_code == 201
    assert response.json()["cheque_count"] == 1


@pytest.mark.asyncio
async def test_cheques_without_number_are_counted_one_by_one(
    client: AsyncClient, db_session: AsyncSession, admin_user: User, auth_headers: dict
) -> None:
    a = await _cheque_payment(
        db_session, nom="Sans A", number="F-2026-904", amount="10.00", cheque_number=None
    )
    b = await _cheque_payment(
        db_session, nom="Sans B", number="F-2026-905", amount="20.00", cheque_number=None
    )

    response = await client.post(
        "/api/bank/deposits",
        json={"date": "2026-11-10", "type": "cheques", "payment_ids": [a]},
        headers=auth_headers,
    )
    assert response.status_code == 201
    assert response.json()["cheque_count"] == 1

    patched = await client.patch(
        f"/api/bank/deposits/{response.json()['id']}",
        json={"payment_ids": [a, b]},
        headers=auth_headers,
    )
    assert patched.status_code == 200
    assert patched.json()["cheque_count"] == 2
