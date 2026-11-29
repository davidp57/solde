# Lot CHEQUE-UNIQUE — Un chèque qui règle plusieurs factures compte pour un seul chèque

Status: 🔄 in-progress
Branch: fix/cheque-unique → PR → develop

## Problem Statement

Constat de recette (29/11/2026) : le chèque n° `20261107.01` de 180 € règle deux factures.
Il est saisi en deux règlements de 128 € et 52 €, qui portent le même numéro de chèque.
Le bordereau l'affiche comme deux chèques, avec deux lignes et deux cases à cocher.
Rien n'empêche de remettre une moitié du chèque dans un bordereau et l'autre moitié dans un autre.

L'application compte des règlements là où l'utilisateur compte des chèques :

- le résumé des bordereaux en attente (« N chèque(s) ») ;
- l'indicateur « Chèques à remettre » de la vue Paiements ;
- le signal « Chèques à remettre » de la checklist mensuelle ;
- les fenêtres « Nouveau bordereau » et « Gérer le bordereau » : une carte et une case par règlement.

Second constat, dans le même lot : l'étape « Vérifier la sauvegarde » de la checklist ouvre les Paramètres au lieu de la Supervision système, où sont les sauvegardes.

## Solution

- **Règle de regroupement (une par couche).**
  Un chèque = les règlements par chèque qui portent le même `cheque_number`, après `trim`.
  La clé est le numéro seul, sans le contact : un parent peut régler d'un seul chèque les factures de deux enfants sur deux fiches.
  Un règlement sans numéro compte pour un chèque à lui seul.
  Back : `backend/services/cheque_grouping.py`. Front : `frontend/src/utils/cheques.ts`.
- **Comptages (BIZ-271).** Tous les comptages listés plus haut comptent les chèques uniques ; les montants restent des sommes de règlements.
  `DepositRead.cheque_count` porte le nombre de chèques d'un bordereau.
- **Bordereau insécable (BIZ-271).** À la création ou à la modification d'un bordereau, l'API refuse une sélection qui ne prend qu'une partie des règlements disponibles d'un même chèque : `422 DEPOSIT_PARTIAL_CHEQUE`, message dans `api_errors`.
  « Disponibles » = règlements par chèque non remis et hors d'un autre bordereau (plus, à la modification, ceux du bordereau lui-même).
- **Fenêtres de bordereau (BIZ-272).** Une ligne par chèque : « Chèque n° X — 180,00 € (2 factures) », avec le détail des règlements en dessous.
  Une seule case par chèque : la cocher prend tous ses règlements, la décocher les retire tous.
- **Checklist (BIZ-273).** L'étape `check_backup` ouvre la route `system`.

## Tickets

| Ticket | Titre | Statut |
|---|---|---|
| [BIZ-271](tickets/01-count-unique-cheques.md) | Compter les chèques uniques et refuser un chèque coupé en deux | 🔄 |
| [BIZ-272](tickets/02-deposit-dialogs-one-row-per-cheque.md) | Fenêtres de bordereau : une ligne et une case par chèque | 🔄 |
| [BIZ-273](tickets/03-checklist-backup-route.md) | Checklist : « Vérifier la sauvegarde » ouvre la Supervision système | 🔄 |

## Out of scope

- Modifier ou annuler un règlement déjà placé dans un bordereau ne revérifie pas l'intégrité du chèque (ces écrans ne touchent pas la sélection du bordereau).
