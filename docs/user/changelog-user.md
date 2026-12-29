# Nouveautés de Solde ⚖️

Ce document présente les changements visibles dans l'application, version par version.

---

## Version 1.21.0 — 29 décembre 2026

### Trésorier

- **Corriger un virement rapproché avec la mauvaise facture** — dans l'écran **Banque**, **Défaire le rapprochement** (menu **⋯** de la ligne) fonctionne maintenant aussi pour un virement lié à une ou plusieurs factures.
  Une fenêtre indique d'abord les factures touchées, les montants, et ce que devient chaque règlement.
  Pour un virement **client**, le règlement est supprimé et la facture est de nouveau à régler : rapprochez ensuite la ligne avec la bonne facture.
  Pour un virement **fournisseur**, le règlement reste enregistré : s'il porte sur la mauvaise facture, un administrateur l'annule ensuite depuis la fiche de cette facture.
- **Facture partiellement payée** — quand on supprime le seul règlement d'une facture partiellement payée, elle redevient « à régler » au lieu de rester « partiellement payée ».
- **Virements fournisseur oubliés** — dans la séance de comptabilité, l'étape « Rapprocher » signale les virements fournisseur saisis qui ne sont toujours pas liés à leur ligne de relevé, par exemple : « … et 2 virement(s) fournisseur saisi(s) pas encore lié(s) au relevé ».
  Un virement qui reste dans cette liste a été oublié, ou saisi avec un montant différent de celui de la banque : dans ce cas, faites-le annuler par l'administrateur et ressaisissez-le avant de le lier.

### Administrateur

- **Annuler un règlement fournisseur saisi par erreur** — un virement, un chèque ou des espèces versés à un fournisseur s'annulent maintenant comme un règlement client, tant que le virement n'est pas lié à sa ligne de relevé.
  L'écran **Paiements** ne montre que les règlements clients : ouvrez la facture fournisseur (menu **⋯**, **Voir**) et cliquez sur la corbeille de la ligne du règlement.
  **Voir** est désormais proposé pour toutes les factures fournisseur, même sans pièce jointe.
  La facture repasse en attente, et le bon montant peut être ressaisi.
- **Les règlements venus de l'import Excel ne s'annulent plus ici** — les annuler à la main empêchait ensuite d'annuler l'import lui-même.
  La fenêtre d'annulation l'explique ; c'est l'annulation d'import qui les supprime.

## Version 1.20.0 — 29 novembre 2026

### Secrétaire

- **Bouton « Nouveau paiement » dans l'écran Paiements** — en haut de l'écran **Paiements**, sur ordinateur comme sur téléphone, un bouton ouvre le même assistant que la carte « Encoder un paiement » du tableau de bord : choisir la facture impayée, puis saisir le règlement.
  Le paiement enregistré apparaît aussitôt dans la liste.

- **Ouvrir la facture d'un paiement** — dans l'écran **Paiements**, le numéro de facture est maintenant un lien : un clic ouvre la facture.
  Le menu **⋯** de la ligne propose aussi **Voir la facture**.
  La facture s'ouvre même si elle appartient à l'exercice précédent.

- **Payer une facture fournisseur par virement** — la fenêtre « Enregistrer un règlement » d'une facture fournisseur propose maintenant **Virement**, en plus du chèque et des espèces.
  Vous enregistrez le virement le jour où vous le faites, et la facture passe aussitôt à « payée ».
  Quand le relevé arrive, rattachez la ligne de la banque au règlement avec **Lier à un règlement existant**, et non avec **Rapprocher** : la ligne serait marquée rapprochée sans être reliée au règlement, qui resterait en attente.
  Le montant doit être exact : un règlement fournisseur ne se modifie ni ne s'annule après coup, et la liaison ne propose que les virements du même montant que la ligne.
  Pour les factures clients, rien ne change : un virement reçu se crée toujours depuis le relevé.

- **Un chèque qui règle plusieurs factures compte pour un seul chèque** — quand un parent paie d'un seul chèque plusieurs factures, ce chèque apparaît maintenant sur une seule ligne dans les fenêtres de bordereau : « Chèque n° … — 180,00 € (2 factures) », avec le détail en dessous.
  Une seule case le coche ou le décoche en entier : on ne remet pas la moitié d'un chèque.
  Les compteurs « chèques à remettre » et le résumé des bordereaux en attente comptent les chèques, et non plus les règlements.

- **Tableau des bordereaux : une colonne « Chèques »** — dans l'écran **Banque**, la colonne « Paiements inclus » devient **Chèques** et compte les chèques d'un bordereau : un chèque qui règle deux factures compte pour un.
  Pour un bordereau d'espèces, elle affiche « — ».

- **Pas de chèque fournisseur sur un bordereau** — la fenêtre **Gérer le bordereau** proposait aussi les chèques payés à des fournisseurs ; elle ne propose plus que les chèques reçus de clients, comme **Nouveau bordereau**.
  L'application refuse désormais un chèque fournisseur sur un bordereau, même s'il arrive par un autre chemin.

### Trésorier

- **Remise portée à la banque longtemps après le bordereau** — un bordereau préparé un jour et porté à la banque plusieurs semaines plus tard est maintenant reconnu à l'import du relevé : Solde compare la ligne de la banque à la date du bordereau **et** au jour où vous l'avez confirmé.
  Quand Solde ne peut pas rattacher seul une remise du relevé à son bordereau, la fenêtre d'import le dit et liste ces remises sous **Remises à rattacher** : ouvrez **Rattacher à un bordereau enregistré** sur la ligne du relevé.
  La ligne qu'un bordereau confirmé ajoute au compte affiche **Attend le relevé** au lieu du bouton **Rapprocher** : elle se rapproche en la rattachant à la ligne du relevé, jamais seule, sinon la remise compterait deux fois dans le solde.
  Une telle ligne déjà rapprochée à la main peut maintenant être rattachée à sa ligne du relevé, ou dé-rapprochée.

- **Remises et relevé bancaire** — à l'import d'un relevé, une remise de chèques n'est plus rattachée par erreur à un bordereau d'espèces du même montant, et inversement. L'action **Rattacher à un bordereau enregistré** ne propose plus que des bordereaux de la même nature que la ligne.

- **Annuler un règlement en espèces** — l'annulation reste possible tant que les espèces sont en caisse. Dès qu'une remise d'espèces datée du jour du règlement ou après est confirmée, l'argent est considéré comme parti à la banque : l'annulation est refusée et la fenêtre l'explique, pour éviter de retirer de la caisse un montant qui n'y est plus.

