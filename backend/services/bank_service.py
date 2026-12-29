"""Bank service — transactions, deposit slips and reconciliation."""

from __future__ import annotations

import json
import logging
import re
from calendar import monthrange
from collections.abc import Collection, Sequence
from datetime import date, timedelta
from decimal import Decimal
from typing import Protocol

from sqlalchemy import delete, func, insert, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from backend.models.accounting_entry import AccountingEntry, EntrySourceType
from backend.models.bank import (
    BankAccountType,
    BankTransaction,
    BankTransactionCategory,
    BankTransactionSource,
    Deposit,
    DepositType,
    bank_transaction_payments,
    deposit_payments,
)
from backend.models.cash import CashEntrySource, CashMovementType
from backend.models.fiscal_year import FiscalYearStatus
from backend.models.invoice import Invoice, InvoiceType
from backend.models.payment import Payment, PaymentMethod
from backend.schemas.bank import (
    BankTransactionClientPaymentsCreate,
    BankTransactionCreate,
    BankTransactionUpdate,
    BankUnreconcilePreview,
    DepositCreate,
    DepositUpdate,
    UnreconcilePaymentEffect,
)
from backend.services import cheque_grouping
from backend.services import payment as payment_service
from backend.services.bank_import import detect_transaction_category
from backend.services.fiscal_year_service import find_fiscal_year_for_date

logger = logging.getLogger(__name__)


class _Reconcilable(Protocol):
    """Minimal protocol for objects that carry a payment id for reconciliation links."""

    id: int


_CURRENT_ACCOUNT_NUMBER = "512100"
_SAVINGS_ACCOUNT_NUMBER = "512102"
_FISCAL_YEAR_OPENING_LABEL_PREFIX = "Ouverture de l'exercice comptable"

# Sources whose transactions may be deleted (when unreconciled). Excel-imported rows are
# excluded: the reversible-import machinery tracks the rows it created, and deleting one
# behind its back would break the rollback of that import run.
DELETABLE_SOURCES: frozenset[BankTransactionSource] = frozenset(
    {
        BankTransactionSource.MANUAL,
        BankTransactionSource.SYSTEM_OPENING,
        BankTransactionSource.IMPORT_CSV,
        BankTransactionSource.IMPORT_OFX,
        BankTransactionSource.IMPORT_QIF,
    }
)

# Window used to pair an imported row with an already-recorded equivalent. A statement
# line keyed in by hand rarely carries the exact value date the bank later reports.
_DUPLICATE_DATE_TOLERANCE = timedelta(days=3)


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


def _month_windows(months: int) -> list[tuple[str, date]]:
    today = date.today()
    current_month = today.replace(day=1)
    first_month = _shift_month(current_month, -(months - 1))
    windows: list[tuple[str, date]] = []
    month_cursor = first_month
    while month_cursor <= current_month:
        month_end = month_cursor.replace(day=monthrange(month_cursor.year, month_cursor.month)[1])
        windows.append(
            (
                month_cursor.strftime("%Y-%m"),
                today if month_cursor == current_month else month_end,
            )
        )
        month_cursor = _shift_month(month_cursor, 1)
    return windows


def _is_fiscal_year_opening_label(label: str) -> bool:
    return label.startswith(_FISCAL_YEAR_OPENING_LABEL_PREFIX)


def _require_transaction_direction(
    tx: BankTransaction,
    *,
    positive: bool,
    purpose: str,
) -> None:
    if positive and tx.amount <= 0:
        raise ValueError(f"only positive bank transactions can {purpose}")
    if not positive and tx.amount >= 0:
        raise ValueError(f"only negative bank transactions can {purpose}")


async def _require_unreconciled_transaction(
    db: AsyncSession,
    tx: BankTransaction,
) -> None:
    if tx.reconciled or tx.payment_id is not None:
        raise ValueError("bank transaction is already reconciled")
    linked_result = await db.execute(
        select(bank_transaction_payments.c.transaction_id).where(
            bank_transaction_payments.c.transaction_id == tx.id
        )
    )
    if linked_result.scalar_one_or_none() is not None:
        raise ValueError("bank transaction is already reconciled")


async def _require_linkable_payment(
    db: AsyncSession,
    *,
    payment_id: int,
    invoice_type: InvoiceType,
) -> Payment:
    result = await db.execute(select(Payment).where(Payment.id == payment_id))
    payment = result.scalar_one_or_none()
    if payment is None:
        raise LookupError("Payment not found")
    if payment.method != PaymentMethod.VIREMENT:
        invoice_kind = "client" if invoice_type == InvoiceType.CLIENT else "supplier"
        raise ValueError(f"only existing {invoice_kind} virement payments can be linked")
    inv_result = await db.execute(select(Invoice.type).where(Invoice.id == payment.invoice_id))
    actual_type = inv_result.scalar_one_or_none()
    if actual_type != invoice_type:
        invoice_kind = "client" if invoice_type == InvoiceType.CLIENT else "supplier"
        raise ValueError(f"only existing {invoice_kind} virement payments can be linked")

    linked_payment_result = await db.execute(
        select(bank_transaction_payments.c.transaction_id).where(
            bank_transaction_payments.c.payment_id == payment.id
        )
    )
    if linked_payment_result.scalar_one_or_none() is not None:
        raise ValueError("payment is already linked to another bank transaction")
    legacy_linked_payment_result = await db.execute(
        select(BankTransaction.id).where(BankTransaction.payment_id == payment.id)
    )
    if legacy_linked_payment_result.scalar_one_or_none() is not None:
        raise ValueError("payment is already linked to another bank transaction")
    return payment


def _build_reconciled_with_value(
    payment_ids: Sequence[int], invoice_numbers: dict[int, str | None]
) -> str | None:
    if not payment_ids:
        return None
    if len(payment_ids) == 1:
        return invoice_numbers.get(payment_ids[0])
    first_label = invoice_numbers.get(payment_ids[0]) or f"payment-{payment_ids[0]}"
    return f"{first_label} +{len(payment_ids) - 1}"


async def _store_transaction_payment_links(
    db: AsyncSession,
    *,
    tx: BankTransaction,
    payments: Sequence[_Reconcilable],
) -> None:
    payment_ids = [p.id for p in payments]
    await db.execute(
        insert(bank_transaction_payments),
        [{"transaction_id": tx.id, "payment_id": pid} for pid in payment_ids],
    )
    # Fetch invoice numbers for the reconciled_with label
    inv_rows = await db.execute(
        select(Payment.id, Invoice.number)
        .join(Invoice, Invoice.id == Payment.invoice_id)
        .where(Payment.id.in_(payment_ids))
    )
    invoice_numbers: dict[int, str | None] = {row[0]: row[1] for row in inv_rows}
    tx.reconciled = True
    tx.reconciled_with = _build_reconciled_with_value(payment_ids, invoice_numbers)
    tx.payment_id = payment_ids[0] if len(payment_ids) == 1 else None
    # A line settled by a payment *is* a customer or supplier payment, whatever the
    # import guessed: leaving "other credit" on it mislabels work that was done right.
    tx.detected_category = (
        BankTransactionCategory.CUSTOMER_PAYMENT
        if tx.amount > 0
        else BankTransactionCategory.SUPPLIER_PAYMENT
    )


async def _finalize_payment_link(
    db: AsyncSession,
    *,
    tx: BankTransaction,
    payment: Payment,
    expected_amount: Decimal,
) -> BankTransaction:
    return await _finalize_payment_links(
        db,
        tx=tx,
        payments=[payment],
        expected_amount=expected_amount,
        error_message="bank transaction amount must match payment amount",
    )


async def _finalize_payment_links(
    db: AsyncSession,
    *,
    tx: BankTransaction,
    payments: list[Payment],
    expected_amount: Decimal,
    error_message: str,
) -> BankTransaction:
    payments_total = sum((payment.amount for payment in payments), start=Decimal("0"))
    if payments_total != expected_amount:
        raise ValueError(error_message)

    for payment in payments:
        payment.deposited = True
        payment.deposit_date = tx.date

    await _store_transaction_payment_links(db, tx=tx, payments=payments)
    await db.flush()
    await db.refresh(tx)
    return tx


