# Carte natale destinée au partage — 11 décembre 2026

Travail préparé dans `/Users/cecilecl/Documents/WEBSITE_FDA_LAST`.
Le 11 décembre 2026, Cécile autorise le report et le déploiement en production
pour y vérifier elle-même le parcours.

## Parcours prévu pour l'abonnée

Depuis « Mon profil », l'accès à la présentation est remonté juste sous le pseudo.
Le lien est nommé « Écrire ma présentation et compléter mon profil ».
Dans les choix de carte, « Préparer ou modifier ma carte pour le partage » ouvre
`/mon-espace/membres/ma-carte-partagee`.

1. L'original privé est affiché uniquement à sa propriétaire. Elle peut recadrer
   et ajouter jusqu'à trente rectangles pour masquer les informations visibles,
   y compris au centre de la carte. Les sélections sont aussi possibles au clavier
   via des champs en pourcentages. Un PDF est converti en image d'une page choisie.
2. Le bouton d'aperçu demande au serveur de fabriquer l'image réellement proposée
   au partage. Le nom, la date, l'heure, le lieu et les coordonnées ne sont pas
   détectés automatiquement : la propriétaire sélectionne les zones et vérifie
   visuellement le résultat. Il n'y a pas d'OCR externe ni d'appel IA.
3. La propriétaire confirme que l'aperçu ne montre plus ces informations. Modifier
   une zone invalide l'aperçu et oblige à le préparer à nouveau. L'enregistrement
   exige une preuve signée de l'aperçu correspondant exactement aux pixels et aux
   sélections actuelles, valable trente minutes et propre à ce compte.
4. Enregistrer prépare une image, sans publier de profil ni activer un partage.
   La propriétaire choisit ensuite séparément d'afficher cette version sur son
   profil. Les anciennes autorisations portant sur l'original ne suffisent plus.

## Fichier et accès

Le serveur fabrique un canvas RGB neuf, remplace les zones choisies par du blanc,
recadre puis encode en WebP sans perte. Il ne transmet aucun PDF original, texte
PDF caché ou métadonnée EXIF au lecteur. Le diagramme conserve sa résolution
de travail, limitée à 3 200 pixels par l'outil d'image déjà utilisé dans le projet.
La sortie est limitée à 4 Mio. Ce masquage visuel n'est pas présenté comme une
garantie d'anonymat : les positions astrologiques restent présentes.

`cartes_natales_partagees` contient une seule version préparée par compte, avec
référence à l'original, recette de masquage, empreinte, dimensions, date et WebP
en binaire différé. Une nouvelle validation remplace la précédente version,
sans historique de copies. L'original de `cartes_natales_membres` reste intact.
La migration des profils crée cette table après sauvegarde locale. Elle ne
prépare aucune image et n'active aucun consentement.

Les routes de source et d'aperçu utilisent uniquement le compte connecté, jamais
un identifiant transmis par formulaire. Les profils et cartes restent réservés
aux abonnés éligibles. La route de carte d'un profil ne peut servir que la copie
validée, avec profil visible, consentement actif, référence exacte à cette copie
et original toujours inchangé. Aucun secours vers le fichier complet.
Un remplacement de l'original rend la copie inutilisable jusqu'à nouvelle
préparation. Le retrait du partage bloque les nouvelles requêtes du fichier.
Les réponses sont privées, sans cache ni indexation. Le nom de fichier partagé
est générique. Les aperçus et les confirmations sont protégés par CSRF ; les
sources et aperçus sont limités par compte pour éviter les requêtes en boucle.

## Vérification laissée à Cécile

L'agent a préparé le code, effectué les inspections statiques Python/Jinja/JS et
la migration sauvegardée. Aucun original n'a été chargé ou transformé pour un
essai, aucun profil n'a été activé et aucune image d'essai n'a été enregistrée.

- Dans un compte abonné local : préparer des masques sur les informations d'une
  carte, demander l'aperçu, vérifier les pixels, confirmer puis activer le partage.
- Depuis un autre abonné : ouvrir le profil et l'image en grand. Vérifier que la
  version masquée seule est visible et que l'original reste réservé à son compte.
- Modifier une zone après l'aperçu : l'enregistrement doit être désactivé jusqu'à
  nouvel aperçu. Une ancienne page ou un jeton expiré ne doit pas confirmer une
  version différente. Vérifier aussi les contrôles au clavier et sur téléphone.
- Décocher le partage, masquer le profil ou remplacer l'original : l'URL de carte
  partagée ne doit plus servir l'image. Le fichier complet doit rester inchangé.

Après validation, le report en production devra comprendre le modèle sans bind,
la migration des profils mise à jour, les services, routes, templates et deux
nouveaux fichiers statiques, avec les autres ajouts du chantier communautaire.

## Correction locale de l'affichage de l'aperçu — 14 décembre 2026

Le message signalé par Cécile provenait de l'événement `error` de l'image
d'aperçu du navigateur. Il ne prouve pas une erreur de sélection des masques.
La cause précise du chargement n'a pas été reproduite dans un navigateur.

L'aperçu utilise désormais un canevas distinct de l'éditeur. Les octets WebP
masqués reçus du serveur sont décodés avec `createImageBitmap`, avec un repli
FileReader/Image isolé par tentative. Il n'y a plus d'URL blob ni de gestionnaire
d'erreur d'image commun à plusieurs préparations. Une réponse devenue ancienne
ne peut pas activer la confirmation d'une nouvelle sélection.

Le jeton et la confirmation ne deviennent disponibles qu'après le décodage et
le dessin réussis de cette version. Les erreurs, annulations et délais dépassés
conservent les zones choisies, désactivent l'enregistrement et permettent une
nouvelle préparation. Aucun repli vers l'original privé. Le contrôle signé,
le masquage serveur, les droits et les en-têtes de confidentialité sont inchangés.

Fichiers concernés : `static/carte-partagee.js` et
`templates/membres/preparer_carte.html`, avec une nouvelle version du script.
Vérifications limitées à la syntaxe JS et Jinja ; aucun essai fonctionnel,
aucune carte chargée ou enregistrée par l'agent. Vérification à effectuer par
Cécile : sélectionner des masques, préparer l'aperçu, contrôler les informations
cachées puis confirmer ; modifier ensuite une zone pour vérifier qu'une nouvelle
préparation est demandée. Cécile autorise le report et la mise en production
le 14 décembre 2026 ; le résultat à l’écran reste à vérifier par elle.