- **Journal : clôture et report à nouveau séparés** — dans le **Journal** groupé, les écritures de clôture d'un exercice et le report à nouveau de l'exercice suivant formaient un seul groupe, à cheval sur deux exercices, avec un total qui mélangeait les deux. Le report à nouveau forme maintenant son propre groupe dans l'exercice qu'il ouvre, et le filtre par origine propose **Report à nouveau**.

### Administrateur

- **Séance de comptabilité : le lien « Vérifier la sauvegarde » ouvre la Supervision système**, là où sont les sauvegardes, et non plus les Paramètres.

## Version 1.19.0 — 24 octobre 2026

### Tous les utilisateurs

- **Laisser un message pour la compta** — une icône de bulle, en haut à droite, ouvre une petite fenêtre pour écrire un message au trésorier : une facture reçue à la main, un chèque mis de côté, une dépense à rembourser. Le message s'affiche en tête de sa prochaine séance de comptabilité, jusqu'à ce qu'il l'ait traité. Vous voyez vos messages en attente et pouvez les retirer tant qu'ils n'ont pas été traités.

- **Des messages d'erreur qui expliquent** — quand l'application refusait une action, elle affichait souvent « Une erreur est survenue », sans dire pourquoi. Elle donne maintenant la raison : opération déjà rapprochée, rôle insuffisant, serveur injoignable, etc.

- **Avertissement avant un rapprochement « à vide »** — rapprocher une ligne en « Autre crédit », « Autre débit », « Paiement client » ou « Paiement fournisseur » avec le bouton **Rapprocher** ne passe aucune écriture comptable. L'application le signale désormais et propose de créer ou de rattacher plutôt le règlement de la facture.

