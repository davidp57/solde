# Lot PAY-INVOICE-LINK — Ouvrir la facture d'un paiement depuis la vue Paiements

Status: 🔄 in-progress
Branch: feature/pay-invoice-link → PR → develop

## Problem Statement

Constat de recette : dans la vue **Paiements**, le numéro de facture d'un règlement s'affiche en texte brut, dans le tableau comme sur la carte téléphone.
Pour voir la facture, il faut aller dans la vue Factures et la rechercher à la main.

Les vues Factures clients et Factures fournisseurs savent déjà ouvrir une facture depuis l'URL (`?invoiceId=<id>`), puis retirent le paramètre.
Le journal comptable s'en sert déjà.
Mais les deux vues cherchent la facture dans la liste chargée, filtrée par l'exercice sélectionné (et, côté clients, sans les irrécouvrables par défaut).
Une facture hors de cette liste — par exemple une facture d'août réglée en septembre, sur l'exercice suivant — ne s'ouvre pas : le lien ne fait rien, sans message.

## Solution

- Dans la vue Paiements, le numéro de facture devient un lien, dans le tableau et sur la carte téléphone.
  Il ouvre la facture dans sa vue — clients ou fournisseurs selon `invoice_type` — via `?invoiceId=`.
- Le menu d'actions de la ligne gagne une entrée « Voir la facture », pour la cohérence avec les autres actions.
- Un paiement sans facture n'affiche ni lien ni entrée de menu.
- Les vues Factures clients et fournisseurs chargent la facture demandée par son identifiant quand elle n'est pas dans la liste affichée, puis l'ouvrent.
  Le journal comptable en profite aussi.
- Tous les libellés passent par i18n.

La vue Paiements ne liste aujourd'hui que des règlements clients ; le choix de la vue selon `invoice_type` reste en place pour ne pas dépendre de ce filtre.

## Tickets

| Ticket | Titre | Statut |
|---|---|---|
| [BIZ-267](tickets/01-payment-invoice-link.md) | Lien vers la facture depuis la vue Paiements | 🔄 |
