# Lot BACKUP-MIRROR — Un refus de Graph pendant le miroir des PDF ne fait plus échouer la sauvegarde

Status: ⬜ ready
Branch: fix/backup-mirror → PR → develop

## Problem Statement

La sauvegarde nocturne échoue par intermittence : 6 nuits sur 26 en décembre 2026.
Les six fois, Microsoft Graph a répondu 400 en listant le dossier des PDF, sur une page suivante (`@odata.nextLink`), dans `_graph_list_children_by_id`.
La base, elle, a été créée, validée et envoyée à chaque fois ; les PDF en retard partent à la première nuit réussie.

1. **La raison du refus est inconnue.** `raise_for_status()` lève l'erreur sans que le corps de la réponse soit journalisé.
2. **Aucun nouvel essai.** `_graph_request` ne réessaie que 429, 500, 502, 503 et 504. La page refusée change d'une nuit à l'autre et la nuit suivante passe : l'erreur se comporte comme une erreur passagère.
3. **Un échec du miroir des PDF arrête tout ce qui suit.** Dans `backup_scheduler.py`, le miroir des pièces jointes et le ménage des anciennes sauvegardes sont dans le même `try` : ils ne sont pas faits cette nuit-là.

L'adressage du dossier par identifiant (correctif #144) est déjà en place : ce n'est pas le même défaut.

## Solution

- **TEC-265** : journaliser la réponse de Graph, réessayer la page refusée, puis reprendre la liste depuis le début, avec un nombre d'essais limité.
- **TEC-266** : rendre les étapes indépendantes. Un échec sur les PDF est signalé, mais les pièces jointes et le ménage se font quand même.

Rien ne prouve qu'un nouvel essai immédiat suffira. Le journal ajouté par TEC-265 donnera la raison du refus si l'erreur revient.

## Tickets

| Ticket | Titre | Statut |
|---|---|---|
| [TEC-265](tickets/01-graph-listing-retry.md) | Liste Graph : journaliser le 400, réessayer, reprendre depuis le début | ⬜ |
| [TEC-266](tickets/02-independent-mirror-steps.md) | Étapes de la sauvegarde indépendantes | ⬜ |