- **Catégorie des opérations bancaires** — créer ou rattacher un règlement depuis une ligne du relevé met désormais sa catégorie à « Paiement client » ou « Paiement fournisseur ». Sur une opération rapprochée directement, le crayon de la catégorie devient un **cadenas** : un clic explique comment la corriger (défaire d'abord le rapprochement, ce que seul un trésorier peut faire). Une opération rapprochée par un règlement ou un bordereau reste modifiable.

- **Barre latérale allégée** — les boutons séance de comptabilité, mode clair/sombre et déconnexion, ainsi que votre nom, apparaissaient deux fois : en haut de l'écran et en bas de la barre de gauche. Ils restent seulement en haut.

- **Sauvegarde OneDrive réparée** (administrateur) — la sauvegarde automatique se terminait en erreur toutes les nuits, alors que la base de données partait bien et se validait sans problème. C'est la copie des factures PDF qui échouait, et elle échouait **avant d'envoyer quoi que ce soit** : les PDF n'étaient donc plus sauvegardés depuis que leur nombre avait dépassé un certain seuil. Le retard est rattrapé automatiquement à la sauvegarde suivante (comptez un envoi plus long, une seule fois). En prime, un échec de sauvegarde indique maintenant **quelle étape** a échoué, au lieu d'une erreur technique sans contexte, et l'application patiente puis réessaie quand OneDrive se déclare temporairement surchargé — auparavant la sauvegarde s'arrêtait net.

- **Factures et paiements se mettent à jour immédiatement** — comme l'écran Documents, ces écrans ne montraient pas toujours le résultat d'une action (facture créée, supprimée, règlement annulé) sans recharger la page. C'est corrigé pour les trois écrans.

- **Aperçu des documents** — l'icône œil affiche le document directement dans l'application : PDF, images, Markdown mis en forme et fichiers texte. Les formats que le navigateur ne sait pas afficher (Word, Excel) restent en téléchargement seul.

- **Documents Markdown acceptés** — les fichiers `.md` (ainsi que `.json`, `.xml` et `.log`) étaient refusés au dépôt.
- **Le document déposé apparaît immédiatement** — la liste ne se mettait pas toujours à jour après un dépôt, alors que le fichier était bien enregistré. Elle s'appuie maintenant sur la réponse du serveur au lieu de l'interroger une seconde fois. Idem après une modification ou une suppression.

- **Nouvel espace « Documents »** — pour ranger dans l'application les pièces qui n'ont leur place nulle part ailleurs : statuts, procès-verbaux d'assemblée générale, attestations, bilans signés. Chaque document reçoit un titre, éventuellement un exercice et des étiquettes, et se retrouve ensuite par recherche ou par filtre. Tout le monde peut consulter et télécharger ; le dépôt et la suppression sont réservés aux gestionnaires et aux trésoriers.

### Secrétaire

- **Un règlement en espèces demande maintenant de saisir le montant** — jusqu'ici, le montant proposé était le solde de la facture : il suffisait de valider, même sans avoir compté l'argent. Pour les espèces, le champ se vide désormais et attend le montant réellement compté. Un bouton **« Reporter le solde dû »** reste disponible quand les deux coïncident, et l'application indique juste en dessous ce que le règlement va faire au solde de la caisse. Rien ne change pour les chèques, dont le montant est écrit sur le chèque.

- **Écran Paiements : une colonne « Facture »** — le numéro de facture disparaissait pour les règlements par virement, masqué par le libellé de la banque. Il dispose maintenant de sa propre colonne, triable et filtrable, également reprise dans la recherche, l'export Excel et la fenêtre de modification d'un règlement.

- **« Tout l'historique » sur les écrans Factures et Paiements** — comme pour la caisse, un bouton permet d'afficher les factures et les règlements sans se limiter à l'exercice sélectionné. Utile en début d'exercice, quand une saisie datée du nouvel exercice n'apparaît encore nulle part.

- **Caisse : bouton « Tout l'historique »** — pour afficher le journal et les comptages sans se limiter à l'exercice sélectionné. Pratique pour retrouver une saisie faite hors période.

- **Alerte si la date ne tombe dans aucun exercice** — en saisissant une entrée de caisse, un comptage, une opération bancaire ou un règlement de facture, un message apparaît si la date choisie n'appartient à aucun exercice comptable. C'est le piège classique en début d'exercice : la saisie est enregistrée, mais elle n'apparaît dans aucun écran filtré par exercice. Le message n'empêche pas d'enregistrer — il vous invite à créer l'exercice ou à corriger la date.

- **Comptage de caisse : le total s'affiche pendant la saisie** — plus besoin d'enregistrer pour savoir ce qu'on a compté. Le dialogue affiche en direct le total des billets et des pièces, ainsi que l'**écart avec le solde théorique** de la caisse : si tout concorde, l'écart est à zéro et apparaît en vert.

- **Caisse : l'origine d'un règlement est enfin juste** — un règlement de facture fournisseur payé en espèces s'affichait comme « Paiement client » dans le journal de caisse. Le mouvement était pourtant bien enregistré en sortie : seul l'intitulé était trompeur. La colonne distingue maintenant « Règlement client » et « Règlement fournisseur ».

### Trésorier

- **L'import d'un fichier Gestion contenant des salaires fonctionne de nouveau** — depuis mai, un import qui apportait les salaires d'un mois pas encore enregistré s'arrêtait en erreur sur la feuille des salaires : l'application donnait le même numéro à toutes les écritures de salaire, et la base, qui interdit les doublons de numéro, les refusait. Les écritures déjà enregistrées ne sont pas touchées.

- **Défaire un rapprochement** — jusqu'ici, rapprocher était sans retour, et c'est le rapprochement qui verrouille tout le reste : une opération rapprochée ne pouvait plus être ni corrigée ni supprimée, même quand elle n'avait généré aucune écriture. Le menu **…** d'une ligne rapprochée propose maintenant **« Défaire le rapprochement »** : l'opération repasse « à rapprocher » et les écritures produites par ce rapprochement sont supprimées. Réservé au trésorier et à l'administrateur. Trois cas restent refusés, et le message vous dit alors par où passer : quand le rapprochement tient à un **règlement** (c'est le règlement qu'il faut annuler), quand il tient à un **bordereau de remise** (passez par les actions du bordereau), et quand l'opération appartient à un **exercice clôturé**.

- **Une opération importée en double peut enfin être supprimée, et l'import vous la signale** — le solde du compte d'épargne affiché dans l'écran Banque annonçait 39 820,46 € alors que la banque et la balance comptable disaient 42 820,46 €. Le virement de 3 000 € du 1er mai y figurait deux fois : une première saisie à la main, puis la même opération ramenée par l'import du relevé sous le libellé de la banque. Et aucune des deux ne pouvait être supprimée — la suppression n'était possible que sur les opérations saisies à la main et non rapprochées. Deux changements : (1) une opération venue d'un import de relevé peut être supprimée tant qu'elle n'est pas rapprochée ; (2) quand un import ramène une opération qui ressemble à une opération déjà enregistrée — même compte, même montant, à trois jours près — la fenêtre d'import **reste ouverte** et vous montre les deux lignes côte à côte, avec un bouton pour supprimer celle qui est en trop. L'application ne choisit jamais à votre place : les deux lignes sont importées, à vous de dire laquelle part (gardez plutôt celle qui porte la référence de la banque). Les opérations issues d'un import Excel restent protégées, et une opération importée n'est toujours pas modifiable. *Votre comptabilité n'était pas touchée : sur un virement entre vos deux comptes, les écritures ne sont produites que depuis le compte courant, donc une ligne d'épargne en trop ne change rien à la balance. C'est aussi pour cela que l'écart est resté invisible deux mois : sur le livret, le relevé et la comptabilité ne se comparent nulle part.*

- **Le compteur d'opérations à rapprocher ne compte plus l'historique** — il annonçait plus de deux cents opérations non rapprochées, dont l'écrasante majorité venait de la reprise de l'historique à la mise en service et n'a jamais eu vocation à être rapprochée. Il ne compte plus que les opérations venues d'un relevé et datées du mois traité ou avant ; les remises que vous avez enregistrées en attendant leur relevé sont indiquées à part.

- **Nouveau : la séance de comptabilité** — un bouton dans le bandeau, présent sur tous les écrans, ouvre dans un panneau latéral (qui peut rester ouvert pendant que vous travaillez) la liste des gestes du mois dans l'ordre : saisie, paies, un seul passage à la banque en ligne (virements *et* téléchargement du relevé), traitement du relevé, caisse (les mouvements du tiroir puis le comptage), bordereaux de remise, clôture. Vous cochez au fur et à mesure, depuis l'écran où vous travaillez ; l'état est conservé et vous le retrouvez d'un poste à l'autre, y compris après une interruption. Les étapes qui se font ailleurs (plateforme de paie, site de la banque) sont marquées d'une flèche : personne ne peut les constater à votre place. Certaines étapes affichent une indication — « Dernier import le 01/09, 12 opérations », « Chèques à remettre : 2, soit 234,00 € » — mais rien n'est jamais coché automatiquement : la liste sert à vérifier, pas à enregistrer. En fin de séance, le bouton **Clôturer** récapitule ce qui n'a pas été fait avant de confirmer, et ce qui reste est signalé le mois suivant.

- **Une remise en banque confirmée en retard ne fait plus doublon** — l'opération ajoutée au journal quand vous confirmez un bordereau portait la date du jour où vous cliquiez, et non celle où vous aviez porté les chèques ou les espèces à la banque. Si vous confirmiez quelques jours plus tard, l'application ne reconnaissait plus l'opération du relevé et vous vous retrouviez avec deux lignes pour un seul mouvement. Elle porte désormais **la date du bordereau**, et le rapprochement tolère un décalage plus large.

- **Confirmer un bordereau ne crée plus de ligne en double** — si vous aviez déjà importé le relevé, confirmer le bordereau ajoutait une seconde opération pour le même mouvement, et votre solde grimpait du montant de la remise jusqu'à ce que vous rattachiez les deux à la main. L'application reconnaît maintenant l'opération du relevé au moment de la confirmation : elle la renomme du nom du bordereau et la marque rapprochée. Plus rien à faire.

- **Une remise rattachée est rapprochée toute seule** — une fois les deux lignes réunies, il n'y avait plus rien à décider, mais il fallait quand même cliquer sur « Rapprocher ». C'est fait automatiquement, et la colonne *Réf. comptable* indique désormais le bordereau.

- **La fenêtre « Confirmer le dépôt » se referme enfin** — après avoir cliqué sur « Confirmer le dépôt », la demande de confirmation restait affichée, comme si rien ne s'était passé. Le bordereau était pourtant bien confirmé, et re-valider affichait une erreur. Deux fenêtres de confirmation se superposaient ; il n'y en a plus qu'une.

- **Rattacher une remise du relevé à son bordereau** — quand le rapprochement automatique n'a quand même pas eu lieu (deux remises du même montant, par exemple), inutile de supprimer une ligne : sur la ligne venue du relevé, le menu **…** propose **« Rattacher à un bordereau enregistré »**. Vous choisissez le bordereau, les deux lignes n'en font plus qu'une — elle garde le nom du bordereau et prend la date et la référence de la banque. Si le bordereau n'est **pas encore confirmé**, aucune opération n'existe pour lui : le dialogue vous le dit et vous indique lequel confirmer, au lieu de répondre qu'il n'y a rien.

- **Les téléchargements fonctionnent à nouveau** — cliquer sur un export renvoyait un message « Not authenticated » au lieu du fichier. Cela touchait les exports CSV du bilan et du journal, les nouveaux exports PDF et le téléchargement des documents.
- **Écrans Bilan et Compte de résultat harmonisés** — même barre d'actions sur les deux, avec le sélecteur d'exercice et les trois exports (CSV, PDF, Excel) réunis en haut. Le compte de résultat gagne l'export CSV qui lui manquait.

- **Bilan et compte de résultat en PDF** — un bouton « Exporter PDF » sur chacun des deux écrans produit un document mis en page, avec l'en-tête de l'association, la période de l'exercice et la mention « clôturé » ou « en cours ». C'est le document à ranger dans les archives comptables ou à transmettre.

- **Compte de résultat d'un exercice clôturé enfin lisible** — il s'affichait entièrement à zéro, à l'écran comme à l'export, dès que l'exercice était clôturé. La clôture solde les comptes de charges et de produits, et ce solde était compté dans le total : le document devenait vide au moment précis où on en a besoin.

- **Total du passif corrigé** — le bilan affichait un actif positif face à un passif négatif du même montant. Les deux colonnes se lisent maintenant en positif, avec des totaux égaux.

- **Banque : bouton « Tout l'historique »** — pour afficher les opérations et les remises sans se limiter à l'exercice sélectionné. Indispensable après un import de relevé contenant des opérations du nouvel exercice, qui n'apparaissaient nulle part.

- **Factures fournisseur enfin comptabilisées** — une facture fournisseur saisie dans l'application ne générait aucune écriture comptable : seul son règlement en produisait une. Les charges étaient donc sous-évaluées et le compte fournisseur affichait un solde anormal. C'est corrigé pour les nouvelles factures, et l'action « Régénérer les écritures comptables » est désormais proposée sur les factures fournisseur pour rattraper les anciennes.
- **Comptes manquants signalés avant la clôture** — si une écriture utilise un compte absent du plan comptable, la fenêtre de clôture le signale avec son solde. Un tel compte n'est ni soldé ni reporté et fausse l'équilibre de l'exercice sans que rien ne l'indique. Le plan comptable se complète également tout seul au démarrage avec les comptes standard manquants.
- **Messages d'erreur explicites sur les exercices** — quand une clôture ou une ouverture d'exercice est refusée, la raison exacte s'affiche désormais, au lieu du message générique « une erreur est survenue » qui obligeait à deviner.

- **Clôture d'exercice corrigée** — l'écriture de clôture ne soldait pas les comptes de charges et de produits, n'avait pas de contrepartie et portait le résultat à l'envers. Conséquence : l'exercice clôturé et le suivant se retrouvaient déséquilibrés. La clôture produit désormais une écriture complète et équilibrée, et le résultat est enregistré dans le bon sens (excédent au crédit du compte 120000, déficit au débit du 129000).
- **Ouverture d'exercice protégée** — si les soldes à reporter ne s'équilibrent pas, l'ouverture est refusée avec un message expliquant qu'il faut d'abord vérifier la clôture, plutôt que de démarrer l'exercice sur une balance fausse.

- **Plus besoin de recharger la page après une action sur un exercice** — créer, clôturer ou ouvrir un exercice met maintenant à jour le sélecteur d'exercice en haut de l'écran immédiatement. Auparavant il fallait appuyer sur F5 pour que le nouvel exercice apparaisse.

- **Ouverture d'un nouvel exercice réparée** — l'action « Ouvrir le prochain exercice » échouait avec une erreur technique dès qu'il y avait plusieurs soldes à reporter (banque, caisse, créances…), rendant la bascule impossible. Corrigé.

- **Remises sur facture correctement comptabilisées** — une remise saisie sur une facture (ligne à montant négatif) pouvait être ignorée dans les écritures comptables, laissant une balance déséquilibrée du montant de la remise. Le problème n'apparaissait qu'à la clôture, sans indication de la facture en cause.
- **Avertissement de clôture plus juste** — le message sur les écritures non rattachées à un exercice ne signale plus que celles **datées dans la période que vous clôturez**. Les écritures plus anciennes ou postérieures, qui ne concernent pas cette clôture, n'y figurent plus, et les documents en cause sont nommés.
- **Vérifications de clôture plus utiles** — quand la balance est déséquilibrée, la fenêtre de clôture indique maintenant **quelles écritures** posent problème et de combien, au lieu d'un simple total.

- **Passer d'un exercice au suivant sans perdre les soldes** — une fois un exercice clôturé, sa ligne propose **« Ouvrir le prochain exercice »**. Cette action crée le nouvel exercice **et reporte les soldes** de banque, caisse, créances clients et dettes fournisseurs. Le nom et les dates sont pré-remplis dans la continuité du précédent.
- **Attention au bouton « Nouvel exercice »** — il crée une période vide, **sans reprise des soldes**. Pour un changement d'exercice, passez toujours par « Ouvrir le prochain exercice ». Le manuel décrit la procédure complète de fin d'exercice.
- **Voir ce qui cloche avant de clôturer** — la fenêtre de clôture affiche maintenant les vérifications : balance déséquilibrée, écritures sans exercice associé. Elles ne bloquent pas la clôture, mais ce qu'elles signalent sera figé.
- **Plus de chevauchement possible** — créer un exercice dont les dates empiètent sur un exercice existant est désormais refusé, avec le nom de l'exercice en conflit.
- **Soldes bancaires justes après suppression d'une opération** — supprimer une opération dans l'écran Banque laissait affichés les anciens soldes des lignes suivantes, comme si le compte était faux du montant supprimé. Les données en base étaient correctes ; seul l'affichage était périmé. La liste est maintenant rechargée automatiquement.
- **Vos remises n'apparaissent plus en double** — jusqu'ici, confirmer un bordereau créait une opération bancaire, et l'import du relevé en créait une seconde pour le même mouvement : il fallait supprimer l'une des deux à la main, sinon le solde était faux. L'import reconnaît maintenant la remise déjà enregistrée et la complète avec les informations de la banque, au lieu de la dupliquer. Le message de fin d'import précise combien de remises ont été ainsi rapprochées.
- Si deux remises du même montant tombent la même semaine, l'application ne devine pas : elle importe normalement, et vous gardez la main.

### Administrateur

- **Journal d'audit lisible et cherchable** — chaque entrée nomme désormais ce qui a été touché (« 15/03/2026 · 150,00 € · VIR DUPONT », « F-2026-012 · Marie Dupont »), même si l'élément a été supprimé depuis, et le détail s'affiche en clair au lieu d'un code technique. Un champ de recherche et des filtres par domaine et par période donnent accès à tout l'historique — l'écran ne montrait jusqu'ici que les 50 dernières actions. Un « Tout rapprocher » liste les opérations qu'il a rapprochées.

- **Envoi d'e-mails : un seul réglage de sécurité pour tous les envois** — l'interrupteur « Utiliser TLS » des paramètres SMTP n'avait pas le même effet sur l'envoi de factures que sur le mailing adhérents et sur l'alerte d'échec de sauvegarde : selon le réglage, l'un ou l'autre échouait. Il est remplacé par un choix **« Sécurité de la connexion »** — STARTTLS (port 587), SSL/TLS (port 465) ou Aucune (relais local sans identifiant) — qui vaut pour tous les envois. Votre réglage actuel est repris automatiquement, à l'identique pour l'envoi de factures. Et si l'alerte d'échec de sauvegarde ne peut pas partir, la raison apparaît désormais dans l'état de la sauvegarde au lieu de passer inaperçue.

- **Annuler un règlement en espèces** — une erreur de saisie sur un règlement en espèces (mauvaise facture, mauvais montant) était définitive : l'application refusait l'annulation en indiquant, à tort, que l'argent était déjà arrivé en banque. Les règlements en espèces sont désormais annulables tant qu'ils n'ont pas été rapprochés d'une opération bancaire ; le mouvement de caisse correspondant est retiré en même temps et le solde de caisse est recalculé.

- **Reconstruire les écritures d'une facture** — depuis le menu **⋯** d'une facture, l'action « Régénérer les écritures comptables » recrée ses écritures à partir des règles en vigueur. Utile après une correction de l'application : les factures déjà enregistrées gardent sinon leurs anciennes écritures. Sans effet sur un exercice clôturé.

- **Sécurité renforcée** — trois failles ont été corrigées, dont une qui permettait de lire des fichiers du serveur sans être connecté. Le mot de passe d'envoi d'e-mails et la clé de l'assistant de chat n'apparaissent plus dans les journaux de l'application (les journaux déjà écrits ne sont pas effacés). La bibliothèque des jetons de connexion, presque plus maintenue, est remplacée sans déconnecter personne ; seul l'assistant de chat peut afficher une erreur au premier message dans l'heure qui suit la mise à jour, et recharger la page suffit.

## Version 1.10.0 — 3 août 2026

### Administrateur

- **Annuler un règlement saisi par erreur** — un règlement qui n'est pas encore arrivé sur le compte bancaire (typiquement un chèque client dont la remise n'est pas confirmée) peut désormais être annulé depuis l'écran **Paiements**, via le menu **⋯** de la ligne. La facture repasse alors en attente de règlement, prête pour une nouvelle saisie. Utile quand plusieurs chèques réglant une même facture ont été saisis comme un seul règlement.
- **Voir l'effet avant de valider** — la fenêtre de confirmation indique le montant qui sera supprimé et, si le chèque figure dans un bordereau de remise, le nouveau total de ce bordereau — ou sa suppression s'il ne contenait que ce chèque.
- **Comprendre un refus** — quand l'annulation n'est pas possible (règlement déjà encaissé, espèces, virement, règlement rapproché avec une opération bancaire, exercice clôturé), la raison est affichée explicitement.