async def _current_bank_balance(db: AsyncSession) -> Decimal:
    """Return the sum of all bank transaction amounts for the courant account."""
    result = await db.execute(
        select(func.sum(BankTransaction.amount)).where(
            BankTransaction.bank_account == BankAccountType.COURANT
        )
    )
    total = result.scalar_one_or_none() or Decimal("0")
    return Decimal(str(total))


async def _savings_bank_balance(db: AsyncSession) -> Decimal:
    """Return the sum of all bank transaction amounts for the epargne account."""
    result = await db.execute(
        select(func.sum(BankTransaction.amount)).where(
            BankTransaction.bank_account == BankAccountType.EPARGNE
        )
    )
    total = result.scalar_one_or_none() or Decimal("0")
    return Decimal(str(total))


async def recompute_bank_balances(db: AsyncSession) -> bool:
    """Recompute running bank balances per account and report whether persisted values changed."""
    # Process each account independently to maintain correct per-account running totals
    running_balances: dict[BankAccountType, Decimal] = {
        BankAccountType.COURANT: Decimal("0"),
        BankAccountType.EPARGNE: Decimal("0"),
    }
    result = await db.execute(
        select(BankTransaction).order_by(BankTransaction.date.asc(), BankTransaction.id.asc())
    )
    changed = False
    for entry in result.scalars().all():
        acct = entry.bank_account
        running_balances[acct] += entry.amount
        if entry.balance_after != running_balances[acct]:
            entry.balance_after = running_balances[acct]
            changed = True
    return changed


async def get_excel_cutoffs(db: AsyncSession) -> dict[BankAccountType, date]:
    """Return the max date of Excel-imported transactions per bank account.

    Used as a cut-off when importing OFX/CSV/QIF files to avoid re-importing
    transactions that were already captured through the Excel import.
    """
    result = await db.execute(
        select(BankTransaction.bank_account, func.max(BankTransaction.date))
        .where(
            BankTransaction.source.in_(
                [
                    BankTransactionSource.IMPORT_EXCEL,
                    BankTransactionSource.IMPORT,  # legacy: Excel imports before source enum
                ]
            )
        )
        .group_by(BankTransaction.bank_account)
    )
    return {row[0]: row[1] for row in result.all()}


#: Categories of a bank line that mirrors a deposit slip confirmed in Solde.
_DEPOSIT_CATEGORIES = (
    BankTransactionCategory.CHEQUE_DEPOSIT,
    BankTransactionCategory.CASH_DEPOSIT,
)

#: How far the statement date may sit from either date of the slip: the day it was
#: made up (which dates the provisional line) or the day it was confirmed. The slip
#: date is declarative (the slip may be carried to the bank days or weeks later), so
#: the window absorbs the residual drift around each. The "exactly one candidate"
#: guard still forbids any guessing.
_DEPOSIT_MERGE_WINDOW_DAYS = 10


#: Reference Solde writes on the provisional line, e.g. ``DEP-CHQ-8``.
_SLIP_REFERENCE_RE = re.compile(r"^DEP-(?:ESP|CHQ)-(\d+)$")
_SLIP_LABEL_RE = re.compile(r"^Bordereau #(\d+)")
#: Matches the slip id inside a deposit line's description — see :func:`_deposit_description`.
#: That description is the only mark that survives every deposit path: a merged line takes
#: the statement's reference, and ``reconciled_with`` stays empty when the slip carries a
#: hand-typed bank reference.
_SLIP_IN_DESCRIPTION_RE = re.compile(r"\(bordereau #(\d+)\)")


def _slip_label(deposit_id: int) -> str:
    """Value shown in the journal's accounting-reference column for a deposit slip."""
    return f"Bordereau #{deposit_id}"


def _deposit_description(deposit_type: DepositType, deposit_id: int) -> str:
    """Description carried by the bank line of a deposit slip.

    Kept in one place because :data:`_SLIP_IN_DESCRIPTION_RE` reads the slip id back
    out of it: the two must never drift apart.
    """
    kind = "d'espèces" if deposit_type == DepositType.ESPECES else "de chèques"
    return f"Remise {kind} (bordereau #{deposit_id})"


def _slip_label_from_reference(reference: str | None) -> str | None:
    """Recover the slip label from the provisional line's own reference.

    Returns None when the user supplied their own bank reference on the slip: the
    link to the slip then lives in the description alone, and guessing is worse
    than leaving the column empty.
    """
    if not reference:
        return None
    match = _SLIP_REFERENCE_RE.match(reference)
    return _slip_label(int(match.group(1))) if match else None


def _mark_merged_deposit_reconciled(tx: BankTransaction, slip_label: str | None) -> None:
    """A merged deposit line *is* the slip — there is nothing left to reconcile by hand.

    Deposit categories are deliberately absent from the accounting engine's trigger
    map (their entries are generated when the slip is confirmed), so flagging the
    line produces no entry: it only takes it out of the "still to handle" pile.
    """
    tx.reconciled = True
    if slip_label is not None:
        tx.reconciled_with = slip_label


def _within_merge_window(statement_date: date, *slip_dates: date | None) -> bool:
    """True when the statement date sits within the merge window of any given slip date.

    A slip has two dates that can match the bank's: the day it was made up (which
    dates the provisional line) and the day it was confirmed, which is when it was
    actually carried to the bank. A slip made up weeks before being carried in
    matches the statement on the second one only.
    """
    window = timedelta(days=_DEPOSIT_MERGE_WINDOW_DAYS)
    return any(d is not None and abs(statement_date - d) <= window for d in slip_dates)


async def _slip_confirmed_dates(
    db: AsyncSession, txs: Sequence[BankTransaction]
) -> list[tuple[BankTransaction, date | None]]:
    """Pair each provisional deposit line with the confirmation date of its slip.

    None when the slip cannot be traced back from the line, or is gone.
    """
    slip_ids = {tx.id: find_deposit_id_for_transaction(tx) for tx in txs}
    wanted = {i for i in slip_ids.values() if i is not None}
    confirmed: dict[int, date | None] = {}
    if wanted:
        result = await db.execute(
            select(Deposit.id, Deposit.confirmed_date).where(Deposit.id.in_(wanted))
        )
        confirmed = {row[0]: row[1] for row in result.all()}
    return [
        (tx, confirmed.get(slip_id) if (slip_id := slip_ids[tx.id]) is not None else None)
        for tx in txs
    ]


async def absorb_pending_deposit_transaction(
    db: AsyncSession, payload: BankTransactionCreate
) -> BankTransaction | None:
    """Fold a statement row into the provisional transaction created at deposit confirmation.

    Confirming a deposit slip credits the account right away with a ``manual``
    transaction; the statement later brings the very same movement with the
    bank's own reference. Nothing links the two — the import only deduplicates
    on ``reference`` — so both used to be kept and the balance counted twice.

    A candidate matches when the statement date sits within the merge window of
    the slip date or of the slip's confirmation date (see :func:`_within_merge_window`).

    Returns the updated transaction when exactly one provisional candidate
    matches, else None (the caller then inserts the row normally). Ambiguity is
    never resolved by guessing: several candidates means no merge.
    """
    if payload.source in (BankTransactionSource.MANUAL, BankTransactionSource.SYSTEM_OPENING):
        return None

    category = detect_transaction_category(
        amount=payload.amount,
        description=payload.description,
        reference=payload.reference,
    )
    if category not in _DEPOSIT_CATEGORIES:
        return None

    # No date filter in SQL: the window is measured around the slip date *or* the
    # slip's confirmation date, and the latter lives on the deposit, not on the line.
    result = await db.execute(
        select(BankTransaction).where(
            BankTransaction.source == BankTransactionSource.MANUAL,
            BankTransaction.reconciled == False,  # noqa: E712
            BankTransaction.bank_account == payload.bank_account,
            BankTransaction.amount == payload.amount,
            # The exact category, not merely a deposit one: a cheque credit must never
            # be folded into a cash slip's line of the same amount.
            BankTransaction.detected_category == category,
        )
    )
    confirmed_dates = await _slip_confirmed_dates(db, result.scalars().all())
    candidates = [
        tx
        for tx, confirmed_on in confirmed_dates
        if _within_merge_window(payload.date, tx.date, confirmed_on)
    ]
    if len(candidates) != 1:
        if len(candidates) > 1:
            logger.info(
                "Deposit merge skipped: %d provisional candidates for %s on %s",
                len(candidates),
                payload.amount,
                payload.date,
            )
        return None

    tx = candidates[0]
    # Keep Solde's description — it names the deposit slip — but take the bank's
    # date, reference and source so the row becomes the statement's own.
    slip_label = _slip_label_from_reference(tx.reference)
    tx.date = payload.date
    tx.reference = payload.reference
    tx.source = payload.source
    _mark_merged_deposit_reconciled(tx, slip_label)
    await db.flush()
    await recompute_bank_balances(db)
    await db.flush()
    await db.refresh(tx)
    return tx


