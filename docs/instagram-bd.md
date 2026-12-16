# Publier les nouvelles BD de Bludit sur Instagram

## Images indisponibles juste après une publication programmée

Le travailleur de publication lit un catalogue Bludit frais, tandis qu’un autre
processus web peut encore conserver le catalogue de la minute précédente. Si
Instagram récupère les images avant l’expiration de ce cache, une nouvelle BD
ou une nouvelle version peut sembler introuvable et provoquer l’erreur Meta 9004.
La route d’export JPEG relit désormais Bludit sans cache lorsque la BD manque ou
que son empreinte ne correspond pas à celle demandée. Elle vérifie à nouveau la
publication, l’exclusion, l’index de l’image et l’empreinte avant de servir le JPEG.
Une lecture fraîche indisponible renvoie 503 ; une révision invalide reste refusée.

Le 15 décembre 2026, le journal HTTP a confirmé une réponse 404 au robot Meta
sur la première image de « Saturne en Maison V ». L’envoi était arrêté avant toute
publication. Après vérification des dix images et de l’absence de la BD sur le
compte, seule la file Instagram a été relancée ; le carrousel de dix images a été
confirmé publié : <https://www.instagram.com/p/Dg-s5FzlUp8/>. Facebook n’a pas été
relancé. Les tests couvrent les caches sans la nouvelle BD, ceux avec une ancienne
révision, les indisponibilités de Bludit et le refus des brouillons.

## Fonctionnement prévu

L'envoi optionnel des mêmes slides sur la Page Facebook, sans lien vers le site,
possède son propre accès et son propre suivi : voir [facebook-bd.md](facebook-bd.md).
Le partage automatique d'une publication via l'API Instagram ne suffit pas à
la publier également sur Facebook.

Tu continues de publier les BD dans Bludit. Après activation, le site interroge
Bludit toutes les 60 secondes et envoie les nouvelles BD à ton compte Instagram
professionnel. Le délai réel comprend aussi le traitement des images par Meta.
Le serveur Railway existant assure ce travail ; aucun service tiers supplémentaire
n'est nécessaire pour cette intégration.

Toutes les images `<img>` du corps de la BD, dans leur ordre d'apparition, deviennent
les slides Instagram. Cela concerne les catégories BD, Bandes dessinées, Les bases,
Les placements, Les aspects et Sitcom astro. Les articles de blog ordinaires ne
sont pas envoyés. Les images doivent donc être uniquement les slides à publier :
un logo ajouté comme image indépendante dans le corps deviendrait une slide.

Les fichiers WebP/PNG/JPEG sont exportés en JPEG 1080 × 1350 sans recadrage.
Les fichiers d'origine restent intacts. Une image d'un autre ratio reçoit des
marges crème pour conserver l'intégralité des bulles. L'export lit seulement les
images publiques du site (`/blog/media/`, `/static/`) ou les images intégrées en
base64 dans une BD publiée. Les serveurs d'images externes et les brouillons sont
refusés. Le carrousel comporte 1 à 20 slides ; une BD plus longue est signalée
en erreur, jamais tronquée.

La légende reprend **le titre, le texte du corps de l'article et l'adresse de la
BD**. Les paragraphes et les listes sont conservés ; les images, balises HTML,
scripts et styles ne sont pas ajoutés à la légende. Si l'article ne contient que
des images, la courte description Bludit sert de solution de repli.

Instagram limite la légende à **2 200 caractères**, lien compris. Si l'ensemble
dépasse cette taille, le programme produit un extrait en privilégiant une fin de
phrase ou de paragraphe, avec la mention explicite « … Suite de l’article : » et
le lien. **La place des hashtags écrits dans le texte est réservée avant de couper
l'article** : ceux qui se trouvent après la coupure sont ajoutés intégralement à
la fin de la légende, sans répéter ceux déjà présents dans l'extrait. Les hashtags
ne doivent donc pas être déplacés au début de l'article. Les mots-clés du champ
Tags de Bludit ne sont pas ajoutés comme hashtags. Si leur nombre dépasse la
limite API de 30 ou si les hashtags et le lien prennent à eux seuls toute la place,
le programme signale une erreur plutôt que d'en supprimer silencieusement.
La commande `preview` affiche la longueur et signale cet extrait. Le
texte du site reste intégral. Ce changement concerne les prochains envois ;
modifier l'article ne corrige pas la légende d'une publication déjà envoyée.

Pour exclure
une nouvelle BD, ajoute le mot-clé **sans-instagram avant sa publication**. Cette
exclusion est conservée ; retirer le mot-clé ne republie pas automatiquement la BD.

