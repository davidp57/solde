# BIZ-272 — Fenêtres de bordereau : une ligne et une case par chèque

Status: 🔄 in-progress
Type: fix
Files: `frontend/src/components/bank/BankNewDepositDialog.vue`, `frontend/src/components/bank/BankDepositActionsDialog.vue`, `frontend/src/i18n/fr.ts`

## What to build

- « Nouveau bordereau » et « Gérer le bordereau » listent les chèques, pas les règlements : « Chèque n° X — 180,00 € (2 factures) », détail des règlements en dessous.
- Une case par chèque ; la sélection envoyée à l'API contient tous les règlements des chèques cochés.
- Un bordereau existant qui ne contient qu'une partie d'un chèque l'affiche coché : l'enregistrer complète le chèque.

## Acceptance criteria

- [ ] Le chèque de 180 € en deux règlements s'affiche sur une ligne avec une seule case.
- [ ] Cocher la case envoie les deux `payment_ids` ; la décocher les retire tous les deux.

## Blocked by

BIZ-271 (util de regroupement).
