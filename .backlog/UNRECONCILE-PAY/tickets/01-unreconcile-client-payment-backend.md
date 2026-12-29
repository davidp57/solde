# BIZ-276 — Dé-rapprochement d'une ligne tenue par des virements client

Status: ✅ done
Type: feature · P1
Files: `backend/services/bank_service.py`, `backend/services/payment.py`, `backend/routers/bank_transactions.py`, `backend/schemas/bank.py`, `tests/unit/test_bank_service.py`, `tests/integration/test_bank_api.py`

## What to build

1. `unreconcile_transaction` accepte une ligne liée à des virements client, par `bank_transaction_payments` ou par l'ancien champ `payment_id`.
2. Pour un virement créé depuis la ligne : retirer le lien, supprimer ses écritures, supprimer le règlement, recalculer le statut de la facture.
3. Pour un virement importé d'Excel (effet encore appliqué) : retirer le lien, remettre `deposited` et `deposit_date` dans l'état laissé par l'import (sinon son annulation échoue ; le plus souvent faux et vide), garder le règlement et ses écritures.
4. Sur la ligne : `reconciled` à faux, `reconciled_with` et `payment_id` à vide. La catégorie reste.
5. Un aperçu en lecture seule renvoie les factures, les montants et l'effet prévu, ou le motif de refus.
6. L'audit enregistre le détail avant la suppression.

## Acceptance criteria

- [x] Test rouge avant correctif : ligne rapprochée avec la facture A → défaite → rapprochée avec la facture B. A est de nouveau à régler, B est payée, et il ne reste qu'un jeu d'écritures de règlement.
- [x] Une ligne qui règle plusieurs factures est défaite en entier ; chaque facture retrouve son statut, y compris « partiellement payée ».
- [x] Une facture en litige garde son statut.
- [x] Un virement importé d'Excel survit, détaché, et l'annulation de l'import fonctionne encore.
- [x] L'ancien lien `payment_id`, sans ligne dans `bank_transaction_payments`, est traité.
- [x] Refus sans aucune modification : exercice clôturé, règlement fournisseur (jusqu'à BIZ-279), bordereau de remise.
- [x] Le dé-rapprochement simple se comporte comme avant.
- [x] Un secrétaire reçoit un 403.