def _is_statement_source(source: BankTransactionSource) -> bool:
    """True for a row that came from a bank statement rather than from Solde."""
    return source not in (
        BankTransactionSource.MANUAL,
        BankTransactionSource.SYSTEM_OPENING,
    )


async def list_deposit_merge_candidates(db: AsyncSession, *, tx_id: int) -> list[BankTransaction]:
    """Provisional deposit lines the given statement row could be folded into.

    The counterpart of :func:`absorb_pending_deposit_transaction`, for after the
    fact: when the automatic merge did not happen at import time (slip confirmed
    well after the credit, statement imported first), both lines sit in the
    account and the user has to sort it out.  Candidates are ``manual`` deposit
    lines of the same slip type (cheques or cash) on the same account, for the very
    same amount — no date window here, since the user is the one designating the
    match.  They are unreconciled, or provisional slip lines reconciled by hand with
    no payment behind them: the trapped state this repairs.

    Ordered by date proximity, closest first.
    """
    tx = await get_transaction(db, tx_id)
    if tx is None:
        raise LookupError("Transaction not found")
    if not _is_statement_source(tx.source):
        raise ValueError("only a statement row can absorb a provisional deposit line")
    if tx.reconciled:
        raise ValueError("this transaction is already reconciled")
    if tx.detected_category not in _DEPOSIT_CATEGORIES:
        raise ValueError("only a deposit row can be merged with a deposit slip")

    linked_to_payment = select(bank_transaction_payments.c.transaction_id).where(
        bank_transaction_payments.c.transaction_id == BankTransaction.id
    )
    has_own_entries = select(AccountingEntry.id).where(
        AccountingEntry.source_type == EntrySourceType.BANK_TRANSACTION,
        AccountingEntry.source_id == BankTransaction.id,
    )
    result = await db.execute(
        select(BankTransaction).where(
            BankTransaction.id != tx.id,
            BankTransaction.source == BankTransactionSource.MANUAL,
            BankTransaction.bank_account == tx.bank_account,
            BankTransaction.amount == tx.amount,
            # Same slip type only: offering a cash slip to a cheque credit invites
            # the user to attach the statement row to the wrong slip.
            BankTransaction.detected_category == tx.detected_category,
            # A payment link is another kind of reconciliation, never ours to undo.
            BankTransaction.payment_id.is_(None),
            ~linked_to_payment.exists(),
            # Entries generated by a hand reconciliation are undone by
            # unreconcile_transaction (accounting role, closed-year guard), never
            # silently by a merge: such a line is not offered until that is done.
            ~has_own_entries.exists(),
        )
    )
    # A reconciled provisional line is one the user reconciled by hand before that
    # was refused (see is_provisional_deposit_line): it still waits for its statement
    # row, and merging is the only way out of that state.
    candidates = [
        c
        for c in result.scalars().all()
        if not c.reconciled or find_deposit_id_for_transaction(c) is not None
    ]
    candidates.sort(key=lambda c: abs((c.date - tx.date).days))
    return candidates


async def find_waiting_slip_lines(db: AsyncSession, tx: BankTransaction) -> list[BankTransaction]:
    """Provisional slip lines an imported row could be attached to, if it is a deposit.

    Run on a statement row the automatic merge left alone: a non-empty result means
    the deposit now sits twice in the account until the user attaches the row to its
    slip. Empty for anything that is not an unreconciled statement deposit row.
    """
    if (
        not _is_statement_source(tx.source)
        or tx.reconciled
        or tx.detected_category not in _DEPOSIT_CATEGORIES
    ):
        return []
    return await list_deposit_merge_candidates(db, tx_id=tx.id)


async def merge_deposit_transaction(
    db: AsyncSession, *, tx_id: int, provisional_tx_id: int
) -> BankTransaction:
    """Fold a statement row into a provisional deposit line the user designated.

    Same outcome as the automatic merge at import time: the provisional line is
    kept — its description names the slip — and takes the statement's date,
    reference and source; the imported row is then removed.  Returns the
    surviving line.
    """
    candidates = await list_deposit_merge_candidates(db, tx_id=tx_id)
    provisional = next((c for c in candidates if c.id == provisional_tx_id), None)
    if provisional is None:
        raise ValueError("this deposit slip line cannot absorb that statement row")

    tx = await get_transaction(db, tx_id)
    if tx is None:  # pragma: no cover — list_deposit_merge_candidates already checked
        raise LookupError("Transaction not found")

    slip_label = _slip_label_from_reference(provisional.reference)
    provisional.date = tx.date
    provisional.reference = tx.reference
    provisional.source = tx.source
    _mark_merged_deposit_reconciled(provisional, slip_label)
    await db.delete(tx)
    await db.flush()
    await recompute_bank_balances(db)
    await db.flush()
    await db.refresh(provisional)
    return provisional


