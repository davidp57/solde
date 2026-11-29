"""Unit tests for the bank service — transactions, deposits, balance."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models.accounting_entry import AccountingEntry, EntrySourceType
from backend.models.accounting_rule import (
    AccountingRule,
    AccountingRuleEntry,
    EntrySide,
    TriggerType,
)
from backend.models.bank import (
    BankTransaction,
    BankTransactionCategory,
    BankTransactionSource,
    DepositType,
    bank_transaction_payments,
)
from backend.models.contact import Contact, ContactType
from backend.models.invoice import Invoice, InvoiceStatus, InvoiceType
from backend.models.payment import Payment, PaymentMethod
from backend.schemas.bank import (
    BankTransactionClientPaymentAllocation,
    BankTransactionClientPaymentsCreate,
    BankTransactionCreate,
    BankTransactionUpdate,
    DepositCreate,
    DepositUpdate,
)
from backend.services import bank_service

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _make_payment(db: AsyncSession) -> Payment:
    contact = Contact(type=ContactType.CLIENT, nom="Martin")
    db.add(contact)
    await db.flush()

    inv = Invoice(
        number="F-2024-001",
        type=InvoiceType.CLIENT,
        contact_id=contact.id,
        date=date(2024, 1, 15),
        total_amount=Decimal("100.00"),
        paid_amount=Decimal("0"),
        status=InvoiceStatus.SENT,
    )
    db.add(inv)
    await db.flush()

    payment = Payment(
        invoice_id=inv.id,
        contact_id=contact.id,
        amount=Decimal("100.00"),
        date=date(2024, 2, 1),
        method=PaymentMethod.CHEQUE,
        deposited=False,
    )
    db.add(payment)
    await db.flush()
    return payment


# ---------------------------------------------------------------------------
# Transactions
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_add_transaction(db_session: AsyncSession) -> None:
    payload = BankTransactionCreate(
        date=date(2024, 3, 1),
        amount=Decimal("500.00"),
        description="Virement reçu",
        balance_after=Decimal("1500.00"),
    )
    tx = await bank_service.add_transaction(db_session, payload)

    assert tx.id is not None
    assert tx.amount == Decimal("500.00")
    assert tx.reconciled is False
    assert tx.source == BankTransactionSource.MANUAL


@pytest.mark.asyncio
async def test_get_transaction_not_found(db_session: AsyncSession) -> None:
    result = await bank_service.get_transaction(db_session, 9999)
    assert result is None


@pytest.mark.asyncio
async def test_list_transactions(db_session: AsyncSession) -> None:
    for i in range(3):
        await bank_service.add_transaction(
            db_session,
            BankTransactionCreate(
                date=date(2024, 1, i + 1),
                amount=Decimal("100.00"),
            ),
        )
    txs = await bank_service.list_transactions(db_session)
    assert len(txs) == 3


@pytest.mark.asyncio
async def test_list_transactions_filter_by_date_range(db_session: AsyncSession) -> None:
    await bank_service.add_transaction(
        db_session,
        BankTransactionCreate(date=date(2024, 7, 31), amount=Decimal("50.00")),
    )
    kept = await bank_service.add_transaction(
        db_session,
        BankTransactionCreate(date=date(2024, 8, 1), amount=Decimal("100.00")),
    )

    txs = await bank_service.list_transactions(
        db_session,
        from_date=date(2024, 8, 1),
        to_date=date(2025, 7, 31),
    )

    assert [tx.id for tx in txs] == [kept.id]


@pytest.mark.asyncio
async def test_list_transactions_unreconciled_only(db_session: AsyncSession) -> None:
    t1 = await bank_service.add_transaction(
        db_session,
        BankTransactionCreate(date=date(2024, 1, 1), amount=Decimal("100.00")),
    )
    await bank_service.add_transaction(
        db_session,
        BankTransactionCreate(date=date(2024, 1, 2), amount=Decimal("200.00")),
    )
    # manually reconcile t1
    t1.reconciled = True
    await db_session.commit()

    unreconciled = await bank_service.list_transactions(db_session, unreconciled_only=True)
    assert all(not t.reconciled for t in unreconciled)
    assert len(unreconciled) == 1


@pytest.mark.asyncio
async def test_update_transaction_reconcile(db_session: AsyncSession) -> None:
    tx = await bank_service.add_transaction(
        db_session,
        BankTransactionCreate(date=date(2024, 1, 1), amount=Decimal("100.00")),
    )
    updated = await bank_service.update_transaction(
        db_session, tx, BankTransactionUpdate(reconciled=True, reconciled_with="REF123")
    )
    assert updated.reconciled is True
    assert updated.reconciled_with == "REF123"


@pytest.mark.asyncio
async def test_create_client_payment_from_transaction(db_session: AsyncSession) -> None:
    contact = Contact(type=ContactType.CLIENT, nom="Durand")
    db_session.add(contact)
    await db_session.flush()

    invoice = Invoice(
        number="F-2024-200",
        type=InvoiceType.CLIENT,
        contact_id=contact.id,
        date=date(2024, 3, 1),
        total_amount=Decimal("120.00"),
        paid_amount=Decimal("0"),
        status=InvoiceStatus.SENT,
    )
    db_session.add(invoice)
    await db_session.flush()

    tx = await bank_service.add_transaction(
        db_session,
        BankTransactionCreate(
            date=date(2024, 3, 10),
            amount=Decimal("120.00"),
            description="VIR DURAND",
            reference="BANK-REF-001",
            source=BankTransactionSource.IMPORT,
        ),
    )

    updated_tx = await bank_service.create_client_payment_from_transaction(
        db_session,
        tx_id=tx.id,
        invoice_id=invoice.id,
    )

    assert updated_tx.reconciled is True
    assert updated_tx.reconciled_with == invoice.number
    assert updated_tx.payment_id is not None

    payment = await db_session.get(Payment, updated_tx.payment_id)
    assert payment is not None
    assert payment.method == PaymentMethod.VIREMENT
    assert payment.reference == "VIR DURAND"
    assert payment.deposited is True
    assert payment.deposit_date == date(2024, 3, 10)


@pytest.mark.asyncio
async def test_create_client_payments_from_transaction(db_session: AsyncSession) -> None:
    contact = Contact(type=ContactType.CLIENT, nom="Durand")
    db_session.add(contact)
    await db_session.flush()

    invoice_one = Invoice(
        number="F-2024-210",
        type=InvoiceType.CLIENT,
        contact_id=contact.id,
        date=date(2024, 3, 1),
        total_amount=Decimal("70.00"),
        paid_amount=Decimal("0"),
        status=InvoiceStatus.SENT,
    )
    invoice_two = Invoice(
        number="F-2024-211",
        type=InvoiceType.CLIENT,
        contact_id=contact.id,
        date=date(2024, 3, 2),
        total_amount=Decimal("50.00"),
        paid_amount=Decimal("0"),
        status=InvoiceStatus.SENT,
    )
    db_session.add_all([invoice_one, invoice_two])
    await db_session.flush()

    tx = await bank_service.add_transaction(
        db_session,
        BankTransactionCreate(
            date=date(2024, 3, 10),
            amount=Decimal("120.00"),
            description="VIR DURAND GROUPE",
            reference="BANK-REF-002",
            source=BankTransactionSource.IMPORT,
        ),
    )

    updated_tx = await bank_service.create_client_payments_from_transaction(
        db_session,
        tx_id=tx.id,
        payload=BankTransactionClientPaymentsCreate(
            allocations=[
                BankTransactionClientPaymentAllocation(
                    invoice_id=invoice_one.id,
                    amount=Decimal("70.00"),
                ),
                BankTransactionClientPaymentAllocation(
                    invoice_id=invoice_two.id,
                    amount=Decimal("50.00"),
                ),
            ]
        ),
    )

    assert updated_tx.reconciled is True
    assert updated_tx.payment_id is None

    payment_ids = await bank_service.get_transaction_payment_ids(db_session, updated_tx.id)
    assert len(payment_ids) == 2

    created_payments = [await db_session.get(Payment, payment_id) for payment_id in payment_ids]
    assert [payment.invoice_id for payment in created_payments if payment is not None] == [
        invoice_one.id,
        invoice_two.id,
    ]
    assert all(
        payment is not None and payment.method == PaymentMethod.VIREMENT
        for payment in created_payments
    )

    await db_session.refresh(invoice_one)
    await db_session.refresh(invoice_two)
    assert invoice_one.status == InvoiceStatus.PAID
    assert invoice_two.status == InvoiceStatus.PAID


@pytest.mark.asyncio
async def test_create_client_payments_from_transaction_rejects_amount_mismatch(
    db_session: AsyncSession,
) -> None:
    contact = Contact(type=ContactType.CLIENT, nom="Durand")
    db_session.add(contact)
    await db_session.flush()

    invoice = Invoice(
        number="F-2024-212",
        type=InvoiceType.CLIENT,
        contact_id=contact.id,
        date=date(2024, 3, 1),
        total_amount=Decimal("120.00"),
        paid_amount=Decimal("0"),
        status=InvoiceStatus.SENT,
    )
    db_session.add(invoice)
    await db_session.flush()

    tx = await bank_service.add_transaction(
        db_session,
        BankTransactionCreate(
            date=date(2024, 3, 10),
            amount=Decimal("120.00"),
            description="VIR DURAND GROUPE",
            source=BankTransactionSource.IMPORT,
        ),
    )

    with pytest.raises(ValueError, match="allocated amount must match bank transaction amount"):
        await bank_service.create_client_payments_from_transaction(
            db_session,
            tx_id=tx.id,
            payload=BankTransactionClientPaymentsCreate(
                allocations=[
                    BankTransactionClientPaymentAllocation(
                        invoice_id=invoice.id,
                        amount=Decimal("100.00"),
                    )
                ]
            ),
        )


@pytest.mark.asyncio
async def test_create_client_payment_rejects_transaction_with_existing_association_link(
    db_session: AsyncSession,
) -> None:
    contact = Contact(type=ContactType.CLIENT, nom="Durand")
    db_session.add(contact)
    await db_session.flush()

    invoice = Invoice(
        number="F-2024-216",
        type=InvoiceType.CLIENT,
        contact_id=contact.id,
        date=date(2024, 3, 1),
        total_amount=Decimal("120.00"),
        paid_amount=Decimal("0"),
        status=InvoiceStatus.SENT,
    )
    linked_invoice = Invoice(
        number="F-2024-217",
        type=InvoiceType.CLIENT,
        contact_id=contact.id,
        date=date(2024, 3, 2),
        total_amount=Decimal("120.00"),
        paid_amount=Decimal("120.00"),
        status=InvoiceStatus.PAID,
    )
    db_session.add_all([invoice, linked_invoice])
    await db_session.flush()

    linked_payment = Payment(
        invoice_id=linked_invoice.id,
        contact_id=contact.id,
        amount=Decimal("120.00"),
        date=date(2024, 3, 9),
        method=PaymentMethod.VIREMENT,
        deposited=False,
    )
    db_session.add(linked_payment)
    await db_session.flush()

    tx = await bank_service.add_transaction(
        db_session,
        BankTransactionCreate(
            date=date(2024, 3, 10),
            amount=Decimal("120.00"),
            description="VIR DURAND",
            source=BankTransactionSource.IMPORT,
        ),
    )
    tx.reconciled = False
    tx.payment_id = None
    await db_session.flush()
    await db_session.execute(
        insert(bank_transaction_payments),
        [{"transaction_id": tx.id, "payment_id": linked_payment.id}],
    )
    await db_session.commit()

    with pytest.raises(ValueError, match="bank transaction is already reconciled"):
        await bank_service.create_client_payment_from_transaction(
            db_session,
            tx_id=tx.id,
            invoice_id=invoice.id,
        )


@pytest.mark.asyncio
async def test_link_existing_client_payment_to_transaction(db_session: AsyncSession) -> None:
    contact = Contact(type=ContactType.CLIENT, nom="Durand")
    db_session.add(contact)
    await db_session.flush()

    invoice = Invoice(
        number="F-2024-201",
        type=InvoiceType.CLIENT,
        contact_id=contact.id,
        date=date(2024, 3, 1),
        total_amount=Decimal("120.00"),
        paid_amount=Decimal("0"),
        status=InvoiceStatus.SENT,
    )
    db_session.add(invoice)
    await db_session.flush()

    payment = Payment(
        invoice_id=invoice.id,
        contact_id=contact.id,
        amount=Decimal("120.00"),
        date=date(2024, 3, 9),
        method=PaymentMethod.VIREMENT,
        deposited=False,
    )
    db_session.add(payment)
    await db_session.commit()
    await db_session.refresh(payment)

    tx = await bank_service.add_transaction(
        db_session,
        BankTransactionCreate(
            date=date(2024, 3, 10),
            amount=Decimal("120.00"),
            description="VIR DURAND",
            source=BankTransactionSource.IMPORT,
        ),
    )

    updated_tx = await bank_service.link_client_payment_to_transaction(
        db_session,
        tx_id=tx.id,
        payment_id=payment.id,
    )

    assert updated_tx.reconciled is True
    assert updated_tx.payment_id == payment.id

    await db_session.refresh(payment)
    assert payment.deposited is True
    assert payment.deposit_date == date(2024, 3, 10)


@pytest.mark.asyncio
async def test_link_existing_client_payments_to_transaction(db_session: AsyncSession) -> None:
    contact = Contact(type=ContactType.CLIENT, nom="Durand")
    db_session.add(contact)
    await db_session.flush()

    invoice_one = Invoice(
        number="F-2024-213",
        type=InvoiceType.CLIENT,
        contact_id=contact.id,
        date=date(2024, 3, 1),
        total_amount=Decimal("70.00"),
        paid_amount=Decimal("70.00"),
        status=InvoiceStatus.PAID,
    )
    invoice_two = Invoice(
        number="F-2024-214",
        type=InvoiceType.CLIENT,
        contact_id=contact.id,
        date=date(2024, 3, 2),
        total_amount=Decimal("50.00"),
        paid_amount=Decimal("50.00"),
        status=InvoiceStatus.PAID,
    )
    db_session.add_all([invoice_one, invoice_two])
    await db_session.flush()

    payment_one = Payment(
        invoice_id=invoice_one.id,
        contact_id=contact.id,
        amount=Decimal("70.00"),
        date=date(2024, 3, 8),
        method=PaymentMethod.VIREMENT,
        reference="LEGACY-VIR-070",
        deposited=False,
    )
    payment_two = Payment(
        invoice_id=invoice_two.id,
        contact_id=contact.id,
        amount=Decimal("50.00"),
        date=date(2024, 3, 9),
        method=PaymentMethod.VIREMENT,
        reference="LEGACY-VIR-050",
        deposited=False,
    )
    db_session.add_all([payment_one, payment_two])
    await db_session.commit()
    await db_session.refresh(payment_one)
    await db_session.refresh(payment_two)

    tx = await bank_service.add_transaction(
        db_session,
        BankTransactionCreate(
            date=date(2024, 3, 10),
            amount=Decimal("120.00"),
            description="VIR DURAND GROUPE",
            source=BankTransactionSource.IMPORT,
        ),
    )

    updated_tx = await bank_service.link_client_payments_to_transaction(
        db_session,
        tx_id=tx.id,
        payment_ids=[payment_one.id, payment_two.id],
    )

    assert updated_tx.reconciled is True
    assert updated_tx.payment_id is None

    payment_ids = await bank_service.get_transaction_payment_ids(db_session, updated_tx.id)
    assert payment_ids == [payment_one.id, payment_two.id]

    await db_session.refresh(payment_one)
    await db_session.refresh(payment_two)
    assert payment_one.deposited is True
    assert payment_two.deposited is True
    assert payment_one.deposit_date == date(2024, 3, 10)
    assert payment_two.deposit_date == date(2024, 3, 10)


@pytest.mark.asyncio
async def test_get_transaction_payment_ids_map_supports_association_and_legacy_link(
    db_session: AsyncSession,
) -> None:
    payment = await _make_payment(db_session)
    second_payment = Payment(
        invoice_id=payment.invoice_id,
        contact_id=payment.contact_id,
        amount=Decimal("40.00"),
        date=date(2024, 2, 2),
        method=PaymentMethod.CHEQUE,
        deposited=False,
    )
    db_session.add(second_payment)
    await db_session.flush()

    legacy_tx = await bank_service.add_transaction(
        db_session,
        BankTransactionCreate(date=date(2024, 3, 10), amount=Decimal("100.00")),
    )
    legacy_tx.payment_id = payment.id
    associated_tx = await bank_service.add_transaction(
        db_session,
        BankTransactionCreate(date=date(2024, 3, 11), amount=Decimal("40.00")),
    )
    await db_session.execute(
        insert(bank_transaction_payments),
        [{"transaction_id": associated_tx.id, "payment_id": second_payment.id}],
    )
    await db_session.commit()

    payment_ids_by_tx_id = await bank_service.get_transaction_payment_ids_map(
        db_session,
        [legacy_tx.id, associated_tx.id],
    )

    assert payment_ids_by_tx_id == {
        legacy_tx.id: [payment.id],
        associated_tx.id: [second_payment.id],
    }


@pytest.mark.asyncio
async def test_link_existing_client_payments_rejects_amount_mismatch(
    db_session: AsyncSession,
) -> None:
    contact = Contact(type=ContactType.CLIENT, nom="Durand")
    db_session.add(contact)
    await db_session.flush()

    invoice = Invoice(
        number="F-2024-215",
        type=InvoiceType.CLIENT,
        contact_id=contact.id,
        date=date(2024, 3, 1),
        total_amount=Decimal("120.00"),
        paid_amount=Decimal("120.00"),
        status=InvoiceStatus.PAID,
    )
    db_session.add(invoice)
    await db_session.flush()

    payment = Payment(
        invoice_id=invoice.id,
        contact_id=contact.id,
        amount=Decimal("100.00"),
        date=date(2024, 3, 8),
        method=PaymentMethod.VIREMENT,
        deposited=False,
    )
    db_session.add(payment)
    await db_session.commit()
    await db_session.refresh(payment)

    tx = await bank_service.add_transaction(
        db_session,
        BankTransactionCreate(
            date=date(2024, 3, 10),
            amount=Decimal("120.00"),
            description="VIR DURAND GROUPE",
            source=BankTransactionSource.IMPORT,
        ),
    )

    with pytest.raises(
        ValueError,
        match="linked payments total must match bank transaction amount",
    ):
        await bank_service.link_client_payments_to_transaction(
            db_session,
            tx_id=tx.id,
            payment_ids=[payment.id],
        )


@pytest.mark.asyncio
async def test_create_supplier_payment_from_transaction(db_session: AsyncSession) -> None:
    contact = Contact(type=ContactType.FOURNISSEUR, nom="Fournisseur")
    db_session.add(contact)
    await db_session.flush()

    invoice = Invoice(
        number="A-2024-200",
        type=InvoiceType.FOURNISSEUR,
        contact_id=contact.id,
        date=date(2024, 3, 1),
        total_amount=Decimal("220.00"),
        paid_amount=Decimal("0"),
        status=InvoiceStatus.SENT,
        reference="SUP-001",
    )
    db_session.add(invoice)
    await db_session.flush()

    tx = await bank_service.add_transaction(
        db_session,
        BankTransactionCreate(
            date=date(2024, 3, 10),
            amount=Decimal("-220.00"),
            description="VIR FOURNISSEUR",
            reference="SUP-001",
            source=BankTransactionSource.IMPORT,
        ),
    )

    updated_tx = await bank_service.create_supplier_payment_from_transaction(
        db_session,
        tx_id=tx.id,
        invoice_id=invoice.id,
    )

    assert updated_tx.reconciled is True
    assert updated_tx.reconciled_with == invoice.number
    assert updated_tx.payment_id is not None

    payment = await db_session.get(Payment, updated_tx.payment_id)
    assert payment is not None
    assert payment.amount == Decimal("220.00")
    assert payment.method == PaymentMethod.VIREMENT
    assert payment.deposited is True
    assert payment.deposit_date == date(2024, 3, 10)


@pytest.mark.asyncio
async def test_link_existing_supplier_payment_to_transaction(db_session: AsyncSession) -> None:
    contact = Contact(type=ContactType.FOURNISSEUR, nom="Fournisseur")
    db_session.add(contact)
    await db_session.flush()

    invoice = Invoice(
        number="A-2024-201",
        type=InvoiceType.FOURNISSEUR,
        contact_id=contact.id,
        date=date(2024, 3, 1),
        total_amount=Decimal("220.00"),
        paid_amount=Decimal("0"),
        status=InvoiceStatus.SENT,
    )
    db_session.add(invoice)
    await db_session.flush()

    payment = Payment(
        invoice_id=invoice.id,
        contact_id=contact.id,
        amount=Decimal("220.00"),
        date=date(2024, 3, 9),
        method=PaymentMethod.VIREMENT,
        deposited=False,
    )
    db_session.add(payment)
    await db_session.commit()
    await db_session.refresh(payment)

    tx = await bank_service.add_transaction(
        db_session,
        BankTransactionCreate(
            date=date(2024, 3, 10),
            amount=Decimal("-220.00"),
            description="VIR FOURNISSEUR",
            source=BankTransactionSource.IMPORT,
        ),
    )

    updated_tx = await bank_service.link_supplier_payment_to_transaction(
        db_session,
        tx_id=tx.id,
        payment_id=payment.id,
    )

    assert updated_tx.reconciled is True
    assert updated_tx.payment_id == payment.id

    await db_session.refresh(payment)
    assert payment.deposited is True
    assert payment.deposit_date == date(2024, 3, 10)


@pytest.mark.asyncio
async def test_get_bank_balance(db_session: AsyncSession) -> None:
    await bank_service.add_transaction(
        db_session,
        BankTransactionCreate(date=date(2024, 1, 1), amount=Decimal("500.00")),
    )
    await bank_service.add_transaction(
        db_session,
        BankTransactionCreate(date=date(2024, 1, 2), amount=Decimal("-100.00")),
    )
    balance = await bank_service.get_bank_balance(db_session)
    assert balance["balance"] == Decimal("400.00")
    assert balance["balance_courant"] == Decimal("400.00")
    assert balance["balance_epargne"] == Decimal("0")


# ---------------------------------------------------------------------------
# Deposits
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_create_deposit_marks_payments_deposited(
    db_session: AsyncSession,
) -> None:
    p = await _make_payment(db_session)
    payload = DepositCreate(
        date=date(2024, 3, 1),
        type=DepositType.CHEQUES,
        payment_ids=[p.id],
        bank_reference="BDX-001",
    )
    deposit = await bank_service.create_deposit(db_session, payload)

    assert deposit.id is not None
    assert deposit.total_amount == Decimal("100.00")

    await db_session.refresh(p)
    # At creation time the payment is "en transit" (in_deposit=True) but NOT yet deposited
    assert p.in_deposit is True
    assert p.deposited is False
    assert p.deposit_date == date(2024, 3, 1)


@pytest.mark.asyncio
async def test_create_deposit_invalid_payment_raises(db_session: AsyncSession) -> None:
    payload = DepositCreate(
        date=date(2024, 3, 1),
        type=DepositType.CHEQUES,
        payment_ids=[99999],
    )
    with pytest.raises(ValueError, match="not found"):
        await bank_service.create_deposit(db_session, payload)


@pytest.mark.asyncio
async def test_get_deposit_payment_ids(db_session: AsyncSession) -> None:
    p = await _make_payment(db_session)
    deposit = await bank_service.create_deposit(
        db_session,
        DepositCreate(
            date=date(2024, 3, 1),
            type=DepositType.CHEQUES,
            payment_ids=[p.id],
        ),
    )
    ids = await bank_service.get_deposit_payment_ids(db_session, deposit.id)
    assert ids == [p.id]


@pytest.mark.asyncio
async def test_list_deposits(db_session: AsyncSession) -> None:
    p1 = await _make_payment(db_session)

    contact = await db_session.get(Contact, p1.contact_id)
    assert contact is not None
    inv = await db_session.get(Invoice, p1.invoice_id)
    assert inv is not None
    p2 = Payment(
        invoice_id=inv.id,
        contact_id=contact.id,
        amount=Decimal("50.00"),
        date=date(2024, 2, 2),
        method=PaymentMethod.ESPECES,
        deposited=True,
        deposit_date=date(2024, 2, 2),
    )
    db_session.add(p2)
    await db_session.flush()

    await bank_service.create_deposit(
        db_session,
        DepositCreate(date=date(2024, 3, 1), type=DepositType.CHEQUES, payment_ids=[p1.id]),
    )
    await bank_service.create_deposit(
        db_session,
        DepositCreate(
            date=date(2024, 3, 2), type=DepositType.ESPECES, total_amount=Decimal("50.00")
        ),
    )

    deposits = await bank_service.list_deposits(db_session)
    assert len(deposits) == 2


@pytest.mark.asyncio
async def test_list_deposits_filter_by_date_range(db_session: AsyncSession) -> None:
    p1 = await _make_payment(db_session)
    await bank_service.create_deposit(
        db_session,
        DepositCreate(date=date(2024, 7, 31), type=DepositType.CHEQUES, payment_ids=[p1.id]),
    )

    contact = await db_session.get(Contact, p1.contact_id)
    assert contact is not None
    inv = await db_session.get(Invoice, p1.invoice_id)
    assert inv is not None
    p2 = Payment(
        invoice_id=inv.id,
        contact_id=contact.id,
        amount=Decimal("80.00"),
        date=date(2024, 8, 2),
        method=PaymentMethod.CHEQUE,
        deposited=False,
    )
    db_session.add(p2)
    await db_session.flush()
    kept = await bank_service.create_deposit(
        db_session,
        DepositCreate(date=date(2024, 8, 3), type=DepositType.CHEQUES, payment_ids=[p2.id]),
    )

    deposits = await bank_service.list_deposits(
        db_session,
        from_date=date(2024, 8, 1),
        to_date=date(2025, 7, 31),
    )

    assert [deposit.id for deposit in deposits] == [kept.id]


@pytest.mark.asyncio
async def test_update_deposit_removes_payment(db_session: AsyncSession) -> None:
    """Removing a payment from a cheques deposit frees it (in_deposit=False)."""
    p1 = await _make_payment(db_session)

    contact = await db_session.get(Contact, p1.contact_id)
    assert contact is not None
    inv = await db_session.get(Invoice, p1.invoice_id)
    assert inv is not None
    p2 = Payment(
        invoice_id=inv.id,
        contact_id=contact.id,
        amount=Decimal("60.00"),
        date=date(2024, 3, 2),
        method=PaymentMethod.CHEQUE,
        deposited=False,
    )
    db_session.add(p2)
    await db_session.flush()

    deposit = await bank_service.create_deposit(
        db_session,
        DepositCreate(
            date=date(2024, 3, 1),
            type=DepositType.CHEQUES,
            payment_ids=[p1.id, p2.id],
        ),
    )

    updated = await bank_service.update_deposit(
        db_session,
        deposit.id,
        DepositUpdate(payment_ids=[p1.id]),
    )

    assert updated.total_amount == Decimal("100.00")
    await db_session.refresh(p2)
    assert p2.in_deposit is False
    assert p2.deposit_date is None


@pytest.mark.asyncio
async def test_update_deposit_confirmed_raises(db_session: AsyncSession) -> None:
    """Updating a confirmed deposit is forbidden."""
    p = await _make_payment(db_session)
    deposit = await bank_service.create_deposit(
        db_session,
        DepositCreate(
            date=date(2024, 3, 1),
            type=DepositType.CHEQUES,
            payment_ids=[p.id],
        ),
    )
    deposit.confirmed = True
    await db_session.flush()

    with pytest.raises(ValueError, match="confirmed"):
        await bank_service.update_deposit(db_session, deposit.id, DepositUpdate(payment_ids=[p.id]))


@pytest.mark.asyncio
async def test_update_deposit_especes_amount(db_session: AsyncSession) -> None:
    """Updating total_amount of an especes deposit works."""
    deposit = await bank_service.create_deposit(
        db_session,
        DepositCreate(
            date=date(2024, 3, 1),
            type=DepositType.ESPECES,
            total_amount=Decimal("200.00"),
        ),
    )

    updated = await bank_service.update_deposit(
        db_session,
        deposit.id,
        DepositUpdate(
            total_amount=Decimal("180.00"), denomination_details='[{"value":20,"count":9}]'
        ),
    )

    assert updated.total_amount == Decimal("180.00")
    assert updated.denomination_details == '[{"value":20,"count":9}]'


@pytest.mark.asyncio
async def test_update_deposit_empty_payment_ids_raises(db_session: AsyncSession) -> None:
    """Removing all payments from a cheques deposit is forbidden."""
    p = await _make_payment(db_session)
    deposit = await bank_service.create_deposit(
        db_session,
        DepositCreate(
            date=date(2024, 3, 1),
            type=DepositType.CHEQUES,
            payment_ids=[p.id],
        ),
    )

    with pytest.raises(ValueError, match="at least one"):
        await bank_service.update_deposit(db_session, deposit.id, DepositUpdate(payment_ids=[]))


@pytest.mark.asyncio
async def test_delete_deposit_frees_payments(db_session: AsyncSession) -> None:
    """Deleting a deposit resets in_deposit on linked payments."""
    p = await _make_payment(db_session)
    deposit = await bank_service.create_deposit(
        db_session,
        DepositCreate(
            date=date(2024, 3, 1),
            type=DepositType.CHEQUES,
            payment_ids=[p.id],
        ),
    )
    deposit_id = deposit.id

    await bank_service.delete_deposit(db_session, deposit_id)

    await db_session.refresh(p)
    assert p.in_deposit is False
    assert p.deposit_date is None

    result = await db_session.get(type(deposit), deposit_id)
    assert result is None


@pytest.mark.asyncio
async def test_delete_deposit_confirmed_raises(db_session: AsyncSession) -> None:
    """Deleting a confirmed deposit is forbidden."""
    p = await _make_payment(db_session)
    deposit = await bank_service.create_deposit(
        db_session,
        DepositCreate(
            date=date(2024, 3, 1),
            type=DepositType.CHEQUES,
            payment_ids=[p.id],
        ),
    )
    deposit.confirmed = True
    await db_session.flush()

    with pytest.raises(ValueError, match="confirmed"):
        await bank_service.delete_deposit(db_session, deposit.id)


async def _seed_bank_fee_rule(db: AsyncSession) -> AccountingRule:
    """Insert a minimal BANK_FEES rule (627100 D / 512100 C)."""
    rule = AccountingRule(
        name="Frais bancaires",
        trigger_type=TriggerType.BANK_FEES,
        is_active=True,
        priority=10,
    )
    db.add(rule)
    await db.flush()
    db.add(
        AccountingRuleEntry(
            rule_id=rule.id,
            account_number="627100",
            side=EntrySide.DEBIT,
            description_template="{{label}}",
        )
    )
    db.add(
        AccountingRuleEntry(
            rule_id=rule.id,
            account_number="512100",
            side=EntrySide.CREDIT,
            description_template="{{label}}",
        )
    )
    await db.commit()
    await db.refresh(rule)
    return rule


@pytest.mark.asyncio
async def test_reconcile_bulk_generates_accounting_entries_for_bank_fee(
    db_session: AsyncSession,
) -> None:
    """A BANK_FEE transaction reconciled via bulk should produce accounting entries."""
    await _seed_bank_fee_rule(db_session)

    tx = await bank_service.add_transaction(
        db_session,
        BankTransactionCreate(
            date=date(2024, 4, 10),
            amount=Decimal("-5.25"),
            description="FACT SGT26050010004897 DONT TVA",
            reference="SGT-REF-001",
            source=BankTransactionSource.IMPORT_OFX,
        ),
    )
    assert tx is not None
    # Force the category (normally set at import time)
    tx.detected_category = BankTransactionCategory.BANK_FEE
    await db_session.commit()

    count = await bank_service.reconcile_transactions_bulk(db_session, ids=[tx.id])

    assert count == 1
    await db_session.refresh(tx)
    assert tx.reconciled is True

    entries_result = await db_session.execute(
        select(AccountingEntry).where(
            AccountingEntry.source_type == EntrySourceType.BANK_TRANSACTION,
            AccountingEntry.source_id == tx.id,
        )
    )
    entries = entries_result.scalars().all()
    assert len(entries) == 2  # one debit + one credit

    debit = next(e for e in entries if e.debit > 0)
    credit = next(e for e in entries if e.credit > 0)
    assert debit.debit == Decimal("5.25")
    assert credit.credit == Decimal("5.25")
    assert debit.account_number == "627100"
    assert credit.account_number == "512100"


@pytest.mark.asyncio
async def test_reconcile_bulk_no_entries_for_uncategorized(
    db_session: AsyncSession,
) -> None:
    """An UNCATEGORIZED transaction reconciled via bulk should not produce entries."""
    await _seed_bank_fee_rule(db_session)

    tx = await bank_service.add_transaction(
        db_session,
        BankTransactionCreate(
            date=date(2024, 4, 15),
            amount=Decimal("-20.00"),
            description="VIREMENT DIVERS",
        ),
    )
    # detected_category defaults to UNCATEGORIZED

    count = await bank_service.reconcile_transactions_bulk(db_session, ids=[tx.id])

    assert count == 1
    entries_result = await db_session.execute(
        select(AccountingEntry).where(
            AccountingEntry.source_type == EntrySourceType.BANK_TRANSACTION,
            AccountingEntry.source_id == tx.id,
        )
    )
    assert entries_result.scalars().all() == []


@pytest.mark.asyncio
async def test_reconcile_bulk_skips_already_reconciled(
    db_session: AsyncSession,
) -> None:
    """Already-reconciled transactions are not double-processed."""
    await _seed_bank_fee_rule(db_session)

    tx = await bank_service.add_transaction(
        db_session,
        BankTransactionCreate(
            date=date(2024, 4, 20),
            amount=Decimal("-3.00"),
            description="FRAIS",
        ),
    )
    tx.reconciled = True
    tx.detected_category = BankTransactionCategory.BANK_FEE
    await db_session.commit()

    count = await bank_service.reconcile_transactions_bulk(db_session, ids=[tx.id])

    assert count == 0
    entries_result = await db_session.execute(
        select(AccountingEntry).where(
            AccountingEntry.source_type == EntrySourceType.BANK_TRANSACTION,
            AccountingEntry.source_id == tx.id,
        )
    )
    assert entries_result.scalars().all() == []


# ---------------------------------------------------------------------------
# Deposit merge on statement import
# ---------------------------------------------------------------------------


async def _make_pending_deposit_tx(
    db: AsyncSession,
    *,
    amount: Decimal = Decimal("226.00"),
    tx_date: date = date(2026, 7, 11),
):
    """Create the provisional transaction Solde writes when a slip is confirmed."""
    tx = await bank_service.create_bank_transaction_record(
        db,
        date=tx_date,
        amount=amount,
        reference="DEP-CHQ-6",
        description="Remise de chèques (bordereau #6)",
        source=BankTransactionSource.MANUAL,
    )
    tx.detected_category = BankTransactionCategory.CHEQUE_DEPOSIT
    await db.flush()
    return tx


def _statement_row(
    *,
    amount: Decimal = Decimal("226.00"),
    tx_date: date = date(2026, 7, 11),
) -> BankTransactionCreate:
    return BankTransactionCreate(
        date=tx_date,
        amount=amount,
        description="REM CHQ REF05001A05",
        reference="LF9UM92LLO",
        source=BankTransactionSource.IMPORT_OFX,
    )


@pytest.mark.asyncio
async def test_statement_row_absorbs_the_provisional_deposit(db_session: AsyncSession) -> None:
    """The statement row updates the provisional line instead of duplicating it."""
    tx = await _make_pending_deposit_tx(db_session)

    merged = await bank_service.absorb_pending_deposit_transaction(db_session, _statement_row())

    assert merged is not None
    assert merged.id == tx.id
    assert merged.reference == "LF9UM92LLO"
    assert merged.source == BankTransactionSource.IMPORT_OFX
    # Solde's description names the slip and is more useful than the bank label.
    assert merged.description == "Remise de chèques (bordereau #6)"
    # The merged line *is* the slip: nothing left for the user to reconcile by hand.
    assert merged.reconciled is True
    assert merged.reconciled_with == "Bordereau #6"
    total = await db_session.execute(select(func.count()).select_from(BankTransaction))
    assert total.scalar_one() == 1


@pytest.mark.asyncio
async def test_no_merge_when_amount_differs(db_session: AsyncSession) -> None:
    await _make_pending_deposit_tx(db_session, amount=Decimal("226.00"))

    merged = await bank_service.absorb_pending_deposit_transaction(
        db_session, _statement_row(amount=Decimal("300.00"))
    )

    assert merged is None


@pytest.mark.asyncio
async def test_no_merge_outside_the_date_window(db_session: AsyncSession) -> None:
    await _make_pending_deposit_tx(db_session, tx_date=date(2026, 6, 20))

    merged = await bank_service.absorb_pending_deposit_transaction(
        db_session, _statement_row(tx_date=date(2026, 7, 11))
    )

    assert merged is None


@pytest.mark.asyncio
async def test_merge_when_the_slip_line_lags_the_credit_by_several_days(
    db_session: AsyncSession,
) -> None:
    """Slip line on the 9th, bank credit on the 4th: five days apart, still one movement.

    The real case that went through: a slip confirmed well after the bank had
    credited the account. Three days were not enough to catch it.
    """
    tx = await _make_pending_deposit_tx(db_session, tx_date=date(2026, 8, 9))

    merged = await bank_service.absorb_pending_deposit_transaction(
        db_session, _statement_row(tx_date=date(2026, 8, 4))
    )

    assert merged is not None
    assert merged.id == tx.id
    assert merged.date == date(2026, 8, 4)


@pytest.mark.asyncio
async def test_no_merge_when_several_candidates_match(db_session: AsyncSession) -> None:
    """Two slips of the same amount: refuse to guess, keep both and import normally."""
    await _make_pending_deposit_tx(db_session, tx_date=date(2026, 7, 10))
    await _make_pending_deposit_tx(db_session, tx_date=date(2026, 7, 11))

    merged = await bank_service.absorb_pending_deposit_transaction(db_session, _statement_row())

    assert merged is None


@pytest.mark.asyncio
async def test_no_merge_for_an_already_reconciled_line(db_session: AsyncSession) -> None:
    tx = await _make_pending_deposit_tx(db_session)
    tx.reconciled = True
    await db_session.flush()

    merged = await bank_service.absorb_pending_deposit_transaction(db_session, _statement_row())

    assert merged is None


@pytest.mark.asyncio
async def test_no_merge_for_a_regular_statement_row(db_session: AsyncSession) -> None:
    """A row that is not a deposit never merges, even on the same amount and date."""
    await _make_pending_deposit_tx(db_session)

    merged = await bank_service.absorb_pending_deposit_transaction(
        db_session,
        BankTransactionCreate(
            date=date(2026, 7, 11),
            amount=Decimal("226.00"),
            description="VIR INST MME DUPONT",
            reference="LF9UM92XX",
            source=BankTransactionSource.IMPORT_OFX,
        ),
    )

    assert merged is None


async def _make_pending_cash_deposit_tx(
    db: AsyncSession,
    *,
    amount: Decimal = Decimal("226.00"),
    tx_date: date = date(2026, 7, 11),
) -> BankTransaction:
    """Create the provisional transaction a confirmed cash slip writes."""
    tx = await bank_service.create_bank_transaction_record(
        db,
        date=tx_date,
        amount=amount,
        reference="DEP-ESP-7",
        description="Remise d'espèces (bordereau #7)",
        source=BankTransactionSource.MANUAL,
    )
    tx.detected_category = BankTransactionCategory.CASH_DEPOSIT
    await db.flush()
    return tx


@pytest.mark.asyncio
async def test_cheque_statement_row_never_absorbs_a_cash_slip_line(
    db_session: AsyncSession,
) -> None:
    """Same amount, same days: a cheque credit must not be folded into a cash slip.

    The merge would mark the cash slip's line reconciled with the cheque credit's
    reference, and name the wrong slip in the audit trail (issue #195).
    """
    cash_line = await _make_pending_cash_deposit_tx(db_session)

    merged = await bank_service.absorb_pending_deposit_transaction(db_session, _statement_row())

    assert merged is None
    await db_session.refresh(cash_line)
    assert cash_line.reconciled is False
    assert cash_line.reference == "DEP-ESP-7"


@pytest.mark.asyncio
async def test_cheque_statement_row_picks_the_cheque_slip_next_to_a_cash_one(
    db_session: AsyncSession,
) -> None:
    """A cash slip of the same amount is not a rival candidate: the cheque one still merges."""
    await _make_pending_cash_deposit_tx(db_session)
    cheque_line = await _make_pending_deposit_tx(db_session)

    merged = await bank_service.absorb_pending_deposit_transaction(db_session, _statement_row())

    assert merged is not None
    assert merged.id == cheque_line.id
    assert merged.reconciled_with == "Bordereau #6"


# ---------------------------------------------------------------------------
# Deposit merge after the fact
# ---------------------------------------------------------------------------


async def _make_statement_deposit_tx(
    db: AsyncSession,
    *,
    amount: Decimal = Decimal("226.00"),
    tx_date: date = date(2026, 8, 4),
) -> BankTransaction:
    """Create the statement row an import left behind next to a provisional line."""
    tx = await bank_service.add_transaction(
        db,
        BankTransactionCreate(
            date=tx_date,
            amount=amount,
            description="REM CHQ REF05001A05",
            reference="LF9UM92LLO",
            source=BankTransactionSource.IMPORT_OFX,
        ),
    )
    assert tx is not None
    return tx


@pytest.mark.asyncio
async def test_merge_candidates_lists_the_provisional_line(db_session: AsyncSession) -> None:
    """Out of the date window, so the import kept both lines: the user can still match them."""
    provisional = await _make_pending_deposit_tx(db_session, tx_date=date(2026, 7, 11))
    statement = await _make_statement_deposit_tx(db_session)

    candidates = await bank_service.list_deposit_merge_candidates(db_session, tx_id=statement.id)

    assert [c.id for c in candidates] == [provisional.id]


@pytest.mark.asyncio
async def test_merge_candidates_ignores_a_slip_of_the_other_type(
    db_session: AsyncSession,
) -> None:
    """A cheque credit is never offered a cash slip line, even for the same amount."""
    await _make_pending_cash_deposit_tx(db_session, tx_date=date(2026, 7, 11))
    statement = await _make_statement_deposit_tx(db_session)

    candidates = await bank_service.list_deposit_merge_candidates(db_session, tx_id=statement.id)

    assert candidates == []


@pytest.mark.asyncio
async def test_merge_candidates_ignores_a_different_amount(db_session: AsyncSession) -> None:
    await _make_pending_deposit_tx(db_session, amount=Decimal("300.00"))
    statement = await _make_statement_deposit_tx(db_session, amount=Decimal("226.00"))

    candidates = await bank_service.list_deposit_merge_candidates(db_session, tx_id=statement.id)

    assert candidates == []


@pytest.mark.asyncio
async def test_merge_candidates_orders_by_date_proximity(db_session: AsyncSession) -> None:
    far = await _make_pending_deposit_tx(db_session, tx_date=date(2026, 6, 1))
    near = await _make_pending_deposit_tx(db_session, tx_date=date(2026, 8, 6))
    statement = await _make_statement_deposit_tx(db_session, tx_date=date(2026, 8, 4))

    candidates = await bank_service.list_deposit_merge_candidates(db_session, tx_id=statement.id)

    assert [c.id for c in candidates] == [near.id, far.id]


@pytest.mark.asyncio
async def test_merge_candidates_refuses_a_manual_row(db_session: AsyncSession) -> None:
    provisional = await _make_pending_deposit_tx(db_session)

    with pytest.raises(ValueError, match="statement row"):
        await bank_service.list_deposit_merge_candidates(db_session, tx_id=provisional.id)


@pytest.mark.asyncio
async def test_merge_candidates_refuses_a_reconciled_row(db_session: AsyncSession) -> None:
    statement = await _make_statement_deposit_tx(db_session)
    statement.reconciled = True
    await db_session.flush()

    with pytest.raises(ValueError, match="already reconciled"):
        await bank_service.list_deposit_merge_candidates(db_session, tx_id=statement.id)


@pytest.mark.asyncio
async def test_merge_candidates_refuses_a_row_that_is_not_a_deposit(
    db_session: AsyncSession,
) -> None:
    tx = await bank_service.add_transaction(
        db_session,
        BankTransactionCreate(
            date=date(2026, 8, 4),
            amount=Decimal("226.00"),
            description="VIR INST MME DUPONT",
            reference="LF9UM92XX",
            source=BankTransactionSource.IMPORT_OFX,
        ),
    )
    assert tx is not None

    with pytest.raises(ValueError, match="deposit row"):
        await bank_service.list_deposit_merge_candidates(db_session, tx_id=tx.id)


@pytest.mark.asyncio
async def test_merge_deposit_keeps_the_slip_line_and_drops_the_statement_row(
    db_session: AsyncSession,
) -> None:
    provisional = await _make_pending_deposit_tx(db_session, tx_date=date(2026, 7, 11))
    statement = await _make_statement_deposit_tx(db_session, tx_date=date(2026, 8, 4))

    merged = await bank_service.merge_deposit_transaction(
        db_session, tx_id=statement.id, provisional_tx_id=provisional.id
    )

    assert merged.id == provisional.id
    # The slip line survives, wearing the bank's date, reference and source.
    assert merged.date == date(2026, 8, 4)
    assert merged.reference == "LF9UM92LLO"
    assert merged.source == BankTransactionSource.IMPORT_OFX
    assert merged.description == "Remise de chèques (bordereau #6)"
    assert merged.reconciled is True
    assert merged.reconciled_with == "Bordereau #6"
    total = await db_session.execute(select(func.count()).select_from(BankTransaction))
    assert total.scalar_one() == 1


@pytest.mark.asyncio
async def test_merge_deposit_leaves_the_reference_column_empty_for_a_custom_reference(
    db_session: AsyncSession,
) -> None:
    """A slip carrying the user's own bank reference: no slip number to recover."""
    provisional = await _make_pending_deposit_tx(db_session, tx_date=date(2026, 7, 11))
    provisional.reference = "BDX-2026-07"
    await db_session.flush()
    statement = await _make_statement_deposit_tx(db_session, tx_date=date(2026, 8, 4))

    merged = await bank_service.merge_deposit_transaction(
        db_session, tx_id=statement.id, provisional_tx_id=provisional.id
    )

    assert merged.reconciled is True
    assert merged.reconciled_with is None


@pytest.mark.asyncio
async def test_merge_deposit_refuses_a_line_that_is_not_a_candidate(
    db_session: AsyncSession,
) -> None:
    provisional = await _make_pending_deposit_tx(db_session, amount=Decimal("300.00"))
    statement = await _make_statement_deposit_tx(db_session, amount=Decimal("226.00"))

    with pytest.raises(ValueError, match="cannot absorb"):
        await bank_service.merge_deposit_transaction(
            db_session, tx_id=statement.id, provisional_tx_id=provisional.id
        )

    total = await db_session.execute(select(func.count()).select_from(BankTransaction))
    assert total.scalar_one() == 2


@pytest.mark.asyncio
async def test_confirm_deposit_dates_the_bank_credit_from_the_slip(
    db_session: AsyncSession,
) -> None:
    """A slip confirmed late must not carry a date the bank never used."""
    p = await _make_payment(db_session)
    deposit = await bank_service.create_deposit(
        db_session,
        DepositCreate(
            date=date(2026, 8, 3),
            type=DepositType.CHEQUES,
            payment_ids=[p.id],
        ),
    )

    await bank_service.confirm_deposit(db_session, deposit.id)

    result = await db_session.execute(
        select(BankTransaction).where(
            BankTransaction.source == BankTransactionSource.MANUAL,
            BankTransaction.detected_category == BankTransactionCategory.CHEQUE_DEPOSIT,
        )
    )
    tx = result.scalar_one()
    assert tx.date == date(2026, 8, 3)
    # The confirmation day is recorded on the slip itself, not on the movement.
    assert deposit.confirmed_date == date.today()


# ---------------------------------------------------------------------------
# Adopting the statement row when the slip is confirmed after the import
# ---------------------------------------------------------------------------


async def _make_cheque_slip(
    db: AsyncSession,
    *,
    slip_date: date = date(2026, 8, 4),
) -> tuple[int, Payment]:
    p = await _make_payment(db)
    deposit = await bank_service.create_deposit(
        db,
        DepositCreate(date=slip_date, type=DepositType.CHEQUES, payment_ids=[p.id]),
    )
    return deposit.id, p


@pytest.mark.asyncio
async def test_confirming_a_slip_adopts_the_statement_row(db_session: AsyncSession) -> None:
    """Statement imported first: confirming must not credit the account a second time."""
    statement = await _make_statement_deposit_tx(
        db_session, amount=Decimal("100.00"), tx_date=date(2026, 8, 4)
    )
    deposit_id, _ = await _make_cheque_slip(db_session)

    await bank_service.confirm_deposit(db_session, deposit_id)

    result = await db_session.execute(select(BankTransaction))
    rows = list(result.scalars().all())
    assert len(rows) == 1
    adopted = rows[0]
    assert adopted.id == statement.id
    # The bank's own date, reference and source are kept; only the wording changes.
    assert adopted.reference == "LF9UM92LLO"
    assert adopted.source == BankTransactionSource.IMPORT_OFX
    assert adopted.description == f"Remise de chèques (bordereau #{deposit_id})"
    assert adopted.reconciled is True
    assert adopted.reconciled_with == f"Bordereau #{deposit_id}"


@pytest.mark.asyncio
async def test_confirming_a_slip_still_credits_when_no_statement_row(
    db_session: AsyncSession,
) -> None:
    deposit_id, _ = await _make_cheque_slip(db_session)

    await bank_service.confirm_deposit(db_session, deposit_id)

    result = await db_session.execute(select(BankTransaction))
    rows = list(result.scalars().all())
    assert len(rows) == 1
    assert rows[0].source == BankTransactionSource.MANUAL
    assert rows[0].reconciled is False


@pytest.mark.asyncio
async def test_no_adoption_of_a_cash_row_by_a_cheque_slip(db_session: AsyncSession) -> None:
    """Same amount, same day, wrong kind of deposit: never adopt."""
    cash_row = await bank_service.add_transaction(
        db_session,
        BankTransactionCreate(
            date=date(2026, 8, 4),
            amount=Decimal("100.00"),
            description="VRST REF05001A05",
            reference="LF9UM92LZZ",
            source=BankTransactionSource.IMPORT_OFX,
        ),
    )
    assert cash_row is not None
    assert cash_row.detected_category == BankTransactionCategory.CASH_DEPOSIT
    deposit_id, _ = await _make_cheque_slip(db_session)

    await bank_service.confirm_deposit(db_session, deposit_id)

    total = await db_session.execute(select(func.count()).select_from(BankTransaction))
    assert total.scalar_one() == 2


@pytest.mark.asyncio
async def test_no_adoption_when_two_statement_rows_match(db_session: AsyncSession) -> None:
    await _make_statement_deposit_tx(db_session, amount=Decimal("100.00"), tx_date=date(2026, 8, 4))
    second = await bank_service.add_transaction(
        db_session,
        BankTransactionCreate(
            date=date(2026, 8, 5),
            amount=Decimal("100.00"),
            description="REM CHQ REF05001A06",
            reference="LF9UM92LXX",
            source=BankTransactionSource.IMPORT_OFX,
        ),
    )
    assert second is not None
    deposit_id, _ = await _make_cheque_slip(db_session)

    await bank_service.confirm_deposit(db_session, deposit_id)

    total = await db_session.execute(select(func.count()).select_from(BankTransaction))
    assert total.scalar_one() == 3


@pytest.mark.asyncio
async def test_no_adoption_of_an_already_reconciled_row(db_session: AsyncSession) -> None:
    statement = await _make_statement_deposit_tx(
        db_session, amount=Decimal("100.00"), tx_date=date(2026, 8, 4)
    )
    statement.reconciled = True
    await db_session.flush()
    deposit_id, _ = await _make_cheque_slip(db_session)

    await bank_service.confirm_deposit(db_session, deposit_id)

    total = await db_session.execute(select(func.count()).select_from(BankTransaction))
    assert total.scalar_one() == 2


# ---------------------------------------------------------------------------
# DEPOSIT-LATE — slips carried to the bank long after their own date
# ---------------------------------------------------------------------------


async def _late_confirmed_slip(
    db: AsyncSession,
    *,
    deposit_type: DepositType,
    slip_date: date,
    amount: Decimal,
    confirmed_on: date,
) -> tuple[int, BankTransaction]:
    """A slip made up on *slip_date*, carried to the bank and confirmed on *confirmed_on*.

    ``confirm_deposit`` stamps today's date: the test moves it back to the day of the
    real case so the dates stay fixed whatever day the suite runs.
    """
    if deposit_type == DepositType.CHEQUES:
        p = await _make_payment(db)
        p.amount = amount
        await db.flush()
        payload = DepositCreate(date=slip_date, type=deposit_type, payment_ids=[p.id])
    else:
        payload = DepositCreate(date=slip_date, type=deposit_type, total_amount=amount)
    deposit = await bank_service.create_deposit(db, payload)
    await bank_service.confirm_deposit(db, deposit.id)
    deposit.confirmed_date = confirmed_on
    await db.flush()
    result = await db.execute(
        select(BankTransaction)
        .where(BankTransaction.source == BankTransactionSource.MANUAL)
        .where(BankTransaction.amount == amount)
    )
    return deposit.id, result.scalar_one()


def _late_statement_row(
    *,
    amount: Decimal = Decimal("76.00"),
    tx_date: date = date(2026, 11, 18),
    description: str = "REM CHQ N1483110",
) -> BankTransactionCreate:
    return BankTransactionCreate(
        date=tx_date,
        amount=amount,
        description=description,
        reference=f"REF-{description[-8:]}",
        source=BankTransactionSource.IMPORT_OFX,
    )


@pytest.mark.asyncio
async def test_statement_row_merges_on_the_confirmation_date_of_a_late_slip(
    db_session: AsyncSession,
) -> None:
    """The real case (slip #14): made up on 26/10, confirmed on 17/11, credited on 18/11.

    23 days separate the slip line from the statement row: the window around the slip
    date misses it, the one around the confirmation date catches it.
    """
    deposit_id, provisional = await _late_confirmed_slip(
        db_session,
        deposit_type=DepositType.CHEQUES,
        slip_date=date(2026, 10, 26),
        amount=Decimal("76.00"),
        confirmed_on=date(2026, 11, 17),
    )
    assert provisional.date == date(2026, 10, 26)

    merged = await bank_service.absorb_pending_deposit_transaction(
        db_session, _late_statement_row()
    )

    assert merged is not None
    assert merged.id == provisional.id
    assert merged.date == date(2026, 11, 18)
    assert merged.reconciled_with == f"Bordereau #{deposit_id}"


@pytest.mark.asyncio
async def test_cash_statement_row_merges_on_the_confirmation_date_of_a_late_slip(
    db_session: AsyncSession,
) -> None:
    """The real case (slip #13): cash made up on 25/10, confirmed and paid in on 17/11."""
    _, provisional = await _late_confirmed_slip(
        db_session,
        deposit_type=DepositType.ESPECES,
        slip_date=date(2026, 10, 25),
        amount=Decimal("310.00"),
        confirmed_on=date(2026, 11, 17),
    )

    merged = await bank_service.absorb_pending_deposit_transaction(
        db_session,
        _late_statement_row(
            amount=Decimal("310.00"),
            tx_date=date(2026, 11, 17),
            description="VRST REF G30663A00",
        ),
    )

    assert merged is not None
    assert merged.id == provisional.id


@pytest.mark.asyncio
async def test_slip_with_a_custom_bank_reference_is_found_through_its_description(
    db_session: AsyncSession,
) -> None:
    """A hand-typed bank reference hides the slip number: the description still names it."""
    p = await _make_payment(db_session)
    p.amount = Decimal("76.00")
    await db_session.flush()
    deposit = await bank_service.create_deposit(
        db_session,
        DepositCreate(
            date=date(2026, 10, 26),
            type=DepositType.CHEQUES,
            payment_ids=[p.id],
            bank_reference="BDX-2026-10",
        ),
    )
    await bank_service.confirm_deposit(db_session, deposit.id)
    deposit.confirmed_date = date(2026, 11, 17)
    await db_session.flush()

    merged = await bank_service.absorb_pending_deposit_transaction(
        db_session, _late_statement_row()
    )

    assert merged is not None


@pytest.mark.asyncio
async def test_no_merge_outside_both_windows(db_session: AsyncSession) -> None:
    """Far from the slip date and far from the confirmation date: still no guessing."""
    await _late_confirmed_slip(
        db_session,
        deposit_type=DepositType.CHEQUES,
        slip_date=date(2026, 10, 26),
        amount=Decimal("76.00"),
        confirmed_on=date(2026, 11, 17),
    )

    merged = await bank_service.absorb_pending_deposit_transaction(
        db_session, _late_statement_row(tx_date=date(2026, 12, 15))
    )

    assert merged is None


@pytest.mark.asyncio
async def test_no_merge_when_a_late_slip_and_a_recent_one_both_match(
    db_session: AsyncSession,
) -> None:
    """One candidate by its confirmation date, one by its slip date: ambiguous, no merge."""
    await _late_confirmed_slip(
        db_session,
        deposit_type=DepositType.CHEQUES,
        slip_date=date(2026, 10, 26),
        amount=Decimal("76.00"),
        confirmed_on=date(2026, 11, 17),
    )
    await _make_pending_deposit_tx(db_session, amount=Decimal("76.00"), tx_date=date(2026, 11, 16))

    merged = await bank_service.absorb_pending_deposit_transaction(
        db_session, _late_statement_row()
    )

    assert merged is None


@pytest.mark.asyncio
async def test_confirming_an_old_slip_adopts_a_statement_row_near_today(
    db_session: AsyncSession,
) -> None:
    """Statement imported first, slip made up weeks ago and confirmed now: adopt it."""
    statement = await _make_statement_deposit_tx(
        db_session, amount=Decimal("100.00"), tx_date=date.today()
    )
    deposit_id, _ = await _make_cheque_slip(db_session, slip_date=date(2026, 1, 5))

    await bank_service.confirm_deposit(db_session, deposit_id)

    result = await db_session.execute(select(BankTransaction))
    rows = list(result.scalars().all())
    assert [r.id for r in rows] == [statement.id]
    assert rows[0].reconciled is True


# --- A provisional deposit line is reconciled by merging, never on its own ---


@pytest.mark.asyncio
async def test_provisional_deposit_line_is_recognised(db_session: AsyncSession) -> None:
    provisional = await _make_pending_deposit_tx(db_session)
    statement = await _make_statement_deposit_tx(db_session)

    assert bank_service.is_provisional_deposit_line(provisional) is True
    assert bank_service.is_provisional_deposit_line(statement) is False


@pytest.mark.asyncio
async def test_bulk_reconcile_refuses_a_provisional_deposit_line(
    db_session: AsyncSession,
) -> None:
    provisional = await _make_pending_deposit_tx(db_session)
    other = await bank_service.add_transaction(
        db_session,
        BankTransactionCreate(
            date=date(2026, 7, 11),
            amount=Decimal("-15.00"),
            description="FRAIS TENUE DE COMPTE",
            reference="FRAIS-1",
            source=BankTransactionSource.IMPORT_OFX,
        ),
    )
    assert other is not None

    with pytest.raises(bank_service.ReconcileError) as exc_info:
        await bank_service.reconcile_transactions_bulk(db_session, ids=[other.id, provisional.id])

    assert exc_info.value.code == "PROVISIONAL_DEPOSIT_LINE"
    # All or nothing: the batch is refused as a whole.
    await db_session.refresh(other)
    await db_session.refresh(provisional)
    assert other.reconciled is False
    assert provisional.reconciled is False


async def _hand_reconciled_provisional(db: AsyncSession) -> BankTransaction:
    """The trapped state of the real case: a provisional line reconciled by the button."""
    provisional = await _make_pending_deposit_tx(db, tx_date=date(2026, 7, 11))
    provisional.reconciled = True
    await db.flush()
    return provisional


@pytest.mark.asyncio
async def test_merge_candidates_include_a_hand_reconciled_provisional_line(
    db_session: AsyncSession,
) -> None:
    provisional = await _hand_reconciled_provisional(db_session)
    statement = await _make_statement_deposit_tx(db_session)

    candidates = await bank_service.list_deposit_merge_candidates(db_session, tx_id=statement.id)

    assert [c.id for c in candidates] == [provisional.id]


@pytest.mark.asyncio
async def test_merge_candidates_skip_a_provisional_line_held_by_a_payment(
    db_session: AsyncSession,
) -> None:
    """A payment link is another kind of reconciliation: not ours to repair."""
    provisional = await _hand_reconciled_provisional(db_session)
    p = await _make_payment(db_session)
    provisional.payment_id = p.id
    await db_session.flush()
    statement = await _make_statement_deposit_tx(db_session)

    candidates = await bank_service.list_deposit_merge_candidates(db_session, tx_id=statement.id)

    assert candidates == []


@pytest.mark.asyncio
async def test_merge_candidates_skip_a_hand_reconciled_line_with_its_own_entries(
    db_session: AsyncSession,
) -> None:
    """Entries of a hand reconciliation are undone by unreconcile, not silently by a merge."""
    provisional = await _hand_reconciled_provisional(db_session)
    db_session.add(
        AccountingEntry(
            entry_number="000999",
            date=provisional.date,
            account_number="512100",
            label="Remise",
            debit=provisional.amount,
            credit=Decimal("0"),
            source_type=EntrySourceType.BANK_TRANSACTION,
            source_id=provisional.id,
        )
    )
    await db_session.flush()
    statement = await _make_statement_deposit_tx(db_session)

    candidates = await bank_service.list_deposit_merge_candidates(db_session, tx_id=statement.id)

    assert candidates == []


@pytest.mark.asyncio
async def test_merge_repairs_a_hand_reconciled_provisional_line(
    db_session: AsyncSession,
) -> None:
    provisional = await _hand_reconciled_provisional(db_session)
    statement = await _make_statement_deposit_tx(db_session, tx_date=date(2026, 8, 4))

    merged = await bank_service.merge_deposit_transaction(
        db_session, tx_id=statement.id, provisional_tx_id=provisional.id
    )

    assert merged.id == provisional.id
    assert merged.source == BankTransactionSource.IMPORT_OFX
    assert merged.date == date(2026, 8, 4)
    assert merged.reconciled is True
    assert merged.reconciled_with == "Bordereau #6"
    total = await db_session.execute(select(func.count()).select_from(BankTransaction))
    assert total.scalar_one() == 1


@pytest.mark.asyncio
async def test_unreconcile_accepts_a_hand_reconciled_provisional_line(
    db_session: AsyncSession,
) -> None:
    """Still ``manual``: the slip never reconciled it, the button did, so it can be undone."""
    provisional = await _hand_reconciled_provisional(db_session)

    await bank_service.unreconcile_transaction(db_session, provisional)

    assert provisional.reconciled is False


@pytest.mark.asyncio
async def test_unreconcile_still_refuses_a_merged_deposit_line(
    db_session: AsyncSession,
) -> None:
    provisional = await _make_pending_deposit_tx(db_session)
    merged = await bank_service.absorb_pending_deposit_transaction(db_session, _statement_row())
    assert merged is not None and merged.id == provisional.id

    with pytest.raises(bank_service.UnreconcileError) as exc_info:
        await bank_service.unreconcile_transaction(db_session, merged)

    assert exc_info.value.code == "RECONCILED_VIA_DEPOSIT"
