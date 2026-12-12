# Publier les slides sur la Page Facebook, sans lien

## Résultat

La même BD peut être envoyée à Instagram et à la Page Facebook. Sur Facebook,
chaque slide est téléversée comme photo, puis toutes les photos sont réunies
dans une seule publication, dans leur ordre d'origine. Le texte de l'article et
ses hashtags accompagnent les images. Il n'y a pas de lien d'article ajouté,
pas d'aperçu de lien et pas de paramètre `link` dans l'envoi à Facebook.
Les URL HTTP/HTTPS, les adresses commençant par `www.` et les adresses Web
présentes en clair dans le texte sont aussi retirées de cette version.
Un lien HTML conserve son libellé, sans son adresse.

Cette intégration produit une publication de photos native sur la Page. Elle ne
déclenche pas le bouton de partage croisé de l'application Instagram.

Le suivi et les identifiants sont **séparés de ceux d'Instagram**. Une reprise
Facebook ne republie pas une BD déjà envoyée à Instagram. Les nouvelles tables
`facebook_bd_accounts` et `facebook_bd_posts` sont créées explicitement lors de
l'initialisation. Les premières BD déjà en ligne sont ignorées par défaut.
Le mot-clé Bludit `sans-facebook` exclut uniquement l'envoi à Facebook ; le
mot-clé `sans-instagram` reste propre à Instagram.

Facebook reçoit le texte intégral, sans la limite de légende Instagram. Pour
éviter des envois inutilisables, le programme refuse un texte de plus de 60 000
caractères et une BD hors du périmètre de 1 à 20 slides. Il ne supprime pas de
photos ni de hashtags pour faire entrer un envoi : les restrictions propres à
l'API Meta restent vérifiées par Meta au moment de la publication.

## État et configuration

Le code est désactivé tant que `FACEBOOK_BD_AUTO` est absent ou à `off`.
Le jeton Instagram actuellement configuré n'accorde pas les permissions Pages
nécessaires. La connexion à la Page Facebook doit être autorisée séparément.
Les tests locaux n'envoient rien à Facebook ; ils ne prouvent pas encore que
les autorisations du compte réel sont accordées.

Pour cette étape, utiliser une app Meta proposant la gestion des Pages Facebook
et les permissions `pages_show_list`, `pages_read_engagement` et `pages_manage_posts`.
Le compte Facebook qui autorise la connexion doit pouvoir créer du contenu
sur la Page. Le résultat attendu est un **jeton d'accès de Page**, pas un jeton
d'utilisateur Instagram et pas un jeton de profil Facebook personnel.

Le [Graph API Explorer](https://developers.facebook.com/tools/explorer) permet
de sélectionner l'app Meta, d'accorder ces permissions, puis de sélectionner
la Page pour obtenir son jeton. L'écran dépend des cas d'utilisation disponibles
dans l'app. Le jeton est à copier directement dans les variables du service
Railway, jamais dans Git, une capture ou un message. Vérifier sa durée de validité
avant de laisser tourner l'automatisation ; le programme ne renouvelle pas les
jetons automatiquement.

| Variable Railway | Valeur |
| --- | --- |
| `FACEBOOK_PAGE_ACCESS_TOKEN` | Jeton de la Page Facebook autorisée |
| `FACEBOOK_PAGE_ID` | Identifiant numérique de cette Page |
| `FACEBOOK_API_VERSION` | `v27.0` par défaut, à maintenir avec Meta |
| `FACEBOOK_BD_AUTO` | `off` pendant les essais, puis `on` après validation |

`DATABASE_URL`, `BLUDIT_BLOG_URL` et `BLUDIT_BLOG_API_TOKEN` restent les variables
existantes du site. L'activation d'Instagram et celle de Facebook sont indépendantes.
Le serveur Railway déjà présent vérifie les deux plateformes chaque minute ; il
n'est pas nécessaire de créer un service supplémentaire.

## Ordre de mise en place

1. Enregistrer et pousser les changements GitHub, puis attendre le déploiement
   Railway. Ne pas redéployer directement par CLI en plus de ce push.
2. Autoriser la connexion Meta pour la Page et stocker son jeton dans Railway.
   Laisser `FACEBOOK_BD_AUTO=off`. En cas de redéploiement au changement de variable,
   GitHub contient ainsi déjà la bonne version du code.
3. Vérifier l'identité de la Page, en lecture seule :

   ```sh
   python scripts/facebook_bd.py check
   ```

   L'identifiant peut être récupéré même si `FACEBOOK_PAGE_ID` n'est pas encore
   renseigné. Une fois la variable définie, cette vérification refuse un jeton
   dont la Page diffère de l'identifiant configuré.
4. Prévisualiser le message et le nombre de slides, sans publier :

   ```sh
   python scripts/facebook_bd.py preview mars-en-vierge-astrologie
   ```
5. Initialiser le suivi des anciennes BD :

   ```sh
   python scripts/facebook_bd.py init
   ```
6. Pour un essai réel, envoyer uniquement Mars en Vierge à Facebook :

   ```sh
   python scripts/facebook_bd.py publish-one mars-en-vierge-astrologie
   ```

   Cette commande ne touche pas au suivi Instagram et n'active pas l'envoi des
   prochaines BD. Elle ne republie pas un résultat déjà confirmé.
7. Contrôler la publication dans Facebook, puis activer `FACEBOOK_BD_AUTO=on` si
   souhaité. Les nouvelles BD publiées seront alors détectées automatiquement.

## Résultats et reprises

```sh
python scripts/facebook_bd.py status
```

Les photos sont d'abord téléversées sans publication. En cas d'arrêt pendant
cette préparation, les identifiants déjà enregistrés sont réutilisés si la BD
n'a pas changé et si les photos ont moins de 23 heures. Meta conserve les photos
temporaires environ 24 heures. Trois préparations interrompues conduisent à une
erreur pour éviter des essais sans fin.

L'intention de publication du post est enregistrée **avant** l'appel Meta. Si
Meta ne renvoie pas de résultat clair, le statut devient `uncertain`. Le programme
cherche alors un même `page_story_id` sur toutes les photos publiées ; si ce
champ n'est pas disponible, il conserve l'incertitude et ne reposte pas.

Après vérification directe sur Facebook qu'aucune publication n'a été créée :

```sh
python scripts/facebook_bd.py retry SLUG --after-checking-facebook
```

Le suivi est conservé même après désactivation afin de protéger les publications
existantes contre les doublons. Une panne Facebook n'empêche pas le worker de
traiter Instagram, et inversement. Consulter les statuts en cas de publication
manquante : aucune notification n'est envoyée automatiquement.

## Tests

```sh
python -m pytest -q tests/test_facebook_bd.py tests/test_instagram_bd.py tests/test_bd_reader.py
```

Tests avec faux clients Meta et SQLite en mémoire : ordre des sept slides, un
seul post photo, absence de lien, texte long et hashtags intacts, reprise d'un
téléversement, réponse de publication inconnue, identité du jeton, exclusions et
indépendance des deux historiques. Le test réel de la Page reste nécessaire.

Références : [publication sur une Page](https://developers.facebook.com/documentation/pages-api/posts),
[photos et publication multi-photo](https://developers.facebook.com/docs/graph-api/reference/page/photos/),
[obtenir un jeton de Page](https://developers.facebook.com/documentation/pages-api/getting-started),
[champ page_story_id](https://developers.facebook.com/docs/graph-api/reference/photo/).