Une modification, une suppression ou une remise en ligne d'une BD déjà connue
ne crée pas une nouvelle publication Instagram. Les retouches faites sur le site
ne modifient pas un post Instagram existant.
Le suivi reconnaît une BD par son adresse (slug) : conserver cette adresse après
publication. Changer le slug ferait apparaître une nouvelle BD pour le programme.

## État de la livraison

Le code est désactivé par défaut (`INSTAGRAM_BD_AUTO` absent ou `off`). Installer
ce code ne connecte pas le compte et ne publie rien. L'accès Meta et l'activation
sont à configurer pour chaque environnement. Les tests automatisés utilisent un
faux client Meta ; l'essai réel ci-dessous confirme séparément la connexion du compte.

## Essai réel du 12 décembre 2026

Le carrousel **Mars en Vierge** a été publié une fois sur `@lesfousdastro` :
[publication Instagram](https://www.instagram.com/p/Dg2DpzTCCRX/).
Meta confirme sept images en **1080 × 1350**, avec conservation du ratio 4:5.
Le compte a été identifié via Unified Login et le droit `instagram_content_publish`
vérifié avant l'envoi. Le suivi PostgreSQL a enregistré le résultat `published`.
La variable `INSTAGRAM_BD_AUTO` reste à **off** : cet essai n'active pas l'envoi de
nouvelles BD. Aucun jeton ni secret n'est conservé dans ce document.

Le dépôt local contenait déjà 17 commits non poussés avant ce travail. Des
versions avaient été déployées directement par CLI alors que GitHub restait plus
ancien ; une modification de variable Railway a redéployé cet ancien code.
Pour les prochaines mises en ligne, utiliser **commit + push GitHub → déploiement
Railway**, puis contrôler le résultat. Réserver un déploiement direct par CLI à
une demande explicite, et synchroniser ensuite GitHub avant toute modification
susceptible de redéployer le service. Ne pas supprimer les commits en attente
pour masquer ce décalage : ils contiennent des changements réels du site.

## Connexion initiale — Unified Login

1. Dans l'app Meta, ouvrir le cas d'utilisation Instagram, puis
   **API setup with Unified login**. Créer une configuration compatible Instagram.
   Pour publier, les autorisations utiles sont `instagram_basic` et
   `instagram_content_publish`. Vérifier les permissions de la configuration :
   le modèle Meta inclut aussi des accès aux publicités, commentaires et messages.
   Garder uniquement ce qui est nécessaire et modifiable dans l'interface.
2. Pour l'essai sur son propre compte en mode développement, ouvrir le bloc
   **Generate access tokens**, ajouter `@lesfousdastro` comme **Instagram Tester**,
   accepter l'invitation dans Instagram sur le Web (Autorisations du site Web >
   Applications et sites Web > Invitations de testeur), puis générer le jeton.
   Ce parcours de test ne nécessite pas d'inventer une URL de retour : aucun
   callback OAuth n'est implémenté par ce module. Le parcours de connexion complet
   via URL de retour devra être ajouté séparément si nécessaire.
   Stocker le jeton uniquement dans les variables Railway, jamais dans Git,
   une capture ou un message. Utiliser l'identifiant du **compte Instagram**,
   et non celui de l'app Meta ou de l'utilisateur système. Avec un jeton SUAT,
   les comptes se découvrent via `/me/assigned_instagram_accounts?fields=id,username` ;
   `/me` seul ne représente pas le compte Instagram.
3. Déployer d'abord avec l'automatisation **désactivée**, puis configurer :

   | Variable | Valeur |
   | --- | --- |
   | `INSTAGRAM_ACCOUNT_ID` | Identifiant numérique du compte professionnel |
   | `INSTAGRAM_ACCESS_TOKEN` | Jeton de ce compte, avec droit de publication |
   | `INSTAGRAM_LOGIN_MODE` | `unified` (valeur par défaut, API `graph.facebook.com`) |
   | `INSTAGRAM_API_VERSION` | `v27.0`, à maintenir selon les versions Meta disponibles |
   | `INSTAGRAM_BD_PUBLIC_URL` | `https://lesfousdastro.fr` |
   | `INSTAGRAM_BD_AUTO` | `off` pour préparer et tester |

   L'ancien parcours Instagram Login reste disponible avec
   `INSTAGRAM_LOGIN_MODE=instagram`, un jeton Instagram Login et les permissions
   `instagram_business_basic` et `instagram_business_content_publish`.
   Ne pas mélanger ces jetons avec ceux d'Unified Login.

   Les variables existantes `DATABASE_URL` (PostgreSQL), `BLUDIT_BLOG_URL` et
   `BLUDIT_BLOG_API_TOKEN` sont également requises. Le programme utilise deux
   tables supplémentaires : `instagram_bd_accounts` et `instagram_bd_posts`.

