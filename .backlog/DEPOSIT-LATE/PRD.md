# Lot DEPOSIT-LATE — Remise portée à la banque bien après la date du bordereau

Status: ✅ done
Branch: fix/deposit-late → PR → develop

## Problem Statement

Cas réel (prod, constaté le 29/11/2026) : le solde du compte courant était gonflé de 386 €.

- Les bordereaux #13 (espèces, 310 €) et #14 (chèques, 76 €) sont datés du 25/10 et du 26/10.
  Ils ont été portés à la banque et confirmés dans Solde le 17/11.
  `confirm_deposit` a créé les lignes provisoires 470 et 471, datées du bordereau (octobre).
- Le relevé importé le 28/11 apporte `VRST REF G30663A00` (+310 €, 17/11) et `REM CHQ N1483110` (+76 €, 18/11).
  `absorb_pending_deposit_transaction` ne les fusionne pas : la fenêtre de 10 jours est mesurée autour de la date du bordereau, et il y a 23 jours d'écart.
  Le doublon est silencieux : rien ne le signale à l'import.
- Les deux lignes provisoires ont ensuite été rapprochées à la main (« Rapprocher »).
  Ce geste est accepté, mais il les sort de la liste « Rattacher à un bordereau enregistré », qui devient vide.
  « Défaire le rapprochement » les refuse avec `RECONCILED_VIA_DEPOSIT` (« Passez par les actions du bordereau »), alors qu'aucune action du bordereau ne débloque la situation.
  C'est une impasse : il a fallu remettre `reconciled=0` en base.

Trois défauts s'additionnent :

1. La fusion automatique ignore la date de confirmation du bordereau, qui est la date à laquelle la remise est réellement partie à la banque.
2. Une fusion manquée ne se signale nulle part.
3. Une ligne provisoire de remise peut être rapprochée seule, et ce rapprochement la rend irréparable depuis l'interface.

## Solution

- **Fusion par la date de confirmation (BIZ-268).** La fusion automatique à l'import accepte une ligne du relevé proche de la date du bordereau **ou** de sa date de confirmation.
  Le bordereau se retrouve depuis la ligne provisoire (`find_deposit_id_for_transaction` : référence `DEP-…` ou description).
  La règle « exactement un candidat, sinon pas de fusion » et la fenêtre de 10 jours ne changent pas.
  L'adoption à la confirmation (`_adopt_statement_row_for_deposit`, cas miroir : relevé importé d'abord) suit la même règle, avec la date du jour comme date de confirmation.
- **Signalement à l'import (BIZ-269).** Quand une ligne de remise du relevé n'est pas fusionnée alors qu'une ligne provisoire du même type et du même montant attend, le résultat d'import le signale, sur le modèle des doublons probables (IMPORT-DUP).
  Le message dit quoi faire : « Rattacher à un bordereau enregistré » sur la ligne du relevé.
- **Une ligne provisoire ne se rapproche pas seule (BIZ-270).** Son rapprochement, c'est la fusion avec la ligne du relevé.
  `reconcile_transactions_bulk` et `PUT /transactions/{id}` (`reconciled: true`) la refusent avec le code `PROVISIONAL_DEPOSIT_LINE`.
  L'interface masque le bouton « Rapprocher » sur ces lignes et les exclut des rapprochements en masse.
  Pour réparer les états déjà piégés, `list_deposit_merge_candidates` accepte aussi une ligne provisoire rapprochée à la main, et « Défaire le rapprochement » l'accepte : une ligne provisoire encore `manual` n'a jamais été rapprochée par le bordereau lui-même, elle l'a été par le bouton.

## Garanties des lots précédents conservées

- DEPOSIT-MERGE : jamais de fusion sur plusieurs candidats ; jamais de fusion entre une remise de chèques et une remise d'espèces.
- DEPOSIT-MERGE-2 : la ligne provisoire reste datée du bordereau ; le rattachement manuel garde la ligne du bordereau et supprime la ligne du relevé.
- DEPOSIT-ADOPT : la ligne adoptée garde la date, la référence et la source de la banque.
- UNRECONCILE : une ligne qui **est** le bordereau (fusionnée ou adoptée, donc de source relevé) reste refusée avec `RECONCILED_VIA_DEPOSIT`.

## Tickets

| Ticket | Sujet | Statut |
|---|---|---|
| [BIZ-268](tickets/01-merge-on-confirmed-date.md) | Fusion et adoption par la date de confirmation | ✅ |
| [BIZ-269](tickets/02-report-unmerged-deposit.md) | Signaler à l'import une remise non fusionnée | ✅ |
| [BIZ-270](tickets/03-provisional-line-not-reconcilable.md) | Ligne provisoire : pas de rapprochement seul, réparation des états piégés | ✅ |
