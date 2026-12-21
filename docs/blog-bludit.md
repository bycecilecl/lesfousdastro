# Écrire le blog des Fous d’Astro dans Bludit

## Publier une BD

La rubrique `/bd` lit les pages **publiées** de Bludit classées dans « BD » ou directement dans une catégorie de thème : « Les bases », « Les placements », « Les aspects » ou « Sitcom astro ». Elle reste distincte du blog d'articles.

Pour chaque planche, créer un contenu avec un titre et une courte description. Choisir directement sa catégorie de thème, ou la catégorie **BD** avec l'un des mots-clés `bases`, `placements`, `aspects` ou `sitcom-astro` pour son filtre dans la galerie. Avec la catégorie BD sans mot-clé de thème, la planche reste visible dans « Toutes les BD » sous « À découvrir ».

Insérer la planche directement dans le corps du contenu, dans l'ordre de lecture. La première image devient automatiquement la vignette de la galerie ; aucune image de couverture supplémentaire n'est nécessaire. Ajouter une description alternative utile à chaque image dans l'éditeur, et quelques lignes de texte sous la planche pour les lecteurs et les moteurs de recherche. La BD apparaît sur `/bd/<slug>` seulement après publication dans Bludit.

Sur la page publique d’une BD contenant plusieurs images, les vignettes s’affichent une à la fois dans un carrousel, dans leur ordre d’insertion. Les flèches, les touches gauche/droite et le balayage sur mobile permettent d’avancer ou de revenir en arrière. Le compteur indique la position ; chaque vignette reste agrandissable. Le texte de l’article reste affiché sous le carrousel pour être accessible sans parcourir toutes les images. Sans JavaScript, les images et le texte restent lisibles en défilant. Une BD à une seule image conserve son affichage simple. Aucun réglage supplémentaire dans Bludit n’est nécessaire.

### Publication sur Pinterest

Le site expose `/bd/rss.xml`, un flux RSS 2.0 réservé aux BD publiées. Chaque entrée contient le titre, la description, l'URL publique de la BD et sa première image. Les brouillons et les BD sans image en sont exclus. Après déploiement, vérifier que l'adresse `https://lesfousdastro.fr/bd/rss.xml` s'ouvre et qu'une BD de test y figure. Dans Pinterest, utiliser un compte professionnel, revendiquer `lesfousdastro.fr`, puis ouvrir **Paramètres > Créer des Épingles en masse > Publication automatique > Connecter le flux RSS** et choisir un tableau. Pinterest récupère les nouvelles entrées avec un délai pouvant atteindre 24 heures. Le flux propose une image par BD pour renvoyer vers la lecture complète sur le site ; vérifier le rendu de la première épingle avant de généraliser.

### Publication automatique sur Instagram

L'intégration optionnelle peut envoyer les nouvelles BD publiées dans Bludit sous
forme de carrousels Instagram, avec toutes leurs slides dans l'ordre. Elle est
désactivée par défaut. La connexion Meta, l'initialisation des BD existantes et
l'activation sur Railway sont décrites dans [instagram-bd.md](instagram-bd.md).
Le mot-clé `sans-instagram` permet d'exclure une nouvelle BD avant publication.

### Programmer une date et une heure

Dans Bludit, choisir une date et une heure futures puis publier le contenu pour
le placer dans la file programmée. Le travailleur Railway existant déclenche le
planificateur Bludit toutes les 60 secondes avant de lire les pages publiées et de
traiter les envois Instagram/Facebook. Il utilise une requête HEAD sur le site
Bludit, sans télécharger le HTML ni les images ; les appels à l’API seuls ne
déclenchent pas le planificateur, car son plugin répond avant cette étape du boot.
Une requête qui varie chaque minute et des en-têtes sans cache évitent de servir
une ancienne réponse. Le même verrou PostgreSQL limite le déclenchement au
travailleur qui traite déjà les publications. Une panne temporaire est retentée
au passage suivant.

Le délai normal du déclenchement est d’au plus un passage du travailleur après
l’heure définie dans le fuseau horaire de Bludit, auquel s’ajoutent le traitement
réseau et le cache public du blog (jusqu’à une minute). Les réseaux ont également
leur propre délai de préparation. La page n’est donc pas garantie à la seconde
près. Ce mécanisme utilise le service déjà actif (`INSTAGRAM_BD_AUTO` ou
`FACEBOOK_BD_AUTO`) ; aucun cron externe ni nouveau service facturé n’est créé.

## Ce qui est prêt localement