4. Depuis un terminal **dans l'environnement Railway de production**, vérifier
   les sept images et la légende de la BD d'exemple, sans contacter Instagram :

   ```sh
   python scripts/instagram_bd.py preview mars-en-vierge-astrologie
   ```

5. Initialiser le suivi, toujours avec l'automatisation désactivée :

   ```sh
   python scripts/instagram_bd.py init
   ```

   Cette commande crée les deux tables et enregistre toutes les BD déjà publiées
   comme **existing**. Elle n'envoie rien à Instagram. Le succès de la lecture
   de Bludit est obligatoire ; une panne ne produit pas une initialisation vide.
   La commande peut être relancée sans réinitialiser le suivi.

6. Après vérification de la connexion Meta et accord pour l'activation, définir
   `INSTAGRAM_BD_AUTO=on` et redémarrer le service utilisant `espace_wsgi:app`.
   La prochaine **nouvelle** BD publiée sera envoyée. La BD Mars en Vierge,
   déjà en ligne à l'initialisation, restera ignorée. Pour un essai réel,
   publier une nouvelle BD prévue pour Instagram et contrôler son rendu.

Le programme ne démarre que si `RAILWAY_ENVIRONMENT_ID` est présent. La préproduction
`preview_wsgi:app` et les requêtes des visiteurs ne déclenchent aucun envoi.
Ne pas activer les mêmes identifiants Instagram dans un autre environnement avec
une autre base de suivi : le verrou et l'historique protègent une base donnée.

## Suivi et erreurs

### Essai d'une BD déjà publiée sur le site

Après déploiement des routes JPEG et configuration du compte Meta, cette commande
permet de publier **uniquement Mars en Vierge**, en gardant `INSTAGRAM_BD_AUTO=off` :

```sh
python scripts/instagram_bd.py publish-one mars-en-vierge-astrologie
```

Elle initialise au besoin le suivi des anciennes BD, sélectionne uniquement cette
adresse puis attend le traitement de Meta pendant environ 90 secondes. Si le
traitement continue, relancer la même commande reprend les conteneurs en cours.
Un résultat `published` n'est jamais republié ; un résultat `uncertain` est
seulement vérifié, sans réessayer l'envoi. La commande ne traite aucune autre BD
et n'active pas l'automatisation générale. Elle est destinée à un essai réel :
son succès crée une publication visible sur le compte connecté.

### Consulter les résultats

```sh
python scripts/instagram_bd.py status
```

Les statuts principaux sont `existing`, `excluded`, `pending`, `preparing`,
`children`, `processing`, `publishing`, `published`, `error` et `uncertain`.
Les statuts `children` et `processing` attendent que Meta finisse le traitement.
Les BD déjà publiées ne sont jamais renvoyées. Une BD retirée avant son traitement
suivant n'est plus envoyée ; une publication déjà reçue par Meta ne peut pas être
annulée par un changement ultérieur sur le site.

Une erreur de préparation reste en attente d'une intervention plutôt que de
répéter des appels sans limite. Si le résultat de `media_publish` est inconnu
(délai réseau ou arrêt du serveur), le statut devient `uncertain` et le programme
interroge le conteneur Meta. Il ne recommence **jamais** l'envoi automatiquement.
Si Meta confirme `PUBLISHED`, le statut est corrigé sans nouveau post.

Après avoir vérifié directement sur Instagram qu'aucun post n'a été publié et
corrigé la cause de l'erreur :

```sh
python scripts/instagram_bd.py retry SLUG --after-checking-instagram
```

Cette commande prépare une relance au prochain passage. Elle refuse les BD
déjà publiées, anciennes ou exclues. Désactiver l'ensemble avec
`INSTAGRAM_BD_AUTO=off` puis redémarrer le service. Conserver les tables de suivi
pour maintenir la protection contre les doublons.

Un jeton expiré ou révoqué doit être remplacé dans Railway. Le code ne renouvelle
pas le jeton et n'envoie pas de notification : consulter les statuts en cas de
publication manquante. Les erreurs brutes Meta et les secrets ne sont pas écrits
dans les journaux.

## Vérification locale

```sh
python -m pytest -q tests/test_instagram_bd.py tests/test_bd_reader.py
```

Ces tests couvrent notamment l'ordre des sept slides, les reprises de traitement,
l'absence de doublons après retouche ou timeout, les images de brouillons refusées,
le WebP/PNG vers JPEG, l'exclusion et le maintien du lecteur de BD et du flux RSS.
La base de test est SQLite en mémoire ; le verrou PostgreSQL inter-workers devra
également être contrôlé dans l'environnement de test avant activation publique.

Références : [publication Meta](https://developers.facebook.com/documentation/instagram-platform/content-publishing),
[spécifications des images](https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-user/media),
[configuration Unified Login et jetons de test](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/get-started),
[authentification Unified Login](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/authentication).
