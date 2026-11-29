# BIZ-268 — Fusion et adoption par la date de confirmation du bordereau

Status: ✅ done
Type: fix
Files: `backend/services/bank_service.py`, `tests/unit/test_bank_service.py`

## What to build

`absorb_pending_deposit_transaction` retient une ligne provisoire quand la ligne du relevé est à 10 jours au plus de la date de la ligne provisoire (date du bordereau) **ou** de la date de confirmation du bordereau.
Le bordereau se retrouve avec `find_deposit_id_for_transaction`.
`_adopt_statement_row_for_deposit` applique la même règle dans l'autre sens.

## Acceptance criteria

- [x] Bordereau daté 23 jours avant la ligne du relevé, confirmé la veille : la ligne du relevé fusionne.
- [x] Hors des deux fenêtres : pas de fusion.
- [x] Deux candidats : pas de fusion (inchangé).
- [x] Relevé importé d'abord, bordereau ancien confirmé près de la date du relevé : la ligne du relevé est adoptée.

## Blocked by

None.
