# Profils et échanges entre abonnés — 11 décembre 2026

Préparé dans `/Users/cecilecl/Documents/WEBSITE_FDA_LAST`.
Le 11 décembre 2026, Cécile autorise le report et le déploiement direct en production
pour effectuer elle-même les vérifications dans cet environnement.

Cécile a choisi l'accès réservé aux abonnés payants : Boussole, Accompagnement,
bêta encore active et administratrice. Les mots de Cécile et leurs réponses
restent accessibles aux comptes gratuits comme auparavant.

## Parcours

- « Mon profil » conserve le choix du pseudo existant et donne accès au nouveau
  profil communautaire. « Communauté → Les membres » ouvre l'annuaire.
- `/mon-espace/membres/mon-profil` : pseudo, ville saisie séparément des lieux
  de naissance et de cycles, présentation libre, choix de visibilité, de carte
  et de contacts. Tous les choix sont désactivés par défaut. Aucun profil n'est
  publié automatiquement.
- `/mon-espace/membres` : seuls les profils rendus visibles et encore éligibles
  apparaissent. Un lien sur un pseudo du tchat, des partages ou des commentaires
  donne accès à son profil uniquement pour un lecteur abonné éligible.
- La présentation permet de raconter son vécu de positions astrologiques sans
  extraction du thème, sans copie du journal, sans IA et sans calcul.
- Le partage de la carte utilise le fichier déjà enregistré par Cécile. Le membre
  peut l'ouvrir avant de consentir ; le formulaire indique qu'elle peut contenir
  nom, date, heure et lieu de naissance. Pas de nouvel upload par le membre ; une version raster masquée est préparée et validée avant partage. Le document complet reste privé.
  Une référence à la version du fichier doit correspondre : après remplacement,
  la carte reste masquée jusqu'à une nouvelle confirmation.
- Les profils et cartes passent par des routes avec connexion et droits, avec
  réponses privées non mises en cache. Pas d'URL publique de fichier ni d'e-mail
  ou de données de naissance ajoutés à la fiche.

## Contacts

Un message entre membres n'est possible que si les deux comptes sont actifs,
éligibles, avec profil visible et consentement aux contacts privés. Les envois
relisent ces conditions côté serveur ; les choix de profil sont verrouillés
pendant l'envoi. Désactiver les contacts ou masquer son profil ferme les envois
dans les deux sens, y compris depuis un formulaire déjà ouvert. Les anciens
messages restent lisibles par leurs participants tant qu'ils ont accès à cette
fonction réservée aux abonnés.

Les nouveaux échanges ont leurs propres tables ; les fils Cécile/membre restent
intacts. La boîte « Messages privés » montre les deux catégories pour les
comptes éligibles et son badge compte les messages non lus des deux catégories.
Un fil entre membres n'est lisible que par ses deux participants, sans accès
implicite lié au rôle administrateur. Identifiants opaques, CSRF, texte échappé,
limite de 5 000 caractères, 30 envois par heure et nonce contre les doubles envois.
La lecture ne fait avancer le curseur que jusqu'aux messages effectivement chargés.
Une ouverture de formulaire GET ne crée aucune conversation. Aucun e-mail,
service de messagerie externe ni appel IA ; aucune relance automatique d'envoi.

## Stockage local

La migration ajoute uniquement `profils_membres_partages`,
`conversations_entre_membres`, `messages_entre_membres` et `cartes_natales_partagees`, avec une sauvegarde
de `instance/journal.db`. Aucun compte, abonnement, profil astral, journal ou
ancien message n'est modifié. Modèles locaux liés au bind `journal`.

```sh
env/bin/python scripts/migrate_profils_membres.py --apply
```

Cette migration a été appliquée pour préparer le local ; aucun profil ou message
d'essai n'a été créé. L'agent a seulement effectué les inspections statiques
Python/Jinja/JavaScript. Il n'a lancé ni l'application, ni test fonctionnel,
ni changement de rôle, ni génération.

## Validation laissée à Cécile

1. Avec un compte abonné local : ouvrir « Mon profil → Mon profil communautaire ».
   Sans enregistrer de partage, aucun autre membre ne doit voir de fiche.
2. Choisir un pseudo, publier la fiche, et vérifier depuis un autre compte abonné
   que seule la ville cochée et la présentation voulue apparaissent. Le compte
   gratuit ne voit aucun profil, carte ou échange entre membres, y compris via URL.
3. Vérifier les liens sur les pseudos dans les réponses et le tchat. Les profils
   masqués et expirés ne doivent pas fournir de lien.
4. Partager puis masquer la carte : le lien direct du fichier ne doit plus marcher.
   Le remplacement de la carte privée doit demander une nouvelle confirmation.
5. Activer les contacts des deux comptes, envoyer un message puis répondre :
   vérifier la boîte, le compteur, les anciennes pages et l'absence de doublon.
6. Décocher les contacts dans un autre onglet : le formulaire déjà ouvert ne doit
   plus pouvoir envoyer. Le fil reste lisible par ses participants. Un troisième
   compte, même administrateur, n'a pas accès au fil via son URL.
7. Relire/répondre à l'ancien échange avec Cécile pour valider la continuité.

## Report en production après validation

Porter uniquement ces changements ciblés ; ne pas recopier le `main.py`, les
routes, modèles ou la navigation locaux dans leur intégralité. Les nouveaux
modèles PostgreSQL n'auront pas de bind. Enregistrer `profils_membres_bp` dans
`espace_wsgi.py`, intégrer la migration `--production --apply` au pré-déploiement
et `--production --check` au démarrage, conserver les règles et particularités
de production. Aucune modification du moteur RS, des paiements ou des prompts.

## Choix sous le pseudo — ajout du 11 décembre

« Mon profil → Mon pseudo pour la communauté » permet aussi de régler la visibilité
et deux consentements séparés : carte natale et ville choisie pour les RL. Le
formulaire de pseudo et les choix sont enregistrés dans la même transaction.
Les anciens formulaires de pseudo sans ces champs ne modifient pas les partages.

La ville RL vient uniquement de `ProfilAstral.ville_cycles`, pas du lieu de
naissance. Elle n'est pas présentée comme domicile ou résidence. Le nom de ville
seul est affiché, sans latitude ni longitude. Une référence à la ville confirmée
est conservée : un changement de ville masque son partage jusqu'à confirmation.
Les formulaires comparent aussi la version affichée de la carte et de la ville
à leur version actuelle avant d'accepter un consentement ; un ancien onglet ne
peut donc pas autoriser par erreur une carte ou une ville remplacée entre-temps.

Deux colonnes facultatives sont ajoutées au modèle de partage. La migration
locale sait les ajouter après sauvegarde, sans toucher aux autres choix. En
production, la création des profils les inclura directement. Aucun consentement
n'a été activé par l'agent. Le report en production est autorisé par Cécile ; ses vérifications fonctionnelles restent à sa main.


## Carte destinée au partage et accès à la présentation

Le lien « Écrire ma présentation et compléter mon profil » est placé juste sous
le champ de pseudo, dans un encadré visible. L’outil de carte se trouve à
`/mon-espace/membres/ma-carte-partagee`. Il permet de recadrer, de couvrir plusieurs
zones de texte et de contrôler un aperçu réellement rendu par le serveur.
Une confirmation de l’aperçu est nécessaire avant enregistrement ; le partage
sur le profil reste un choix séparé. Aucun original n’est servi par la route
partagée, même si un ancien consentement désignait l’ancien fichier complet.
Voir `docs/cartes_partagees.md` pour le fonctionnement et la validation manuelle.
