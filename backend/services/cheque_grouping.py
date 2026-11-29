"""Grouping of cheque payments into physical cheques.

One cheque can settle several invoices: it is then recorded as several payments that
carry the same cheque number.  This module is the single place, server-side, that
decides which payments make up one cheque (mirrored by ``frontend/src/utils/cheques.ts``):

* payments whose ``cheque_number`` is equal after ``strip()`` are one cheque — the
  contact is deliberately ignored, a parent may pay two children's invoices, recorded
  on two contact records, with one cheque;
* a payment without a number is a cheque on its own.

Payments are passed as ``(payment_id, cheque_number)`` pairs so the rule works on ORM
objects and on plain query rows alike.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Collection, Iterable

ChequeRow = tuple[int, str | None]


def cheque_key(payment_id: int, cheque_number: str | None) -> str:
    """Return the key shared by every payment of the same physical cheque."""
    number = (cheque_number or "").strip()
    return f"number:{number}" if number else f"payment:{payment_id}"


def count_cheques(payments: Iterable[ChequeRow]) -> int:
    """Return the number of distinct cheques among ``payments``."""
    return len({cheque_key(pid, number) for pid, number in payments})


def find_partial_cheques(
    selected_ids: Collection[int], available: Iterable[ChequeRow]
) -> list[str]:
    """Return the numbers of the cheques that ``selected_ids`` only takes in part.

    ``available`` is every payment that could be part of the selection (for a deposit
    slip: the cheque payments not yet deposited nor on another slip).  A cheque is
    split when some of its available payments are selected and others are not.
    Payments without a number are cheques on their own and are never split.
    """
    members: dict[str, list[int]] = defaultdict(list)
    numbers: dict[str, str] = {}
    for pid, number in available:
        key = cheque_key(pid, number)
        members[key].append(pid)
        numbers[key] = (number or "").strip()
    selected = set(selected_ids)
    return sorted(
        numbers[key]
        for key, ids in members.items()
        if any(pid in selected for pid in ids) and not all(pid in selected for pid in ids)
    )
