"""Unit tests for the monthly bookkeeping checklist service."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models.checklist import ChecklistSessionStatus
from backend.models.contact import Contact, ContactType
from backend.models.invoice import Invoice, InvoiceStatus, InvoiceType
from backend.models.payment import Payment, PaymentMethod
from backend.services import checklist_service
from backend.services.checklist_steps import CHECKLIST_STEPS, ChecklistBlock

# ---------------------------------------------------------------------------
# Which period a session is about
# ---------------------------------------------------------------------------


def test_period_before_mid_month_is_the_previous_one() -> None:
    """Bookkeeping done on 2 October is September's."""
    assert checklist_service.suggest_period(date(2026, 10, 2)) == "2026-09"


def test_period_from_mid_month_is_the_current_one() -> None:
    assert checklist_service.suggest_period(date(2026, 9, 28)) == "2026-09"


def test_period_rolls_back_over_the_year() -> None:
    assert checklist_service.suggest_period(date(2027, 1, 3)) == "2026-12"


# ---------------------------------------------------------------------------
# The step list itself
# ---------------------------------------------------------------------------


def test_step_keys_are_unique() -> None:
    keys = [step.key for step in CHECKLIST_STEPS]
    assert len(keys) == len(set(keys))


def test_external_steps_carry_no_signal() -> None:
    """Nothing in the application can observe what happens outside it."""
    for step in CHECKLIST_STEPS:
        if step.external:
            assert step.signal is None, step.key
            assert step.route is None, step.key


def test_cash_is_counted_after_every_till_movement_is_entered() -> None:
    """Counting before the last movement is entered compares the drawer to a stale total."""
    keys = [step.key for step in CHECKLIST_STEPS]
    count_at = keys.index("cash_count")
    for movement in ("supplier_cash_payments", "cash_movements"):
        assert keys.index(movement) < count_at, movement


def test_deposit_slips_are_prepared_from_the_bank_screen() -> None:
    """They are made up in Bank, not in Cash — the block name must not mislead."""
    for step in CHECKLIST_STEPS:
        if step.key in ("prepare_cash_slip", "prepare_cheque_slip"):
            assert step.block == ChecklistBlock.DEPOSITS, step.key
            assert step.route == "bank", step.key


def test_the_backup_step_opens_system_supervision() -> None:
    """Backups live in the System supervision screen, not in Settings."""
    step = next(step for step in CHECKLIST_STEPS if step.key == "check_backup")
    assert step.route == "system"


def test_the_single_bank_visit_is_one_contiguous_block() -> None:
    """The whole point of the ordering: one visit to the bank's website, not two."""
    blocks = [step.block for step in CHECKLIST_STEPS]
    visit_positions = [i for i, b in enumerate(blocks) if b == ChecklistBlock.BANK_VISIT]
    assert visit_positions == list(range(visit_positions[0], visit_positions[-1] + 1))
    assert all(CHECKLIST_STEPS[i].external for i in visit_positions)


# ---------------------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_open_session(db_session: AsyncSession) -> None:
    session = await checklist_service.open_session(db_session, period="2026-09", actor="zip")

    assert session.period == "2026-09"
    assert session.status == ChecklistSessionStatus.OPEN
    assert session.opened_by == "zip"


@pytest.mark.asyncio
async def test_only_one_session_open_at_a_time(db_session: AsyncSession) -> None:
    await checklist_service.open_session(db_session, period="2026-09")

    with pytest.raises(checklist_service.ChecklistError, match="still open"):
        await checklist_service.open_session(db_session, period="2026-10")


@pytest.mark.asyncio
async def test_a_period_cannot_be_opened_twice(db_session: AsyncSession) -> None:
    session = await checklist_service.open_session(db_session, period="2026-09")
    await checklist_service.close_session(db_session, session=session)

    with pytest.raises(checklist_service.ChecklistError, match="already exists"):
        await checklist_service.open_session(db_session, period="2026-09")


