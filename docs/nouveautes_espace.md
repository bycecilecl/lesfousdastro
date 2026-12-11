# Nouveautés à consulter — 11 décembre 2026

Version locale validée par Cécile, puis report ciblé dans le dépôt de déploiement
le 11 décembre 2026 à sa demande. Migration intégrée au déploiement Railway.

## Comportement

- Compteurs rouges personnels dans « Les lunaisons » et « On décortique ».
- Point rouge dans le menu mobile fermé s'il reste des contenus à consulter.
- Point sur chaque carte non encore ouverte pour retrouver les contenus concernés.
- Seule l'ouverture réussie d'une lecture complète enregistre sa consultation.
  Une liste, une image seule, un refus d'accès ou une erreur ne la marque pas comme vue.
- Tous les contenus actuellement publiés sont initialement considérés non ouverts :
  l'historique de navigation antérieur n'est pas reconstitué.
- Le retrait d'une publication la retire du compteur ; la modification d'un
  contenu portant le même identifiant ne remet pas son compteur à zéro.
- Les comptes gratuits ou expirés n'ont pas de compteur pour les articles privés.
  L'administratrice conserve son accès habituel à ces articles.
- L'actualisation est asynchrone au chargement, au retour sur l'onglet et toutes
  les 60 secondes si la page est visible. Le catalogue des identifiants seuls est
  gardé au maximum 60 secondes en mémoire par processus pour limiter les appels Bludit.
  Une panne du catalogue ne marque aucun article comme vu et ne simule pas un zéro.

## Stockage

`LectureNouveaute` / `lectures_nouveautes` : clé composée de l'utilisateur,
la rubrique et l'identifiant du contenu, avec la date de première consultation.
SQLite utilise le bind `journal` en local. Le modèle PostgreSQL de production
devra rester sans bind. Aucun texte, média, journal ou message n'est dupliqué.

La migration locale a été appliquée avec sauvegarde préalable. Elle ne modifie
aucune lecture existante, aucun compte ni abonnement et ne lance aucun appel IA.

```sh
env/bin/python scripts/migrate_nouveautes_espace.py --apply
```

## Validation par Cécile

Dans l'espace local habituel, ouvrir une liste et repérer son compteur, puis
ouvrir un article ou une lunaison : à l'affichage du menu suivant, le compteur
doit diminuer et le point de la carte disparaître. Recharger la page doit garder
cet état. La consultation d'un membre ne doit pas modifier le compteur d'un autre.
Une liste ou une page d'accès refusé ne doit pas effacer de compteur.

Seules les inspections statiques Python/Jinja/JavaScript et la migration ont été
effectuées par l'agent. Aucun essai fonctionnel, faux compte, changement de rôle,
appel IA, génération ou message n'a été exécuté.

## Report après validation

Reporter les ajouts ciblés, sans recopier les routes, les modèles ou le main locaux
en entier. Outre les fichiers de compteurs et leur migration :

- enregistrer `routes.nouveautes.nouveautes_bp` dans le point d'entrée de production
  `espace_wsgi.py`, en conservant les autres blueprints ;
- ajouter la migration `--production --apply` au pré-déploiement Railway et le
  contrôle `--production --check` au démarrage ;
- reporter le nouveau modèle sans `__bind_key__` ;
- conserver les particularités de la navigation et des routes de production ;
- n'ajouter à la consultation des articles et des lunaisons que les repères vus
  et les points dans leurs listes. Les moteurs de rapports et les paiements
  restent hors du report.
