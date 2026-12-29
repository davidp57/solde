# Lot SUPPLIER-ATTACH — Joindre un fichier dès la saisie d'une facture fournisseur

Status: ⬜ ready
Branch: feature/supplier-attach → PR → develop

## Problem Statement

La fenêtre de saisie d'une facture fournisseur ne permet pas de joindre le fichier reçu.
Il faut enregistrer la facture, la retrouver dans la liste, puis ouvrir **Joindre un fichier**.
Le manuel décrit pourtant déjà le fichier comme une étape facultative de la saisie.

## Solution

La fenêtre de saisie propose un champ facultatif pour choisir le fichier.
À l'enregistrement, la facture est créée, puis le fichier est envoyé par la route existante (`POST /api/invoices/{id}/file`).
Aucun changement côté serveur.

Idée notée pour plus tard : pas de version cible.

## Tickets

| Ticket | Titre | Statut |
|---|---|---|
| [BIZ-278](tickets/01-attach-file-on-entry.md) | Champ fichier dans la saisie d'une facture fournisseur | ⬜ |
