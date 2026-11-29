# BIZ-267 — Lien vers la facture depuis la vue Paiements

Status: 🔄 in-progress
Type: feature
Files: `frontend/src/views/PaymentsView.vue`,
`frontend/src/views/ClientInvoicesView.vue`,
`frontend/src/views/SupplierInvoicesView.vue`,
`frontend/src/i18n/fr.ts`,
`frontend/src/tests/views/PaymentsView.spec.ts`,
`frontend/src/tests/views/ClientInvoicesView.spec.ts`,
`frontend/src/tests/views/SupplierInvoicesView.spec.ts`,
`docs/user/manuel.md`, `docs/user/changelog-user.md`, `CHANGELOG.md`

## What to build

- `PaymentsView` : le numéro de facture est un `RouterLink` vers `invoices-client` ou `invoices-supplier` (selon `invoice_type`), avec `query: { invoiceId }`, dans la colonne « Facture » et sur la carte téléphone.
- Entrée de menu « Voir la facture » (`payments.view_invoice`, `pi pi-file`) dans `paymentMenuItems`, pour tous les rôles qui voient la vue ; l'annulation reste réservée à l'admin.
- Pas de lien ni d'entrée de menu quand `invoice_id` est nul.
- `ClientInvoicesView` et `SupplierInvoicesView` : si la facture de `?invoiceId=` n'est pas dans la liste chargée, la charger par `getInvoiceApi`, puis l'ouvrir ; le paramètre est retiré de l'URL dans tous les cas.

## Acceptance criteria

- [ ] Le numéro d'une facture client mène à `invoices-client?invoiceId=<id>`.
- [ ] Le numéro d'une facture fournisseur mène à `invoices-supplier?invoiceId=<id>`.
- [ ] Un paiement sans facture n'a ni lien ni entrée « Voir la facture ».
- [ ] « Voir la facture » est proposé aux non-admins, sans l'annulation.
- [ ] La vue fournisseurs ouvre la facture de `?invoiceId=` et retire le paramètre.
- [ ] Une facture hors de la liste chargée s'ouvre quand même, côté clients et fournisseurs.
