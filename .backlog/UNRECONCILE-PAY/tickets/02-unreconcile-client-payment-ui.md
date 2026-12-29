# BIZ-277 — Confirmation détaillée et messages dans l'interface

Status: ✅ done
Type: feature · P1
Files: `frontend/src/views/BankView.vue`, `frontend/src/api/bank.ts`, `frontend/src/i18n/fr.ts`, `docs/user/manuel.md`, `docs/user/changelog-user.md`
Depends on: BIZ-276

## What to build

1. Avant de défaire, la fenêtre de confirmation affiche l'aperçu : numéros de facture, montants, et règlements supprimés ou seulement détachés.
2. Après l'opération, la ligne revient dans la liste « à rapprocher » sans recharger la page.
3. Le message de refus `RECONCILED_VIA_PAYMENT` ne renvoie plus vers une annulation impossible.
4. Dans Paiements, le refus d'annuler un virement client indique : Banque, menu de la ligne, **Défaire le rapprochement**.
5. Le manuel décrit la correction d'un virement rapproché avec la mauvaise facture.

## Acceptance criteria

- [x] La confirmation nomme toutes les factures d'une ligne qui en règle plusieurs.
- [x] Un refus s'affiche en français, avec un chemin qui existe.
- [x] Le parcours complet est testé dans l'application : mauvais rapprochement, défaire, rapprocher avec la bonne facture.
- [x] Aucun texte en dur : tout passe par i18n.
