# Lunaisons dans le compte gratuit

Préparation locale dans `/Users/cecilecl/Documents/WEBSITE_FDA_LAST`.
Cécile a validé le report ciblé et la mise en production des deux rubriques.
Le déploiement et la création additive des tables sont vérifiés séparément.

## Deux lectures complémentaires

- **Horoscopes par signe** : douze textes éditoriaux de Cécile, du Bélier aux Poissons, lisibles par tous les comptes connectés actifs, gratuits compris.
  Aucun profil de naissance n’est nécessaire. Les textes ne sont pas générés par IA.
- **La lunaison dans mon thème** : position réelle de la Lune à l’instant de la
  Nouvelle ou Pleine Lune, dans les maisons natales déjà enregistrées. Une lecture
  courte et une question éditoriales sont sélectionnées selon la maison et la phase.
  Aucun aspect natal, RS, RL ni rapport payant n’est calculé par ce nouveau module.

Le profil doit contenir la date, l’heure, le lieu et un thème avec douze cuspides
valides. La ville des RL n’est pas utilisée pour ce repère natal. Aucune heure
inconnue n’est remplacée arbitrairement par midi ; l’interface invite à ne pas
inventer l’heure. Les autres fonctions gratuites restent utilisables sans profil.
Seuls les instants et longitudes collectifs sont mis en cache en mémoire ; aucune
lecture personnelle n’est partagée entre les comptes. Un changement du profil est
pris en compte à la consultation suivante.

## Où regarder

1. Ouvrir `http://127.0.0.1:5050/mon-espace/lunaisons` avec ton compte admin.
2. Ouvrir « Rédiger les horoscopes · Admin ». Cet outil reste accessible à l’admin avant la première publication.
   Les liens proposent la lunaison en cours et la prochaine.
3. Renseigner les douze textes ; enregistrer un brouillon ou publier. Un texte
   vide dans l’un des douze signes empêche la publication. Le brouillon ne
   remplace pas la version déjà publiée.
4. Les anciennes publications restent dans les archives, avec leurs commentaires.
   Les autres dates peuvent aussi être ouvertes depuis l’éditeur habituel des
   analyses de lunaisons, via « Rédiger aussi l’horoscope gratuit par signe ».
5. Depuis un compte gratuit, lire les douze textes puis publier une réponse.
   Chacun peut retirer sa propre réponse. L’admin peut retirer toute réponse.
6. Vérifier le complément personnel avec et sans profil de naissance : le bouton
   de complétion revient à la lunaison choisie après l’enregistrement du profil.
7. « Répondre dans mon journal » affiche la question choisie par le serveur.
   La question, sa date et sa maison sont conservées avec la note et restent
   visibles à la relecture et à la modification, même si le profil évolue ensuite.

Le nouveau bloc de l’accueil peut être masqué et déplacé dans « Personnaliser
mon accueil ». Pour un accueil déjà personnalisé, il s’ajoute à la fin afin de
respecter l’ordre existant. Les autres choix de blocs restent conservés.

## Commentaires et nouveautés

Les réponses sont en texte simple, échappées à l’affichage, de 1 à 2 000 caractères.
Les formulaires sont protégés par session, CSRF, contrôle de l’auteur, limitation
de fréquence et nonce d’envoi unique. Les discussions sont paginées par vingt.
Le pseudo peut ouvrir un profil communautaire uniquement selon les droits et
consentements déjà en place. Aucun e-mail ni coordonnées de naissance ne sont
affichés dans les commentaires.

Une publication a son propre identifiant dans les nouveautés de « Les lunaisons ».
Ouvrir cette rubrique acquitte ses nouveautés, comme pour les lectures collectives.
Un brouillon ou une modification d’un horoscope déjà vu ne recrée pas de badge.
Retirer la publication masque la lecture et sa discussion ; les réponses sont
conservées et redeviennent lisibles si la même lunaison est republiée.

## Stockage

Deux nouvelles tables locales : `horoscopes_lunaisons` et
`reponses_horoscopes_lunaisons`. Préparation sans démarrer Flask :

```sh
env/bin/python script/migrate_horoscopes_lunaisons.py --apply
```

Le lanceur sauvegarde `instance/journal.db` avant la création. Il ne crée ni membre,
ni horoscope, ni commentaire, et ne déclenche aucun rapport, appel IA ou envoi.
Les questions du journal utilisent le champ de repères existant ; aucune nouvelle
colonne de journal n’est nécessaire.

## Validation et production

Les contrôles réalisés par l’agent restent statiques : lecture du code et syntaxe
Python/Jinja. Les parcours, publications et commentaires sont à essayer par Cécile.
Le report de production conserve les différences du dépôt Git : seuls les
changements validés sont appliqués aux routes, modèles et templates partagés.
Les deux nouveaux modèles PostgreSQL sont sans bind `journal`. Le lanceur
`scripts/migrate_horoscopes_lunaisons.py --production --apply` crée seulement les
deux tables manquantes, dans une transaction verrouillée, puis contrôle leurs
colonnes, clés, contraintes et index. La variante `--check` reste en lecture seule.
Ces commandes sont intégrées au pré-déploiement et au contrôle de démarrage.
Le lanceur SQLite ci-dessus ne doit pas être exécuté contre PostgreSQL.

Les droits payants, les envois automatiques, les moteurs de rapports et la météo
quotidienne ne sont pas modifiés par cette évolution.

Les liens et annonces d’horoscopes (accueil, lunaisons, profil et offres) restent masqués tant qu’aucun horoscope n’est effectivement publié. Les brouillons ne comptent pas. Ils réapparaissent automatiquement à la première publication et disparaissent si toutes les publications sont retirées. Les outils de rédaction restent accessibles uniquement à l’admin, y compris avant cette première publication.

La mise en ligne ne publie aucun horoscope : Cécile renseigne et publie les
douze lectures dans l’éditeur. Les lectures par maison sont disponibles depuis
le profil enregistré sans attendre cette publication éditoriale.