async def find_probable_duplicate(db: AsyncSession, tx: BankTransaction) -> BankTransaction | None:
    """Return an already-recorded transaction that *tx* probably duplicates.

    Reference-based deduplication (see `add_transaction`) only catches rows the bank
    itself keyed: it is blind to a statement line entered by hand, which carries no
    bank reference. Such a line and its later import are the same movement recorded
    twice, and nothing flags it. This pairs them on account, amount and a short date
    window, restricted to candidates with no reference and a different source — an
    imported row that already had a reference would have been deduplicated upstream.
    """
    result = await db.execute(
        select(BankTransaction)
        .where(
            BankTransaction.id != tx.id,
            BankTransaction.bank_account == tx.bank_account,
            BankTransaction.amount == tx.amount,
            BankTransaction.reference.is_(None),
            BankTransaction.source != tx.source,
            BankTransaction.date >= tx.date - _DUPLICATE_DATE_TOLERANCE,
            BankTransaction.date <= tx.date + _DUPLICATE_DATE_TOLERANCE,
        )
        .order_by(BankTransaction.date.asc(), BankTransaction.id.asc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def add_transaction(
    db: AsyncSession, payload: BankTransactionCreate
) -> BankTransaction | None:
    """Insert a transaction. Returns None (skipped) if the reference already exists."""
    if payload.reference:
        existing = await db.execute(
            select(BankTransaction).where(BankTransaction.reference == payload.reference)
        )
        if existing.scalar_one_or_none() is not None:
            return None
    tx = await create_bank_transaction_record(
        db,
        date=payload.date,
        amount=payload.amount,
        reference=payload.reference,
        description=payload.description,
        source=payload.source,
        bank_account=payload.bank_account,
    )
    await db.flush()
    await db.refresh(tx)
    return tx


async def create_bank_transaction_record(
    db: AsyncSession,
    *,
    date: date,
    amount: Decimal,
    reference: str | None = None,
    description: str = "",
    source: BankTransactionSource = BankTransactionSource.MANUAL,
    bank_account: BankAccountType = BankAccountType.COURANT,
) -> BankTransaction:
    """Create a bank transaction without committing, then recompute balances."""
    tx = BankTransaction(
        date=date,
        amount=amount,
        reference=reference,
        description=description,
        balance_after=Decimal("0"),
        source=source,
        bank_account=bank_account,
        detected_category=(
            BankTransactionCategory.UNCATEGORIZED
            if source == BankTransactionSource.SYSTEM_OPENING
            else detect_transaction_category(
                amount=amount,
                description=description,
                reference=reference,
            )
        ),
    )
    db.add(tx)
    await db.flush()
    await recompute_bank_balances(db)
    return tx


async def get_transaction(db: AsyncSession, tx_id: int) -> BankTransaction | None:
    result = await db.execute(select(BankTransaction).where(BankTransaction.id == tx_id))
    return result.scalar_one_or_none()


async def list_transactions(
    db: AsyncSession,
    *,
    from_date: date | None = None,
    to_date: date | None = None,
    unreconciled_only: bool = False,
    bank_account: BankAccountType | None = None,
    skip: int = 0,
    limit: int = 100,
) -> list[BankTransaction]:
    query = select(BankTransaction)
    if from_date is not None:
        query = query.where(BankTransaction.date >= from_date)
    if to_date is not None:
        query = query.where(BankTransaction.date <= to_date)
    if unreconciled_only:
        query = query.where(BankTransaction.reconciled == False)  # noqa: E712
    if bank_account is not None:
        query = query.where(BankTransaction.bank_account == bank_account)
    query = query.order_by(BankTransaction.date.desc(), BankTransaction.id.desc())
    query = query.offset(skip)
    query = query.limit(limit)
    result = await db.execute(query)
    return list(result.scalars().all())


async def count_transactions(
    db: AsyncSession,
    *,
    from_date: date | None = None,
    to_date: date | None = None,
    unreconciled_only: bool = False,
    bank_account: BankAccountType | None = None,
) -> int:
    """Count bank transactions matching filters (no limit)."""
    query = select(func.count()).select_from(BankTransaction)
    if from_date is not None:
        query = query.where(BankTransaction.date >= from_date)
    if to_date is not None:
        query = query.where(BankTransaction.date <= to_date)
    if unreconciled_only:
        query = query.where(BankTransaction.reconciled == False)  # noqa: E712
    if bank_account is not None:
        query = query.where(BankTransaction.bank_account == bank_account)
    result = await db.execute(query)
    return result.scalar_one()


async def get_monthly_funds_series(
    db: AsyncSession,
    *,
    months: int = 6,
) -> list[dict[str, Decimal | str]]:
    if await recompute_bank_balances(db):
        await db.flush()

    result = await db.execute(
        select(BankTransaction.date, BankTransaction.balance_after)
        .where(BankTransaction.bank_account == BankAccountType.COURANT)
        .order_by(BankTransaction.date.asc(), BankTransaction.id.asc())
    )
    current_account_points = [
        (point_date, Decimal(str(balance_after))) for point_date, balance_after in result.all()
    ]

    windows = _month_windows(months)
    max_period_end = windows[-1][1] if windows else date.today()

    accounting_result = await db.execute(
        select(
            AccountingEntry.date,
            AccountingEntry.account_number,
            AccountingEntry.label,
            AccountingEntry.debit,
            AccountingEntry.credit,
        )
        .where(
            AccountingEntry.account_number.in_([_CURRENT_ACCOUNT_NUMBER, _SAVINGS_ACCOUNT_NUMBER]),
            AccountingEntry.date <= max_period_end,
        )
        .order_by(AccountingEntry.date.asc(), AccountingEntry.id.asc())
    )
    accounting_points = [
        (
            point_date,
            account_number,
            label,
            Decimal(str(debit)) - Decimal(str(credit)),
        )
        for point_date, account_number, label, debit, credit in accounting_result.all()
    ]

    rows: list[dict[str, Decimal | str]] = []
    transaction_current_balance = Decimal("0")
    accounting_balances = {
        _CURRENT_ACCOUNT_NUMBER: Decimal("0"),
        _SAVINGS_ACCOUNT_NUMBER: Decimal("0"),
    }
    current_point_index = 0
    accounting_point_index = 0
    for month_label, period_end in windows:
        while (
            current_point_index < len(current_account_points)
            and current_account_points[current_point_index][0] <= period_end
        ):
            transaction_current_balance = current_account_points[current_point_index][1]
            current_point_index += 1
        while (
            accounting_point_index < len(accounting_points)
            and accounting_points[accounting_point_index][0] <= period_end
        ):
            _, account_number, label, amount_delta = accounting_points[accounting_point_index]
            if _is_fiscal_year_opening_label(label):
                accounting_balances[account_number] = amount_delta
            else:
                accounting_balances[account_number] += amount_delta
            accounting_point_index += 1
        accounting_current_balance = accounting_balances[_CURRENT_ACCOUNT_NUMBER]
        savings_account_balance = accounting_balances[_SAVINGS_ACCOUNT_NUMBER]
        current_account_balance = (
            transaction_current_balance if current_point_index > 0 else accounting_current_balance
        )
        total_balance = current_account_balance + savings_account_balance
        rows.append(
            {
                "month": month_label,
                "current_account": current_account_balance,
                "savings_account": savings_account_balance,
                "total": total_balance,
                "balance": total_balance,
            }
        )
    return rows


async def update_transaction(
    db: AsyncSession, tx: BankTransaction, payload: BankTransactionUpdate
) -> BankTransaction:
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(tx, field, value)
    await db.flush()
    await recompute_bank_balances(db)
    await db.flush()
    await db.refresh(tx)
    return tx


class UnreconcileError(ValueError):
    """Raised when a reconciliation cannot be undone, carrying a machine-readable code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


#: Refusal codes for :func:`unreconcile_transaction`, mapped to their API message.
UNRECONCILE_REFUSAL_MESSAGES: dict[str, str] = {
    "NOT_RECONCILED": "transaction is not reconciled",
    "RECONCILED_VIA_PAYMENT": (
        "reconciliation is held by a cheque or cash payment and cannot be undone from the bank line"
    ),
    "RECONCILED_VIA_DEPOSIT": (
        "reconciliation is held by a deposit slip — act on the slip instead"
    ),
    "FISCAL_YEAR_CLOSED": (
        "transaction or its payment belongs to a closed fiscal year and cannot be unreconciled"
    ),
}


def find_deposit_id_for_transaction(tx: BankTransaction) -> int | None:
    """Return the id of the deposit slip a transaction belongs to, if any.

    Nothing links a bank line to a slip in the schema, so the three marks a deposit
    path leaves behind are read back, in order of reliability: the slip's own
    reference on a line Solde created, the accounting-reference label, and finally
    the description — the only one that survives a merge, where the line takes the
    statement's reference and ``reconciled_with`` may never have been set.
    """
    for value, pattern in (
        (tx.reference, _SLIP_REFERENCE_RE),
        (tx.reconciled_with, _SLIP_LABEL_RE),
        (tx.description, _SLIP_IN_DESCRIPTION_RE),
    ):
        match = pattern.search(value) if value else None
        if match:
            return int(match.group(1))
    return None


def is_provisional_deposit_line(tx: BankTransaction) -> bool:
    """True for the bank line a confirmed slip created, still waiting for its statement row.

    Such a line is a placeholder: it is reconciled by merging it with the statement
    row (import or "Rattacher à un bordereau enregistré"), never on its own — that
    would leave the statement row unmatched and count the deposit twice.
    """
    return (
        tx.source == BankTransactionSource.MANUAL
        and find_deposit_id_for_transaction(tx) is not None
    )


def is_category_locked(tx: BankTransaction, payment_ids: Sequence[int]) -> bool:
    """Tell whether the category of *tx* can no longer be edited.

    Only a direct reconciliation (:func:`reconcile_transactions_bulk`) turns the
    category into accounting entries, so only there would editing it leave the
    journal stale. A line held by a payment or a deposit slip gets its entries from
    the payment or the slip: its category is a label, free to fix.
    """
    if not tx.reconciled:
        return False
    if tx.payment_id is not None or payment_ids:
        return False
    return find_deposit_id_for_transaction(tx) is None


async def _load_line_payments(
    db: AsyncSession, tx: BankTransaction
) -> list[tuple[Payment, Invoice]]:
    """Return the payments holding *tx* (current or legacy link), each with its invoice."""
    payment_ids = await get_transaction_payment_ids(db, tx.id)
    rows = await db.execute(
        select(Payment, Invoice)
        .join(Invoice, Invoice.id == Payment.invoice_id)
        .where(Payment.id.in_(payment_ids))
        .order_by(Payment.id)
    )
    return [(payment, invoice) for payment, invoice in rows.all()]


async def _find_unreconcile_refusal(
    db: AsyncSession, tx: BankTransaction, payments: Sequence[Payment]
) -> str | None:
    """Return the refusal code blocking an unreconciliation, or None if it is allowed."""
    if not tx.reconciled:
        return "NOT_RECONCILED"
    # Only transfers are born from, or linked to, a bank line. A cheque or cash held
    # by an old link also lives in a slip or in the till, which this would not undo.
    if any(payment.method != PaymentMethod.VIREMENT for payment in payments):
        return "RECONCILED_VIA_PAYMENT"
    # A provisional line still ``manual`` was never reconciled by its slip — the slip
    # leaves it open, only a merge or the button closes it — so the button's work can
    # be undone like any other. A line held by payments is no slip, whatever its label.
    if (
        not payments
        and find_deposit_id_for_transaction(tx) is not None
        and not is_provisional_deposit_line(tx)
    ):
        return "RECONCILED_VIA_DEPOSIT"
    for day in {tx.date, *(payment.date for payment in payments)}:
        fiscal_year = await find_fiscal_year_for_date(db, day)
        if fiscal_year is not None and fiscal_year.status == FiscalYearStatus.CLOSED:
            return "FISCAL_YEAR_CLOSED"
    return None


async def _count_entries(
    db: AsyncSession, source_type: EntrySourceType, source_ids: Collection[int]
) -> int:
    result = await db.execute(
        select(func.count())
        .select_from(AccountingEntry)
        .where(AccountingEntry.source_type == source_type)
        .where(AccountingEntry.source_id.in_(source_ids))
    )
    return int(result.scalar_one())


async def preview_unreconcile(db: AsyncSession, tx: BankTransaction) -> BankUnreconcilePreview:
    """Describe what undoing the reconciliation of *tx* would do, or why it is refused.

    A client transfer created from the line exists only because of it: it is deleted.
    One an applied Excel import created is only detached, or that import could no
    longer be undone. A supplier transfer is always detached: it may have been entered
    before the statement arrived, and nothing tells the two origins apart afterwards.
    """
    held = await _load_line_payments(db, tx)
    refusal = await _find_unreconcile_refusal(db, tx, [payment for payment, _ in held])
    if refusal is not None:
        return BankUnreconcilePreview(
            transaction_id=tx.id, can_unreconcile=False, reason_code=refusal
        )

    effects: list[UnreconcilePaymentEffect] = []
    for payment, invoice in held:
        detached = invoice.type != InvoiceType.CLIENT or await payment_service.is_imported_payment(
            db, payment.id
        )
        effects.append(
            UnreconcilePaymentEffect(
                payment_id=payment.id,
                invoice_number=invoice.number,
                invoice_type=InvoiceType(invoice.type),
                amount=payment.amount,
                effect="detached" if detached else "deleted",
            )
        )
    if held:
        deleted_ids = [effect.payment_id for effect in effects if effect.effect == "deleted"]
        entry_count = await _count_entries(db, EntrySourceType.PAYMENT, deleted_ids)
    else:
        entry_count = await _count_entries(db, EntrySourceType.BANK_TRANSACTION, [tx.id])
    return BankUnreconcilePreview(
        transaction_id=tx.id,
        can_unreconcile=True,
        payments=effects,
        entries_deleted=entry_count,
    )


async def unreconcile_transaction(db: AsyncSession, tx: BankTransaction) -> BankUnreconcilePreview:
    """Undo the reconciliation of *tx* as a whole, and return what was done.

    A direct reconciliation (:func:`reconcile_transactions_bulk`) loses the entries it
    generated — often none: a `no_entry` transaction generates none, and neither does
    a category absent from the engine's trigger map. A line held by transfers releases
    all of them, each deleted or detached as :func:`preview_unreconcile` says. A line
    held by a deposit slip is refused: the slip is what has to be acted on.
    """
    from backend.services import accounting_engine  # noqa: PLC0415

    outcome = await preview_unreconcile(db, tx)
    if outcome.reason_code is not None:
        raise UnreconcileError(
            outcome.reason_code, UNRECONCILE_REFUSAL_MESSAGES[outcome.reason_code]
        )

    held = await _load_line_payments(db, tx)
    tx.reconciled = False
    tx.reconciled_with = None
    tx.payment_id = None
    await db.execute(
        delete(bank_transaction_payments).where(bank_transaction_payments.c.transaction_id == tx.id)
    )
    await db.flush()

    if held:
        effect_by_payment = {effect.payment_id: effect.effect for effect in outcome.payments}
        for payment, _invoice in held:
            if effect_by_payment[payment.id] == "deleted":
                await payment_service.delete_payment_and_entries(db, payment)
            else:
                await payment_service.restore_unlinked_state(db, payment)
    else:
        await accounting_engine.delete_entries_for_source(
            db, EntrySourceType.BANK_TRANSACTION, tx.id
        )
    await db.flush()
    await db.refresh(tx)
    return outcome


async def delete_transaction(db: AsyncSession, tx: BankTransaction) -> None:
    """Delete a manual or directly-imported transaction and recompute balances.

    Raises ValueError if the transaction comes from an Excel import or is reconciled.
    """
    if tx.source not in DELETABLE_SOURCES:
        raise ValueError("Excel-imported transactions cannot be deleted")
    if tx.reconciled:
        raise ValueError("Reconciled transactions cannot be deleted")
    await db.delete(tx)
    await db.flush()
    await recompute_bank_balances(db)
    await db.flush()


async def list_unreconciled_transaction_ids(db: AsyncSession, ids: list[int]) -> list[int]:
    """Return, in date order, the ids among *ids* that are not reconciled yet."""
    result = await db.execute(
        select(BankTransaction.id)
        .where(BankTransaction.id.in_(ids))
        .where(BankTransaction.reconciled.is_(False))
        .order_by(BankTransaction.date, BankTransaction.id)
    )
    return list(result.scalars())


class ReconcileError(ValueError):
    """Raised when a transaction cannot be reconciled directly, with a machine-readable code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


#: Refusal code of a direct reconciliation of a provisional deposit line.
PROVISIONAL_DEPOSIT_LINE = "PROVISIONAL_DEPOSIT_LINE"


def ensure_reconcilable(tx: BankTransaction) -> None:
    """Refuse a direct reconciliation of a provisional deposit line.

    See :func:`is_provisional_deposit_line`: its reconciliation is the merge with the
    statement row.
    """
    if is_provisional_deposit_line(tx):
        raise ReconcileError(
            PROVISIONAL_DEPOSIT_LINE,
            "a provisional deposit line is reconciled by merging it with its statement row",
        )


async def reconcile_transactions_bulk(
    db: AsyncSession,
    *,
    ids: list[int],
) -> int:
    """Mark a batch of transactions as reconciled and generate accounting entries.

    Returns the count of updated rows. The whole batch is refused, before any change,
    when it holds a provisional deposit line (:func:`ensure_reconcilable`).
    """
    from backend.services import accounting_engine  # noqa: PLC0415

    result = await db.execute(
        select(BankTransaction)
        .where(BankTransaction.id.in_(ids))
        .where(BankTransaction.reconciled.is_(False))
    )
    txs = result.scalars().all()
    for tx in txs:
        ensure_reconcilable(tx)

    for tx in txs:
        tx.reconciled = True
        await accounting_engine.generate_entries_for_bank_transaction(db, tx)

    await db.flush()
    return len(txs)


async def create_client_payment_from_transaction(
    db: AsyncSession,
    *,
    tx_id: int,
    invoice_id: int,
) -> BankTransaction:
    """Create a client virement from a positive bank transaction and reconcile it."""
    tx = await get_transaction(db, tx_id)
    if tx is None:
        raise LookupError("Transaction not found")
    _require_transaction_direction(tx, positive=True, purpose="create client payments")
    await _require_unreconciled_transaction(db, tx)

    payment = await payment_service.create_bank_reconciled_client_payment(
        db,
        invoice_id=invoice_id,
        amount=tx.amount,
        payment_date=tx.date,
        reference=tx.description or None,
        notes=tx.description or None,
    )

    await _store_transaction_payment_links(db, tx=tx, payments=[payment])
    await db.flush()
    await db.flush()
    await db.refresh(tx)
    return tx


async def create_client_payments_from_transaction(
    db: AsyncSession,
    *,
    tx_id: int,
    payload: BankTransactionClientPaymentsCreate,
) -> BankTransaction:
    """Create multiple client virements from a single positive bank transaction."""
    tx = await get_transaction(db, tx_id)
    if tx is None:
        raise LookupError("Transaction not found")
    _require_transaction_direction(tx, positive=True, purpose="create client payments")
    await _require_unreconciled_transaction(db, tx)

    expected_amount = tx.amount
    allocated_amount = sum(
        (allocation.amount for allocation in payload.allocations),
        start=Decimal("0"),
    )
    if allocated_amount != expected_amount:
        raise ValueError("allocated amount must match bank transaction amount")

    payments: list[_Reconcilable] = []
    for allocation in payload.allocations:
        payment = await payment_service.create_bank_reconciled_client_payment(
            db,
            invoice_id=allocation.invoice_id,
            amount=allocation.amount,
            payment_date=tx.date,
            reference=tx.description or None,
            notes=tx.description or None,
            flush_and_refresh=False,
        )
        payments.append(payment)

    await _store_transaction_payment_links(db, tx=tx, payments=payments)
    await db.flush()
    await db.flush()
    await db.refresh(tx)
    return tx


async def create_supplier_payment_from_transaction(
    db: AsyncSession,
    *,
    tx_id: int,
    invoice_id: int,
) -> BankTransaction:
    """Create a supplier virement from a negative bank transaction and reconcile it."""
    tx = await get_transaction(db, tx_id)
    if tx is None:
        raise LookupError("Transaction not found")
    _require_transaction_direction(tx, positive=False, purpose="create supplier payments")
    await _require_unreconciled_transaction(db, tx)

    payment = await payment_service.create_bank_reconciled_supplier_payment(
        db,
        invoice_id=invoice_id,
        amount=abs(tx.amount),
        payment_date=tx.date,
        reference=tx.description or None,
        notes=tx.description or None,
    )

    await _store_transaction_payment_links(db, tx=tx, payments=[payment])
    await db.flush()
    await db.flush()
    await db.refresh(tx)
    return tx


async def link_client_payment_to_transaction(
    db: AsyncSession,
    *,
    tx_id: int,
    payment_id: int,
) -> BankTransaction:
    """Link a positive bank transaction to an existing client virement payment."""
    tx = await get_transaction(db, tx_id)
    if tx is None:
        raise LookupError("Transaction not found")
    _require_transaction_direction(
        tx,
        positive=True,
        purpose="link existing client payments",
    )
    await _require_unreconciled_transaction(db, tx)

    payment = await _require_linkable_payment(
        db,
        payment_id=payment_id,
        invoice_type=InvoiceType.CLIENT,
    )
    return await _finalize_payment_link(
        db,
        tx=tx,
        payment=payment,
        expected_amount=tx.amount,
    )


async def link_client_payments_to_transaction(
    db: AsyncSession,
    *,
    tx_id: int,
    payment_ids: list[int],
) -> BankTransaction:
    """Link a positive bank transaction to multiple existing client virement payments."""
    tx = await get_transaction(db, tx_id)
    if tx is None:
        raise LookupError("Transaction not found")
    _require_transaction_direction(
        tx,
        positive=True,
        purpose="link existing client payments",
    )
    await _require_unreconciled_transaction(db, tx)

    payments: list[Payment] = []
    for payment_id in payment_ids:
        payment = await _require_linkable_payment(
            db,
            payment_id=payment_id,
            invoice_type=InvoiceType.CLIENT,
        )
        payments.append(payment)

    return await _finalize_payment_links(
        db,
        tx=tx,
        payments=payments,
        expected_amount=tx.amount,
        error_message="linked payments total must match bank transaction amount",
    )


async def link_supplier_payment_to_transaction(
    db: AsyncSession,
    *,
    tx_id: int,
    payment_id: int,
) -> BankTransaction:
    """Link a negative bank transaction to an existing supplier virement payment."""
    tx = await get_transaction(db, tx_id)
    if tx is None:
        raise LookupError("Transaction not found")
    _require_transaction_direction(
        tx,
        positive=False,
        purpose="link existing supplier payments",
    )
    await _require_unreconciled_transaction(db, tx)

    payment = await _require_linkable_payment(
        db,
        payment_id=payment_id,
        invoice_type=InvoiceType.FOURNISSEUR,
    )
    return await _finalize_payment_link(
        db,
        tx=tx,
        payment=payment,
        expected_amount=abs(tx.amount),
    )


async def get_bank_balance(db: AsyncSession) -> dict[str, Decimal]:
    courant = await _current_bank_balance(db)
    epargne = await _savings_bank_balance(db)
    return {"balance": courant, "balance_courant": courant, "balance_epargne": epargne}


# ---------------------------------------------------------------------------
# Deposit slips
# ---------------------------------------------------------------------------


#: Refusal code of a deposit selection that takes only part of a cheque.
DEPOSIT_PARTIAL_CHEQUE = "DEPOSIT_PARTIAL_CHEQUE"
#: Refusal code of a deposit selection holding a payment that is not a client payment.
DEPOSIT_NOT_CLIENT_CHEQUE = "DEPOSIT_NOT_CLIENT_CHEQUE"


class DepositSelectionError(ValueError):
    """Raised when a cheques deposit selection is refused, carrying a machine-readable code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


async def _ensure_client_payments(db: AsyncSession, payment_ids: Collection[int]) -> None:
    """Refuse a selection holding a payment that does not settle a client invoice.

    A deposit slip takes received cheques to the bank; a cheque paid to a supplier
    has no place on it.
    """
    result = await db.execute(
        select(Payment.id)
        .join(Invoice, Invoice.id == Payment.invoice_id)
        .where(Payment.id.in_(payment_ids), Invoice.type != InvoiceType.CLIENT)
    )
    foreign = sorted(int(pid) for pid in result.scalars().all())
    if foreign:
        raise DepositSelectionError(
            DEPOSIT_NOT_CLIENT_CHEQUE,
            f"only client cheques go on a deposit slip: payments {foreign} are not",
        )


async def _ensure_whole_cheques(
    db: AsyncSession,
    selected_ids: Collection[int],
    selected_payments: Sequence[Payment],
    *,
    deposit_id: int | None = None,
) -> None:
    """Refuse a selection that takes only some payments of one cheque.

    A cheque settling several invoices is several payments sharing its number (see
    :mod:`backend.services.cheque_grouping`); it goes to the bank whole.  The
    payments that must come along are its cheque payments still free, plus those
    already on the slip being edited.  A sibling deposited or on another slip
    (older data) is out of reach and does not block.
    """
    numbers = {(p.cheque_number or "").strip() for p in selected_payments} - {""}
    if not numbers:
        return
    reachable: ColumnElement[bool] = Payment.deposited.is_(False) & Payment.in_deposit.is_(False)
    if deposit_id is not None:
        reachable = or_(
            reachable,
            Payment.id.in_(
                select(deposit_payments.c.payment_id).where(
                    deposit_payments.c.deposit_id == deposit_id
                )
            ),
        )
    result = await db.execute(
        select(Payment.id, Payment.cheque_number).where(
            Payment.method == PaymentMethod.CHEQUE,
            func.trim(Payment.cheque_number).in_(numbers),
            reachable,
        )
    )
    available = [(int(pid), number) for pid, number in result.all()]
    split = cheque_grouping.find_partial_cheques(selected_ids, available)
    if split:
        raise DepositSelectionError(
            DEPOSIT_PARTIAL_CHEQUE,
            "a cheque is deposited whole: select every payment of cheque(s) " + ", ".join(split),
        )


async def create_deposit(db: AsyncSession, payload: DepositCreate) -> Deposit:
    """Create a deposit slip.

    Cheques deposit: payment_ids must be provided; amounts are summed from those
    payments, which are marked as ``in_deposit=True`` (en transit — assigned to
    a slip but not yet confirmed at the bank).  ``deposited`` is only set to
    ``True`` at confirmation time.  Accounting entries are generated on
    *confirmation* (when the slip is physically taken to the bank).

    Especes deposit: total_amount is provided directly (the cash was already
    counted from the till).  No payment links, no CashEntry, no accounting
    entries at this stage — all that happens on *confirmation*.
    """
    if payload.type == DepositType.CHEQUES:
        if not payload.payment_ids:
            raise ValueError("at least one payment_id is required for a cheques deposit")

        result = await db.execute(select(Payment).where(Payment.id.in_(payload.payment_ids)))
        payments = list(result.scalars().all())
        if len(payments) != len(payload.payment_ids):
            raise ValueError("one or more payment_ids not found")

        invalid_payment = next(
            (p for p in payments if p.method != PaymentMethod.CHEQUE),
            None,
        )
        if invalid_payment is not None:
            raise ValueError("all payments in a cheques deposit must be cheque payments")
        await _ensure_client_payments(db, payload.payment_ids)

        already_busy = [p for p in payments if p.deposited or p.in_deposit]
        if already_busy:
            ids = [p.id for p in already_busy]
            raise ValueError(
                f"payments {ids} are already deposited or assigned to another deposit slip"
            )

        await _ensure_whole_cheques(db, payload.payment_ids, payments)

        total_amount = sum((p.amount for p in payments), Decimal("0"))

        deposit = Deposit(
            date=payload.date,
            type=payload.type,
            total_amount=total_amount,
            bank_reference=payload.bank_reference,
            notes=payload.notes,
            denomination_details=None,
        )
        db.add(deposit)
        await db.flush()

        await db.execute(
            insert(deposit_payments),
            [{"deposit_id": deposit.id, "payment_id": pid} for pid in payload.payment_ids],
        )

        # Mark cheques as "en transit" — assigned to a slip, not yet confirmed
        for p in payments:
            p.in_deposit = True
            p.deposit_date = payload.date

    else:
        # DepositType.ESPECES
        if payload.total_amount is None or payload.total_amount <= Decimal("0"):
            raise ValueError("total_amount must be a positive amount for an especes deposit")
        if payload.payment_ids:
            raise ValueError("payment_ids must be empty for an especes deposit")

        deposit = Deposit(
            date=payload.date,
            type=payload.type,
            total_amount=payload.total_amount,
            bank_reference=payload.bank_reference,
            notes=payload.notes,
            denomination_details=payload.denomination_details,
        )
        db.add(deposit)
        await db.flush()

    await db.flush()
    await db.refresh(deposit)
    return deposit


async def update_deposit(db: AsyncSession, deposit_id: int, payload: DepositUpdate) -> Deposit:
    """Update an unconfirmed deposit slip (modify payment selection or amount).

    Cheques deposit: ``payment_ids`` replaces the current selection.  The set
    must remain non-empty and all entries must be cheque payments that are not
    already assigned to another slip.
    Especes deposit: ``total_amount`` and/or ``denomination_details`` can be
    updated independently.
    """
    deposit = await get_deposit(db, deposit_id)
    if deposit is None:
        raise LookupError("Deposit not found")
    if deposit.confirmed:
        raise ValueError("Cannot update a confirmed deposit")

    if deposit.type == DepositType.CHEQUES:
        if payload.payment_ids is not None:
            new_ids = payload.payment_ids
            if not new_ids:
                raise ValueError("A cheques deposit must include at least one payment")

            current_pids = await get_deposit_payment_ids(db, deposit_id)
            current_set = set(current_pids)
            new_set = set(new_ids)

            # Validate new payments
            if new_set:
                result = await db.execute(select(Payment).where(Payment.id.in_(new_set)))
                new_payments = list(result.scalars().all())
                if len(new_payments) != len(new_set):
                    raise ValueError("one or more payment_ids not found")
                invalid = next((p for p in new_payments if p.method != PaymentMethod.CHEQUE), None)
                if invalid:
                    raise ValueError("all payments in a cheques deposit must be cheque payments")
                await _ensure_client_payments(db, new_set)
                # Check that payments not already in THIS deposit aren't busy elsewhere
                busy = [
                    p
                    for p in new_payments
                    if p.id not in current_set and (p.deposited or p.in_deposit)
                ]
                if busy:
                    raise ValueError(
                        f"payments {[p.id for p in busy]} are already assigned to another deposit"
                    )
                await _ensure_whole_cheques(db, new_set, new_payments, deposit_id=deposit_id)

            # Remove payments no longer selected
            to_remove = current_set - new_set
            if to_remove:
                await db.execute(
                    delete(deposit_payments).where(
                        deposit_payments.c.deposit_id == deposit_id,
                        deposit_payments.c.payment_id.in_(to_remove),
                    )
                )
                rm_result = await db.execute(select(Payment).where(Payment.id.in_(to_remove)))
                for p in rm_result.scalars().all():
                    p.in_deposit = False
                    p.deposit_date = None
                await db.flush()

            # Add newly selected payments
            to_add = new_set - current_set
            if to_add:
                add_result = await db.execute(select(Payment).where(Payment.id.in_(to_add)))
                for p in add_result.scalars().all():
                    p.in_deposit = True
                    p.deposit_date = deposit.date
                await db.execute(
                    insert(deposit_payments),
                    [{"deposit_id": deposit_id, "payment_id": pid} for pid in to_add],
                )
                await db.flush()

            # Recompute total_amount from the final set
            all_pids = new_set
            if all_pids:
                total_result = await db.execute(select(Payment).where(Payment.id.in_(all_pids)))
                deposit.total_amount = sum(
                    (p.amount for p in total_result.scalars().all()), Decimal("0")
                )

    else:
        # DepositType.ESPECES
        if payload.denomination_details is not None:
            deposit.denomination_details = payload.denomination_details
            # Recompute total from denominations; ignore any client-supplied total_amount
            try:
                lines = json.loads(payload.denomination_details)
                deposit.total_amount = sum(
                    (
                        Decimal(str(line["value"])) * int(line["count"])
                        for line in lines
                        if line.get("count", 0)
                    ),
                    Decimal("0"),
                )
            except Exception as exc:
                raise ValueError("invalid denomination_details format") from exc
        elif payload.total_amount is not None:
            if payload.total_amount <= Decimal("0"):
                raise ValueError("total_amount must be a positive amount")
            deposit.total_amount = payload.total_amount

    await db.flush()
    await db.refresh(deposit)
    return deposit


async def delete_deposit(db: AsyncSession, deposit_id: int) -> None:
    """Cancel and delete an unconfirmed deposit slip.

    For cheques deposits, all linked payments are freed (``in_deposit`` reset
    to ``False``) so they can be included in a new slip.
    """
    deposit = await get_deposit(db, deposit_id)
    if deposit is None:
        raise LookupError("Deposit not found")
    if deposit.confirmed:
        raise ValueError("Cannot cancel a confirmed deposit")

    if deposit.type == DepositType.CHEQUES:
        pids = await get_deposit_payment_ids(db, deposit_id)
        if pids:
            result = await db.execute(select(Payment).where(Payment.id.in_(pids)))
            for p in result.scalars().all():
                p.in_deposit = False
                p.deposit_date = None
            await db.flush()

    # Always clean up the association rows (prevents FK constraint errors)
    await db.execute(delete(deposit_payments).where(deposit_payments.c.deposit_id == deposit_id))
    await db.flush()
    await db.delete(deposit)
    await db.flush()


async def get_transaction_payment_ids(db: AsyncSession, tx_id: int) -> list[int]:
    return (await get_transaction_payment_ids_map(db, [tx_id])).get(tx_id, [])


async def get_transaction_payment_ids_map(
    db: AsyncSession,
    tx_ids: list[int],
) -> dict[int, list[int]]:
    if not tx_ids:
        return {}

    payment_ids_by_tx_id: dict[int, list[int]] = {tx_id: [] for tx_id in tx_ids}

    association_result = await db.execute(
        select(
            bank_transaction_payments.c.transaction_id,
            bank_transaction_payments.c.payment_id,
        )
        .where(bank_transaction_payments.c.transaction_id.in_(tx_ids))
        .order_by(
            bank_transaction_payments.c.transaction_id.asc(),
            bank_transaction_payments.c.payment_id.asc(),
        )
    )
    for transaction_id, payment_id in association_result.all():
        payment_ids_by_tx_id[transaction_id].append(payment_id)

    legacy_result = await db.execute(
        select(BankTransaction.id, BankTransaction.payment_id).where(
            BankTransaction.id.in_(tx_ids),
            BankTransaction.payment_id.is_not(None),
        )
    )
    for transaction_id, payment_id in legacy_result.all():
        if payment_id is not None and not payment_ids_by_tx_id[transaction_id]:
            payment_ids_by_tx_id[transaction_id] = [payment_id]

    return payment_ids_by_tx_id


async def get_deposit(db: AsyncSession, deposit_id: int) -> Deposit | None:
    result = await db.execute(select(Deposit).where(Deposit.id == deposit_id))
    return result.scalar_one_or_none()


async def list_deposits(
    db: AsyncSession,
    *,
    from_date: date | None = None,
    to_date: date | None = None,
    confirmed: bool | None = None,
    skip: int = 0,
    limit: int = 100,
) -> list[Deposit]:
    query = select(Deposit)
    if from_date is not None:
        query = query.where(Deposit.date >= from_date)
    if to_date is not None:
        query = query.where(Deposit.date <= to_date)
    if confirmed is not None:
        query = query.where(Deposit.confirmed == confirmed)
    query = query.order_by(Deposit.date.desc(), Deposit.id.desc()).offset(skip)
    query = query.limit(limit)
    result = await db.execute(query)
    return list(result.scalars().all())


async def count_deposits(
    db: AsyncSession,
    *,
    from_date: date | None = None,
    to_date: date | None = None,
    confirmed: bool | None = None,
) -> int:
    """Count deposits matching filters (no limit)."""
    query = select(func.count()).select_from(Deposit)
    if from_date is not None:
        query = query.where(Deposit.date >= from_date)
    if to_date is not None:
        query = query.where(Deposit.date <= to_date)
    if confirmed is not None:
        query = query.where(Deposit.confirmed == confirmed)
    result = await db.execute(query)
    return result.scalar_one()


async def get_deposit_payment_ids(db: AsyncSession, deposit_id: int) -> list[int]:
    result = await db.execute(
        select(deposit_payments.c.payment_id).where(deposit_payments.c.deposit_id == deposit_id)
    )
    return [row[0] for row in result.all()]


async def count_deposit_cheques(db: AsyncSession, deposit_id: int) -> int:
    """Return the number of distinct cheques on a slip (see :mod:`cheque_grouping`)."""
    result = await db.execute(
        select(Payment.id, Payment.cheque_number)
        .join(deposit_payments, deposit_payments.c.payment_id == Payment.id)
        .where(deposit_payments.c.deposit_id == deposit_id)
    )
    return cheque_grouping.count_cheques((int(pid), number) for pid, number in result.all())


async def get_deposit_id_for_payment(db: AsyncSession, payment_id: int) -> int | None:
    """Return the deposit slip a payment belongs to, or None if it is unassigned."""
    result = await db.execute(
        select(deposit_payments.c.deposit_id).where(deposit_payments.c.payment_id == payment_id)
    )
    row = result.first()
    return None if row is None else int(row[0])


async def _adopt_statement_row_for_deposit(
    db: AsyncSession,
    *,
    deposit: Deposit,
    category: BankTransactionCategory,
    description: str,
    reference: str,
) -> BankTransaction | None:
    """Reuse the statement row that already carries this deposit, if it is there.

    The mirror image of :func:`absorb_pending_deposit_transaction`: that one runs
    when the slip is confirmed *before* the statement arrives.  When the statement
    was imported first — the common case for a slip confirmed a few days late —
    creating a provisional line would credit the account a second time, leaving
    the user to merge the two by hand.

    Returns the adopted row, or None when there is no single obvious match (the
    caller then creates the provisional line as before).  Ambiguity is never
    resolved by guessing: several candidates means no adoption.
    """
    result = await db.execute(
        select(BankTransaction).where(
            BankTransaction.source.not_in(
                (BankTransactionSource.MANUAL, BankTransactionSource.SYSTEM_OPENING)
            ),
            BankTransaction.reconciled == False,  # noqa: E712
            BankTransaction.bank_account == BankAccountType.COURANT,
            BankTransaction.amount == deposit.total_amount,
            # The exact category, not merely a deposit one: a cash deposit must never
            # be adopted by a cheque slip of the same amount.
            BankTransaction.detected_category == category,
        )
    )
    # Same two dates as the import-side merge: the slip's own, and the day it is
    # confirmed — a slip made up weeks ago is carried to the bank around now.
    candidates = [
        tx
        for tx in result.scalars().all()
        if _within_merge_window(tx.date, deposit.date, deposit.confirmed_date)
    ]
    if len(candidates) != 1:
        if len(candidates) > 1:
            logger.info(
                "Deposit adoption skipped: %d statement candidates for %s on %s",
                len(candidates),
                deposit.total_amount,
                deposit.date,
            )
        return None

    tx = candidates[0]
    # Solde's own wording names the slip, where "REM CHQ REF05001A05" says nothing.
    # The bank's date, reference and source are left untouched: this row *is* the
    # statement's.
    tx.description = description
    _mark_merged_deposit_reconciled(tx, _slip_label_from_reference(reference))
    await db.flush()
    return tx


async def confirm_deposit(db: AsyncSession, deposit_id: int) -> Deposit:
    """Confirm a deposit (physically taken to the bank).

    At confirmation time:
    - Mark deposit as confirmed + set confirmed_date.
    - For especes: create CashEntry OUT (cash leaves the till for the bank).
    - For both types: generate accounting entries (caisse/chèques → banque).
    - For both types: credit the bank account with a positive BankTransaction —
      unless the statement already brought that very movement, in which case that
      row is adopted rather than doubled (see
      :func:`_adopt_statement_row_for_deposit`).

    The cash movement and the bank credit are dated from ``deposit.date`` — the day
    the slip was made up — and not from the confirmation day: a slip confirmed late
    would otherwise carry a date the bank never used, drifting away from the
    accounting entries (already dated from the slip) and from the statement row that
    is meant to absorb it.  ``confirmed_date`` still records when the confirmation
    itself happened.
    """
    deposit = await get_deposit(db, deposit_id)
    if deposit is None:
        raise LookupError("Deposit not found")
    if deposit.confirmed:
        raise ValueError("Deposit is already confirmed")

    deposit.confirmed = True
    deposit.confirmed_date = date.today()
    await db.flush()

    if deposit.type == DepositType.ESPECES:
        from backend.services.cash_service import create_cash_entry_record  # noqa: PLC0415

        reference = deposit.bank_reference or f"DEP-ESP-{deposit.id}"
        await create_cash_entry_record(
            db,
            date=deposit.date,
            amount=deposit.total_amount,
            type=CashMovementType.OUT,
            reference=reference,
            description="Remise d'espèces en banque",
            source=CashEntrySource.DEPOSIT,
        )
        # Also credit the bank account so the bank balance is updated — unless the
        # statement already brought this very movement.
        description = _deposit_description(DepositType.ESPECES, deposit.id)
        adopted = await _adopt_statement_row_for_deposit(
            db,
            deposit=deposit,
            category=BankTransactionCategory.CASH_DEPOSIT,
            description=description,
            reference=reference,
        )
        if adopted is None:
            esp_tx = await create_bank_transaction_record(
                db,
                date=deposit.date,
                amount=deposit.total_amount,
                reference=reference,
                description=description,
                source=BankTransactionSource.MANUAL,
            )
            esp_tx.detected_category = BankTransactionCategory.CASH_DEPOSIT
    else:
        # Cheques: create a bank transaction credit so the bank balance is updated
        reference = deposit.bank_reference or f"DEP-CHQ-{deposit.id}"
        description = _deposit_description(DepositType.CHEQUES, deposit.id)
        adopted = await _adopt_statement_row_for_deposit(
            db,
            deposit=deposit,
            category=BankTransactionCategory.CHEQUE_DEPOSIT,
            description=description,
            reference=reference,
        )
        if adopted is None:
            chq_tx = await create_bank_transaction_record(
                db,
                date=deposit.date,
                amount=deposit.total_amount,
                reference=reference,
                description=description,
                source=BankTransactionSource.MANUAL,
            )
            chq_tx.detected_category = BankTransactionCategory.CHEQUE_DEPOSIT
        # Mark linked cheque payments as fully deposited
        result = await db.execute(
            select(Payment)
            .join(
                deposit_payments,
                Payment.id == deposit_payments.c.payment_id,
            )
            .where(deposit_payments.c.deposit_id == deposit.id)
        )
        for p in result.scalars().all():
            p.deposited = True
            p.in_deposit = False

    # Generate accounting entries (caisse/chèques → banque)
    from backend.services.accounting_engine import (  # noqa: PLC0415
        generate_entries_for_deposit,
    )

    await generate_entries_for_deposit(db, deposit)

    await db.flush()
    await db.refresh(deposit)
    return deposit
