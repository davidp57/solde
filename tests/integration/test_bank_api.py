"""Integration tests for the bank API."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models.accounting_entry import AccountingEntry, EntrySourceType
from backend.models.accounting_rule import (
    AccountingRule,
    AccountingRuleEntry,
    EntrySide,
    TriggerType,
)
from backend.models.audit_log import AuditLog
from backend.models.bank import (
    BankTransaction,
    BankTransactionCategory,
    BankTransactionSource,
    Deposit,
    DepositType,
)
from backend.models.cash import CashEntrySource, CashMovementType, CashRegister
from backend.models.contact import Contact, ContactType
from backend.models.fiscal_year import FiscalYear, FiscalYearStatus
from backend.models.import_run import (
    ImportEffectAction,
    ImportOperation,
    ImportOperationDecision,
    ImportOperationStatus,
    ImportRun,
    ImportRunStatus,
)
from backend.models.invoice import Invoice, InvoiceStatus, InvoiceType
from backend.models.payment import Payment, PaymentMethod
from backend.models.user import User
from backend.services import checklist_service, import_reversible
from backend.services.accounting_engine import seed_default_rules


def _shift_month(value: date, months: int) -> date:
    year = value.year
    month = value.month + months
    while month <= 0:
        year -= 1
        month += 12
    while month > 12:
        year += 1
        month -= 12
    return date(year, month, 1)


def _month_fixture(months_ago: int, day: int = 10) -> date:
    month_start = _shift_month(date.today().replace(day=1), -months_ago)
    return month_start.replace(day=day)


async def _make_payment(db_session: AsyncSession) -> int:
    c = Contact(type=ContactType.CLIENT, nom="Banque Test")
    db_session.add(c)
    await db_session.flush()
    inv = Invoice(
        number="F-2024-099",
        type=InvoiceType.CLIENT,
        contact_id=c.id,
        date=date(2024, 1, 15),
        total_amount=Decimal("100.00"),
        paid_amount=Decimal("0"),
        status=InvoiceStatus.SENT,
    )
    db_session.add(inv)
    await db_session.flush()
    p = Payment(
        invoice_id=inv.id,
        contact_id=c.id,
        amount=Decimal("100.00"),
        date=date(2024, 2, 1),
        method=PaymentMethod.CHEQUE,
        deposited=False,
    )
    db_session.add(p)
    await db_session.commit()
    return p.id


async def _make_client_invoice(
    db_session: AsyncSession,
    *,
    number: str = "F-2024-101",
    total_amount: Decimal = Decimal("150.00"),
) -> Invoice:
    contact = Contact(type=ContactType.CLIENT, nom="Virement Client")
    db_session.add(contact)
    await db_session.flush()

    invoice = Invoice(
        number=number,
        type=InvoiceType.CLIENT,
        contact_id=contact.id,
        date=date(2024, 3, 1),
        total_amount=total_amount,
        paid_amount=Decimal("0"),
        status=InvoiceStatus.SENT,
    )
    db_session.add(invoice)
    await db_session.commit()
    await db_session.refresh(invoice)
    return invoice


async def _make_client_virement_payment(
    db_session: AsyncSession,
    *,
    number: str = "F-2024-103",
    amount: Decimal = Decimal("150.00"),
) -> Payment:
    invoice = await _make_client_invoice(
        db_session,
        number=number,
        total_amount=amount,
    )
    payment = Payment(
        invoice_id=invoice.id,
        contact_id=invoice.contact_id,
        amount=amount,
        date=date(2024, 3, 14),
        method=PaymentMethod.VIREMENT,
        reference="LEGACY-VIR-001",
        deposited=False,
    )
    db_session.add(payment)
    await db_session.commit()
    await db_session.refresh(payment)
    return payment


async def _make_supplier_invoice(
    db_session: AsyncSession,
    *,
    number: str = "A-2024-001",
    total_amount: Decimal = Decimal("200.00"),
) -> Invoice:
    contact = Contact(type=ContactType.FOURNISSEUR, nom="Fournisseur Test")
    db_session.add(contact)
    await db_session.flush()

    invoice = Invoice(
        number=number,
        type=InvoiceType.FOURNISSEUR,
        contact_id=contact.id,
        date=date(2024, 3, 1),
        total_amount=total_amount,
        paid_amount=Decimal("0"),
        status=InvoiceStatus.SENT,
        reference="FAC-FOURN-001",
    )
    db_session.add(invoice)
    await db_session.commit()
    await db_session.refresh(invoice)
    return invoice


async def _make_supplier_virement_payment(
    db_session: AsyncSession,
    *,
    amount: Decimal = Decimal("200.00"),
) -> Payment:
    invoice = await _make_supplier_invoice(db_session, total_amount=amount)
    payment = Payment(
        invoice_id=invoice.id,
        contact_id=invoice.contact_id,
        amount=amount,
        date=date(2024, 3, 14),
        method=PaymentMethod.VIREMENT,
        reference="FOURN-VIR-001",
        deposited=False,
    )
    db_session.add(payment)
    await db_session.commit()
    await db_session.refresh(payment)
    return payment


@pytest.mark.asyncio
async def test_get_balance_empty(client: AsyncClient, admin_user: User, auth_headers: dict) -> None:
    response = await client.get("/api/bank/balance", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["balance"] == "0"


@pytest.mark.asyncio
async def test_add_transaction(client: AsyncClient, admin_user: User, auth_headers: dict) -> None:
    response = await client.post(
        "/api/bank/transactions",
        json={
            "date": "2024-03-01",
            "amount": "500.00",
            "description": "Virement association",
            "balance_after": "1500.00",
        },
        headers=auth_headers,
    )
    assert response.status_code == 201
    data = response.json()
    assert data["amount"] == "500.00"
    assert data["reconciled"] is False


@pytest.mark.asyncio
async def test_secretaire_can_add_transaction(
    client: AsyncClient, secretaire_user: User, secretaire_auth_headers: dict
) -> None:
    response = await client.post(
        "/api/bank/transactions",
        json={
            "date": "2024-03-01",
            "amount": "500.00",
            "description": "Virement association",
            "balance_after": "1500.00",
        },
        headers=secretaire_auth_headers,
    )
    assert response.status_code == 201


@pytest.mark.asyncio
async def test_readonly_cannot_access_bank_balance(
    client: AsyncClient, readonly_user: User, readonly_auth_headers: dict
) -> None:
    response = await client.get("/api/bank/balance", headers=readonly_auth_headers)
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_list_transactions(client: AsyncClient, admin_user: User, auth_headers: dict) -> None:
    for i in range(3):
        await client.post(
            "/api/bank/transactions",
            json={"date": f"2024-03-0{i + 1}", "amount": "100.00"},
            headers=auth_headers,
        )
    response = await client.get("/api/bank/transactions", headers=auth_headers)
    assert response.status_code == 200
    assert len(response.json()) == 3


@pytest.mark.asyncio
async def test_list_transactions_filter_by_date_range(
    client: AsyncClient, admin_user: User, auth_headers: dict
) -> None:
    await client.post(
        "/api/bank/transactions",
        json={"date": "2024-07-31", "amount": "100.00"},
        headers=auth_headers,
    )
    kept = await client.post(
        "/api/bank/transactions",
        json={"date": "2024-08-01", "amount": "200.00"},
        headers=auth_headers,
    )

    response = await client.get(
        "/api/bank/transactions?from_date=2024-08-01&to_date=2025-07-31",
        headers=auth_headers,
    )
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["id"] == kept.json()["id"]


@pytest.mark.asyncio
async def test_bank_funds_chart_returns_last_six_month_closing_balances(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    auth_headers: dict,
) -> None:
    fixtures = [
        (_month_fixture(5, 5), "100.00"),
        (_month_fixture(3, 8), "50.00"),
        (_month_fixture(1, 12), "-20.00"),
    ]
    for tx_date, amount in fixtures:
        response = await client.post(
            "/api/bank/transactions",
            json={"date": tx_date.isoformat(), "amount": amount},
            headers=auth_headers,
        )
        assert response.status_code == 201

    db_session.add_all(
        [
            AccountingEntry(
                entry_number="BANK-SAV-001",
                date=_month_fixture(4, 6),
                account_number="512102",
                label="Epargne ouverture",
                debit=Decimal("80.00"),
                credit=Decimal("0.00"),
                fiscal_year_id=None,
                source_type=EntrySourceType.MANUAL,
            ),
            AccountingEntry(
                entry_number="BANK-SAV-002",
                date=_month_fixture(1, 14),
                account_number="512102",
                label="Retrait epargne",
                debit=Decimal("0.00"),
                credit=Decimal("30.00"),
                fiscal_year_id=None,
                source_type=EntrySourceType.MANUAL,
            ),
        ]
    )
    await db_session.commit()

    response = await client.get("/api/bank/chart/funds", headers=auth_headers)

    assert response.status_code == 200
    data = response.json()
    assert [row["month"] for row in data] == [
        _shift_month(date.today().replace(day=1), offset).strftime("%Y-%m")
        for offset in range(-5, 1)
    ]
    assert [Decimal(str(row["current_account"])) for row in data] == [
        Decimal("100.00"),
        Decimal("100.00"),
        Decimal("150.00"),
        Decimal("150.00"),
        Decimal("130.00"),
        Decimal("130.00"),
    ]
    assert [Decimal(str(row["savings_account"])) for row in data] == [
        Decimal("0.00"),
        Decimal("80.00"),
        Decimal("80.00"),
        Decimal("80.00"),
        Decimal("50.00"),
        Decimal("50.00"),
    ]
    assert [Decimal(str(row["total"])) for row in data] == [
        Decimal("100.00"),
        Decimal("180.00"),
        Decimal("230.00"),
        Decimal("230.00"),
        Decimal("180.00"),
        Decimal("180.00"),
    ]


@pytest.mark.asyncio
async def test_bank_funds_chart_uses_latest_fiscal_year_opening_for_savings_balance(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    auth_headers: dict,
) -> None:
    fixtures = [
        (_month_fixture(5, 5), "100.00"),
        (_month_fixture(3, 8), "50.00"),
        (_month_fixture(1, 12), "-20.00"),
    ]
    for tx_date, amount in fixtures:
        response = await client.post(
            "/api/bank/transactions",
            json={"date": tx_date.isoformat(), "amount": amount},
            headers=auth_headers,
        )
        assert response.status_code == 201

    db_session.add_all(
        [
            AccountingEntry(
                entry_number="BANK-SAV-OPEN-2024",
                date=_month_fixture(7, 2),
                account_number="512102",
                label="Ouverture de l'exercice comptable 2024",
                debit=Decimal("100.00"),
                credit=Decimal("0.00"),
                fiscal_year_id=2,
                source_type=EntrySourceType.MANUAL,
            ),
            AccountingEntry(
                entry_number="BANK-SAV-INT-2024",
                date=_month_fixture(6, 3),
                account_number="512102",
                label="Interets livret 2024",
                debit=Decimal("20.00"),
                credit=Decimal("0.00"),
                fiscal_year_id=2,
                source_type=EntrySourceType.MANUAL,
            ),
            AccountingEntry(
                entry_number="BANK-SAV-OPEN-2025",
                date=_month_fixture(4, 2),
                account_number="512102",
                label="Ouverture de l'exercice comptable 2025",
                debit=Decimal("120.00"),
                credit=Decimal("0.00"),
                fiscal_year_id=3,
                source_type=EntrySourceType.MANUAL,
            ),
            AccountingEntry(
                entry_number="BANK-SAV-TRF-2026",
                date=_month_fixture(1, 14),
                account_number="512102",
                label="Virement interne",
                debit=Decimal("0.00"),
                credit=Decimal("30.00"),
                fiscal_year_id=3,
                source_type=EntrySourceType.GESTION,
            ),
        ]
    )
    await db_session.commit()

    response = await client.get("/api/bank/chart/funds", headers=auth_headers)

    assert response.status_code == 200
    data = response.json()
    assert [Decimal(str(row["savings_account"])) for row in data] == [
        Decimal("120.00"),
        Decimal("120.00"),
        Decimal("120.00"),
        Decimal("120.00"),
        Decimal("90.00"),
        Decimal("90.00"),
    ]
    assert [Decimal(str(row["total"])) for row in data] == [
        Decimal("220.00"),
        Decimal("220.00"),
        Decimal("270.00"),
        Decimal("270.00"),
        Decimal("220.00"),
        Decimal("220.00"),
    ]


@pytest.mark.asyncio
async def test_update_transaction_reconcile(
    client: AsyncClient, admin_user: User, auth_headers: dict
) -> None:
    create_resp = await client.post(
        "/api/bank/transactions",
        json={"date": "2024-03-01", "amount": "200.00"},
        headers=auth_headers,
    )
    tx_id = create_resp.json()["id"]

    update_resp = await client.put(
        f"/api/bank/transactions/{tx_id}",
        json={"reconciled": True, "reconciled_with": "REF-999"},
        headers=auth_headers,
    )
    assert update_resp.status_code == 200
    assert update_resp.json()["reconciled"] is True


@pytest.mark.asyncio
async def test_create_deposit(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    auth_headers: dict,
) -> None:
    payment_id = await _make_payment(db_session)
    response = await client.post(
        "/api/bank/deposits",
        json={
            "date": "2024-03-01",
            "type": "cheques",
            "payment_ids": [payment_id],
            "bank_reference": "BDX-001",
        },
        headers=auth_headers,
    )
    assert response.status_code == 201
    data = response.json()
    assert data["total_amount"] == "100.00"
    assert payment_id in data["payment_ids"]
    assert data["confirmed"] is False
    assert data["confirmed_date"] is None

    # Payment must be in_deposit=True (en transit) but NOT deposited yet
    payment = await db_session.get(Payment, payment_id)
    assert payment is not None
    await db_session.refresh(payment)
    assert payment.in_deposit is True
    assert payment.deposited is False


@pytest.mark.asyncio
async def test_confirm_deposit(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    auth_headers: dict,
) -> None:
    payment_id = await _make_payment(db_session)
    create_response = await client.post(
        "/api/bank/deposits",
        json={
            "date": "2024-03-01",
            "type": "cheques",
            "payment_ids": [payment_id],
        },
        headers=auth_headers,
    )
    assert create_response.status_code == 201
    deposit_id = create_response.json()["id"]

    confirm_response = await client.post(
        f"/api/bank/deposits/{deposit_id}/confirm",
        headers=auth_headers,
    )
    assert confirm_response.status_code == 200
    data = confirm_response.json()
    assert data["confirmed"] is True
    assert data["confirmed_date"] is not None

    # Payment must now be fully deposited and no longer in transit
    payment = await db_session.get(Payment, payment_id)
    assert payment is not None
    await db_session.refresh(payment)
    assert payment.deposited is True
    assert payment.in_deposit is False


@pytest.mark.asyncio
async def test_confirm_deposit_already_confirmed(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    auth_headers: dict,
) -> None:
    payment_id = await _make_payment(db_session)
    create_response = await client.post(
        "/api/bank/deposits",
        json={
            "date": "2024-03-01",
            "type": "cheques",
            "payment_ids": [payment_id],
        },
        headers=auth_headers,
    )
    deposit_id = create_response.json()["id"]
    await client.post(f"/api/bank/deposits/{deposit_id}/confirm", headers=auth_headers)
    response = await client.post(
        f"/api/bank/deposits/{deposit_id}/confirm",
        headers=auth_headers,
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_confirm_deposit_not_found(
    client: AsyncClient, admin_user: User, auth_headers: dict
) -> None:
    response = await client.post("/api/bank/deposits/9999/confirm", headers=auth_headers)
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_list_deposits_filter_by_confirmed(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    auth_headers: dict,
) -> None:
    payment_id = await _make_payment(db_session)
    create_response = await client.post(
        "/api/bank/deposits",
        json={"date": "2024-03-01", "type": "cheques", "payment_ids": [payment_id]},
        headers=auth_headers,
    )
    deposit_id = create_response.json()["id"]

    pending_response = await client.get(
        "/api/bank/deposits", params={"confirmed": "false"}, headers=auth_headers
    )
    assert any(d["id"] == deposit_id for d in pending_response.json())

    await client.post(f"/api/bank/deposits/{deposit_id}/confirm", headers=auth_headers)

    confirmed_response = await client.get(
        "/api/bank/deposits", params={"confirmed": "true"}, headers=auth_headers
    )
    assert any(d["id"] == deposit_id for d in confirmed_response.json())

    still_pending_response = await client.get(
        "/api/bank/deposits", params={"confirmed": "false"}, headers=auth_headers
    )
    assert all(d["id"] != deposit_id for d in still_pending_response.json())


@pytest.mark.asyncio
async def test_create_especes_deposit(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    auth_headers: dict,
) -> None:
    """Creating an especes deposit only requires total_amount (no payment_ids)."""
    response = await client.post(
        "/api/bank/deposits",
        json={
            "date": "2024-03-05",
            "type": "especes",
            "total_amount": "80.00",
            "bank_reference": "ESP-001",
        },
        headers=auth_headers,
    )
    assert response.status_code == 201
    data = response.json()
    assert data["total_amount"] == "80.00"
    assert data["payment_ids"] == []
    assert data["confirmed"] is False
    assert data["denomination_details"] is None


@pytest.mark.asyncio
async def test_create_especes_deposit_with_denominations(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    auth_headers: dict,
) -> None:
    """Denomination details are stored and returned as-is."""
    import json as json_mod

    denoms = json_mod.dumps([{"value": 50, "count": 1}, {"value": 20, "count": 2}])
    response = await client.post(
        "/api/bank/deposits",
        json={
            "date": "2024-03-05",
            "type": "especes",
            "total_amount": "90.00",
            "denomination_details": denoms,
        },
        headers=auth_headers,
    )
    assert response.status_code == 201
    assert response.json()["denomination_details"] == denoms


@pytest.mark.asyncio
async def test_especes_payment_auto_deposited(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    auth_headers: dict,
) -> None:
    """Cash payments (especes) must be deposited=True immediately on creation."""
    c = Contact(type=ContactType.CLIENT, nom="Cash Auto")
    db_session.add(c)
    await db_session.flush()
    inv = Invoice(
        number="F-2024-ESP-01",
        type=InvoiceType.CLIENT,
        contact_id=c.id,
        date=date(2024, 1, 15),
        total_amount=Decimal("60.00"),
        paid_amount=Decimal("0"),
        status=InvoiceStatus.SENT,
    )
    db_session.add(inv)
    await db_session.commit()

    payment_response = await client.post(
        "/api/payments/",
        json={
            "invoice_id": inv.id,
            "contact_id": c.id,
            "amount": "60.00",
            "date": "2024-03-01",
            "method": "especes",
        },
        headers=auth_headers,
    )
    assert payment_response.status_code == 201
    data = payment_response.json()
    assert data["deposited"] is True
    assert data["deposit_date"] == "2024-03-01"


@pytest.mark.asyncio
async def test_confirm_especes_deposit_creates_cash_out_entry(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    auth_headers: dict,
) -> None:
    """Confirming a cash deposit creates a CashEntry OUT (caisse → banque)."""
    create_resp = await client.post(
        "/api/bank/deposits",
        json={"date": "2024-03-05", "type": "especes", "total_amount": "80.00"},
        headers=auth_headers,
    )
    assert create_resp.status_code == 201
    deposit_id = create_resp.json()["id"]

    # No CashEntry yet
    entries_before = list(
        (await db_session.execute(select(CashRegister).order_by(CashRegister.id.asc()))).scalars()
    )
    assert all(e.source != CashEntrySource.DEPOSIT for e in entries_before)

    confirm_resp = await client.post(
        f"/api/bank/deposits/{deposit_id}/confirm",
        headers=auth_headers,
    )
    assert confirm_resp.status_code == 200
    assert confirm_resp.json()["confirmed"] is True

    entries_after = list(
        (await db_session.execute(select(CashRegister).order_by(CashRegister.id.asc()))).scalars()
    )
    cash_out = [e for e in entries_after if e.source == CashEntrySource.DEPOSIT]
    assert len(cash_out) == 1
    assert cash_out[0].type == CashMovementType.OUT
    assert cash_out[0].amount == Decimal("80.00")

    # Confirming an espèces deposit must also create a BankTransaction credit
    bank_txs = list(
        (
            await db_session.execute(
                select(BankTransaction).where(BankTransaction.amount == Decimal("80.00"))
            )
        ).scalars()
    )
    assert len(bank_txs) == 1
    assert bank_txs[0].amount == Decimal("80.00")


@pytest.mark.asyncio
async def test_create_deposit_invalid_payment(
    client: AsyncClient, admin_user: User, auth_headers: dict
) -> None:
    response = await client.post(
        "/api/bank/deposits",
        json={"date": "2024-03-01", "type": "cheques", "payment_ids": [99999]},
        headers=auth_headers,
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_get_deposit_not_found(
    client: AsyncClient, admin_user: User, auth_headers: dict
) -> None:
    response = await client.get("/api/bank/deposits/9999", headers=auth_headers)
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_import_csv(client: AsyncClient, admin_user: User, auth_headers: dict) -> None:
    csv_content = (
        "Date;Valeur;Montant;Libellé;Solde\n"
        "01/03/2024;01/03/2024;150,00;VIR DUPONT;1650,00\n"
        "05/03/2024;05/03/2024;-45,50;PRLV EDF;1604,50\n"
    )
    response = await client.post(
        "/api/bank/transactions/import-csv",
        json={"content": csv_content},
        headers=auth_headers,
    )
    assert response.status_code == 201
    data = response.json()
    assert data["skipped"] == 0
    assert len(data["created"]) == 2
    assert data["created"][0]["amount"] == "150.00"
    assert data["created"][0]["detected_category"] == "customer_payment"
    assert data["created"][1]["amount"] == "-45.50"
    assert data["created"][1]["detected_category"] == "sepa_debit"


class TestUnreconcileTransaction:
    """BIZ-260 — undoing a reconciliation, and the paths that refuse it."""

    async def _fiscal_year(
        self, db: AsyncSession, status: FiscalYearStatus = FiscalYearStatus.OPEN
    ) -> FiscalYear:
        fy = FiscalYear(
            name="2024",
            start_date=date(2024, 1, 1),
            end_date=date(2024, 12, 31),
            status=status,
        )
        db.add(fy)
        await db.commit()
        await db.refresh(fy)
        return fy

    async def _bank_fee_rule(self, db: AsyncSession) -> None:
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
                account_number="627000",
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

    async def _make_tx(
        self,
        db: AsyncSession,
        *,
        category: BankTransactionCategory = BankTransactionCategory.BANK_FEE,
        description: str = "Frais tenue de compte",
        reference: str | None = None,
        reconciled_with: str | None = None,
    ) -> int:
        tx = BankTransaction(
            date=date(2024, 5, 1),
            amount=Decimal("-15.00"),
            description=description,
            reference=reference,
            reconciled_with=reconciled_with,
            detected_category=category,
            balance_after=Decimal("0"),
            source=BankTransactionSource.IMPORT_OFX,
        )
        db.add(tx)
        await db.commit()
        await db.refresh(tx)
        return tx.id

    async def _reconcile(self, client: AsyncClient, headers: dict, tx_id: int) -> None:
        r = await client.post(
            "/api/bank/transactions/reconcile-bulk", json={"ids": [tx_id]}, headers=headers
        )
        assert r.status_code == 200

    async def _entry_count(self, db: AsyncSession, tx_id: int) -> int:
        result = await db.execute(
            select(AccountingEntry)
            .where(AccountingEntry.source_type == EntrySourceType.BANK_TRANSACTION)
            .where(AccountingEntry.source_id == tx_id)
        )
        return len(list(result.scalars().all()))

    async def test_undoes_flag_and_deletes_generated_entries(
        self, client: AsyncClient, db_session: AsyncSession, auth_headers: dict
    ):
        await self._fiscal_year(db_session)
        await self._bank_fee_rule(db_session)
        tx_id = await self._make_tx(db_session)
        await self._reconcile(client, auth_headers, tx_id)
        assert await self._entry_count(db_session, tx_id) == 2

        r = await client.post(f"/api/bank/transactions/{tx_id}/unreconcile", headers=auth_headers)

        assert r.status_code == 200
        assert r.json()["reconciled"] is False
        assert await self._entry_count(db_session, tx_id) == 0

    async def test_no_entry_category_unreconciles_without_entries(
        self, client: AsyncClient, db_session: AsyncSession, auth_headers: dict
    ):
        """The common case: nothing was generated, so there is nothing to undo but the flag."""
        await self._fiscal_year(db_session)
        tx_id = await self._make_tx(
            db_session,
            category=BankTransactionCategory.NO_ENTRY,
            description="Virement interne",
        )
        await self._reconcile(client, auth_headers, tx_id)

        r = await client.post(f"/api/bank/transactions/{tx_id}/unreconcile", headers=auth_headers)

        assert r.status_code == 200
        assert r.json()["reconciled"] is False

    async def test_unreconciled_row_becomes_deletable_again(
        self, client: AsyncClient, db_session: AsyncSession, auth_headers: dict
    ):
        """The whole point of the lot: a reconciled duplicate can finally be removed."""
        await self._fiscal_year(db_session)
        tx_id = await self._make_tx(
            db_session, category=BankTransactionCategory.NO_ENTRY, description="Doublon"
        )
        await self._reconcile(client, auth_headers, tx_id)
        blocked = await client.delete(f"/api/bank/transactions/{tx_id}", headers=auth_headers)
        assert blocked.status_code == 422

        await client.post(f"/api/bank/transactions/{tx_id}/unreconcile", headers=auth_headers)

        deleted = await client.delete(f"/api/bank/transactions/{tx_id}", headers=auth_headers)
        assert deleted.status_code == 204

    async def test_already_unreconciled_is_refused(
        self, client: AsyncClient, db_session: AsyncSession, auth_headers: dict
    ):
        tx_id = await self._make_tx(db_session)
        r = await client.post(f"/api/bank/transactions/{tx_id}/unreconcile", headers=auth_headers)
        assert r.status_code == 409
        assert r.json()["detail"]["code"] == "NOT_RECONCILED"

    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("reference", "DEP-CHQ-7"),
            ("reconciled_with", "Bordereau #7"),
            ("description", "Remise de chèques (bordereau #7)"),
        ],
    )
    async def test_deposit_backed_reconciliation_is_refused(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        auth_headers: dict,
        field: str,
        value: str,
    ):
        """Each of the three marks a deposit path leaves behind must be honoured.

        The description is the one that matters: a merged line takes the statement's
        reference, and `reconciled_with` stays empty when the slip carries a hand-typed
        bank reference — the description is then the only remaining link to the slip.
        """
        await self._fiscal_year(db_session)
        kwargs: dict = {"category": BankTransactionCategory.CHEQUE_DEPOSIT}
        kwargs[field] = value
        tx_id = await self._make_tx(db_session, **kwargs)
        await self._reconcile(client, auth_headers, tx_id)

        r = await client.post(f"/api/bank/transactions/{tx_id}/unreconcile", headers=auth_headers)

        assert r.status_code == 409
        assert r.json()["detail"]["code"] == "RECONCILED_VIA_DEPOSIT"

    async def test_closed_fiscal_year_is_refused(
        self, client: AsyncClient, db_session: AsyncSession, auth_headers: dict
    ):
        await self._fiscal_year(db_session, status=FiscalYearStatus.OPEN)
        tx_id = await self._make_tx(db_session, category=BankTransactionCategory.NO_ENTRY)
        await self._reconcile(client, auth_headers, tx_id)
        result = await db_session.execute(select(FiscalYear))
        fy = result.scalars().one()
        fy.status = FiscalYearStatus.CLOSED
        await db_session.commit()

        r = await client.post(f"/api/bank/transactions/{tx_id}/unreconcile", headers=auth_headers)

        assert r.status_code == 409
        assert r.json()["detail"]["code"] == "FISCAL_YEAR_CLOSED"

    async def test_unknown_transaction_returns_404(self, client: AsyncClient, auth_headers: dict):
        r = await client.post("/api/bank/transactions/999999/unreconcile", headers=auth_headers)
        assert r.status_code == 404


async def _statement_line(client: AsyncClient, headers: dict, amount: str) -> int:
    response = await client.post(
        "/api/bank/transactions",
        json={"date": "2024-05-01", "amount": amount, "description": "VIR TEST"},
        headers=headers,
    )
    assert response.status_code == 201
    return response.json()["id"]


async def _payment_entries(db: AsyncSession) -> list[AccountingEntry]:
    result = await db.execute(
        select(AccountingEntry).where(AccountingEntry.source_type == EntrySourceType.PAYMENT)
    )
    return list(result.scalars().all())


async def _mark_payment_imported(
    db: AsyncSession, payment: Payment, *, deposited: bool = False
) -> int:
    """Attach *payment* to an applied import run, as executing one would; return the run id."""
    payment.deposited = deposited
    payment.deposit_date = payment.date if deposited else None
    run = ImportRun(import_type="gestion", status=ImportRunStatus.COMPLETED, file_hash="x" * 64)
    db.add(run)
    await db.flush()
    operation = ImportOperation(
        run_id=run.id,
        position=1,
        operation_type="client_payment_row_import",
        title="Règlement importé",
        decision=ImportOperationDecision.APPLY,
        status=ImportOperationStatus.APPLIED,
    )
    db.add(operation)
    await db.flush()
    await db.refresh(payment)
    await import_reversible._record_effect(
        db,
        operation=operation,
        position=1,
        entity_type="payment",
        action=ImportEffectAction.CREATE,
        before_snapshot=None,
        after_snapshot=import_reversible._serialize_instance(payment),
    )
    await db.commit()
    return run.id


class TestUnreconcileTransfers:
    """UNRECONCILE-PAY — undoing a line held by client or supplier transfers."""

    async def _create(
        self, client: AsyncClient, headers: dict, tx_id: int, invoice_id: int, kind: str = "client"
    ) -> None:
        r = await client.post(
            f"/api/bank/transactions/{tx_id}/create-{kind}-payment",
            json={"invoice_id": invoice_id},
            headers=headers,
        )
        assert r.status_code == 201, r.text

    async def _link(
        self, client: AsyncClient, headers: dict, tx_id: int, payment_id: int, kind: str
    ) -> None:
        r = await client.post(
            f"/api/bank/transactions/{tx_id}/link-{kind}-payment",
            json={"payment_id": payment_id},
            headers=headers,
        )
        assert r.status_code == 200, r.text

    async def _preview(self, client: AsyncClient, headers: dict, tx_id: int) -> dict:
        r = await client.get(f"/api/bank/transactions/{tx_id}/unreconcile-preview", headers=headers)
        assert r.status_code == 200, r.text
        return r.json()

    async def _undo(self, client: AsyncClient, headers: dict, tx_id: int) -> dict:
        r = await client.post(f"/api/bank/transactions/{tx_id}/unreconcile", headers=headers)
        assert r.status_code == 200, r.text
        return r.json()

    async def _assert_refused(
        self, client: AsyncClient, headers: dict, tx_id: int, code: str
    ) -> None:
        preview = await self._preview(client, headers, tx_id)
        assert preview["can_unreconcile"] is False
        assert preview["reason_code"] == code
        r = await client.post(f"/api/bank/transactions/{tx_id}/unreconcile", headers=headers)
        assert r.status_code == 409
        assert r.json()["detail"]["code"] == code

    async def test_wrong_client_invoice_can_be_corrected(
        self, client: AsyncClient, db_session: AsyncSession, tresorier_auth_headers: dict
    ):
        await seed_default_rules(db_session)
        wrong = await _make_client_invoice(db_session, number="F-A")
        right = await _make_client_invoice(db_session, number="F-B")
        tx_id = await _statement_line(client, tresorier_auth_headers, "150.00")
        await self._create(client, tresorier_auth_headers, tx_id, wrong.id)
        first_entries = len(await _payment_entries(db_session))
        assert first_entries > 0

        preview = await self._preview(client, tresorier_auth_headers, tx_id)
        assert preview["can_unreconcile"] is True
        assert preview["entries_deleted"] == first_entries
        assert [(p["invoice_number"], p["effect"]) for p in preview["payments"]] == [
            ("F-A", "deleted")
        ]

        undone = await self._undo(client, tresorier_auth_headers, tx_id)

        assert undone["reconciled"] is False
        assert undone["reconciled_with"] is None
        assert undone["payment_id"] is None
        assert undone["payment_ids"] == []
        assert undone["detected_category"] == "customer_payment"
        await db_session.refresh(wrong)
        assert wrong.status == InvoiceStatus.SENT
        assert wrong.paid_amount == Decimal("0")
        assert await _payment_entries(db_session) == []

        await self._create(client, tresorier_auth_headers, tx_id, right.id)
        await db_session.refresh(wrong)
        await db_session.refresh(right)
        assert wrong.status == InvoiceStatus.SENT
        assert right.status == InvoiceStatus.PAID
        assert len(await _payment_entries(db_session)) == first_entries

    async def test_line_settling_several_invoices_is_undone_as_a_whole(
        self, client: AsyncClient, db_session: AsyncSession, auth_headers: dict
    ):
        """One invoice falls back to partial, one to sent, one stays disputed."""
        partial = await _make_client_invoice(db_session, number="F-P")
        db_session.add(
            Payment(
                invoice_id=partial.id,
                contact_id=partial.contact_id,
                amount=Decimal("50.00"),
                date=date(2024, 3, 2),
                method=PaymentMethod.CHEQUE,
            )
        )
        # Only partly paid by the line, so it is "partial" when the line is undone.
        underpaid = await _make_client_invoice(db_session, number="F-U")
        disputed = await _make_client_invoice(db_session, number="F-D")
        disputed.status = InvoiceStatus.DISPUTED
        await db_session.commit()
        tx_id = await _statement_line(client, auth_headers, "300.00")
        r = await client.post(
            f"/api/bank/transactions/{tx_id}/create-client-payments",
            json={
                "allocations": [
                    {"invoice_id": partial.id, "amount": "100.00"},
                    {"invoice_id": underpaid.id, "amount": "50.00"},
                    {"invoice_id": disputed.id, "amount": "150.00"},
                ]
            },
            headers=auth_headers,
        )
        assert r.status_code == 201
        for invoice in (partial, underpaid):
            await db_session.refresh(invoice)
        assert partial.status == InvoiceStatus.PAID
        assert underpaid.status == InvoiceStatus.PARTIAL

        preview = await self._preview(client, auth_headers, tx_id)
        assert [p["invoice_number"] for p in preview["payments"]] == ["F-P", "F-U", "F-D"]
        await self._undo(client, auth_headers, tx_id)

        for invoice in (partial, underpaid, disputed):
            await db_session.refresh(invoice)
        assert (partial.status, partial.paid_amount) == (InvoiceStatus.PARTIAL, Decimal("50.00"))
        assert (underpaid.status, underpaid.paid_amount) == (InvoiceStatus.SENT, Decimal("0"))
        assert (disputed.status, disputed.paid_amount) == (InvoiceStatus.DISPUTED, Decimal("0"))
        remaining = (await db_session.execute(select(Payment))).scalars().all()
        assert [p.method for p in remaining] == [PaymentMethod.CHEQUE]

    async def test_archived_invoice_is_due_again(
        self, client: AsyncClient, db_session: AsyncSession, auth_headers: dict
    ):
        """Left archived, an unpaid invoice would vanish from every list of what is due."""
        invoice = await _make_client_invoice(db_session)
        tx_id = await _statement_line(client, auth_headers, "150.00")
        await self._create(client, auth_headers, tx_id, invoice.id)
        await db_session.refresh(invoice)
        invoice.status = InvoiceStatus.ARCHIVED
        await db_session.commit()

        await self._undo(client, auth_headers, tx_id)

        await db_session.refresh(invoice)
        assert invoice.status == InvoiceStatus.SENT

    @pytest.mark.parametrize("cashed_in_by_import", [False, True])
    async def test_imported_client_transfer_survives_and_its_import_can_be_undone(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        auth_headers: dict,
        cashed_in_by_import: bool,
    ):
        payment = await _make_client_virement_payment(db_session)
        payment_id = payment.id
        run_id = await _mark_payment_imported(db_session, payment, deposited=cashed_in_by_import)
        tx_id = await _statement_line(client, auth_headers, "150.00")
        await self._link(client, auth_headers, tx_id, payment_id, "client")

        preview = await self._preview(client, auth_headers, tx_id)
        assert [p["effect"] for p in preview["payments"]] == ["detached"]
        assert preview["entries_deleted"] == 0
        await self._undo(client, auth_headers, tx_id)

        await db_session.refresh(payment)
        assert payment.deposited is cashed_in_by_import
        assert payment.deposit_date == (payment.date if cashed_in_by_import else None)

        undo = await client.post(f"/api/import/runs/{run_id}/undo", headers=auth_headers)
        assert undo.status_code == 200, undo.text
        remaining = await db_session.execute(select(Payment.id).where(Payment.id == payment_id))
        assert remaining.scalar_one_or_none() is None

    async def test_legacy_payment_link_is_undone(
        self, client: AsyncClient, db_session: AsyncSession, auth_headers: dict
    ):
        """A line pointing at its payment only through `payment_id`, without association row."""
        payment = await _make_client_virement_payment(db_session)
        invoice_id = payment.invoice_id
        payment.deposited = True
        tx = BankTransaction(
            date=date(2024, 5, 1),
            amount=Decimal("150.00"),
            description="VIR",
            source=BankTransactionSource.IMPORT_OFX,
            reconciled=True,
            reconciled_with="F-2024-103",
            payment_id=payment.id,
        )
        db_session.add(tx)
        await db_session.commit()

        undone = await self._undo(client, auth_headers, tx.id)

        assert undone["payment_ids"] == []
        assert (await db_session.execute(select(Payment))).scalars().all() == []
        invoice = await db_session.get(Invoice, invoice_id)
        assert invoice is not None and invoice.status == InvoiceStatus.SENT

    async def test_cheque_held_by_an_old_link_is_refused(
        self, client: AsyncClient, db_session: AsyncSession, auth_headers: dict
    ):
        payment_id = await _make_payment(db_session)
        tx = BankTransaction(
            date=date(2024, 5, 1),
            amount=Decimal("100.00"),
            description="REM CHQ",
            source=BankTransactionSource.IMPORT_OFX,
            reconciled=True,
            payment_id=payment_id,
        )
        db_session.add(tx)
        await db_session.commit()

        await self._assert_refused(client, auth_headers, tx.id, "RECONCILED_VIA_PAYMENT")

        assert await db_session.get(Payment, payment_id) is not None

    @pytest.mark.parametrize("closed_year", ["line", "payment"])
    async def test_closed_year_refuses_without_any_change(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        auth_headers: dict,
        closed_year: str,
    ):
        """The line is dated 1 May, the supplier transfer 14 March: either year blocks."""
        payment = await _make_supplier_virement_payment(db_session)
        tx_id = await _statement_line(client, auth_headers, "-200.00")
        await self._link(client, auth_headers, tx_id, payment.id, "supplier")
        start, end = (
            (date(2024, 4, 1), date(2024, 12, 31))
            if closed_year == "line"
            else (date(2024, 1, 1), date(2024, 3, 31))
        )
        db_session.add(
            FiscalYear(name="clos", start_date=start, end_date=end, status=FiscalYearStatus.CLOSED)
        )
        await db_session.commit()

        await self._assert_refused(client, auth_headers, tx_id, "FISCAL_YEAR_CLOSED")

        await db_session.refresh(payment)
        assert payment.deposited is True
        tx = await db_session.get(BankTransaction, tx_id)
        assert tx is not None and tx.reconciled is True and tx.payment_id == payment.id

    async def test_wrong_supplier_invoice_can_be_corrected(
        self, client: AsyncClient, db_session: AsyncSession, auth_headers: dict
    ):
        await seed_default_rules(db_session)
        wrong = await _make_supplier_invoice(db_session, number="A-A")
        right = await _make_supplier_invoice(db_session, number="A-B")
        tx_id = await _statement_line(client, auth_headers, "-200.00")
        await self._create(client, auth_headers, tx_id, wrong.id, "supplier")
        payment = (await db_session.execute(select(Payment))).scalar_one()
        payment_id = payment.id
        entries = len(await _payment_entries(db_session))
        assert entries > 0

        preview = await self._preview(client, auth_headers, tx_id)
        assert [(p["invoice_type"], p["effect"]) for p in preview["payments"]] == [
            ("fournisseur", "detached")
        ]
        await self._undo(client, auth_headers, tx_id)

        await db_session.refresh(payment)
        await db_session.refresh(wrong)
        assert (payment.deposited, payment.deposit_date) == (False, None)
        assert wrong.status == InvoiceStatus.PAID
        assert len(await _payment_entries(db_session)) == entries

        cancelled = await client.delete(f"/api/payments/{payment_id}", headers=auth_headers)
        assert cancelled.status_code in (200, 204)
        await self._create(client, auth_headers, tx_id, right.id, "supplier")
        await db_session.refresh(wrong)
        await db_session.refresh(right)
        assert wrong.status == InvoiceStatus.SENT
        assert right.status == InvoiceStatus.PAID
        assert len(await _payment_entries(db_session)) == entries

    async def test_detached_supplier_transfer_is_signalled_and_can_be_linked_again(
        self, client: AsyncClient, db_session: AsyncSession, auth_headers: dict
    ):
        payment = await _make_supplier_virement_payment(db_session)
        tx_id = await _statement_line(client, auth_headers, "-200.00")
        await self._link(client, auth_headers, tx_id, payment.id, "supplier")

        async def unlinked() -> int:
            signals = await checklist_service.compute_signals(db_session, period="2024-05")
            return signals["unreconciled"]["unlinked_transfers"]

        assert await unlinked() == 0
        await self._undo(client, auth_headers, tx_id)
        assert await unlinked() == 1

        await self._link(client, auth_headers, tx_id, payment.id, "supplier")
        assert await unlinked() == 0

    async def test_imported_supplier_transfer_detaches_but_stays_uncancellable(
        self, client: AsyncClient, db_session: AsyncSession, auth_headers: dict
    ):
        payment = await _make_supplier_virement_payment(db_session)
        payment_id = payment.id
        await _mark_payment_imported(db_session, payment)
        tx_id = await _statement_line(client, auth_headers, "-200.00")
        await self._link(client, auth_headers, tx_id, payment_id, "supplier")

        await self._undo(client, auth_headers, tx_id)

        refused = await client.delete(f"/api/payments/{payment_id}", headers=auth_headers)
        assert refused.status_code == 409
        assert refused.json()["detail"]["code"] == "PAYMENT_IMPORTED"

    async def test_audit_names_the_payments(
        self, client: AsyncClient, db_session: AsyncSession, auth_headers: dict
    ):
        invoice = await _make_client_invoice(db_session, number="F-A")
        tx_id = await _statement_line(client, auth_headers, "150.00")
        await self._create(client, auth_headers, tx_id, invoice.id)

        await self._undo(client, auth_headers, tx_id)

        await db_session.commit()
        result = await db_session.execute(
            select(AuditLog).where(AuditLog.action == "bank.transaction.unreconcile")
        )
        detail = result.scalar_one().detail
        assert detail is not None
        assert detail["payments_deleted"] == ["01/05/2024 · 150,00 € · F-A"]
        assert "payments_detached" not in detail

    async def test_secretary_is_forbidden(
        self, client: AsyncClient, db_session: AsyncSession, secretaire_auth_headers: dict
    ):
        invoice = await _make_client_invoice(db_session)
        tx_id = await _statement_line(client, secretaire_auth_headers, "150.00")
        await self._create(client, secretaire_auth_headers, tx_id, invoice.id)

        url = f"/api/bank/transactions/{tx_id}"
        preview = await client.get(f"{url}/unreconcile-preview", headers=secretaire_auth_headers)
        undo = await client.post(f"{url}/unreconcile", headers=secretaire_auth_headers)

        assert preview.status_code == 403
        assert undo.status_code == 403

    async def test_preview_of_an_unknown_line_is_404(self, client: AsyncClient, auth_headers: dict):
        r = await client.get(
            "/api/bank/transactions/999999/unreconcile-preview", headers=auth_headers
        )
        assert r.status_code == 404


class TestImportDuplicateReporting:
    """Probable duplicates between an imported row and one already recorded."""

    _OFX_TEMPLATE = """<OFX><BANKMSGSRSV1><STMTTRNRS><STMTRS>