- Le site Flask continue de lire les 42 articles Markdown actuellement en ligne.
- Il peut aussi lire les **articles publiés** d’une installation Bludit distincte, via son API en lecture seule.
- Quand un article Bludit porte le même slug qu’un ancien article, il prend sa place à la **même adresse `/blog/<slug>`**. Un brouillon Bludit ne change rien au site public.
- Les images téléversées dans Bludit passent par `/blog/media/...` sur Les Fous d’Astro, pour rester sur le domaine public du blog. Les anciennes images déjà hébergées sur Les Fous d’Astro restent à leur adresse actuelle.
- Les réponses de Bludit sont conservées une minute en mémoire. Si Bludit devient momentanément indisponible, le dernier résultat connu reste utilisable au plus une heure ; les anciens articles Markdown restent disponibles.
- L’importateur prépare les 42 anciens articles comme **brouillons**, avec leur titre, leur slug, leur date, leur description, leur contenu HTML et leur image à la une. Les catégories multiples deviennent une catégorie principale et une étiquette secondaire.
- Un ZIP Bludit 3.22.0 propre est préparé dans `preproduction/fous-blog-edition-test-20261002.zip` (à côté du dépôt). Il ne contient aucune donnée du Journal. Il convertit aussi les nouvelles images JPG/PNG en WebP et interdit l’indexation du domaine d’édition.

## À installer pour l’essai

1. Dans N0C, créer le sous-domaine `fous-edition-test.bycecilecl.com` sur l’hébergement PHP PlanetHoster, distinct du Journal.
2. Envoyer le ZIP dans le dossier **Local** du gestionnaire de fichiers N0C, puis l’extraire **dans Local** : un dossier `fous-blog-edition` est créé. Dans la gestion des domaines, associer uniquement le nouveau sous-domaine à la racine `/fous-blog-edition`, puis activer son certificat HTTPS.
3. Ouvrir le sous-domaine et terminer l’installation Bludit. Garder l’adresse et le mot de passe d’administration hors du dépôt GitHub.
4. Dans Bludit, activer le plugin **API** et créer au moins la catégorie `Astropapote` avec la clé `astropapote`. Les clés prévues sont `bases`, `signe`, `planete`, `maison`, `analyses`, `astropapote`, `carnets`, `vedique`, `uranienne`.
5. Déployer d’abord une version de test du code Flask des Fous d’Astro, puis y configurer `BLUDIT_BLOG_URL` (URL HTTPS du sous-domaine) et `BLUDIT_BLOG_API_TOKEN` (jeton du plugin API utilisé uniquement en lecture par Flask). Aucun jeton ne doit être ajouté à GitHub.
6. Pour rapatrier les anciens articles sans communiquer de jeton, générer `preproduction/fous-blog-import-brouillons-20261003.zip` avec `python -m tools.prepare_bludit_import_bundle`. Dans N0C, envoyer l’archive dans la racine du Bludit d’édition (`/fous-blog-edition`) et l’y extraire. Cela ajoute uniquement `bl-plugins/fous-blog-import`. Dans Bludit, activer **Import des anciens articles**, ouvrir **Importer les anciens articles** dans le menu d’administration et cliquer **Importer les brouillons**. L’opération ignore les articles déjà présents et peut être relancée après une interruption.
7. Ouvrir et retoucher l’article dans Bludit. L’aperçu Bludit permet de vérifier sa mise en forme. Le publier seulement quand il est prêt. Contrôler ensuite `/blog/astrologie-libre-arbitre` sur la version de test de Flask, ainsi que l’image et la description SEO. La version publique sur `lesfousdastro.fr` ne change pas avant le déploiement validé du code Flask.

## Avant la bascule publique

- Répéter avec un article contenant plusieurs images pour vérifier leurs chemins et légendes.
- Vérifier les 42 slugs et les dates. `elements-theme-astral.md` contient une date invalide (`2022-0602-15`) également visible sur la page publique. Son brouillon reçoit provisoirement `2022-06-15` et doit être vérifié avant publication.
- Une fois les essais validés, activer les variables sur le site public. Les articles qui ne sont pas encore publiés dans Bludit restent servis depuis leurs fichiers Markdown.
- Le domaine d’édition Bludit est destiné à l’administration ; les lecteurs continuent à utiliser les adresses des Fous d’Astro.

## Essai isolé sur Railway

1. Dans le projet Railway, créer un environnement **Empty Environment** nommé exactement `blog-test`. Ne pas dupliquer `production` : cela copierait aussi sa configuration et ses variables.
2. Dans `blog-test`, créer un service depuis le dépôt GitHub `bycecilecl/lesfousdastro` et choisir la branche `codex/bludit-blog-updated`. La configuration de cette branche emploie `Dockerfile.blog-preview` et démarre `preview_wsgi:app` uniquement dans cet environnement. Ce petit serveur ne charge ni les paiements, ni les comptes, ni la base de données.
3. Ajouter un domaine Railway au service pour ouvrir `/blog`. L'aperçu affiche les anciens articles Markdown et porte `X-Robots-Tag: noindex`. Ses autres rubriques et formulaires sont inactifs.
4. Dans les variables **de ce service d'essai seulement**, définir `BLUDIT_BLOG_URL=https://fous-edition-test.bycecilecl.com` et `BLUDIT_BLOG_API_TOKEN` avec le jeton du plugin API Bludit. Ne jamais placer le jeton dans GitHub ni dans une capture.
5. Publier un seul brouillon corrigé dans le Bludit d'édition et vérifier son URL `/blog/<slug>` sur le service d'essai : texte, images, date, description et absence d'image de couverture si souhaitée. Le site public Railway reste connecté à `main` et n'est pas modifié par ce test.
