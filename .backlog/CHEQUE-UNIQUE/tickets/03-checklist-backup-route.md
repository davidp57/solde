# BIZ-273 — Checklist : « Vérifier la sauvegarde » ouvre la Supervision système

Status: 🔄 in-progress
Type: fix
Files: `backend/services/checklist_steps.py`, `tests/unit/test_checklist_service.py`

## What to build

- L'étape `check_backup` porte `route="system"` (Supervision système, où sont les sauvegardes) au lieu de `settings`.
- Le front n'a pas de table de correspondance propre : `ChecklistPanel` pousse la route nommée reçue de l'API.

## Acceptance criteria

- [x] Le lien de l'étape ouvre la Supervision système.

## Blocked by

None.
