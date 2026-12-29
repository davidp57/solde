# BIZ-278 — Champ fichier dans la saisie d'une facture fournisseur

Status: ⬜ ready
Type: feature · P3
Files: `frontend/src/components/SupplierInvoiceForm.vue`, `frontend/src/views/SupplierInvoicesView.vue`, `frontend/src/i18n/fr.ts`, `docs/user/manuel.md`

## What to build

1. Un champ facultatif dans la fenêtre de création, avec les mêmes formats et la même taille maximale que **Joindre un fichier**.
2. À l'enregistrement : création de la facture, puis envoi du fichier.
3. Si l'envoi échoue, la facture reste créée ; un message le dit et indique comment joindre le fichier ensuite.

## Acceptance criteria

- [ ] Saisie avec fichier : la facture apparaît avec sa pièce jointe, sans autre manipulation.
- [ ] Saisie sans fichier : comportement inchangé.
- [ ] Échec de l'envoi : une seule facture créée, message clair, aucun doublon si l'utilisateur recommence l'envoi.
- [ ] Le champ fonctionne sur téléphone.
