# BIZ-274 — Colonne « Chèques » du tableau des bordereaux

Status: 🔄 in-progress
Type: fix
Files: `frontend/src/views/BankView.vue`, `frontend/src/i18n/fr.ts`, `frontend/src/i18n/en.ts`

## What to build

- La colonne « Paiements inclus » devient « Chèques » et affiche `cheque_count`.
- Bordereau d'espèces : « — ».
- Tri, filtre et recherche globale sur le nombre de chèques ; carte mobile alignée.

## Acceptance criteria

- [ ] Un bordereau qui porte un chèque de 180 € en deux règlements affiche « 1 chèque(s) ».
- [ ] Un bordereau d'espèces affiche « — ».

## Blocked by

None.
