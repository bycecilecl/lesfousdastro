# Personnalisation de l’accueil

L’accueil propose « Personnaliser mon accueil ». Tous les comptes connectés, gratuits ou payants, peuvent masquer leurs blocs et les ordonner. Les accès restent contrôlés par leur formule. Les outils admin ne figurent pas dans les choix des autres comptes.

Dans les réglages : cases d’affichage, boutons Monter / Descendre, déplacement à la souris sur ordinateur. Sans JavaScript, les listes de positions et les cases restent utilisables. Il faut enregistrer pour appliquer les changements ; Annuler revient à l’accueil sans sauvegarder. « Rétablir l’accueil par défaut » remet tous les blocs accessibles dans leur ordre initial.

La disposition garde l’ordre choisi : deux blocs compacts peuvent partager une ligne ; un bloc compact isolé avant un bloc large, ou en fin de page, s’élargit automatiquement pour éviter les trous. Sur téléphone, chaque bloc occupe une ligne.

Les deux blocs « Ma dernière Révolution Solaire » et « Ma dernière Révolution Lunaire » occupent chacun toute la largeur, sous forme de rectangle horizontal. Ils restent masquables et déplaçables séparément.

Les choix sont enregistrés en base dans `preferences_accueil`, une seule ligne par compte, sans service externe. Ils sont relus à chaque visite, sur tous les appareils. Aucune préférence n’est écrite à la simple ouverture d’une page. Un changement de formule conserve les préférences des blocs temporairement inaccessibles. Les nouveaux blocs seront ajoutés à la fin ; les anciennes clés inconnues sont ignorées.

Les identifiants de blocs et les chemins de templates sont définis côté serveur, jamais depuis le formulaire ou la base. L’enregistrement utilise uniquement l’identité connectée et la protection CSRF existante. Une révision évite qu’un ancien onglet écrase les choix enregistrés entre-temps. Aucun contenu, message, consentement, abonnement ou rapport n’est modifié.

Les blocs masqués ne sont pas inclus dans le HTML de l’accueil. En particulier, masquer la météo retire la carte et son déclencheur : l’accueil ne lance pas sa génération. Les archives restent accessibles dans le menu. Les moteurs de calcul et les routes de génération restent inchangés.

## Préparation de la base

Dans `/Users/cecilecl/Documents/WEBSITE_FDA_LAST` :

```sh
./env/bin/python scripts/migrate_personnalisation_accueil.py --apply
```

La migration sauvegarde la base SQLite locale avant de créer la table. Elle ne modifie aucun réglage existant. Si la table manque, l’accueil conserve la disposition par défaut et la page de réglages indique son indisponibilité.

Lors d’un report ultérieur en production, retirer uniquement le `__bind_key__` du nouveau modèle, conformément à la structure PostgreSQL du dépôt. Appliquer et vérifier la migration avec `--production --apply` puis `--production --check` avant l’ouverture de la fonctionnalité. Reporter les seuls blocs et changements de route validés, en conservant les différences des environnements.

## Vérification par Cécile

1. Ouvrir `/mon-espace/personnaliser-accueil`, masquer un bloc et en remonter un autre, puis enregistrer.
2. Recharger l’accueil et rouvrir les réglages : les choix doivent être conservés. Une autre connexion au même compte doit les retrouver ; un autre compte garde ses propres choix.
3. Vérifier les déplacements sur téléphone, Annuler, puis le retour à l’accueil par défaut. Tous les blocs peuvent être masqués ; le lien Personnaliser reste toujours accessible.
4. Avec un compte gratuit, vérifier que les réglages ne donnent pas accès à la météo quotidienne ou aux outils admin. Avec une météo masquée, l’accueil ne contient pas la carte et ne déclenche pas sa préparation.

Les contrôles réalisés par l’agent restent statiques (Python, Jinja et JavaScript). Aucun test fonctionnel, changement de rôle ou appel IA n’est lancé sans demande explicite.