### Trésorier

- **Vos bordereaux de remise peuvent évoluer** — l'annulation d'un chèque par l'administrateur retire ce chèque du bordereau de remise en préparation : son total est recalculé, et le bordereau est supprimé s'il ne contenait que ce chèque. Les bordereaux déjà confirmés ne sont jamais touchés.

### Secrétaire

- **Une erreur de saisie n'est plus définitive** — un règlement reste non modifiable, mais si vous vous êtes trompé (mauvais montant, plusieurs chèques saisis en un seul), demandez son annulation à l'administrateur : vous pourrez ensuite saisir les règlements corrects.

## Version 1.9.1 — 30 juin 2026

### Tous les utilisateurs

- **Tableau de bord : « Recettes/Dépenses du mois » justes** — ces deux indicateurs pouvaient afficher 0 € (ils montraient le dernier mois de l'exercice, souvent encore à venir, au lieu du mois en cours). Ils reflètent désormais bien le mois courant.

### Secrétaire

- **Saisie des salaires plus sûre** — le « Net à payer » se remplit automatiquement à partir du brut et des cotisations, tout en restant modifiable, et une paie ne peut plus être enregistrée avec un net à zéro.

### Trésorier

- **Correction d'un salaire répercutée en comptabilité** — modifier le montant d'un salaire déjà saisi met à jour automatiquement ses écritures, y compris le paiement en banque, ce qui évite qu'un règlement manque dans le compte banque.

---

## Version 1.9.0 — 29 juin 2026

### Tous les utilisateurs

- **Tableaux mieux affichés sur grand écran** : les écrans riches en colonnes (Banque, comptabilité…) utilisent désormais toute la largeur disponible. Fini la barre de défilement horizontale et les libellés écrasés sur les grands écrans.

### Secrétaire

- **Relances des factures impayées** : depuis la liste des factures en retard, le bouton « Relancer » envoie un e-mail de rappel au texte dédié (distinct du premier envoi de la facture), modifiable avant l'envoi. Chaque relance est datée et la date de la dernière apparaît dans une nouvelle colonne « Dernière relance ». Deux modèles personnalisables (premier rappel et relances suivantes) sont disponibles dans **Paramètres › Communication**.
- **Vue « En retard » plus juste** : les créances passées en « irrécouvrable » ne polluent plus la liste ni le montant « Restant en retard ». Un bouton permet de basculer pour consulter, à la place, l'ensemble des factures irrécouvrables.

### Administrateur

- **Sauvegardes plus légères** : une nouvelle option (Système › Sauvegardes, désactivée par défaut) permet de ne sauvegarder que les PDFs « irremplaçables » — factures archivées et pièces importées. Les PDFs des autres factures sont recréés automatiquement à la consultation, ce qui réduit l'espace utilisé sur la destination distante. *(Un PDF recréé peut avoir une apparence légèrement différente si le modèle a changé ; il n'a pas de valeur légale.)*