<CURDEF>EUR</CURDEF><BANKACCTFROM><ACCTID>00023135701</ACCTID></BANKACCTFROM>
<BANKTRANLIST>
<STMTTRN><TRNTYPE>DEBIT</TRNTYPE><DTPOSTED>{posted}</DTPOSTED>
<TRNAMT>{amount}</TRNAMT><FITID>{fitid}</FITID><NAME>{name}</NAME></STMTTRN>
</BANKTRANLIST></STMTRS></STMTTRNRS></BANKMSGSRSV1></OFX>"""

    async def _existing_manual(
        self,
        client: AsyncClient,
        headers: dict,
        *,
        tx_date: str = "2026-05-01",
        amount: str = "-3000.00",
    ) -> int:
        r = await client.post(
            "/api/bank/transactions",
            json={"date": tx_date, "amount": amount, "description": "Virement interne"},
            headers=headers,
        )
        assert r.status_code == 201
        return r.json()["id"]

    async def _import(
        self,
        client: AsyncClient,
        headers: dict,
        *,
        posted: str = "20260501",
        amount: str = "-3000.00",
        fitid: str = "LXS01G6OCF",
        name: str = "VIR COMPTE COURANT ASSOCIATION",
    ) -> dict:
        r = await client.post(
            "/api/bank/transactions/import-ofx",
            json={
                "content": self._OFX_TEMPLATE.format(
                    posted=posted, amount=amount, fitid=fitid, name=name
                )
            },
            headers=headers,
        )
        assert r.status_code == 201
        return r.json()

    async def test_manual_row_reported_as_probable_duplicate(
        self, client: AsyncClient, auth_headers: dict
    ):
        existing_id = await self._existing_manual(client, auth_headers)
        body = await self._import(client, auth_headers)
        assert len(body["created"]) == 1
        assert len(body["duplicates"]) == 1
        pair = body["duplicates"][0]
        assert pair["existing"]["id"] == existing_id
        assert pair["imported"]["id"] == body["created"][0]["id"]

    async def test_duplicate_reported_within_date_tolerance(
        self, client: AsyncClient, auth_headers: dict
    ):
        """A hand-keyed line rarely carries the exact value date the bank reports."""
        await self._existing_manual(client, auth_headers, tx_date="2026-04-29")
        body = await self._import(client, auth_headers)
        assert len(body["duplicates"]) == 1

    async def test_no_report_beyond_date_tolerance(self, client: AsyncClient, auth_headers: dict):
        await self._existing_manual(client, auth_headers, tx_date="2026-04-20")
        body = await self._import(client, auth_headers)
        assert body["duplicates"] == []

    async def test_no_report_on_different_amount(self, client: AsyncClient, auth_headers: dict):
        await self._existing_manual(client, auth_headers, amount="-2000.00")
        body = await self._import(client, auth_headers)
        assert body["duplicates"] == []

    async def test_reimport_is_skipped_not_reported(self, client: AsyncClient, auth_headers: dict):
        """Same reference twice: the existing dedup still wins, nothing new to arbitrate."""
        first = await self._import(client, auth_headers)
        assert len(first["created"]) == 1
        second = await self._import(client, auth_headers)
        assert second["created"] == []
        assert second["skipped"] == 1
        assert second["duplicates"] == []

    async def test_reported_duplicate_can_be_deleted(self, client: AsyncClient, auth_headers: dict):
        await self._existing_manual(client, auth_headers)
        body = await self._import(client, auth_headers)
        imported_id = body["duplicates"][0]["imported"]["id"]
        r = await client.delete(f"/api/bank/transactions/{imported_id}", headers=auth_headers)
        assert r.status_code == 204


@pytest.mark.asyncio
async def test_create_client_payment_from_bank_transaction(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    auth_headers: dict,
) -> None:
    invoice = await _make_client_invoice(db_session)

    create_tx_response = await client.post(
        "/api/bank/transactions",
        json={
            "date": "2024-03-15",
            "amount": "150.00",
            "description": "VIR DUPONT",
            "reference": "VIR-2024-001",
            "source": "import",
        },
        headers=auth_headers,
    )
    assert create_tx_response.status_code == 201
    tx_id = create_tx_response.json()["id"]

    reconcile_response = await client.post(
        f"/api/bank/transactions/{tx_id}/create-client-payment",
        json={"invoice_id": invoice.id},
        headers=auth_headers,
    )

    assert reconcile_response.status_code == 201
    data = reconcile_response.json()
    assert data["reconciled"] is True
    assert data["reconciled_with"] == invoice.number
    assert data["payment_id"] is not None

    payment = await db_session.get(Payment, data["payment_id"])
    assert payment is not None
    assert payment.invoice_id == invoice.id
    assert payment.contact_id == invoice.contact_id
    assert payment.amount == Decimal("150.00")
    assert payment.date == date(2024, 3, 15)
    assert payment.method == PaymentMethod.VIREMENT
    assert payment.reference == "VIR DUPONT"


@pytest.mark.asyncio
async def test_create_client_payments_from_bank_transaction(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    auth_headers: dict,
) -> None:
    contact = Contact(type=ContactType.CLIENT, nom="Virement Groupe")
    db_session.add(contact)
    await db_session.flush()

    invoice_one = Invoice(
        number="F-2024-301",
        type=InvoiceType.CLIENT,
        contact_id=contact.id,
        date=date(2024, 3, 1),
        total_amount=Decimal("70.00"),
        paid_amount=Decimal("0"),
        status=InvoiceStatus.SENT,
    )
    invoice_two = Invoice(
        number="F-2024-302",
        type=InvoiceType.CLIENT,
        contact_id=contact.id,
        date=date(2024, 3, 2),
        total_amount=Decimal("50.00"),
        paid_amount=Decimal("0"),
        status=InvoiceStatus.SENT,
    )
    db_session.add_all([invoice_one, invoice_two])
    await db_session.commit()
    await db_session.refresh(invoice_one)
    await db_session.refresh(invoice_two)

    create_tx_response = await client.post(
        "/api/bank/transactions",
        json={
            "date": "2024-03-15",
            "amount": "120.00",
            "description": "VIR CLIENT GROUPE",
            "reference": "VIR-2024-002",
            "source": "import",
        },
        headers=auth_headers,
    )
    assert create_tx_response.status_code == 201
    tx_id = create_tx_response.json()["id"]

    reconcile_response = await client.post(
        f"/api/bank/transactions/{tx_id}/create-client-payments",
        json={
            "allocations": [
                {"invoice_id": invoice_one.id, "amount": "70.00"},
                {"invoice_id": invoice_two.id, "amount": "50.00"},
            ]
        },
        headers=auth_headers,
    )

    assert reconcile_response.status_code == 201
    data = reconcile_response.json()
    assert data["reconciled"] is True
    assert data["payment_id"] is None
    assert len(data["payment_ids"]) == 2

    payments = list(
        (
            await db_session.execute(
                select(Payment)
                .where(Payment.id.in_(data["payment_ids"]))
                .order_by(Payment.id.asc())
            )
        ).scalars()
    )
    assert [payment.invoice_id for payment in payments] == [invoice_one.id, invoice_two.id]
    assert all(payment.method == PaymentMethod.VIREMENT for payment in payments)
    assert all(payment.deposited is True for payment in payments)
    assert all(payment.deposit_date == date(2024, 3, 15) for payment in payments)

    await db_session.refresh(invoice_one)
    await db_session.refresh(invoice_two)
    assert invoice_one.status == InvoiceStatus.PAID
    assert invoice_two.status == InvoiceStatus.PAID


@pytest.mark.asyncio
async def test_create_client_payment_from_debit_transaction_is_rejected(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    auth_headers: dict,
) -> None:
    invoice = await _make_client_invoice(
        db_session,
        number="F-2024-102",
        total_amount=Decimal("45.50"),
    )

    create_tx_response = await client.post(
        "/api/bank/transactions",
        json={
            "date": "2024-03-15",
            "amount": "-45.50",
            "description": "PRLV EDF",
            "source": "import",
        },
        headers=auth_headers,
    )
    assert create_tx_response.status_code == 201
    tx_id = create_tx_response.json()["id"]

    reconcile_response = await client.post(
        f"/api/bank/transactions/{tx_id}/create-client-payment",
        json={"invoice_id": invoice.id},
        headers=auth_headers,
    )

    assert reconcile_response.status_code == 422
    assert (
        reconcile_response.json()["detail"]["detail"]
        == "only positive bank transactions can create client payments"
    )


@pytest.mark.asyncio
async def test_link_existing_client_payment_to_bank_transaction(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    auth_headers: dict,
) -> None:
    payment = await _make_client_virement_payment(db_session)

    create_tx_response = await client.post(
        "/api/bank/transactions",
        json={
            "date": "2024-03-15",
            "amount": "150.00",
            "description": "VIR DUPONT",
            "reference": "VIR-2024-001",
            "source": "import",
        },
        headers=auth_headers,
    )
    assert create_tx_response.status_code == 201
    tx_id = create_tx_response.json()["id"]

    link_response = await client.post(
        f"/api/bank/transactions/{tx_id}/link-client-payment",
        json={"payment_id": payment.id},
        headers=auth_headers,
    )

    assert link_response.status_code == 200
    data = link_response.json()
    assert data["reconciled"] is True
    assert data["payment_id"] == payment.id

    await db_session.refresh(payment)
    assert payment.deposited is True
    assert payment.deposit_date == date(2024, 3, 15)


@pytest.mark.asyncio
async def test_link_existing_client_payments_to_bank_transaction(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    auth_headers: dict,
) -> None:
    payment_one = await _make_client_virement_payment(
        db_session,
        number="F-2024-104",
        amount=Decimal("70.00"),
    )
    payment_two = await _make_client_virement_payment(
        db_session,
        number="F-2024-105",
        amount=Decimal("50.00"),
    )

    create_tx_response = await client.post(
        "/api/bank/transactions",
        json={
            "date": "2024-03-15",
            "amount": "120.00",
            "description": "VIR DUPONT GROUPE",
            "reference": "VIR-2024-003",
            "source": "import",
        },
        headers=auth_headers,
    )
    assert create_tx_response.status_code == 201
    tx_id = create_tx_response.json()["id"]

    link_response = await client.post(
        f"/api/bank/transactions/{tx_id}/link-client-payments",
        json={"payment_ids": [payment_one.id, payment_two.id]},
        headers=auth_headers,
    )

    assert link_response.status_code == 200
    data = link_response.json()
    assert data["reconciled"] is True
    assert data["payment_id"] is None
    assert data["payment_ids"] == [payment_one.id, payment_two.id]

    await db_session.refresh(payment_one)
    await db_session.refresh(payment_two)
    assert payment_one.deposited is True
    assert payment_two.deposited is True
    assert payment_one.deposit_date == date(2024, 3, 15)
    assert payment_two.deposit_date == date(2024, 3, 15)


@pytest.mark.asyncio
async def test_link_existing_client_payments_rejects_amount_mismatch(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    auth_headers: dict,
) -> None:
    payment = await _make_client_virement_payment(db_session, amount=Decimal("100.00"))

    create_tx_response = await client.post(
        "/api/bank/transactions",
        json={
            "date": "2024-03-15",
            "amount": "120.00",
            "description": "VIR DUPONT GROUPE",
            "source": "import",
        },
        headers=auth_headers,
    )
    assert create_tx_response.status_code == 201
    tx_id = create_tx_response.json()["id"]

    link_response = await client.post(
        f"/api/bank/transactions/{tx_id}/link-client-payments",
        json={"payment_ids": [payment.id]},
        headers=auth_headers,
    )

    assert link_response.status_code == 422
    detail = link_response.json()["detail"]["detail"]
    assert detail == "linked payments total must match bank transaction amount"


@pytest.mark.asyncio
async def test_link_existing_client_payment_rejects_amount_mismatch(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    auth_headers: dict,
) -> None:
    payment = await _make_client_virement_payment(db_session, amount=Decimal("120.00"))

    create_tx_response = await client.post(
        "/api/bank/transactions",
        json={
            "date": "2024-03-15",
            "amount": "150.00",
            "description": "VIR DUPONT",
            "source": "import",
        },
        headers=auth_headers,
    )
    assert create_tx_response.status_code == 201
    tx_id = create_tx_response.json()["id"]

    link_response = await client.post(
        f"/api/bank/transactions/{tx_id}/link-client-payment",
        json={"payment_id": payment.id},
        headers=auth_headers,
    )

    assert link_response.status_code == 422
    detail = link_response.json()["detail"]["detail"]
    assert detail == "bank transaction amount must match payment amount"


@pytest.mark.asyncio
async def test_create_supplier_payment_from_bank_transaction(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    auth_headers: dict,
) -> None:
    invoice = await _make_supplier_invoice(db_session)

    create_tx_response = await client.post(
        "/api/bank/transactions",
        json={
            "date": "2024-03-15",
            "amount": "-200.00",
            "description": "VIR FOURNISSEUR TEST",
            "reference": "FOURN-2024-001",
            "source": "import",
        },
        headers=auth_headers,
    )
    assert create_tx_response.status_code == 201
    tx_id = create_tx_response.json()["id"]

    reconcile_response = await client.post(
        f"/api/bank/transactions/{tx_id}/create-supplier-payment",
        json={"invoice_id": invoice.id},
        headers=auth_headers,
    )

    assert reconcile_response.status_code == 201
    data = reconcile_response.json()
    assert data["reconciled"] is True
    assert data["reconciled_with"] == invoice.number
    assert data["payment_id"] is not None

    payment = await db_session.get(Payment, data["payment_id"])
    assert payment is not None
    assert payment.invoice_id == invoice.id
    assert payment.contact_id == invoice.contact_id
    assert payment.amount == Decimal("200.00")
    assert payment.date == date(2024, 3, 15)
    assert payment.method == PaymentMethod.VIREMENT
    assert payment.reference == "VIR FOURNISSEUR TEST"
    assert payment.deposited is True
    assert payment.deposit_date == date(2024, 3, 15)


@pytest.mark.asyncio
async def test_link_existing_supplier_payment_to_bank_transaction(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    auth_headers: dict,
) -> None:
    payment = await _make_supplier_virement_payment(db_session)

    create_tx_response = await client.post(
        "/api/bank/transactions",
        json={
            "date": "2024-03-15",
            "amount": "-200.00",
            "description": "VIR FOURNISSEUR TEST",
            "reference": "FOURN-2024-001",
            "source": "import",
        },
        headers=auth_headers,
    )
    assert create_tx_response.status_code == 201
    tx_id = create_tx_response.json()["id"]

    link_response = await client.post(
        f"/api/bank/transactions/{tx_id}/link-supplier-payment",
        json={"payment_id": payment.id},
        headers=auth_headers,
    )

    assert link_response.status_code == 200
    data = link_response.json()
    assert data["reconciled"] is True
    assert data["payment_id"] == payment.id

    await db_session.refresh(payment)
    assert payment.deposited is True
    assert payment.deposit_date == date(2024, 3, 15)


@pytest.mark.asyncio
async def test_update_transaction_detected_category(
    client: AsyncClient, admin_user: User, auth_headers: dict
) -> None:
    create_resp = await client.post(
        "/api/bank/transactions",
        json={"date": "2024-04-01", "amount": "75.00", "description": "VIR DIVERS"},
        headers=auth_headers,
    )
    assert create_resp.status_code == 201
    tx_id = create_resp.json()["id"]

    update_resp = await client.put(
        f"/api/bank/transactions/{tx_id}",
        json={"detected_category": "customer_payment"},
        headers=auth_headers,
    )
    assert update_resp.status_code == 200
    assert update_resp.json()["detected_category"] == "customer_payment"


@pytest.mark.asyncio
async def test_reconcile_transactions_bulk(
    client: AsyncClient, admin_user: User, auth_headers: dict
) -> None:
    ids = []
    for i, amount in enumerate(["100.00", "200.00", "300.00"], start=1):
        resp = await client.post(
            "/api/bank/transactions",
            json={"date": f"2024-05-{i:02d}", "amount": amount, "description": f"TX {i}"},
            headers=auth_headers,
        )
        assert resp.status_code == 201
        ids.append(resp.json()["id"])

    bulk_resp = await client.post(
        "/api/bank/transactions/reconcile-bulk",
        json={"ids": ids},
        headers=auth_headers,
    )
    assert bulk_resp.status_code == 200
    assert bulk_resp.json() == 3


@pytest.mark.asyncio
async def test_reconcile_transactions_bulk_skips_already_reconciled(
    client: AsyncClient, admin_user: User, auth_headers: dict
) -> None:
    resp1 = await client.post(
        "/api/bank/transactions",
        json={"date": "2024-06-01", "amount": "50.00"},
        headers=auth_headers,
    )
    tx1_id = resp1.json()["id"]
    await client.put(
        f"/api/bank/transactions/{tx1_id}",
        json={"reconciled": True},
        headers=auth_headers,
    )

    resp2 = await client.post(
        "/api/bank/transactions",
        json={"date": "2024-06-02", "amount": "75.00"},
        headers=auth_headers,
    )
    tx2_id = resp2.json()["id"]

    bulk_resp = await client.post(
        "/api/bank/transactions/reconcile-bulk",
        json={"ids": [tx1_id, tx2_id]},
        headers=auth_headers,
    )
    assert bulk_resp.status_code == 200
    assert bulk_resp.json() == 1


# ---------------------------------------------------------------------------
# PATCH /api/bank/deposits/{id} — update deposit
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_update_deposit_removes_payment(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    auth_headers: dict,
) -> None:
    """Removing one payment from a cheques deposit via PATCH frees it."""
    p1_id = await _make_payment(db_session)

    # Create a second cheque payment
    p1_obj = await db_session.get(Payment, p1_id)
    assert p1_obj is not None
    p2 = Payment(
        invoice_id=p1_obj.invoice_id,
        contact_id=p1_obj.contact_id,
        amount=Decimal("60.00"),
        date=date(2024, 3, 2),
        method=PaymentMethod.CHEQUE,
        deposited=False,
    )
    db_session.add(p2)
    await db_session.commit()
    await db_session.refresh(p2)

    create_resp = await client.post(
        "/api/bank/deposits",
        json={"date": "2024-03-10", "type": "cheques", "payment_ids": [p1_id, p2.id]},
        headers=auth_headers,
    )
    assert create_resp.status_code == 201
    deposit_id = create_resp.json()["id"]

    patch_resp = await client.patch(
        f"/api/bank/deposits/{deposit_id}",
        json={"payment_ids": [p1_id]},
        headers=auth_headers,
    )
    assert patch_resp.status_code == 200
    data = patch_resp.json()
    assert data["payment_ids"] == [p1_id]
    assert float(data["total_amount"]) == pytest.approx(100.00)

    await db_session.refresh(p2)
    assert p2.in_deposit is False
    assert p2.deposit_date is None


@pytest.mark.asyncio
async def test_update_deposit_not_found(
    client: AsyncClient, admin_user: User, auth_headers: dict
) -> None:
    resp = await client.patch(
        "/api/bank/deposits/99999",
        json={"payment_ids": [1]},
        headers=auth_headers,
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_update_deposit_confirmed_is_rejected(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    auth_headers: dict,
) -> None:
    p_id = await _make_payment(db_session)
    create_resp = await client.post(
        "/api/bank/deposits",
        json={"date": "2024-03-10", "type": "cheques", "payment_ids": [p_id]},
        headers=auth_headers,
    )
    assert create_resp.status_code == 201
    deposit_id = create_resp.json()["id"]

    # Confirm the deposit first
    await client.post(
        f"/api/bank/deposits/{deposit_id}/confirm",
        headers=auth_headers,
    )

    patch_resp = await client.patch(
        f"/api/bank/deposits/{deposit_id}",
        json={"payment_ids": [p_id]},
        headers=auth_headers,
    )
    assert patch_resp.status_code == 422


# ---------------------------------------------------------------------------
# DELETE /api/bank/deposits/{id} — cancel deposit
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_delete_deposit_frees_payments(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    auth_headers: dict,
) -> None:
    p_id = await _make_payment(db_session)
    create_resp = await client.post(
        "/api/bank/deposits",
        json={"date": "2024-03-10", "type": "cheques", "payment_ids": [p_id]},
        headers=auth_headers,
    )
    assert create_resp.status_code == 201
    deposit_id = create_resp.json()["id"]

    del_resp = await client.delete(
        f"/api/bank/deposits/{deposit_id}",
        headers=auth_headers,
    )
    assert del_resp.status_code == 204

    get_resp = await client.get(f"/api/bank/deposits/{deposit_id}", headers=auth_headers)
    assert get_resp.status_code == 404

    p_obj = await db_session.get(Payment, p_id)
    assert p_obj is not None
    assert p_obj.in_deposit is False
    assert p_obj.deposit_date is None


@pytest.mark.asyncio
async def test_delete_deposit_not_found(
    client: AsyncClient, admin_user: User, auth_headers: dict
) -> None:
    resp = await client.delete("/api/bank/deposits/99999", headers=auth_headers)
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_delete_confirmed_deposit_is_rejected(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_user: User,
    auth_headers: dict,
) -> None:
    p_id = await _make_payment(db_session)
    create_resp = await client.post(
        "/api/bank/deposits",
        json={"date": "2024-03-10", "type": "cheques", "payment_ids": [p_id]},
        headers=auth_headers,
    )
    assert create_resp.status_code == 201
    deposit_id = create_resp.json()["id"]

    await client.post(
        f"/api/bank/deposits/{deposit_id}/confirm",
        headers=auth_headers,
    )

    del_resp = await client.delete(
        f"/api/bank/deposits/{deposit_id}",
        headers=auth_headers,
    )
    assert del_resp.status_code == 422


class TestEditDeleteManualTransactions:
    """BIZ-169 — edit/delete manual bank operations + accounting guards."""

    async def _create_manual(
        self, client: AsyncClient, headers: dict, amount: str = "50.00"
    ) -> int:
        r = await client.post(
            "/api/bank/transactions",
            json={"date": "2024-06-01", "amount": amount, "description": "Manuelle"},
            headers=headers,
        )
        assert r.status_code == 201
        return r.json()["id"]

    async def _create_imported(
        self,
        db_session: AsyncSession,
        source: BankTransactionSource = BankTransactionSource.IMPORT_OFX,
    ) -> int:
        tx = BankTransaction(
            date=date(2024, 6, 1),
            amount=Decimal("12.00"),
            description="OFX import",
            source=source,
        )
        db_session.add(tx)
        await db_session.commit()
        await db_session.refresh(tx)
        return tx.id

    async def _reconcile(self, client: AsyncClient, headers: dict, tx_id: int) -> None:
        r = await client.post(
            "/api/bank/transactions/reconcile-bulk",
            json={"ids": [tx_id]},
            headers=headers,
        )
        assert r.status_code == 200

    async def test_edit_manual_transaction(self, client: AsyncClient, auth_headers: dict):
        tx_id = await self._create_manual(client, auth_headers)
        r = await client.put(
            f"/api/bank/transactions/{tx_id}",
            json={"date": "2024-07-15", "amount": "99.00", "description": "Corrigée"},
            headers=auth_headers,
        )
        assert r.status_code == 200
        body = r.json()
        assert body["amount"] == "99.00"
        assert body["description"] == "Corrigée"

    async def test_delete_manual_transaction(self, client: AsyncClient, auth_headers: dict):
        tx_id = await self._create_manual(client, auth_headers)
        r = await client.delete(f"/api/bank/transactions/{tx_id}", headers=auth_headers)
        assert r.status_code == 204
        listing = await client.get("/api/bank/transactions", headers=auth_headers)
        assert all(t["id"] != tx_id for t in listing.json())

    async def test_delete_excel_imported_transaction_refused(
        self, client: AsyncClient, auth_headers: dict, db_session: AsyncSession
    ):
        """Excel rows back a reversible import run — deleting one would break its rollback."""
        tx_id = await self._create_imported(db_session, source=BankTransactionSource.IMPORT_EXCEL)
        r = await client.delete(f"/api/bank/transactions/{tx_id}", headers=auth_headers)
        assert r.status_code == 422

    async def test_delete_ofx_imported_transaction_allowed(
        self, client: AsyncClient, auth_headers: dict, db_session: AsyncSession
    ):
        """An unreconciled statement row can be dropped — that is how a duplicate goes away."""
        tx_id = await self._create_imported(db_session)
        r = await client.delete(f"/api/bank/transactions/{tx_id}", headers=auth_headers)
        assert r.status_code == 204
        listing = await client.get("/api/bank/transactions", headers=auth_headers)
        assert all(t["id"] != tx_id for t in listing.json())

    async def test_delete_reconciled_imported_transaction_refused(
        self, client: AsyncClient, auth_headers: dict, db_session: AsyncSession
    ):
        tx_id = await self._create_imported(db_session)
        await self._reconcile(client, auth_headers, tx_id)
        r = await client.delete(f"/api/bank/transactions/{tx_id}", headers=auth_headers)
        assert r.status_code == 422

    async def test_delete_reconciled_transaction_refused(
        self, client: AsyncClient, auth_headers: dict
    ):
        tx_id = await self._create_manual(client, auth_headers)
        await self._reconcile(client, auth_headers, tx_id)
        r = await client.delete(f"/api/bank/transactions/{tx_id}", headers=auth_headers)
        assert r.status_code == 422

    async def test_edit_imported_amount_refused(
        self, client: AsyncClient, auth_headers: dict, db_session: AsyncSession
    ):
        tx_id = await self._create_imported(db_session)
        r = await client.put(
            f"/api/bank/transactions/{tx_id}",
            json={"amount": "5.00"},
            headers=auth_headers,
        )
        assert r.status_code == 422

    async def test_edit_reconciled_accounting_field_refused(
        self, client: AsyncClient, auth_headers: dict
    ):
        tx_id = await self._create_manual(client, auth_headers)
        await self._reconcile(client, auth_headers, tx_id)
        r = await client.put(
            f"/api/bank/transactions/{tx_id}",
            json={"amount": "77.00"},
            headers=auth_headers,
        )
        assert r.status_code == 422

    async def test_edit_reconciled_cosmetic_field_allowed(
        self, client: AsyncClient, auth_headers: dict
    ):
        tx_id = await self._create_manual(client, auth_headers)
        await self._reconcile(client, auth_headers, tx_id)
        r = await client.put(
            f"/api/bank/transactions/{tx_id}",
            json={"description": "Note ajoutée après rapprochement"},
            headers=auth_headers,
        )
        assert r.status_code == 200
        assert r.json()["description"] == "Note ajoutée après rapprochement"


class TestAuditTrail:
    """Lot AUDIT-LOG — bank actions say which lines they touched."""

    async def _create(self, client: AsyncClient, headers: dict, description: str) -> int:
        r = await client.post(
            "/api/bank/transactions",
            json={"date": "2026-03-15", "amount": "-15.00", "description": description},
            headers=headers,
        )
        return int(r.json()["id"])

    async def _last(
        self, client: AsyncClient, db: AsyncSession, headers: dict, action: str
    ) -> dict:
        # The test client shares one session that never commits: flush the pending
        # audit rows so the journal endpoint can read them.
        await db.flush()
        r = await client.get("/api/settings/audit-logs", params={"action": action}, headers=headers)
        return r.json()[0]

    async def test_bulk_reconcile_lists_the_reconciled_lines(
        self, client: AsyncClient, db_session: AsyncSession, auth_headers: dict
    ):
        first = await self._create(client, auth_headers, "FRAIS A")
        second = await self._create(client, auth_headers, "FRAIS B")
        await client.post(
            "/api/bank/transactions/reconcile-bulk",
            json={"ids": [first, second]},
            headers=auth_headers,
        )

        entry = await self._last(
            client, db_session, auth_headers, "bank.transaction.bulk_reconcile"
        )

        assert entry["detail"]["count"] == 2
        assert entry["detail"]["transactions"] == [
            "15/03/2026 · -15,00 € · FRAIS A",
            "15/03/2026 · -15,00 € · FRAIS B",
        ]

    async def test_single_reconcile_names_its_line(
        self, client: AsyncClient, db_session: AsyncSession, auth_headers: dict
    ):
        tx_id = await self._create(client, auth_headers, "FRAIS SEUL")
        await client.post(
            "/api/bank/transactions/reconcile-bulk", json={"ids": [tx_id]}, headers=auth_headers
        )

        entry = await self._last(
            client, db_session, auth_headers, "bank.transaction.bulk_reconcile"
        )

        assert entry["target_id"] == tx_id
        assert entry["target_label"] == "15/03/2026 · -15,00 € · FRAIS SEUL"

    async def test_deleted_line_keeps_its_label(
        self, client: AsyncClient, db_session: AsyncSession, auth_headers: dict
    ):
        tx_id = await self._create(client, auth_headers, "DOUBLON")
        await client.delete(f"/api/bank/transactions/{tx_id}", headers=auth_headers)

        entry = await self._last(client, db_session, auth_headers, "bank.transaction.delete")

        assert entry["target_label"] == "15/03/2026 · -15,00 € · DOUBLON"

    async def test_payment_reconciliation_names_the_invoice(
        self, client: AsyncClient, db_session: AsyncSession, auth_headers: dict
    ):
        invoice = await _make_client_invoice(db_session)
        r = await client.post(
            "/api/bank/transactions",
            json={"date": "2024-03-15", "amount": "150.00", "description": "VIR CLIENT"},
            headers=auth_headers,
        )
        await client.post(
            f"/api/bank/transactions/{r.json()['id']}/create-client-payment",
            json={"invoice_id": invoice.id},
            headers=auth_headers,
        )

        entry = await self._last(client, db_session, auth_headers, "bank.reconcile.payment")

        assert entry["detail"]["invoices"] == invoice.number
        assert entry["target_label"] == "15/03/2024 · 150,00 € · VIR CLIENT"


class TestCategoryLock:
    """The category only freezes where it generated the entries: a direct reconciliation."""

    async def _create_imported(self, client: AsyncClient, headers: dict, amount: str) -> int:
        r = await client.post(
            "/api/bank/transactions",
            json={
                "date": "2024-03-15",
                "amount": amount,
                "description": "VIR CLIENT",
                "reference": f"REF-{amount}",
                "source": "import",
            },
            headers=headers,
        )
        assert r.status_code == 201
        return int(r.json()["id"])

    async def _row(self, client: AsyncClient, headers: dict, tx_id: int) -> dict:
        listing = await client.get("/api/bank/transactions", headers=headers)
        return next(t for t in listing.json() if t["id"] == tx_id)

    async def test_direct_reconciliation_locks_the_category(
        self, client: AsyncClient, auth_headers: dict
    ):
        tx_id = await self._create_imported(client, auth_headers, "150.00")
        assert (await self._row(client, auth_headers, tx_id))["category_locked"] is False
        r = await client.post(
            "/api/bank/transactions/reconcile-bulk", json={"ids": [tx_id]}, headers=auth_headers
        )
        assert r.status_code == 200
        assert (await self._row(client, auth_headers, tx_id))["category_locked"] is True

        r = await client.put(
            f"/api/bank/transactions/{tx_id}",
            json={"detected_category": "customer_payment"},
            headers=auth_headers,
        )

        assert r.status_code == 422
        assert r.json()["detail"]["code"] == "BANK_TRANSACTION_RECONCILED_LOCKED"

    async def test_payment_created_from_the_line_sets_its_category(
        self, client: AsyncClient, db_session: AsyncSession, auth_headers: dict
    ):
        """The secretary validated a client transfer left on "other credit": the label
        stayed wrong although the payment was right."""
        invoice = await _make_client_invoice(db_session)
        tx_id = await self._create_imported(client, auth_headers, "150.00")
        put = await client.put(
            f"/api/bank/transactions/{tx_id}",
            json={"detected_category": "other_credit"},
            headers=auth_headers,
        )
        assert put.status_code == 200

        r = await client.post(
            f"/api/bank/transactions/{tx_id}/create-client-payment",
            json={"invoice_id": invoice.id},
            headers=auth_headers,
        )

        assert r.status_code == 201
        assert r.json()["detected_category"] == "customer_payment"
        assert r.json()["category_locked"] is False

    async def test_linked_supplier_payment_sets_its_category(
        self, client: AsyncClient, db_session: AsyncSession, auth_headers: dict
    ):
        payment = await _make_supplier_virement_payment(db_session)
        tx_id = await self._create_imported(client, auth_headers, "-200.00")

        r = await client.post(
            f"/api/bank/transactions/{tx_id}/link-supplier-payment",
            json={"payment_id": payment.id},
            headers=auth_headers,
        )

        assert r.status_code == 200
        assert r.json()["detected_category"] == "supplier_payment"

    async def test_category_stays_editable_on_a_line_held_by_a_payment(
        self, client: AsyncClient, db_session: AsyncSession, auth_headers: dict
    ):
        """Its entries come from the payment: the category is only a label there."""
        invoice = await _make_client_invoice(db_session)
        tx_id = await self._create_imported(client, auth_headers, "150.00")
        await client.post(
            f"/api/bank/transactions/{tx_id}/create-client-payment",
            json={"invoice_id": invoice.id},
            headers=auth_headers,
        )

        r = await client.put(
            f"/api/bank/transactions/{tx_id}",
            json={"detected_category": "grant"},
            headers=auth_headers,
        )

        assert r.status_code == 200
        assert r.json()["detected_category"] == "grant"

    async def test_amount_stays_locked_on_a_line_held_by_a_payment(
        self, client: AsyncClient, db_session: AsyncSession, auth_headers: dict
    ):
        invoice = await _make_client_invoice(db_session)
        manual = await client.post(
            "/api/bank/transactions",
            json={"date": "2024-03-15", "amount": "150.00", "description": "Saisie"},
            headers=auth_headers,
        )
        tx_id = manual.json()["id"]
        await client.post(
            f"/api/bank/transactions/{tx_id}/create-client-payment",
            json={"invoice_id": invoice.id},
            headers=auth_headers,
        )

        r = await client.put(
            f"/api/bank/transactions/{tx_id}",
            json={"date": "2024-03-20"},
            headers=auth_headers,
        )

        assert r.status_code == 422
        assert r.json()["detail"]["code"] == "BANK_TRANSACTION_RECONCILED_LOCKED"


# ---------------------------------------------------------------------------
# Merging a statement deposit row with a slip, after the fact
# ---------------------------------------------------------------------------


async def _make_provisional_and_statement_rows(
    client: AsyncClient, auth_headers: dict
) -> tuple[int, int]:
    """A slip line and its statement row that the import left side by side."""
    provisional_resp = await client.post(
        "/api/bank/transactions",
        json={
            "date": "2026-07-11",
            "amount": "226.00",
            "description": "Remise de chèques (bordereau #6)",
            "reference": "DEP-CHQ-6",
        },
        headers=auth_headers,
    )
    assert provisional_resp.status_code == 201
    provisional_id = provisional_resp.json()["id"]
    # confirm_deposit stamps the category on the line it creates; the plain
    # description does not match any detection pattern on its own.
    category_resp = await client.put(
        f"/api/bank/transactions/{provisional_id}",
        json={"detected_category": "cheque_deposit"},
        headers=auth_headers,
    )
    assert category_resp.status_code == 200
    statement_resp = await client.post(
        "/api/bank/transactions",
        json={
            "date": "2026-08-04",
            "amount": "226.00",
            "description": "REM CHQ REF05001A05",
            "reference": "LF9UM92LLO",
            "source": "import_ofx",
        },
        headers=auth_headers,
    )
    assert statement_resp.status_code == 201
    return provisional_id, statement_resp.json()["id"]


@pytest.mark.asyncio
async def test_list_deposit_merge_candidates(
    client: AsyncClient, admin_user: User, auth_headers: dict
) -> None:
    provisional_id, statement_id = await _make_provisional_and_statement_rows(client, auth_headers)

    response = await client.get(
        f"/api/bank/transactions/{statement_id}/deposit-merge-candidates",
        headers=auth_headers,
    )

    assert response.status_code == 200
    assert [c["id"] for c in response.json()] == [provisional_id]


@pytest.mark.asyncio
async def test_merge_deposit_transaction(
    client: AsyncClient, db_session: AsyncSession, admin_user: User, auth_headers: dict
) -> None:
    provisional_id, statement_id = await _make_provisional_and_statement_rows(client, auth_headers)

    response = await client.post(
        f"/api/bank/transactions/{statement_id}/merge-deposit",
        json={"provisional_tx_id": provisional_id},
        headers=auth_headers,
    )

    assert response.status_code == 200
    data = response.json()
    assert data["id"] == provisional_id
    assert data["date"] == "2026-08-04"
    assert data["reference"] == "LF9UM92LLO"
    assert data["description"] == "Remise de chèques (bordereau #6)"
    assert data["reconciled"] is True
    assert data["reconciled_with"] == "Bordereau #6"
    assert await db_session.get(BankTransaction, statement_id) is None


@pytest.mark.asyncio
async def test_merge_deposit_transaction_rejects_a_stranger(
    client: AsyncClient, admin_user: User, auth_headers: dict
) -> None:
    _, statement_id = await _make_provisional_and_statement_rows(client, auth_headers)
    other_resp = await client.post(
        "/api/bank/transactions",
        json={"date": "2026-07-11", "amount": "300.00", "description": "Remise d'espèces"},
        headers=auth_headers,
    )
    assert other_resp.status_code == 201

    response = await client.post(
        f"/api/bank/transactions/{statement_id}/merge-deposit",
        json={"provisional_tx_id": other_resp.json()["id"]},
        headers=auth_headers,
    )

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "BANK_DEPOSIT_MERGE_INVALID"


@pytest.mark.asyncio
async def test_deposit_merge_candidates_not_found(
    client: AsyncClient, admin_user: User, auth_headers: dict
) -> None:
    response = await client.get(
        "/api/bank/transactions/999999/deposit-merge-candidates", headers=auth_headers
    )
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# DEPOSIT-LATE — slips carried to the bank long after their own date
# ---------------------------------------------------------------------------


class TestLateDeposit:
    """The real case: slip #14 made up on 26/10, confirmed on 17/11, credited on 18/11."""

    _OFX = """<OFX><BANKMSGSRSV1><STMTTRNRS><STMTRS>
<CURDEF>EUR</CURDEF><BANKACCTFROM><ACCTID>00023135701</ACCTID></BANKACCTFROM>
<BANKTRANLIST>
<STMTTRN><TRNTYPE>CREDIT</TRNTYPE><DTPOSTED>20261118</DTPOSTED>
<TRNAMT>76.00</TRNAMT><FITID>N1483110</FITID><NAME>REM CHQ N1483110</NAME></STMTTRN>
</BANKTRANLIST></STMTRS></STMTTRNRS></BANKMSGSRSV1></OFX>"""

    async def _provisional_line(
        self,
        db: AsyncSession,
        *,
        confirmed_on: date | None,
        reconciled: bool = False,
    ) -> int:
        """The line confirm_deposit writes for slip #14, dated from the slip."""
        deposit = Deposit(
            date=date(2026, 10, 26),
            type=DepositType.CHEQUES,
            total_amount=Decimal("76.00"),
            confirmed=True,
            confirmed_date=confirmed_on,
        )
        db.add(deposit)
        await db.flush()
        tx = BankTransaction(
            date=date(2026, 10, 26),
            amount=Decimal("76.00"),
            reference=f"DEP-CHQ-{deposit.id}",
            description=f"Remise de chèques (bordereau #{deposit.id})",
            detected_category=BankTransactionCategory.CHEQUE_DEPOSIT,
            balance_after=Decimal("0"),
            source=BankTransactionSource.MANUAL,
            reconciled=reconciled,
        )
        db.add(tx)
        await db.commit()
        await db.refresh(tx)
        return tx.id

    async def _import(self, client: AsyncClient, headers: dict) -> dict:
        r = await client.post(
            "/api/bank/transactions/import-ofx", json={"content": self._OFX}, headers=headers
        )
        assert r.status_code == 201
        return r.json()

    async def test_import_merges_on_the_confirmation_date(
        self, client: AsyncClient, db_session: AsyncSession, auth_headers: dict
    ):
        provisional_id = await self._provisional_line(db_session, confirmed_on=date(2026, 11, 17))

        body = await self._import(client, auth_headers)

        assert body["merged"] == 1
        assert body["created"] == []
        assert body["pending_deposits"] == []
        tx = await db_session.get(BankTransaction, provisional_id)
        assert tx is not None
        await db_session.refresh(tx)
        assert tx.reconciled is True
        assert tx.date == date(2026, 11, 18)

    async def test_import_reports_a_deposit_it_could_not_merge(
        self, client: AsyncClient, db_session: AsyncSession, auth_headers: dict
    ):
        """Confirmation date unknown: no merge, but no silent duplicate either."""
        provisional_id = await self._provisional_line(db_session, confirmed_on=None)

        body = await self._import(client, auth_headers)

        assert body["merged"] == 0
        assert len(body["created"]) == 1
        assert len(body["pending_deposits"]) == 1
        pending = body["pending_deposits"][0]
        assert pending["imported"]["id"] == body["created"][0]["id"]
        assert [c["id"] for c in pending["candidates"]] == [provisional_id]

    async def test_import_reports_nothing_without_a_waiting_slip(
        self, client: AsyncClient, auth_headers: dict
    ):
        body = await self._import(client, auth_headers)

        assert len(body["created"]) == 1
        assert body["pending_deposits"] == []

    async def test_provisional_line_is_flagged(
        self, client: AsyncClient, db_session: AsyncSession, auth_headers: dict
    ):
        provisional_id = await self._provisional_line(db_session, confirmed_on=None)

        r = await client.get("/api/bank/transactions", headers=auth_headers)

        flags = {row["id"]: row["provisional_deposit"] for row in r.json()}
        assert flags[provisional_id] is True

    async def test_bulk_reconcile_refuses_a_provisional_line(
        self, client: AsyncClient, db_session: AsyncSession, auth_headers: dict
    ):
        provisional_id = await self._provisional_line(db_session, confirmed_on=None)

        r = await client.post(
            "/api/bank/transactions/reconcile-bulk",
            json={"ids": [provisional_id]},
            headers=auth_headers,
        )

        assert r.status_code == 409
        assert r.json()["detail"]["code"] == "PROVISIONAL_DEPOSIT_LINE"
        tx = await db_session.get(BankTransaction, provisional_id)
        assert tx is not None
        await db_session.refresh(tx)
        assert tx.reconciled is False

    async def test_update_refuses_to_reconcile_a_provisional_line(
        self, client: AsyncClient, db_session: AsyncSession, auth_headers: dict
    ):
        provisional_id = await self._provisional_line(db_session, confirmed_on=None)

        r = await client.put(
            f"/api/bank/transactions/{provisional_id}",
            json={"reconciled": True},
            headers=auth_headers,
        )

        assert r.status_code == 409
        assert r.json()["detail"]["code"] == "PROVISIONAL_DEPOSIT_LINE"

    async def test_hand_reconciled_line_is_repaired_by_a_merge(
        self, client: AsyncClient, db_session: AsyncSession, auth_headers: dict
    ):
        """The trapped prod state: reconciled by the button, then the statement arrives."""
        provisional_id = await self._provisional_line(
            db_session, confirmed_on=None, reconciled=True
        )
        body = await self._import(client, auth_headers)
        statement_id = body["created"][0]["id"]
        assert [c["id"] for c in body["pending_deposits"][0]["candidates"]] == [provisional_id]

        candidates = await client.get(
            f"/api/bank/transactions/{statement_id}/deposit-merge-candidates",
            headers=auth_headers,
        )
        assert [c["id"] for c in candidates.json()] == [provisional_id]

        merged = await client.post(
            f"/api/bank/transactions/{statement_id}/merge-deposit",
            json={"provisional_tx_id": provisional_id},
            headers=auth_headers,
        )

        assert merged.status_code == 200
        assert merged.json()["id"] == provisional_id
        assert merged.json()["reconciled"] is True
        assert merged.json()["provisional_deposit"] is False
        assert await db_session.get(BankTransaction, statement_id) is None

    async def test_hand_reconciled_line_can_be_unreconciled(
        self, client: AsyncClient, db_session: AsyncSession, auth_headers: dict
    ):
        provisional_id = await self._provisional_line(
            db_session, confirmed_on=None, reconciled=True
        )

        r = await client.post(
            f"/api/bank/transactions/{provisional_id}/unreconcile", headers=auth_headers
        )

        assert r.status_code == 200
        assert r.json()["reconciled"] is False