@pytest.mark.asyncio
async def test_check_and_uncheck_a_step(db_session: AsyncSession) -> None:
    session = await checklist_service.open_session(db_session, period="2026-09")

    state = await checklist_service.set_step(
        db_session, session=session, step_key="import_statement", checked=True, actor="zip"
    )
    assert state.checked is True
    assert state.checked_by == "zip"
    assert state.checked_at is not None

    state = await checklist_service.set_step(
        db_session, session=session, step_key="import_statement", checked=False, actor="zip"
    )
    assert state.checked is False
    assert state.checked_by is None
    assert state.checked_at is None


@pytest.mark.asyncio
async def test_unknown_step_is_refused(db_session: AsyncSession) -> None:
    session = await checklist_service.open_session(db_session, period="2026-09")

    with pytest.raises(checklist_service.ChecklistError, match="unknown step"):
        await checklist_service.set_step(
            db_session, session=session, step_key="buy_milk", checked=True
        )


@pytest.mark.asyncio
async def test_a_closed_session_cannot_be_changed(db_session: AsyncSession) -> None:
    session = await checklist_service.open_session(db_session, period="2026-09")
    await checklist_service.close_session(db_session, session=session, actor="zip")

    with pytest.raises(checklist_service.ChecklistError, match="closed session"):
        await checklist_service.set_step(
            db_session, session=session, step_key="reconcile", checked=True
        )


@pytest.mark.asyncio
async def test_closing_twice_is_refused(db_session: AsyncSession) -> None:
    session = await checklist_service.open_session(db_session, period="2026-09")
    await checklist_service.close_session(db_session, session=session)

    with pytest.raises(checklist_service.ChecklistError, match="already closed"):
        await checklist_service.close_session(db_session, session=session)


@pytest.mark.asyncio
async def test_an_incomplete_session_can_be_closed(db_session: AsyncSession) -> None:
    """A step that does not depend on the user must not hold the month hostage."""
    session = await checklist_service.open_session(db_session, period="2026-09")
    await checklist_service.set_step(
        db_session, session=session, step_key="reconcile", checked=True
    )

    closed = await checklist_service.close_session(db_session, session=session, actor="zip")

    assert closed.status == ChecklistSessionStatus.CLOSED
    assert closed.closed_by == "zip"
    assert closed.closed_at is not None


@pytest.mark.asyncio
async def test_unchecked_steps_carry_over_to_the_next_session(
    db_session: AsyncSession,
) -> None:
    first = await checklist_service.open_session(db_session, period="2026-09")
    await checklist_service.set_step(
        db_session, session=first, step_key="import_statement", checked=True
    )
    await checklist_service.close_session(db_session, session=first)

    second = await checklist_service.open_session(db_session, period="2026-10")

    states = {s.step_key: s for s in await checklist_service.get_step_states(db_session, second.id)}
    # Ticked last month: nothing to carry.
    assert "import_statement" not in states or not states["import_statement"].carried_over
    # Left unchecked: flagged as late, but not ticked.
    assert states["reconcile"].carried_over is True
    assert states["reconcile"].checked is False


@pytest.mark.asyncio
async def test_a_fully_checked_session_carries_nothing(db_session: AsyncSession) -> None:
    first = await checklist_service.open_session(db_session, period="2026-09")
    for step in CHECKLIST_STEPS:
        await checklist_service.set_step(db_session, session=first, step_key=step.key, checked=True)
    await checklist_service.close_session(db_session, session=first)

    second = await checklist_service.open_session(db_session, period="2026-10")

    states = await checklist_service.get_step_states(db_session, second.id)
    assert [s for s in states if s.carried_over] == []


# ---------------------------------------------------------------------------
# Signals
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_signals_never_tick_anything(db_session: AsyncSession) -> None:
    """Signals are facts placed beside a step, never a verdict replacing the user."""
    session = await checklist_service.open_session(db_session, period="2026-09")

    signals = await checklist_service.compute_signals(db_session, period="2026-09")
    states = await checklist_service.get_step_states(db_session, session.id)

    assert signals  # something was observed
    assert all(not s.checked for s in states)


