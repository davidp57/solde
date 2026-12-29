"""Unit tests for the payment service."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models.accounting_entry import AccountingEntry, EntrySourceType
from backend.models.bank import BankTransaction, DepositType
from backend.models.cash import CashEntrySource, CashMovementType, CashRegister
from backend.models.contact import Contact, ContactType
from backend.models.fiscal_year import FiscalYear, FiscalYearStatus
from backend.models.import_run import (
    ImportEffect,
    ImportEffectAction,
    ImportEffectStatus,
    ImportOperation,
    ImportOperationDecision,
    ImportOperationStatus,
    ImportRun,
    ImportRunStatus,
)
from backend.models.invoice import Invoice, InvoiceStatus, InvoiceType
from backend.models.payment import Payment, PaymentMethod
from backend.schemas.bank import DepositCreate
from backend.schemas.payment import PaymentCreate, PaymentUpdate
from backend.services import bank_service
from backend.services import payment as payment_service

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _make_contact(db: AsyncSession) -> Contact:
    c = Contact(type=ContactType.CLIENT, nom="Dupont", prenom="Alice")
    db.add(c)
    await db.flush()
    return c


async def _make_invoice(
    db: AsyncSession,
    contact_id: int,
    total: Decimal = Decimal("100.00"),
    status: InvoiceStatus = InvoiceStatus.SENT,
) -> Invoice:
    inv = Invoice(
        number="F-2024-001",
        type=InvoiceType.CLIENT,
        contact_id=contact_id,
        date=date(2024, 1, 15),
        total_amount=total,
        paid_amount=Decimal("0"),
        status=status,
    )
    db.add(inv)
    await db.flush()
    return inv


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_create_payment_basic(db_session: AsyncSession) -> None:
    """Creating a payment persists it and refreshes the invoice status."""
    contact = await _make_contact(db_session)
    inv = await _make_invoice(db_session, contact.id, Decimal("100.00"))

    payload = PaymentCreate(
        invoice_id=inv.id,
        contact_id=contact.id,
        amount=Decimal("100.00"),
        date=date(2024, 2, 1),
        method=PaymentMethod.CHEQUE,
    )
    payment = await payment_service.create_payment(db_session, payload)

    assert payment.id is not None
    assert payment.amount == Decimal("100.00")
    assert payment.method == PaymentMethod.CHEQUE
    assert payment.deposited is False


@pytest.mark.asyncio
async def test_create_payment_sets_invoice_paid(db_session: AsyncSession) -> None:
    """Full payment sets invoice status to PAID."""
    contact = await _make_contact(db_session)
    inv = await _make_invoice(db_session, contact.id, Decimal("50.00"))

    payload = PaymentCreate(
        invoice_id=inv.id,
        contact_id=contact.id,
        amount=Decimal("50.00"),
        date=date(2024, 2, 1),
        method=PaymentMethod.CHEQUE,
    )
    await payment_service.create_payment(db_session, payload)

    await db_session.refresh(inv)
    assert inv.status == InvoiceStatus.PAID
    assert inv.paid_amount == Decimal("50.00")


@pytest.mark.asyncio
async def test_create_payment_client_virement_is_rejected(db_session: AsyncSession) -> None:
    contact = await _make_contact(db_session)
    inv = await _make_invoice(db_session, contact.id, Decimal("50.00"))

    with pytest.raises(
        ValueError,
        match="client virement payments must be created from bank reconciliation",
    ):
        await payment_service.create_payment(
            db_session,
            PaymentCreate(
                invoice_id=inv.id,
                contact_id=contact.id,
                amount=Decimal("50.00"),
                date=date(2024, 2, 1),
                method=PaymentMethod.VIREMENT,
            ),
        )


@pytest.mark.asyncio
async def test_create_payment_rejects_unknown_invoice(db_session: AsyncSession) -> None:
    contact = await _make_contact(db_session)

    with pytest.raises(payment_service.InvoiceNotFoundError, match="Invoice not found"):
        await payment_service.create_payment(
            db_session,
            PaymentCreate(
                invoice_id=999999,
                contact_id=contact.id,
                amount=Decimal("50.00"),
                date=date(2024, 2, 1),
                method=PaymentMethod.CHEQUE,
            ),
        )


@pytest.mark.asyncio
async def test_create_payment_partial(db_session: AsyncSession) -> None:
    """Partial payment sets invoice status to PARTIAL."""
    contact = await _make_contact(db_session)
    inv = await _make_invoice(db_session, contact.id, Decimal("100.00"))

    payload = PaymentCreate(
        invoice_id=inv.id,
        contact_id=contact.id,
        amount=Decimal("40.00"),
        date=date(2024, 2, 1),
        method=PaymentMethod.ESPECES,
    )
    await payment_service.create_payment(db_session, payload)

    await db_session.refresh(inv)
    assert inv.status == InvoiceStatus.PARTIAL
    assert inv.paid_amount == Decimal("40.00")

    cash_entries = list(
        (await db_session.execute(select(CashRegister).order_by(CashRegister.id.asc()))).scalars()
    )
    assert len(cash_entries) == 1
    assert cash_entries[0].amount == Decimal("40.00")
    assert cash_entries[0].type == CashMovementType.IN
    assert cash_entries[0].source == CashEntrySource.PAYMENT


@pytest.mark.asyncio
async def test_create_payment_cheque_does_not_create_treasury_entry(
    db_session: AsyncSession,
) -> None:
    contact = await _make_contact(db_session)
    inv = await _make_invoice(db_session, contact.id, Decimal("100.00"))

    await payment_service.create_payment(
        db_session,
        PaymentCreate(
            invoice_id=inv.id,
            contact_id=contact.id,
            amount=Decimal("40.00"),
            date=date(2024, 2, 1),
            method=PaymentMethod.CHEQUE,
        ),
    )

    bank_transactions = list((await db_session.execute(select(BankTransaction))).scalars())
    cash_entries = list((await db_session.execute(select(CashRegister))).scalars())
    assert bank_transactions == []
    assert cash_entries == []


@pytest.mark.asyncio
async def test_update_cash_payment_rejects_amount_change(db_session: AsyncSession) -> None:
    contact = await _make_contact(db_session)
    inv = await _make_invoice(db_session, contact.id, Decimal("100.00"))
    payment = await payment_service.create_payment(
        db_session,
        PaymentCreate(
            invoice_id=inv.id,
            contact_id=contact.id,
            amount=Decimal("40.00"),
            date=date(2024, 2, 1),
            method=PaymentMethod.ESPECES,
        ),
    )

    with pytest.raises(
        ValueError,
        match="cash client payments cannot change amount after creation",
    ):
        await payment_service.update_payment(
            db_session,
            payment.id,
            PaymentUpdate(amount=Decimal("50.00")),
        )


@pytest.mark.asyncio
async def test_update_client_payment_rejects_method_change_between_cheque_and_cash(
    db_session: AsyncSession,
) -> None:
    contact = await _make_contact(db_session)
    inv = await _make_invoice(db_session, contact.id, Decimal("100.00"))
    payment = await payment_service.create_payment(
        db_session,
        PaymentCreate(
            invoice_id=inv.id,
            contact_id=contact.id,
            amount=Decimal("40.00"),
            date=date(2024, 2, 1),
            method=PaymentMethod.CHEQUE,
        ),
    )

    with pytest.raises(
        ValueError,
        match="client cheque and cash payments cannot change method after creation",
    ):
        await payment_service.update_payment(
            db_session,
            payment.id,
            PaymentUpdate(method=PaymentMethod.ESPECES),
        )


@pytest.mark.asyncio
async def test_create_multiple_payments_sum(db_session: AsyncSession) -> None:
    """Multiple payments sum to set the invoice as PAID."""
    contact = await _make_contact(db_session)
    inv = await _make_invoice(db_session, contact.id, Decimal("100.00"))

    for amount in [Decimal("60.00"), Decimal("40.00")]:
        payload = PaymentCreate(
            invoice_id=inv.id,
            contact_id=contact.id,
            amount=amount,
            date=date(2024, 2, 1),
            method=PaymentMethod.CHEQUE,
        )
        await payment_service.create_payment(db_session, payload)

    await db_session.refresh(inv)
    assert inv.status == InvoiceStatus.PAID


@pytest.mark.asyncio
async def test_get_payment_found(db_session: AsyncSession) -> None:
    contact = await _make_contact(db_session)
    inv = await _make_invoice(db_session, contact.id)
    payload = PaymentCreate(
        invoice_id=inv.id,
        contact_id=contact.id,
        amount=Decimal("10.00"),
        date=date(2024, 2, 1),
        method=PaymentMethod.ESPECES,
    )
    created = await payment_service.create_payment(db_session, payload)
    found = await payment_service.get_payment(db_session, created.id)
    assert found is not None
    assert found.id == created.id


@pytest.mark.asyncio
async def test_get_payment_not_found(db_session: AsyncSession) -> None:
    result = await payment_service.get_payment(db_session, 9999)
    assert result is None


@pytest.mark.asyncio
async def test_list_payments_filter_invoice(db_session: AsyncSession) -> None:
    contact = await _make_contact(db_session)
    inv1 = await _make_invoice(db_session, contact.id, Decimal("100.00"))
    inv2 = Invoice(
        number="F-2024-002",
        type=InvoiceType.CLIENT,
        contact_id=contact.id,
        date=date(2024, 1, 15),
        total_amount=Decimal("50.00"),
        paid_amount=Decimal("0"),
        status=InvoiceStatus.SENT,
    )
    db_session.add(inv2)
    await db_session.flush()

    for inv, amount in [(inv1, Decimal("30.00")), (inv2, Decimal("20.00"))]:
        await payment_service.create_payment(
            db_session,
            PaymentCreate(
                invoice_id=inv.id,
                contact_id=contact.id,
                amount=amount,
                date=date(2024, 2, 1),
                method=PaymentMethod.CHEQUE,
            ),
        )

    payments = await payment_service.list_payments(db_session, invoice_id=inv1.id)
    assert len(payments) == 1
    assert payments[0].invoice_id == inv1.id


@pytest.mark.asyncio
async def test_list_payments_undeposited_only(db_session: AsyncSession) -> None:
    contact = await _make_contact(db_session)
    inv = await _make_invoice(db_session, contact.id, Decimal("100.00"))
    p1 = await payment_service.create_payment(
        db_session,
        PaymentCreate(
            invoice_id=inv.id,
            contact_id=contact.id,
            amount=Decimal("30.00"),
            date=date(2024, 2, 1),
            method=PaymentMethod.CHEQUE,
        ),
    )
    # manually mark one as deposited via ORM
    orm_p1 = await db_session.get(Payment, p1.id)
    assert orm_p1 is not None
    orm_p1.deposited = True
    await db_session.commit()

    await payment_service.create_payment(
        db_session,
        PaymentCreate(
            invoice_id=inv.id,
            contact_id=contact.id,
            amount=Decimal("20.00"),
            date=date(2024, 2, 2),
            method=PaymentMethod.CHEQUE,
        ),
    )

    undep = await payment_service.list_payments(db_session, undeposited_only=True)
    assert all(not p.deposited for p in undep)
    assert len(undep) == 1


@pytest.mark.asyncio
async def test_update_payment(db_session: AsyncSession) -> None:
    contact = await _make_contact(db_session)
    inv = await _make_invoice(db_session, contact.id, Decimal("100.00"))
    p = await payment_service.create_payment(
        db_session,
        PaymentCreate(
            invoice_id=inv.id,
            contact_id=contact.id,
            amount=Decimal("50.00"),
            date=date(2024, 2, 1),
            method=PaymentMethod.CHEQUE,
        ),
    )
    with pytest.raises(ValueError, match="payments cannot change amount after creation"):
        await payment_service.update_payment(
            db_session, p.id, PaymentUpdate(amount=Decimal("100.00"))
        )


@pytest.mark.asyncio
async def test_update_payment_allows_minor_reference_and_notes_changes(
    db_session: AsyncSession,
) -> None:
    contact = await _make_contact(db_session)
    inv = await _make_invoice(db_session, contact.id, Decimal("100.00"))
    p = await payment_service.create_payment(
        db_session,
        PaymentCreate(
            invoice_id=inv.id,
            contact_id=contact.id,
            amount=Decimal("50.00"),
            date=date(2024, 2, 1),
            method=PaymentMethod.CHEQUE,
            cheque_number="CHQ-001",
        ),
    )

    updated = await payment_service.update_payment(
        db_session,
        p.id,
        PaymentUpdate(
            cheque_number="CHQ-002",
            reference="REF-2024-001",
            notes="Correction mineure",
        ),
    )

    assert updated.amount == Decimal("50.00")
    assert updated.date == date(2024, 2, 1)
    assert updated.method == PaymentMethod.CHEQUE
    assert updated.cheque_number == "CHQ-002"
    assert updated.reference == "REF-2024-001"
    assert updated.notes == "Correction mineure"


@pytest.mark.asyncio
async def test_update_cheque_payment_rejects_date_change(db_session: AsyncSession) -> None:
    contact = await _make_contact(db_session)
    inv = await _make_invoice(db_session, contact.id, Decimal("100.00"))
    payment = await payment_service.create_payment(
        db_session,
        PaymentCreate(
            invoice_id=inv.id,
            contact_id=contact.id,
            amount=Decimal("40.00"),
            date=date(2024, 2, 1),
            method=PaymentMethod.CHEQUE,
        ),
    )

    with pytest.raises(ValueError, match="payments cannot change date after creation"):
        await payment_service.update_payment(
            db_session,
            payment.id,
            PaymentUpdate(date=date(2024, 2, 5)),
        )


@pytest.mark.asyncio
async def test_cancel_payment_reverts_invoice(db_session: AsyncSession) -> None:
    """Cancelling an uncashed cheque removes it and sends the invoice back to SENT."""
    contact = await _make_contact(db_session)
    inv = await _make_invoice(db_session, contact.id, Decimal("100.00"))
    p = await payment_service.create_payment(
        db_session,
        PaymentCreate(
            invoice_id=inv.id,
            contact_id=contact.id,
            amount=Decimal("100.00"),
            date=date(2024, 2, 1),
            method=PaymentMethod.CHEQUE,
        ),
    )
    await db_session.refresh(inv)
    assert inv.status == InvoiceStatus.PAID

    await payment_service.cancel_payment(db_session, p.id)

    await db_session.refresh(inv)
    assert inv.status == InvoiceStatus.SENT
    assert inv.paid_amount == Decimal("0")
    assert await payment_service.get_payment(db_session, p.id) is None


@pytest.mark.asyncio
async def test_create_supplier_cash_payment_creates_cash_out(db_session: AsyncSession) -> None:
    """Supplier cash payment creates a CashMovementType.OUT entry automatically."""
    contact = Contact(type=ContactType.FOURNISSEUR, nom="Fournisseur", prenom="Test")
    db_session.add(contact)
    await db_session.flush()

    inv = Invoice(
        number="FF-2024-001",
        type=InvoiceType.FOURNISSEUR,
        contact_id=contact.id,
        date=date(2024, 3, 1),
        total_amount=Decimal("75.00"),
        paid_amount=Decimal("0"),
        status=InvoiceStatus.SENT,
    )
    db_session.add(inv)
    await db_session.flush()

    await payment_service.create_payment(
        db_session,
        PaymentCreate(
            invoice_id=inv.id,
            contact_id=contact.id,
            amount=Decimal("75.00"),
            date=date(2024, 3, 15),
            method=PaymentMethod.ESPECES,
        ),
    )

    cash_entries = list(
        (await db_session.execute(select(CashRegister).order_by(CashRegister.id.asc()))).scalars()
    )
    assert len(cash_entries) == 1
    assert cash_entries[0].amount == Decimal("75.00")
    assert cash_entries[0].type == CashMovementType.OUT
    assert cash_entries[0].source == CashEntrySource.PAYMENT
    assert cash_entries[0].contact_id == contact.id


@pytest.mark.asyncio
async def test_create_supplier_cheque_payment_no_cash_entry(db_session: AsyncSession) -> None:
    """Supplier cheque payment must not create any cash entry."""
    contact = Contact(type=ContactType.FOURNISSEUR, nom="Fournisseur", prenom="Test")
    db_session.add(contact)
    await db_session.flush()

    inv = Invoice(
        number="FF-2024-002",
        type=InvoiceType.FOURNISSEUR,
        contact_id=contact.id,
        date=date(2024, 3, 1),
        total_amount=Decimal("50.00"),
        paid_amount=Decimal("0"),
        status=InvoiceStatus.SENT,
    )
    db_session.add(inv)
    await db_session.flush()

    await payment_service.create_payment(
        db_session,
        PaymentCreate(
            invoice_id=inv.id,
            contact_id=contact.id,
            amount=Decimal("50.00"),
            date=date(2024, 3, 15),
            method=PaymentMethod.CHEQUE,
        ),
    )

    cash_entries = list((await db_session.execute(select(CashRegister))).scalars())
    assert cash_entries == []


@pytest.mark.asyncio
async def test_disputed_invoice_not_updated(db_session: AsyncSession) -> None:
    """DISPUTED invoice status is not overwritten by a payment."""
    contact = await _make_contact(db_session)
    inv = await _make_invoice(
        db_session, contact.id, Decimal("100.00"), status=InvoiceStatus.DISPUTED
    )
    await payment_service.create_payment(
        db_session,
        PaymentCreate(
            invoice_id=inv.id,
            contact_id=contact.id,
            amount=Decimal("100.00"),
            date=date(2024, 2, 1),
            method=PaymentMethod.CHEQUE,
        ),
    )
    await db_session.refresh(inv)
    assert inv.status == InvoiceStatus.DISPUTED


# ---------------------------------------------------------------------------
# Cancellation
# ---------------------------------------------------------------------------


async def _make_cheque(
    db: AsyncSession,
    contact_id: int,
    invoice_id: int,
    amount: Decimal,
) -> int:
    payment = await payment_service.create_payment(
        db,
        PaymentCreate(
            invoice_id=invoice_id,
            contact_id=contact_id,
            amount=amount,
            date=date(2024, 2, 1),
            method=PaymentMethod.CHEQUE,
        ),
    )
    return payment.id


@pytest.mark.asyncio
async def test_cancel_payment_keeps_deposit_with_other_cheques(db_session: AsyncSession) -> None:
    """Cancelling one cheque of a shared slip keeps the slip and lowers its total."""
    contact = await _make_contact(db_session)
    inv = await _make_invoice(db_session, contact.id, Decimal("300.00"))
    first = await _make_cheque(db_session, contact.id, inv.id, Decimal("120.00"))
    second = await _make_cheque(db_session, contact.id, inv.id, Decimal("80.00"))
    deposit = await bank_service.create_deposit(
        db_session,
        DepositCreate(
            date=date(2024, 2, 2),
            type=DepositType.CHEQUES,
            payment_ids=[first, second],
        ),
    )
    assert deposit.total_amount == Decimal("200.00")

    await payment_service.cancel_payment(db_session, first)

    await db_session.refresh(deposit)
    assert deposit.total_amount == Decimal("80.00")
    assert await bank_service.get_deposit_payment_ids(db_session, deposit.id) == [second]
    assert await payment_service.get_payment(db_session, first) is None


@pytest.mark.asyncio
async def test_cancel_payment_deletes_slip_left_empty(db_session: AsyncSession) -> None:
    """A slip holding only the cancelled cheque is removed, associations included."""
    contact = await _make_contact(db_session)
    inv = await _make_invoice(db_session, contact.id, Decimal("100.00"))
    only = await _make_cheque(db_session, contact.id, inv.id, Decimal("100.00"))
    deposit = await bank_service.create_deposit(
        db_session,
        DepositCreate(
            date=date(2024, 2, 2),
            type=DepositType.CHEQUES,
            payment_ids=[only],
        ),
    )
    deposit_id = deposit.id

    await payment_service.cancel_payment(db_session, only)

    assert await bank_service.get_deposit(db_session, deposit_id) is None
    assert await bank_service.get_deposit_payment_ids(db_session, deposit_id) == []


@pytest.mark.asyncio
async def test_cancel_payment_removes_accounting_entries(db_session: AsyncSession) -> None:
    """Entries generated by the payment are dropped along with it."""
    contact = await _make_contact(db_session)
    inv = await _make_invoice(db_session, contact.id, Decimal("100.00"))
    payment_id = await _make_cheque(db_session, contact.id, inv.id, Decimal("100.00"))
    db_session.add(
        AccountingEntry(
            entry_number="EC-0001",
            date=date(2024, 2, 1),
            account_number="511200",
            label="Cheque",
            debit=Decimal("100.00"),
            credit=Decimal("0"),
            source_type=EntrySourceType.PAYMENT,
            source_id=payment_id,
        )
    )
    await db_session.flush()

    await payment_service.cancel_payment(db_session, payment_id)

    remaining = list(
        (
            await db_session.execute(
                select(AccountingEntry).where(
                    AccountingEntry.source_type == EntrySourceType.PAYMENT,
                    AccountingEntry.source_id == payment_id,
                )
            )
        ).scalars()
    )
    assert remaining == []


@pytest.mark.asyncio
async def test_cancel_cash_payment_removes_it_from_the_till(db_session: AsyncSession) -> None:
    """Cash sits in the till, not at the bank: a mistyped receipt stays correctable."""
    contact = await _make_contact(db_session)
    inv = await _make_invoice(db_session, contact.id, Decimal("100.00"))
    payment = await payment_service.create_payment(
        db_session,
        PaymentCreate(
            invoice_id=inv.id,
            contact_id=contact.id,
            amount=Decimal("100.00"),
            date=date(2024, 2, 1),
            method=PaymentMethod.ESPECES,
        ),
    )
    assert payment.deposited is True  # cash is marked deposited from creation

    preview = await payment_service.preview_payment_cancellation(db_session, payment.id)
    assert preview.can_cancel is True

    await payment_service.cancel_payment(db_session, payment.id)

    assert await payment_service.get_payment(db_session, payment.id) is None
    till = list(
        (
            await db_session.execute(
                select(CashRegister).where(CashRegister.payment_id == payment.id)
            )
        ).scalars()
    )
    assert till == []
    refreshed = (await db_session.execute(select(Invoice).where(Invoice.id == inv.id))).scalar_one()
    assert refreshed.paid_amount == Decimal("0.00")
    assert refreshed.status != InvoiceStatus.PAID


async def _make_cash_receipt(db: AsyncSession, receipt_date: date) -> int:
    contact = await _make_contact(db)
    inv = await _make_invoice(db, contact.id, Decimal("100.00"))
    payment = await payment_service.create_payment(
        db,
        PaymentCreate(
            invoice_id=inv.id,
            contact_id=contact.id,
            amount=Decimal("100.00"),
            date=receipt_date,
            method=PaymentMethod.ESPECES,
        ),
    )
    return payment.id


async def _bank_cash(db: AsyncSession, deposit_date: date, *, confirm: bool = True) -> None:
    deposit = await bank_service.create_deposit(
        db,
        DepositCreate(
            date=deposit_date,
            type=DepositType.ESPECES,
            total_amount=Decimal("100.00"),
        ),
    )
    if confirm:
        await bank_service.confirm_deposit(db, deposit.id)


@pytest.mark.asyncio
async def test_cancel_cash_payment_refused_once_the_cash_went_to_the_bank(
    db_session: AsyncSession,
) -> None:
    """Cash swept to the bank by a confirmed slip is no longer in the till (issue #196).

    Cancelling would delete the till's IN movement while the slip's OUT stays,
    leaving the till 100 € short of what was actually counted.
    """
    payment_id = await _make_cash_receipt(db_session, date(2024, 2, 1))
    await _bank_cash(db_session, date(2024, 2, 5))

    preview = await payment_service.preview_payment_cancellation(db_session, payment_id)
    assert preview.can_cancel is False
    assert preview.reason_code == "PAYMENT_CASH_BANKED"

    with pytest.raises(payment_service.PaymentCancelError) as exc_info:
        await payment_service.cancel_payment(db_session, payment_id)

    assert exc_info.value.code == "PAYMENT_CASH_BANKED"
    assert await payment_service.get_payment(db_session, payment_id) is not None
    till = list(
        (
            await db_session.execute(
                select(CashRegister).where(CashRegister.payment_id == payment_id)
            )
        ).scalars()
    )
    assert len(till) == 1


@pytest.mark.asyncio
async def test_cancel_cash_payment_allowed_when_only_an_earlier_slip_was_banked(
    db_session: AsyncSession,
) -> None:
    """A slip made up before the receipt could not have carried its cash."""
    payment_id = await _make_cash_receipt(db_session, date(2024, 2, 10))
    await _bank_cash(db_session, date(2024, 2, 5))

    preview = await payment_service.preview_payment_cancellation(db_session, payment_id)

    assert preview.can_cancel is True


@pytest.mark.asyncio
async def test_cancel_cash_payment_allowed_while_the_slip_is_not_confirmed(
    db_session: AsyncSession,
) -> None:
    """An unconfirmed slip has not taken the cash out of the till yet."""
    payment_id = await _make_cash_receipt(db_session, date(2024, 2, 1))
    await _bank_cash(db_session, date(2024, 2, 5), confirm=False)

    preview = await payment_service.preview_payment_cancellation(db_session, payment_id)

    assert preview.can_cancel is True


@pytest.mark.asyncio
async def test_cancel_payment_refused_when_deposited(db_session: AsyncSession) -> None:
    """A cheque already cashed in at the bank cannot be cancelled."""
    contact = await _make_contact(db_session)
    inv = await _make_invoice(db_session, contact.id, Decimal("100.00"))
    payment_id = await _make_cheque(db_session, contact.id, inv.id, Decimal("100.00"))
    payment = (
        await db_session.execute(select(Payment).where(Payment.id == payment_id))
    ).scalar_one()
    payment.deposited = True
    await db_session.flush()

    with pytest.raises(payment_service.PaymentCancelError) as exc_info:
        await payment_service.cancel_payment(db_session, payment_id)

    assert exc_info.value.code == "PAYMENT_DEPOSITED"
    assert await payment_service.get_payment(db_session, payment_id) is not None


async def _make_supplier_invoice(db: AsyncSession) -> tuple[Contact, Invoice]:
    contact = Contact(type=ContactType.FOURNISSEUR, nom="Fournisseur", prenom="Test")
    db.add(contact)
    await db.flush()
    inv = Invoice(
        number="FA-2024-009",
        type=InvoiceType.FOURNISSEUR,
        contact_id=contact.id,
        date=date(2024, 1, 15),
        total_amount=Decimal("100.00"),
        paid_amount=Decimal("0"),
        status=InvoiceStatus.SENT,
    )
    db.add(inv)
    await db.flush()
    return contact, inv


async def _pay_supplier(
    db: AsyncSession, contact: Contact, inv: Invoice, method: PaymentMethod
) -> int:
    payment = await payment_service.create_payment(
        db,
        PaymentCreate(
            invoice_id=inv.id,
            contact_id=contact.id,
            amount=Decimal("100.00"),
            date=date(2024, 2, 1),
            method=method,
        ),
    )
    return payment.id


@pytest.mark.asyncio
async def test_cancel_supplier_transfer_reverts_invoice(db_session: AsyncSession) -> None:
    """A mistyped transfer to a supplier, not yet linked to the statement, can be undone."""
    contact, inv = await _make_supplier_invoice(db_session)
    payment_id = await _pay_supplier(db_session, contact, inv, PaymentMethod.VIREMENT)

    preview = await payment_service.preview_payment_cancellation(db_session, payment_id)
    assert preview.can_cancel is True

    await payment_service.cancel_payment(db_session, payment_id)

    assert await payment_service.get_payment(db_session, payment_id) is None
    refreshed = (await db_session.execute(select(Invoice).where(Invoice.id == inv.id))).scalar_one()
    assert refreshed.paid_amount == Decimal("0.00")
    assert refreshed.status != InvoiceStatus.PAID


@pytest.mark.asyncio
async def test_cancel_supplier_cash_payment_puts_money_back_in_the_till(
    db_session: AsyncSession,
) -> None:
    """Cancelling cash paid to a supplier drops the till outflow it created."""
    contact, inv = await _make_supplier_invoice(db_session)
    payment_id = await _pay_supplier(db_session, contact, inv, PaymentMethod.ESPECES)
    outflows = select(CashRegister).where(
        CashRegister.payment_id == payment_id,
        CashRegister.type == CashMovementType.OUT,
    )
    assert len(list((await db_session.execute(outflows)).scalars())) == 1

    await payment_service.cancel_payment(db_session, payment_id)

    assert list((await db_session.execute(outflows)).scalars()) == []


@pytest.mark.asyncio
async def test_cancel_supplier_cash_payment_allowed_after_a_cash_slip(
    db_session: AsyncSession,
) -> None:
    """A slip only carries receipts: undoing a payout gives money back to the till."""
    contact, inv = await _make_supplier_invoice(db_session)
    payment_id = await _pay_supplier(db_session, contact, inv, PaymentMethod.ESPECES)
    await _bank_cash(db_session, date(2024, 2, 5))

    preview = await payment_service.preview_payment_cancellation(db_session, payment_id)
    assert preview.can_cancel is True

    await payment_service.cancel_payment(db_session, payment_id)

    assert await payment_service.get_payment(db_session, payment_id) is None


@pytest.mark.asyncio
async def test_cancel_supplier_transfer_refused_once_linked_to_statement(
    db_session: AsyncSession,
) -> None:
    """Once the transfer is matched to its statement line, the money has left: no undo."""
    contact, inv = await _make_supplier_invoice(db_session)
    payment_id = await _pay_supplier(db_session, contact, inv, PaymentMethod.VIREMENT)
    db_session.add(
        BankTransaction(
            date=date(2024, 2, 3),
            amount=Decimal("-100.00"),
            description="VIR Fournisseur",
            payment_id=payment_id,
        )
    )
    await db_session.flush()

    with pytest.raises(payment_service.PaymentCancelError) as exc_info:
        await payment_service.cancel_payment(db_session, payment_id)

    assert exc_info.value.code == "PAYMENT_RECONCILED"


async def _mark_as_imported(
    db: AsyncSession,
    payment_id: int,
    status: ImportEffectStatus = ImportEffectStatus.APPLIED,
) -> None:
    run = ImportRun(import_type="gestion", status=ImportRunStatus.COMPLETED, file_hash="x" * 64)
    db.add(run)
    await db.flush()
    operation = ImportOperation(
        run_id=run.id,
        position=1,
        operation_type="create_payment",
        title="Règlement importé",
        decision=ImportOperationDecision.APPLY,
        status=ImportOperationStatus.APPLIED,
    )
    db.add(operation)
    await db.flush()
    db.add(
        ImportEffect(
            operation_id=operation.id,
            position=1,
            entity_type="payment",
            action=ImportEffectAction.CREATE,
            entity_id=payment_id,
            status=status,
        )
    )
    await db.flush()


@pytest.mark.asyncio
async def test_cancel_payment_refused_when_created_by_import(db_session: AsyncSession) -> None:
    """Deleting a payment the Excel import created would break undoing that import."""
    contact = await _make_contact(db_session)
    inv = await _make_invoice(db_session, contact.id, Decimal("100.00"))
    payment_id = await _make_cheque(db_session, contact.id, inv.id, Decimal("100.00"))
    await _mark_as_imported(db_session, payment_id)

    preview = await payment_service.preview_payment_cancellation(db_session, payment_id)
    assert preview.can_cancel is False
    assert preview.reason_code == "PAYMENT_IMPORTED"
    with pytest.raises(payment_service.PaymentCancelError) as exc_info:
        await payment_service.cancel_payment(db_session, payment_id)
    assert exc_info.value.code == "PAYMENT_IMPORTED"
    assert await payment_service.get_payment(db_session, payment_id) is not None


@pytest.mark.asyncio
async def test_cancel_refusal_for_imported_payment_names_the_bank_first(
    db_session: AsyncSession,
) -> None:
    """An imported cheque already cashed in is refused for that reason, not for its import.

    "Undo the import" would be the wrong advice for money that reached the bank.
    """
    contact = await _make_contact(db_session)
    inv = await _make_invoice(db_session, contact.id, Decimal("100.00"))
    payment_id = await _make_cheque(db_session, contact.id, inv.id, Decimal("100.00"))
    await _mark_as_imported(db_session, payment_id)
    payment = (
        await db_session.execute(select(Payment).where(Payment.id == payment_id))
    ).scalar_one()
    payment.deposited = True
    await db_session.flush()

    preview = await payment_service.preview_payment_cancellation(db_session, payment_id)

    assert preview.reason_code == "PAYMENT_DEPOSITED"


@pytest.mark.asyncio
async def test_cancel_payment_allowed_when_its_import_was_undone(db_session: AsyncSession) -> None:
    """Only an import still applied owns the payment; an undone effect no longer does."""
    contact = await _make_contact(db_session)
    inv = await _make_invoice(db_session, contact.id, Decimal("100.00"))
    payment_id = await _make_cheque(db_session, contact.id, inv.id, Decimal("100.00"))
    await _mark_as_imported(db_session, payment_id, ImportEffectStatus.UNDONE)

    preview = await payment_service.preview_payment_cancellation(db_session, payment_id)

    assert preview.can_cancel is True


@pytest.mark.asyncio
async def test_cancel_payment_refused_when_bank_linked(db_session: AsyncSession) -> None:
    """A cheque tied to a bank transaction stays put."""
    contact = await _make_contact(db_session)
    inv = await _make_invoice(db_session, contact.id, Decimal("100.00"))
    payment_id = await _make_cheque(db_session, contact.id, inv.id, Decimal("100.00"))
    db_session.add(
        BankTransaction(
            date=date(2024, 2, 3),
            amount=Decimal("100.00"),
            description="Encaissement",
            payment_id=payment_id,
        )
    )
    await db_session.flush()

    with pytest.raises(payment_service.PaymentCancelError) as exc_info:
        await payment_service.cancel_payment(db_session, payment_id)

    assert exc_info.value.code == "PAYMENT_RECONCILED"
    assert await payment_service.get_payment(db_session, payment_id) is not None


@pytest.mark.asyncio
async def test_cancel_payment_refused_when_fiscal_year_closed(db_session: AsyncSession) -> None:
    """A payment sitting in a closed fiscal year cannot be cancelled."""
    contact = await _make_contact(db_session)
    inv = await _make_invoice(db_session, contact.id, Decimal("100.00"))
    payment_id = await _make_cheque(db_session, contact.id, inv.id, Decimal("100.00"))
    db_session.add(
        FiscalYear(
            name="2023-2024",
            start_date=date(2023, 8, 1),
            end_date=date(2024, 7, 31),
            status=FiscalYearStatus.CLOSED,
        )
    )
    await db_session.flush()

    with pytest.raises(payment_service.PaymentCancelError) as exc_info:
        await payment_service.cancel_payment(db_session, payment_id)

    assert exc_info.value.code == "FISCAL_YEAR_CLOSED"
    assert await payment_service.get_payment(db_session, payment_id) is not None


@pytest.mark.asyncio
async def test_preview_cancellation_reports_deposit_impact(db_session: AsyncSession) -> None:
    """The preview announces the slip totals before and after cancellation."""
    contact = await _make_contact(db_session)
    inv = await _make_invoice(db_session, contact.id, Decimal("300.00"))
    first = await _make_cheque(db_session, contact.id, inv.id, Decimal("120.00"))
    second = await _make_cheque(db_session, contact.id, inv.id, Decimal("80.00"))
    deposit = await bank_service.create_deposit(
        db_session,
        DepositCreate(
            date=date(2024, 2, 2),
            type=DepositType.CHEQUES,
            payment_ids=[first, second],
        ),
    )

    preview = await payment_service.preview_payment_cancellation(db_session, first)

    assert preview.can_cancel is True
    assert preview.reason_code is None
    assert preview.deposit_id == deposit.id
    assert preview.deposit_total_before == Decimal("200.00")
    assert preview.deposit_total_after == Decimal("80.00")
    assert preview.deposit_will_be_deleted is False


@pytest.mark.asyncio
async def test_preview_cancellation_flags_slip_deletion(db_session: AsyncSession) -> None:
    """A slip that would be left empty is announced as deleted."""
    contact = await _make_contact(db_session)
    inv = await _make_invoice(db_session, contact.id, Decimal("100.00"))
    only = await _make_cheque(db_session, contact.id, inv.id, Decimal("100.00"))
    await bank_service.create_deposit(
        db_session,
        DepositCreate(
            date=date(2024, 2, 2),
            type=DepositType.CHEQUES,
            payment_ids=[only],
        ),
    )

    preview = await payment_service.preview_payment_cancellation(db_session, only)

    assert preview.can_cancel is True
    assert preview.deposit_will_be_deleted is True


@pytest.mark.asyncio
async def test_preview_cancellation_reports_refusal(db_session: AsyncSession) -> None:
    """An ineligible payment comes back with its refusal code and no deposit data."""
    contact = await _make_contact(db_session)
    inv = await _make_invoice(db_session, contact.id, Decimal("100.00"))
    payment_id = await _make_cheque(db_session, contact.id, inv.id, Decimal("100.00"))
    payment = (
        await db_session.execute(select(Payment).where(Payment.id == payment_id))
    ).scalar_one()
    payment.deposited = True
    await db_session.flush()

    preview = await payment_service.preview_payment_cancellation(db_session, payment_id)

    assert preview.can_cancel is False
    assert preview.reason_code == "PAYMENT_DEPOSITED"
    assert preview.deposit_id is None
