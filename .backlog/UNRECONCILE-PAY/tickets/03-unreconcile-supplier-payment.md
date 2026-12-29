# BIZ-279 — Détacher un virement fournisseur de sa ligne bancaire

Status: ⬜ ready
Type: feature · P1
Files: `backend/services/bank_service.py`, `frontend/src/views/BankView.vue`, `frontend/src/i18n/fr.ts`, `docs/user/manuel.md`, `tests/unit/test_bank_service.py`, `tests/integration/test_bank_api.py`
Depends on: BIZ-276, BIZ-277, PR #193 mergée

## What to build

1. **Défaire le rapprochement** accepte une ligne de décaissement tenue par un virement fournisseur.
2. Le lien est retiré, `deposited` repasse à faux et `deposit_date` à vide. Le règlement, ses écritures et le statut de la facture ne changent pas.
3. La confirmation dit que le règlement reste enregistré, et qu'il faut l'annuler depuis la fiche de la facture s'il porte sur la mauvaise.
4. Le manuel décrit les deux gestes : défaire dans la Banque, puis annuler depuis la facture.

## Acceptance criteria

- [ ] Test rouge avant correctif : virement lié à la facture A → défait → annulé → la ligne est rapprochée avec la facture B. A est de nouveau à régler, B est payée.
- [ ] Un virement détaché peut être lié de nouveau avec **Lier à un règlement existant**.
- [ ] Un virement détaché compte dans le signal des virements fournisseur non liés au relevé (PR #193).
- [ ] Un virement importé d'Excel se détache, mais son annulation reste refusée (`PAYMENT_IMPORTED`).
- [ ] Refus sans aucune modification si l'exercice est clôturé.