@pytest.mark.asyncio
async def test_unreconciled_signal_ignores_what_is_not_this_session_s_work(
    db_session: AsyncSession,
) -> None:
    """Three natures share the "unreconciled" flag; only one is work for this session."""
    from datetime import date as _date
    from decimal import Decimal

    from backend.models.bank import BankTransaction, BankTransactionSource
    from backend.schemas.bank import BankTransactionCreate
    from backend.services import bank_service

    async def add(tx_date: _date, source: BankTransactionSource, reference: str) -> None:
        await bank_service.add_transaction(
            db_session,
            BankTransactionCreate(
                date=tx_date,
                amount=Decimal("10.00"),
                description="VIR TEST",
                reference=reference,
                source=source,
            ),
        )

    # The real work: a statement row inside the period.
    await add(_date(2026, 8, 10), BankTransactionSource.IMPORT_OFX, "A")
    # A statement row after the period — brought by "all available operations",
    # but it belongs to the next session.
    await add(_date(2026, 9, 2), BankTransactionSource.IMPORT_OFX, "B")
    # Historical carry-over: never meant to be reconciled.
    await add(_date(2025, 3, 3), BankTransactionSource.IMPORT, "C")
    await add(_date(2024, 8, 1), BankTransactionSource.SYSTEM_OPENING, "D")
    # A slip confirmed before its statement arrived: only a later import settles it.
    manual = await bank_service.create_bank_transaction_record(
        db_session,
        date=_date(2026, 8, 20),
        amount=Decimal("50.00"),
        reference="DEP-CHQ-1",
        description="Remise de chèques (bordereau #1)",
        source=BankTransactionSource.MANUAL,
    )
    assert manual.reconciled is False
    await db_session.flush()

    signals = await checklist_service.compute_signals(db_session, period="2026-08")

    unreconciled = signals["unreconciled"]
    assert unreconciled["count"] == 1
    assert unreconciled["awaiting"] == 1
    # Sanity check: the journal really does hold more unreconciled rows than that.
    total = await db_session.execute(
        select(func.count(BankTransaction.id)).where(BankTransaction.reconciled.is_(False))
    )
    assert total.scalar_one() == 5


@pytest.mark.asyncio
async def test_unreconciled_signal_counts_supplier_transfers_never_linked(
    db_session: AsyncSession,
) -> None:
    """A transfer recorded when sent must end up linked to its statement line.

    Only the ones typed in the application count: the import's historical
    transfers were never meant to be linked, and listing them every month
    would bury the one that matters.
    """
    from decimal import Decimal

    from backend.models.contact import Contact, ContactType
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
    from backend.schemas.payment import PaymentCreate
    from backend.services import payment as payment_service

    supplier = Contact(type=ContactType.FOURNISSEUR, nom="Prof", prenom="Théo")
    db_session.add(supplier)
    await db_session.flush()
    invoice = Invoice(
        number="FA-2026-001",
        type=InvoiceType.FOURNISSEUR,
        contact_id=supplier.id,
        date=date(2026, 8, 1),
        total_amount=Decimal("1000.00"),
        paid_amount=Decimal("0"),
        status=InvoiceStatus.SENT,
    )
    db_session.add(invoice)
    await db_session.flush()

    async def pay(on: date, method: PaymentMethod = PaymentMethod.VIREMENT) -> int:
        payment = await payment_service.create_payment(
            db_session,
            PaymentCreate(
                invoice_id=invoice.id,
                contact_id=supplier.id,
                amount=Decimal("10.00"),
                date=on,
                method=method,
            ),
        )
        return payment.id

    # The one to report: sent in the period, still not linked.
    await pay(date(2026, 8, 12))
    # Sent after the period: the next session's work.
    await pay(date(2026, 9, 3))
    # Already linked to its statement line.
    linked = await pay(date(2026, 8, 14))
    linked_payment = (
        await db_session.execute(select(Payment).where(Payment.id == linked))
    ).scalar_one()
    linked_payment.deposited = True
    # A cheque is not a transfer.
    await pay(date(2026, 8, 15), PaymentMethod.CHEQUE)
    # Historical transfer brought by the Excel import.
    imported = await pay(date(2026, 8, 16))
    run = ImportRun(import_type="gestion", status=ImportRunStatus.COMPLETED, file_hash="x" * 64)
    db_session.add(run)
    await db_session.flush()
    operation = ImportOperation(
        run_id=run.id,
        position=1,
        operation_type="create_payment",
        title="Règlement importé",
        decision=ImportOperationDecision.APPLY,
        status=ImportOperationStatus.APPLIED,
    )
    db_session.add(operation)
    await db_session.flush()
    db_session.add(
        ImportEffect(
            operation_id=operation.id,
            position=1,
            entity_type="payment",
            action=ImportEffectAction.CREATE,
            entity_id=imported,
            status=ImportEffectStatus.APPLIED,
        )
    )
    await db_session.flush()

    signals = await checklist_service.compute_signals(db_session, period="2026-08")

    assert signals["unreconciled"]["unlinked_transfers"] == 1


