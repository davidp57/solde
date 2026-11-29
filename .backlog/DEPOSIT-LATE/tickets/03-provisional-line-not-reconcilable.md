# BIZ-270 — Une ligne provisoire de remise ne se rapproche pas seule

Status: ✅ done
Type: fix
Files: `backend/services/bank_service.py`, `backend/routers/bank_transactions.py`, `backend/schemas/bank.py`, `frontend/src/views/BankView.vue`, `frontend/src/api/bank.ts`, `frontend/src/i18n/fr.ts`

## What to build

- `is_provisional_deposit_line(tx)` : source `manual` et bordereau retrouvé par `find_deposit_id_for_transaction`.
- `reconcile_transactions_bulk` et `PUT /transactions/{id}` avec `reconciled: true` refusent une telle ligne : `409 PROVISIONAL_DEPOSIT_LINE`, message dans `api_errors`.
- `BankTransactionRead.provisional_deposit` expose le prédicat ; l'interface masque « Rapprocher » sur ces lignes et les retire des rapprochements en masse.
- Réparation des états piégés : `list_deposit_merge_candidates` accepte une ligne provisoire rapprochée à la main (sans règlement lié) ; `merge_deposit_transaction` la fusionne ; `unreconcile_transaction` n'oppose plus `RECONCILED_VIA_DEPOSIT` à une ligne encore `manual`.

## Acceptance criteria

- [x] Rapprocher une ligne provisoire, seule ou en masse : 409 `PROVISIONAL_DEPOSIT_LINE`, rien n'est rapproché.
- [x] Une ligne provisoire rapprochée à la main apparaît dans les candidats et se fusionne.
- [x] Elle peut aussi être dé-rapprochée ; une ligne fusionnée reste refusée (`RECONCILED_VIA_DEPOSIT`).

## Blocked by

None.