---

## Version 1.8.1 — 23 juin 2026

Nouveauté d'envoi d'emails aux adhérents, sauvegardes plus économes, et correction du tableau de bord.

### Secrétaire

- **Email aux adhérents** : depuis l'écran Contacts, un assistant permet d'écrire à tous les adhérents actifs (ceux ayant eu une facture ou un paiement récents). On choisit la période, on ajuste la liste des destinataires (tous cochés par défaut), puis on rédige le message — avec les variables `{prenom}` et `{nom}`. Un récapitulatif indique les envois réussis et les échecs.

### Trésorier

- **Tableau de bord** : le compteur « À rapprocher » de la file « À traiter » affiche désormais le bon nombre (limité à l'exercice courant), au lieu d'un total gonflé par l'historique.

### Administrateur

- **Sauvegardes** : l'espace occupé sur la destination (OneDrive) ne grossit plus sans fin — les anciennes sauvegardes sont automatiquement purgées (5 conservées) et les PDFs ne sont plus dupliqués à chaque sauvegarde. *(Au premier backup après mise à jour, la destination se réorganise automatiquement.)*

---

## Version 1.8.0 — 21 juin 2026

Refonte complète de l'interface de Solde : plus claire, organisée par action à mener, avec un mode sombre et un affichage adapté au mobile et à la tablette.

### Tous les utilisateurs

- Nouvelle interface plus lisible, mettant en avant ce qui demande votre attention.
- **Mode sombre** activable d'un clic (icône lune/soleil), mémorisé.
- Application confortable sur **mobile et tablette** (navigation adaptée, tableaux affichés en cartes).
- Sur les listes, une **action principale claire** par ligne et un menu « ⋯ » pour le reste ; les actions sensibles (suppression…) sont mises à part.

### Secrétaire

- Factures clients et fournisseurs réunies dans un **même espace**, avec une bascule entre les deux.
- Vue « entonnoir » indiquant ce qu'il **reste à encaisser / à payer**.
- **Filtres rapides** par statut (Toutes, En retard, Impayées, Brouillons, Payées) avec compteurs.

### Trésorier

- **Tableau de bord** repensé : trésorerie nette mise en avant, évolution, et une file **« À traiter »** (impayés, retards, chèques à déposer, opérations à rapprocher) qui mène directement à l'écran filtré.
- Nouveau repère **« À rapprocher »** ouvrant la banque déjà filtrée sur les opérations non rapprochées.

### Administrateur

- **Paramètres** réorganisés en 4 onglets, avec enregistrement par section.
- **Supervision** en 2 onglets (état & surveillance / sauvegardes & restauration) ; la restauration de base est mieux sécurisée.
- **Utilisateurs** : vue des rôles avec compteurs, filtres rapides, et repère « vous » sur votre ligne.

---

## Version 1.7.5 — 30 mai 2026

### Tous les utilisateurs

#### Sauvegardes
- Les fichiers PDF des factures (répertoire `data/pdfs`) sont désormais inclus dans chaque sauvegarde automatique envoyée vers les destinations distantes.

#### Factures client — lignes de remise
- Il est désormais possible de saisir un **prix unitaire négatif** sur une ligne de facture (par exemple pour une remise ou un trop-perçu à déduire). Un message d'erreur s'affiche si le total de la facture devient négatif, et la validation reste bloquée tant que ce total n'est pas positif.

---

## Version 1.7.3 — 14 mai 2026

### Tous les utilisateurs

#### Contacts — corrections d'affichage
- Le nom complet du contact s'affiche correctement (NOM Prénom) dans le dialogue de fusion, sans espace superflu.
- L'aperçu d'une facture en PDF sur iPhone/iPad ouvre désormais le document dans un nouvel onglet au lieu d'afficher un espace vide.

### Administrateur

#### Contacts — droits d'accès et saisie
- Le bouton « Fusionner » dans la liste des contacts n'est désormais visible que par les administrateurs, conformément aux droits de l'action.
- Le nom d'un contact est automatiquement mis en **majuscules** et débarrassé des espaces superflus lors de la création ou de la modification.

---

## Version 1.7.2 — 12 mai 2026

### Tous les utilisateurs

#### Listes — limite d'affichage configurable
- Par défaut, chaque grande liste (factures, paiements, contacts, salaires, transactions bancaires) n'affiche désormais que les **500 premiers éléments**.
- Une **bannière d'avertissement** apparaît en haut de la liste quand des éléments sont masqués, avec un lien **« Désactiver la limite »** pour tout charger d'un clic.
- Une fois la limite désactivée, une **notice discrète** indique qu'un chargement jusqu'à **5 000 éléments** est appliqué, avec la possibilité de **réactiver la limite**.
- Ce réglage est **propre à chaque navigateur / onglet** : il s'efface à la fermeture de l'onglet.

#### Contacts — fusion des doublons
- Un dialogue de **fusion de contacts** permet de regrouper deux fiches en une seule quand un doublon est détecté.
- Les informations utiles sont conservées sur la fiche finale et l'historique (factures/paiements) reste rattaché au contact conservé.

### Administrateur

#### Paramètres — limite d'affichage
- La **valeur de la limite** est configurable dans Paramètres > Association (champ *Limite d'affichage par défaut*).
- Valeur **0** = chargement jusqu'à **5 000 éléments** par requête.
- La modification s'applique immédiatement pour tous les utilisateurs dès leur prochaine visite.

#### Sauvegarde OneDrive
- L'autorisation OneDrive repose désormais sur un **code d'appareil** (device code), mieux adaptée aux déploiements Docker/NAS sans navigateur intégré.
- Le transfert vers OneDrive est géré directement via l'API Microsoft, avec un suivi d'état plus fiable dans l'interface.

---

## Version 1.7.1 *(à venir)*

### Secrétaire

#### Factures historiques (import Word) et archivées
- Nouveau script d'import des factures historiques depuis des documents Word (`.docx`), avec reprise des factures déjà payées.
- Les factures historiques importées depuis Word reprennent correctement le montant déjà réglé : le reste dû est affiché à **0 €** quand la facture était déjà payée.
- Quand un PDF existe déjà pour une facture importée, il est réutilisé directement pour l'aperçu au lieu de repasser par le document Word.
- L'aperçu PDF masque désormais le volet latéral des pages quand le navigateur autorise ce réglage.

### Tous les utilisateurs

#### Export Excel
- Un bouton **« Exporter Excel »** est disponible dans toutes les grandes listes : factures fournisseur, paiements, contacts, employés, salaires, mouvements de caisse, transactions bancaires, exercices comptables, plan comptable, règles comptables, journal, grand livre, balance, bilan, compte de résultat.
- L'export télécharge uniquement les **lignes affichées après filtrage**, au format `.xlsx` directement lisible dans Excel ou LibreOffice Calc.

### Secrétaire

#### Factures client — Archivage
- Un nouveau statut **« Archivée »** est disponible pour les factures intégralement réglées. Une facture archivée ne peut plus être modifiée.
- Bouton **« Archiver la sélection »** dans la barre d'outils de la liste des factures client : archive d'un coup toutes les factures payées actuellement visibles.
- Sur une facture archivée, un bouton **« Télécharger le document »** permet de récupérer le fichier Word d'origine (si disponible).

---

## Version 1.7.0 *(à venir)*

### Administrateur

#### Paramètres — Sauvegarde automatique (nouvelle fonctionnalité)
- Nouveau panneau **« Sauvegarde automatique »** dans les paramètres (visible uniquement par les administrateurs).
- Il est possible d'**activer ou désactiver** les sauvegardes automatiques et de choisir leur fréquence :
  - **Quotidien (heure fixe)** : la sauvegarde se déclenche chaque jour à l'heure choisie (format HH:MM).
  - **Toutes les N heures** : sauvegarde répétée selon un intervalle en heures.
  - **Expression cron** : planning avancé personnalisé.
- Par défaut, seul le **dernier fichier de sauvegarde** (snapshot de la base) est envoyé vers la destination. L'option **« Inclure tous les fichiers de sauvegarde précédents »** permet d'envoyer l'intégralité des sauvegardes disponibles.
- Le **statut du dernier enregistrement** (date, heure, succès ou échec) est visible en temps réel, y compris lorsque la sauvegarde a été déclenchée automatiquement — le spinner apparaît dans les 10 secondes suivant le démarrage.
- Il est possible d'ajouter plusieurs **destinations de sauvegarde** : dossier local sur le serveur, partage réseau (SMB/NAS), ou OneDrive.
- Chaque destination peut être **testée** (connexion vérifiée) avant d'être activée.
- La liste des sauvegardes disponibles permet de **tester la restauration** (vérification de l'intégrité du fichier) ou de **restaurer** une sauvegarde précédente.
- Une **notification par e-mail** peut être activée pour prévenir en cas d'échec de sauvegarde.

---

## Version 1.6.0 — 5 mai 2026

### Tous les utilisateurs

#### Factures — vue sur téléphone
- Les **tuiles de factures client** sont allégées : la ligne de catégorie est retirée pour éviter les cartes trop hautes.
- Les **tuiles de factures fournisseur** regroupent la référence et le trombone sur une seule ligne.
- La **fenêtre de prévisualisation d'une facture fournisseur** s'affiche mieux sur mobile : date, échéance et référence sur lignes séparées ; boutons réduits aux icônes ; totaux non tronqués.

### Trésorier

#### Banque — Dépôts en attente
- Le bouton **« Confirmer le dépôt »** est remplacé par un bouton **« Actions »** qui ouvre une fenêtre de gestion complète.
- Depuis cette fenêtre, il est possible de **retirer des chèques** d'un bordereau existant, ou de **modifier les coupures** d'un dépôt espèces.
- Quatre actions disponibles : annuler les changements, enregistrer les changements sans confirmer, **annuler le dépôt** (les règlements sont libérés), ou **confirmer le dépôt**.
- Une confirmation est demandée avant d'annuler ou de valider définitivement un dépôt.
- Le total d'un dépôt espèces est désormais **calculé automatiquement** depuis les coupures saisies — il n'est plus possible de saisir un montant total incohérent avec le détail.

### Administrateur

#### Supervision — Cohérence des données
- Nouveau panneau **« Paiements chèques incohérents »** : liste les chèques marqués comme remis mais sans date de remise (état pouvant résulter d'un import Excel ancien).
- Pour chaque ligne, il suffit de choisir la date de remise et de cliquer **« Corriger »** pour mettre les données en ordre.

---

## Version 1.5.1 — 4 mai 2026

### Tous les utilisateurs

#### Mode téléphone
- Les principales listes (factures client et fournisseur, contacts, transactions bancaires, dépôts, règlements, caisse) s'affichent en **vue cartes** sur les petits écrans, plus lisibles que les tableaux.
- Les fenêtres de dialogue s'adaptent automatiquement à la largeur de l'écran sur mobile.
- Les **cartes de synthèse** (indicateurs chiffrés) s'affichent sur **2 colonnes** sur mobile.

#### Saisie des règlements
- Lorsque le mode de paiement **chèque** est sélectionné, le numéro de chèque est **suggéré automatiquement** au format `AAAAMMJJ.NN` (exemple : `20260504.01`). Le numéro reste modifiable avant validation.

#### Navigation dans les dialogues
- Les dialogues d'historique factures client et les prévisualisations de factures fournisseur disposent d'une barre **Précédent / Suivant** en haut et en bas de la fenêtre pour naviguer entre les éléments sans fermer le dialogue.

### Secrétaire

#### Contacts
- L'onglet **Clients** est désormais actif par défaut dans la vue Contacts.
- Les contacts ayant une facture récente (moins de 6 mois) apparaissent **en tête de liste**, puis par ordre alphabétique.

### Trésorier

#### Banque — Relevé
- Les transactions du relevé peuvent être filtrées par compte : **Tous / Courant / Épargne**.
- Nouvelle catégorie **« Sans écriture »** : une transaction avec cette catégorie ne génère aucune écriture comptable lors du rapprochement. Utile pour les virements extérieurs ou les ajustements techniques.

#### Tableau de bord
- Les détails du contenu d'un dépôt espèces (coupures) sont affichés directement sur chaque dépôt en attente.
- Nouvelle carte **« Solde épargne »** affichant le solde du compte Livret A en complément du solde courant.

#### Factures fournisseur
- La barre de navigation Précédent / Suivant est également disponible **en bas** de la fenêtre de prévisualisation, pour faciliter la consultation du document joint.

#### Contacts
- Le bouton **« Passer en créance douteuse »** n'apparaît plus pour les contacts de type Fournisseur.

### Administrateur

#### Paramètres — Banque
- Deux nouveaux champs : **identifiant ACCTID OFX** pour le compte courant et pour le compte épargne. Une fois renseignés, les fichiers OFX contenant les deux comptes sont automatiquement attribués au bon compte, sans sélection manuelle à l'import.

#### Paramètres — Règlements
- Le **modèle de numérotation des chèques** est configurable. Par défaut : `{date}.{seq}` — les variables `{date}` et `{seq}` sont décrites dans l'aide en ligne.

---

## Version 1.4.0 — 3 mai 2026

### Tous les utilisateurs

#### Confort de navigation
- Les listes affichent désormais **50 lignes par défaut** (au lieu de 20) — moins de clics pour parcourir les données.
- Un message d'avertissement s'affiche quand une liste dépasse 1 000 résultats, pour signaler qu'il faut affiner les filtres.

### Secrétaire

#### Saisie des factures
- Dans les lignes d'une facture, la **virgule est acceptée** comme séparateur décimal (elle est automatiquement convertie en point).
- La **première lettre** d'un libellé de prestation est **mise en majuscule automatiquement** dès qu'on passe au champ suivant.

---

## Version 1.3.0 — 2 mai 2026

### Tous les utilisateurs

#### Tableau de bord
- Les **bordereaux de dépôt en attente** sont désormais visibles directement depuis le tableau de bord, sans avoir à ouvrir la vue Banque.

### Secrétaire

#### Contacts
- Possibilité d'enregistrer **jusqu'à 2 adresses e-mail supplémentaires** par contact, avec un libellé libre (ex. « autre parent »).
- La recherche de contacts porte maintenant sur les noms de l'enfant et de l'autre parent.
- Marquage **« client indésirable »** : badge rouge dans la liste, et blocage de la création de facture tant que le marquage est actif.

#### Assistant de création de facture rapide
- L'étape de confirmation affiche maintenant le **nom complet du contact** concerné.
- Un bouton **« Envoyer par e-mail »** est disponible directement dans la confirmation, avec un badge « E-mail envoyé » après envoi.
- Lors de l'envoi d'une facture, les **adresses e-mail secondaires** du contact apparaissent avec des cases à cocher pour choisir les destinataires.

### Trésorier

#### Paiements et remises en banque
- La colonne « Remis en banque » distingue maintenant **trois états** : ✓ remis / ⏱ en cours de dépôt (orange) / ✗ à remettre.
- Un bouton **« Tout sélectionner / Tout désélectionner »** facilite la création d'un bordereau de chèques.
- Nouveau panneau **« Dépôts en attente »** dans la vue Banque : liste les bordereaux préparés mais pas encore confirmés, avec un bouton « Confirmer » par bordereau.
- Le tableau des dépôts affiche une colonne **Statut** (en attente / confirmé) avec filtre.
- Le total d'un bordereau d'espèces ne compte plus les pièces (seuls les billets sont déposables).

#### Factures fournisseur
- Nouveau **dialogue de prévisualisation** : historique des règlements, aperçu du PDF ou de l'image jointe, navigation entre factures précédente/suivante. Accessible aussi depuis l'historique d'un contact.
- Bouton **« Enregistrer un règlement »** disponible dans la liste des factures fournisseur et dans la prévisualisation.
- Un règlement fournisseur en espèces génère automatiquement une **sortie de caisse** correspondante.
- Les factures fournisseur créées manuellement démarrent avec le statut **« Envoyée »** (au lieu de « Brouillon »).

#### Caisse
- Comptage de caisse : le total des pièces se saisit dans un **champ unique** « Pièces (ferraille) » au lieu de chaque coupure.
- Les paiements en espèces reçus entrent **immédiatement** dans la caisse. La sortie caisse (vers la banque) n'est générée qu'à la confirmation du bordereau.

#### Banque et relevés
- Une **icône crayon** sur chaque transaction du relevé permet de corriger la catégorie détectée automatiquement.
- Deux nouveaux boutons sur le relevé : **« Tout rapprocher »** et **« Rapprocher avant le… »** pour valider plusieurs transactions en une fois.
- Le rapprochement génère désormais automatiquement les **écritures comptables** correspondantes selon la catégorie (frais bancaires, charges sociales, subventions, virements internes).
- La colonne Référence du relevé affiche la référence comptable lisible (plus jamais un code technique interne).
- La source d'un import bancaire est maintenant précise : Excel, CSV, OFX ou QIF.
- Les transactions déjà importées sont silencieusement ignorées (pas de doublons).
- Un fichier OFX contenant plusieurs comptes bancaires est refusé avec un message d'erreur clair.

#### Salaires
- Les écritures comptables de salaires sont désormais datées au **dernier jour du mois** (correction d'une erreur de date).

### Administrateur

#### Sauvegardes
- Le libellé d'une sauvegarde peut contenir jusqu'à **100 caractères** (au lieu de 50).
- Un message de confirmation s'affiche dans l'interface après chaque sauvegarde réussie.

---

## Version 1.2.1 — 2 mai 2026

### Tous les utilisateurs

#### Aperçus PDF
- L'aperçu des factures PDF fonctionne maintenant correctement dans Chrome et Firefox.

---

## Version 1.1.0 — 28 avril 2026

### Secrétaire / Trésorier

#### Paramètres
- Les gestionnaires (trésorier) peuvent désormais **consulter les paramètres** de l'association en lecture seule (modification réservée aux administrateurs).

#### Contacts
- Nouvelles informations sur la fiche contact : **prénom/nom de l'enfant** et **prénom/nom de l'autre parent**.
- La recherche de contacts porte sur ces nouveaux champs.

#### Factures client
- La **date du jour est pré-remplie** à la création d'une nouvelle facture.
- L'édition d'une facture est **bloquée** si elle a déjà été envoyée avec un paiement partiel, ou si elle est entièrement payée.
- Le dialogue de paiement affiche le **nom du client, la description, le montant total et l'échéance** de la facture.

#### PDF des factures
- Les **instructions de règlement** (IBAN, BIC, numéro de chèque à l'ordre de) sont ajoutées en pied de facture.

#### Notes internes
- Tous les utilisateurs peuvent saisir des **notes internes** via la page Aide (bouton « Ajouter une note »).

### Trésorier

#### Paiements et remises en banque
- Nouveau statut intermédiaire pour les chèques : **« en bordereau »** (entre la création du bordereau et sa confirmation).
- Bouton **« Tout sélectionner / Tout désélectionner »** dans le dialogue de création de bordereau.
- La colonne « Remis en banque » distingue les trois états.
- Le compteur de paiements non remis sur le tableau de bord exclut les chèques déjà en bordereau.

#### Dépôts et caisse
- Nouveau bouton **« Confirmer »** pour valider un bordereau de dépôt.
- Panneau **« Dépôts en attente »** dans la vue Banque.

### Administrateur

#### Notes internes
- Les administrateurs voient **tous les commentaires** de tous les utilisateurs depuis la section Administration.
- Possibilité de **marquer une note comme résolue** ou de la supprimer.