@pytest.mark.asyncio
async def test_pending_cheques_count_unique_cheques(db_session: AsyncSession) -> None:
    """A cheque settling two invoices is one cheque to deposit; the amount is the sum."""
    contact = Contact(type=ContactType.CLIENT, nom="Parent")
    db_session.add(contact)
    await db_session.flush()
    invoice = Invoice(
        number="F-2026-950",
        type=InvoiceType.CLIENT,
        contact_id=contact.id,
        date=date(2026, 11, 1),
        total_amount=Decimal("230.00"),
        paid_amount=Decimal("0"),
        status=InvoiceStatus.SENT,
    )
    db_session.add(invoice)
    await db_session.flush()
    for amount, number in (("128.00", "20261107.01"), ("52.00", " 20261107.01"), ("50.00", None)):
        db_session.add(
            Payment(
                invoice_id=invoice.id,
                contact_id=contact.id,
                amount=Decimal(amount),
                date=date(2026, 11, 7),
                method=PaymentMethod.CHEQUE,
                cheque_number=number,
                deposited=False,
            )
        )
    await db_session.flush()

    signals = await checklist_service.compute_signals(db_session, period="2026-11")

    assert signals["pending_cheques"]["count"] == 2
    assert Decimal(signals["pending_cheques"]["amount"]) == Decimal("230.00")


@pytest.mark.asyncio
async def test_signals_are_dated_or_counted_facts(db_session: AsyncSession) -> None:
    signals = await checklist_service.compute_signals(db_session, period="2026-09")

    # Never a bare boolean: a signal says how many, or when.
    for name, payload in signals.items():
        assert payload, name
        assert set(payload) & {"at", "date", "count", "amount"}, name


@pytest.mark.asyncio
async def test_next_period_skips_the_ones_already_held(db_session: AsyncSession) -> None:
    """Offering a month already worked on would offer an action that can only fail."""
    first = await checklist_service.open_session(db_session, period="2026-08")
    await checklist_service.close_session(db_session, session=first)

    # On 1 September, the natural suggestion is August — but it is taken.
    suggested = await checklist_service.next_available_period(db_session, date(2026, 9, 1))

    assert suggested == "2026-09"


@pytest.mark.asyncio
async def test_next_period_rolls_over_the_year(db_session: AsyncSession) -> None:
    for period in ("2026-12", "2027-01"):
        session = await checklist_service.open_session(db_session, period=period)
        await checklist_service.close_session(db_session, session=session)

    suggested = await checklist_service.next_available_period(db_session, date(2027, 1, 5))

    assert suggested == "2027-02"


@pytest.mark.asyncio
async def test_next_period_is_the_plain_suggestion_when_free(db_session: AsyncSession) -> None:
    suggested = await checklist_service.next_available_period(db_session, date(2026, 9, 20))

    assert suggested == "2026-09"


# ---------------------------------------------------------------------------
# Messages left for the accountant
# ---------------------------------------------------------------------------


async def test_a_message_waits_without_any_session(db_session: AsyncSession) -> None:
    message = await checklist_service.add_message(
        db_session, content="  Facture EDF  ", author="sec"
    )

    assert message.content == "Facture EDF"
    assert message.session_id is None
    assert message.checked is False


