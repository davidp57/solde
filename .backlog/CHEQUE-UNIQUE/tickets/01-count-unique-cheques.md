# BIZ-271 — Compter les chèques uniques et refuser un chèque coupé en deux

Status: 🔄 in-progress
Type: fix
Files: `backend/services/cheque_grouping.py`, `backend/services/bank_service.py`, `backend/services/checklist_service.py`, `backend/routers/bank_deposits.py`, `backend/schemas/bank.py`, `frontend/src/utils/cheques.ts`, `frontend/src/components/bank/BankPendingDepositsPanel.vue`, `frontend/src/views/PaymentsView.vue`, `frontend/src/api/bank.ts`, `frontend/src/i18n/fr.ts`

## What to build

- `cheque_grouping` (back) et `utils/cheques.ts` (front) : clé de chèque, regroupement, comptage.
- Signal `PENDING_CHEQUES` de la checklist, `DepositRead.cheque_count`, indicateur « Chèques à remettre » de la vue Paiements : nombre de chèques uniques.
- `create_deposit` / `update_deposit` refusent une sélection partielle d'un chèque : `422 DEPOSIT_PARTIAL_CHEQUE`.

## Acceptance criteria

- [ ] Un chèque de 180 € en deux règlements (128 € + 52 €) compte pour 1 chèque, montant 180 €, partout.
- [ ] Deux règlements sans numéro comptent pour 2 chèques ; deux numéros qui ne diffèrent que par des espaces comptent pour 1.
- [ ] Créer ou modifier un bordereau avec un seul des deux règlements : 422 `DEPOSIT_PARTIAL_CHEQUE`, rien n'est modifié.

## Blocked by

None.
