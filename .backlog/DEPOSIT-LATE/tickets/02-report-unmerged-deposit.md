# BIZ-269 — Signaler à l'import une remise non fusionnée

Status: ✅ done
Type: feature
Files: `backend/routers/bank_import.py`, `backend/schemas/bank.py`, `frontend/src/api/bank.ts`, `frontend/src/components/bank/BankImportStatementDialog.vue`, `frontend/src/i18n/fr.ts`

## What to build

Après import, une ligne de remise créée (non fusionnée) pour laquelle `list_deposit_merge_candidates` trouve au moins une ligne provisoire est rapportée dans `BankImportResult.pending_deposits`.
Le dialogue d'import reste ouvert et liste ces paires, avec la consigne : « Rattacher à un bordereau enregistré » sur la ligne du relevé.

## Acceptance criteria

- [x] Le cas réel (bordereau hors des deux fenêtres) produit un signalement.
- [x] Une remise fusionnée ne produit pas de signalement.
- [x] Le toast d'import le mentionne et le dialogue reste ouvert.

## Blocked by

BIZ-270 (la liste des candidats inclut les lignes provisoires rapprochées à la main).