async def test_an_empty_message_is_refused(db_session: AsyncSession) -> None:
    with pytest.raises(checklist_service.ChecklistError):
        await checklist_service.add_message(db_session, content="   ", author="sec")


async def test_waiting_messages_show_in_the_open_session(db_session: AsyncSession) -> None:
    await checklist_service.add_message(db_session, content="avant", author="sec")
    session = await checklist_service.open_session(db_session, period="2026-09")
    await checklist_service.add_message(db_session, content="pendant", author="sec")

    messages = await checklist_service.get_session_messages(db_session, session)

    assert [m.content for m in messages] == ["avant", "pendant"]


async def test_ticking_a_message_ties_it_to_the_session(db_session: AsyncSession) -> None:
    message = await checklist_service.add_message(db_session, content="x", author="sec")
    session = await checklist_service.open_session(db_session, period="2026-09")

    ticked = await checklist_service.set_message(
        db_session, session=session, message_id=message.id, checked=True, actor="zip"
    )

    assert ticked.checked is True
    assert ticked.session_id == session.id
    assert ticked.checked_by == "zip"

    unticked = await checklist_service.set_message(
        db_session, session=session, message_id=message.id, checked=False, actor="zip"
    )
    assert unticked.session_id is None
    assert unticked.checked_by is None


async def test_an_unticked_message_moves_on_to_the_next_session(db_session: AsyncSession) -> None:
    done = await checklist_service.add_message(db_session, content="fait", author="sec")
    left = await checklist_service.add_message(db_session, content="reste", author="sec")
    september = await checklist_service.open_session(db_session, period="2026-09")
    await checklist_service.set_message(
        db_session, session=september, message_id=done.id, checked=True
    )
    await checklist_service.close_session(db_session, session=september)

    october = await checklist_service.open_session(db_session, period="2026-10")

    assert [m.id for m in await checklist_service.get_session_messages(db_session, october)] == [
        left.id
    ]
    # The closed session keeps what was dealt with in it, and only that.
    assert [m.id for m in await checklist_service.get_session_messages(db_session, september)] == [
        done.id
    ]
    assert checklist_service.is_message_late(left, await checklist_service.late_cutoff(db_session))


async def test_a_message_cannot_be_ticked_in_a_closed_session(db_session: AsyncSession) -> None:
    message = await checklist_service.add_message(db_session, content="x", author="sec")
    session = await checklist_service.open_session(db_session, period="2026-09")
    await checklist_service.close_session(db_session, session=session)

    with pytest.raises(checklist_service.ChecklistError):
        await checklist_service.set_message(
            db_session, session=session, message_id=message.id, checked=True
        )


async def test_only_the_author_deletes_a_waiting_message(db_session: AsyncSession) -> None:
    message = await checklist_service.add_message(db_session, content="x", author="sec")

    with pytest.raises(checklist_service.ChecklistForbiddenError):
        await checklist_service.delete_message(db_session, message_id=message.id, actor="other")

    await checklist_service.delete_message(db_session, message_id=message.id, actor="sec")
    assert await checklist_service.list_waiting_messages(db_session, author="sec") == []


async def test_a_ticked_message_cannot_be_deleted(db_session: AsyncSession) -> None:
    message = await checklist_service.add_message(db_session, content="x", author="sec")
    session = await checklist_service.open_session(db_session, period="2026-09")
    await checklist_service.set_message(
        db_session, session=session, message_id=message.id, checked=True
    )

    with pytest.raises(checklist_service.ChecklistError):
        await checklist_service.delete_message(db_session, message_id=message.id, actor="sec")


async def test_waiting_messages_are_listed_per_author(db_session: AsyncSession) -> None:
    await checklist_service.add_message(db_session, content="a", author="sec")
    await checklist_service.add_message(db_session, content="b", author="other")

    mine = await checklist_service.list_waiting_messages(db_session, author="sec")

    assert [m.content for m in mine] == ["a"]
