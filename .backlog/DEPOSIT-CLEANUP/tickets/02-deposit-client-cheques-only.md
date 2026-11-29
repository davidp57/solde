# BIZ-275 — Un bordereau ne prend que des chèques client

Status: ✅ done
Type: fix
Files: `frontend/src/components/bank/BankDepositActionsDialog.vue`, `backend/services/bank_service.py`, `frontend/src/i18n/fr.ts`

## What to build

- « Gérer le bordereau » ne liste que les règlements de factures client.
- `create_deposit` / `update_deposit` refusent un règlement qui n'est pas un règlement client : `422 DEPOSIT_NOT_CLIENT_CHEQUE`.

## Acceptance criteria

- [x] Un chèque fournisseur libre n'apparaît pas dans « Gérer le bordereau ».
- [x] Un ancien bordereau qui contient un chèque fournisseur le perd à l'enregistrement.
- [x] Créer ou modifier un bordereau avec un chèque fournisseur : 422 `DEPOSIT_NOT_CLIENT_CHEQUE`, rien n'est modifié.

## Blocked by

None.
