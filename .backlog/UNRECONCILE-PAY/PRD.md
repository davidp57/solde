# Lot UNRECONCILE-PAY — Défaire depuis la Banque un rapprochement client tenu par un règlement

Status: ⬜ ready
Branch: feature/unreconcile-pay → PR → develop

## Problem Statement

Un virement client rapproché avec la mauvaise facture ne peut pas être corrigé dans l'application.
Les deux écrans se renvoient l'un à l'autre :

- **Banque → Défaire le rapprochement** refuse (`RECONCILED_VIA_PAYMENT`) et demande d'annuler le règlement.
- **Paiements → Annuler le règlement** refuse aussi (`PAYMENT_DEPOSITED`), parce qu'un virement créé depuis la Banque est marqué encaissé dès sa création.
  Sans ce premier refus, le lien avec la ligne bancaire en déclencherait un second (`PAYMENT_RECONCILED`), qui demande de détacher le règlement : aucun écran ne le permet.

La seule issue est une correction en base.
Le lot [UNRECONCILE](../UNRECONCILE/PRD.md) avait laissé ce cas hors de son périmètre, en comptant sur l'annulation de règlement ; or celle-ci ne couvre pas les virements.

## Solution

**Défaire le rapprochement**, dans le menu de la ligne bancaire, accepte aussi une ligne d'encaissement tenue par un ou plusieurs virements client.
La ligne redevient « à rapprocher » ; il suffit ensuite de la rapprocher avec la bonne facture.

Le sort du règlement dépend de son origine :

| Origine du virement client | Effet |
|---|---|
| Créé depuis la ligne bancaire | Le règlement et ses écritures sont supprimés, le statut de la facture est recalculé |
| Créé par un import Excel encore appliqué, puis lié à la ligne | Le règlement et ses écritures restent, seul le lien est retiré |

Un virement client ne se saisit pas à la main (`_validate_manual_client_payment_method`) : ces deux origines sont les seules.

## Implementation Decisions

- **Une ligne se défait en entier.** Si elle règle plusieurs factures, tous ses règlements sont traités, dans une seule transaction.
- **Origine** : lue dans `import_effects` (création d'un `payment`, effet encore appliqué). Rien ne la marque sur le règlement lui-même.
- **Exercice clôturé** : refus si la ligne ou l'un des règlements appartient à un exercice clôturé.
- **Rôles** : trésorier et administrateur, comme pour le dé-rapprochement actuel.
- **Confirmation** : la fenêtre nomme les factures touchées et dit si les règlements seront supprimés ou seulement détachés.
- **Audit** : l'entrée de dé-rapprochement porte les factures, les montants, et les règlements supprimés ou détachés.
- **`cancel_payment` ne change pas** : l'écran Paiements refuse toujours un virement encaissé. Son message indique désormais le chemin par la Banque.

## Out of Scope

- **Les règlements fournisseur.** Ils sont dans la même impasse, et la PR #193 ne la lève pas : elle refuse l'annulation d'un règlement lié au relevé. Extension à décider.
- Les rapprochements tenus par un bordereau de remise.
- Le changement direct de facture sur un règlement existant.

## Tickets

| Ticket | Titre | Statut |
|---|---|---|
| [BIZ-276](tickets/01-unreconcile-client-payment-backend.md) | Dé-rapprochement d'une ligne tenue par des virements client | ⬜ |
| [BIZ-277](tickets/02-unreconcile-client-payment-ui.md) | Confirmation détaillée et messages dans l'interface | ⬜ |
