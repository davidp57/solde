# TEC-265 — Liste Graph : journaliser le 400, réessayer, reprendre depuis le début

Status: ⬜ ready
Type: fix · P1
Files: `backend/services/backup_destination_service.py`, `tests/unit/test_backup_services.py`

## What to build

Dans `_graph_list_children_by_id`, quand une page suivante répond 400 :

1. journaliser le code et le message d'erreur de Graph, sans le jeton d'accès ni le `$skiptoken` de l'URL ;
2. réessayer la même page, après une attente ;
3. si le refus persiste, reprendre la liste depuis la première page, en repartant d'une liste vide ;
4. après un nombre d'essais limité, lever l'erreur.

Un 400 sur la première page reste une erreur immédiate.

## Acceptance criteria

- [ ] Test rouge avant correctif : un 400 sur la page 2, puis une réponse correcte → la liste est complète.
- [ ] Après une reprise depuis le début, aucun fichier n'est compté deux fois.
- [ ] Un 400 permanent finit par lever l'erreur, après un nombre d'essais borné.
- [ ] Le journal contient la raison donnée par Graph, et aucun jeton.
