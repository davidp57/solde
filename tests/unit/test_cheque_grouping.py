"""Unit tests for the cheque grouping rule (one cheque = same trimmed number)."""

from __future__ import annotations

from backend.services import cheque_grouping


def test_payments_with_the_same_number_are_one_cheque() -> None:
    # The real case: cheque 20261107.01 of 180 € settles two invoices (128 € + 52 €).
    payments = [(1, "20261107.01"), (2, "20261107.01")]
    assert cheque_grouping.count_cheques(payments) == 1


def test_the_number_is_compared_after_trimming() -> None:
    payments = [(1, "20261107.01"), (2, " 20261107.01  ")]
    assert cheque_grouping.cheque_key(1, "20261107.01") == cheque_grouping.cheque_key(
        2, " 20261107.01  "
    )
    assert cheque_grouping.count_cheques(payments) == 1


def test_a_payment_without_number_is_a_cheque_on_its_own() -> None:
    payments = [(1, None), (2, None), (3, ""), (4, "   ")]
    assert cheque_grouping.count_cheques(payments) == 4


def test_distinct_numbers_are_distinct_cheques() -> None:
    payments = [(1, "A1"), (2, "A2"), (3, "A1")]
    assert cheque_grouping.count_cheques(payments) == 2


def test_no_payment_is_no_cheque() -> None:
    assert cheque_grouping.count_cheques([]) == 0


def test_a_full_selection_splits_nothing() -> None:
    available = [(1, "20261107.01"), (2, "20261107.01"), (3, "X")]
    assert cheque_grouping.find_partial_cheques({1, 2}, available) == []


def test_half_a_cheque_is_reported_by_its_number() -> None:
    available = [(1, "20261107.01"), (2, "20261107.01"), (3, "X")]
    assert cheque_grouping.find_partial_cheques({1, 3}, available) == ["20261107.01"]


def test_a_sibling_outside_the_available_set_is_not_required() -> None:
    # Payment 2 shares the number but is already deposited: it is not in `available`.
    available = [(1, "20261107.01")]
    assert cheque_grouping.find_partial_cheques({1}, available) == []


def test_payments_without_number_never_split() -> None:
    available = [(1, None), (2, None)]
    assert cheque_grouping.find_partial_cheques({1}, available) == []
