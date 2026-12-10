# Bons cadeaux — version préparée le 10 décembre 2026

## Catalogue retenu par Cécile

- Racines familiales : 37 € ; les autres analyses conservent leurs prix.
- Packs Essence : 49 €, Origines : 83 €, Intégral : 109 €.
- Cadeaux : Essentiel, Racines familiales, Potentiels et Défis, Profil amoureux,
  Analyse karmique, et les trois packs ci-dessus.
- Exclusions : Point Transits, Révolution solaire et tout pack contenant une RS.
- Ma Vocation et le Duo amoureux restent hors de ce déploiement : leurs moteurs
  sont encore propres à la copie locale.

## Adaptation de production

Le nouveau parcours utilise `/bons-cadeaux/` pour préserver les anciens liens
`/carte-cadeau/`, l'ancien lecteur de codes et l'allocation WooCommerce.
Le contenu et le montant d'un bon sont enregistrés à l'achat ; le bénéficiaire
renseigne ses propres coordonnées lors de l'utilisation du code.

La réservation du bon et la création de l'AnalysisOrder sont dans une seule
transaction. Les AnalysisJob existants verrouillent chaque génération. Un pack
produit un PDF par analyse. Le résultat conserve les clés S3 privées ; les liens
de téléchargement peuvent être renouvelés sans nouveau calcul. Aucun moteur
de rapport ni checkout normal n'est remplacé.

Les remboursements et litiges suspendent à la fois le bon et la commande liée.
Une génération déjà commencée peut finir ; le téléchargement et la livraison du
pack restent bloqués si le bon a été suspendu. Une interruption ne déclenche pas
de nouvelle requête IA automatique : l'état conservé demande une vérification.

## Vérification à lancer explicitement par Cécile ou avec son accord

Depuis `preparation_prod/bons_cadeaux_20261210/candidat` :

```sh
/Users/cecilecl/Documents/WEBSITE_FDA_LAST/env/bin/python -B -m pytest tests/test_cadeaux_production.py tests/test_generation_payment_security.py -q
```

Ces tests utilisent SQLite, des paiements et moteurs factices ; aucun appel IA,
paiement réel ou email n'est autorisé. Avec l'accord explicite de Cécile,
les deux suites ont été exécutées le 10 décembre 2026 : **46 tests réussis**.
Pytest a été installé dans un dossier temporaire, sans modifier l'environnement
habituel ni les dépendances de production. Deux avertissements préexistants
concernent `datetime.utcnow()` dans le checkout normal.

## Déploiement déjà demandé par Cécile

La migration additive `scripts/migrate_cadeaux.py --apply` est ajoutée au
pré-déploiement Railway ; `--check` vérifie le stockage au démarrage.
Le prix doit aussi être réglé à `POINT_ASTRAL_FAMILLE_PRICE_CENTS=3700` dans
Railway : une variable à 3900 y remplace actuellement le prix par défaut.

Avant ouverture, configurer dans Railway, sans les écrire dans Git :

- `CADEAUX_MODE=live`, `CADEAUX_ORIGINE=https://lesfousdastro.fr` ;
- `CADEAUX_SECRET`, stable et propre aux codes et aux cartes ;
- la clé Stripe live existante est reprise si aucune clé dédiée n'est fournie ;
- `CADEAUX_STRIPE_WEBHOOK_LIVE` pour `/bons-cadeaux/stripe-webhook` ;
- événements : `checkout.session.completed`,
  `checkout.session.async_payment_succeeded`, `charge.refunded`,
  `charge.dispute.created` ;
- `CADEAUX_VENTE_ENABLED`, `CADEAUX_GENERATION_ENABLED`,
  `CADEAUX_EMAILS_ENABLED` activés seulement une fois le parcours prêt.

Les ebooks ne sont pas publiés tant que leur catalogue vérifié reste vide.
Ni ce dossier de préparation ni une réussite des tests factices ne prouve
qu'un paiement réel, une génération réelle ou la livraison email ont été testés.
