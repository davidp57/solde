# TEC-266 — Étapes de la sauvegarde indépendantes

Status: ⬜ ready
Type: fix · P2
Files: `backend/services/backup_scheduler.py`, `tests/unit/test_backup_services.py`

## What to build

Une fois la sauvegarde de la base envoyée, le miroir des PDF, le miroir des pièces jointes et le ménage des anciennes sauvegardes s'exécutent chacun de leur côté : l'échec de l'un n'empêche pas les suivants.
Si l'envoi de la base échoue, le ménage n'est pas fait, comme aujourd'hui.

## Acceptance criteria

- [ ] Le miroir des PDF échoue → les pièces jointes sont envoyées et le ménage est fait.
- [ ] La sauvegarde est quand même signalée en échec, avec le nom de chaque étape en défaut.
- [ ] L'envoi de la base échoue → aucun ménage.
