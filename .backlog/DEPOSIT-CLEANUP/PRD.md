# Lot DEPOSIT-CLEANUP — Bordereaux de chèques : compter des chèques, refuser les chèques fournisseurs

Status: 🔄 in-progress
Branch: fix/deposit-cleanup → PR → develop

## Problem Statement

Deux défauts repérés pendant le lot CHEQUE-UNIQUE (PR #204) et laissés hors de son périmètre.

1. Le tableau des bordereaux de l'écran Banque a une colonne « Paiements inclus » qui compte des règlements.
   Un chèque qui règle deux factures y compte pour 2, alors que le résumé des bordereaux en attente dit « 1 chèque ».
   Pour un bordereau d'espèces, la colonne affiche « 0 paiement(s) », ce qui ne veut rien dire.
2. La fenêtre « Gérer le bordereau » propose tous les règlements par chèque, y compris ceux des factures fournisseurs.
   « Nouveau bordereau » ne propose que les règlements de factures client.
   On peut donc mettre un chèque émis à un fournisseur sur une remise en banque, et l'API l'accepte.

## Solution

- **Colonne « Chèques » (BIZ-274).** La colonne affiche `DepositRead.cheque_count` pour un bordereau de chèques (« 1 chèque(s) »), et « — » pour un bordereau d'espèces, qui n'a pas de chèques.
  Le tri et le filtre de la colonne portent sur le nombre de chèques.
  Même chose sur la carte mobile.
- **Chèques client seulement (BIZ-275).**
  « Gérer le bordereau » ne liste que les règlements de factures client, comme « Nouveau bordereau ».
  Le filtre se fait sur `invoice_type === 'client'` après chargement : un ancien bordereau qui contient un chèque fournisseur le perd à l'enregistrement, au lieu de le garder comme un règlement « hors liste ».
  Côté API, la création et la modification d'un bordereau refusent un règlement qui n'est pas un règlement client : `422 DEPOSIT_NOT_CLIENT_CHEQUE`, message dans `api_errors`.

## Tickets

| Ticket | Titre | Statut |
|---|---|---|
| [BIZ-274](tickets/01-deposit-cheque-count-column.md) | Colonne « Chèques » du tableau des bordereaux | 🔄 |
| [BIZ-275](tickets/02-deposit-client-cheques-only.md) | Un bordereau ne prend que des chèques client | 🔄 |
