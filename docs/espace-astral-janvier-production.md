# Offres et liste d’attente — décembre 2026

La page `/abonnements` présente le compte gratuit, Boussole à 4,99 €/mois
et Espace Astral, dont l’ouverture est annoncée pour janvier 2027.

- Les inscriptions au compte gratuit sont publiques. Le formulaire conserve
  Turnstile, les limites de requêtes et la confirmation de l’adresse avant
  définition du mot de passe. Aucun abonnement payant n’est créé à l’inscription.
- Boussole ne comprend pas de météo quotidienne : le droit `meteo_jour` reste
  réservé aux formules `accompagnement_astral` et `beta_accompagnement`
  actives. Les archives de météos existantes ne sont pas supprimées.
- Les libellés commerciaux utilisent désormais Espace Astral. Les codes
  internes, achats existants, tarifs bêta et moteurs de rapports restent inchangés.
- La nouvelle offre publique Espace Astral est annoncée pour janvier 2027,
  avec prix et modalités à préciser. Les inscriptions bêta existantes restent
  actives selon leurs dates et conditions antérieures.

## Liste d’attente

Formulaire : `/abonnements#liste-attente-espace-astral`.
Email unique normalisé, consentement explicite et date UTC conservés dans
la nouvelle table `attente_espace_astral`. Protection CSRF, limite IP/email,
taille maximale et champ anti-robot. Aucun compte, abonnement, contact Brevo
ou email n’est créé/envoyé par l’inscription à cette liste.

Administration : `/admin/beta-testeurs/liste-attente-espace-astral`, également
dans le menu de l’espace administratrice. Consultation, export CSV et retrait
d’adresses ; ces actions exigent le rôle admin, avec CSRF pour les POST.
Le message d’ouverture sera envoyé volontairement par Cécile ; aucun envoi
automatique à une date supposée n’est programmé.

La migration dédiée est exécutée avec `--production --apply` avant le
déploiement, et `--production --check` au démarrage. Aucun jeu de données
de test n’est ajouté.

## Boussole : limite actuelle à afficher clairement

Le paiement mensuel Stripe, ses webhooks et le lecteur privé Bludit ne font
pas partie de ce déploiement. La présentation Boussole est accessible sur
`/abonnements/boussole` ; elle indique que la souscription est en préparation.
Le bouton principal utilise le vrai parcours `boussole.index` uniquement si
ce parcours est enregistré dans l’application ; autrement il mène à cette
présentation, sans risque de proposer à la place le pack bêta à 35 ou 74 €.

Cette livraison ne doit pas être annoncée comme l’ouverture effective des
paiements Boussole ou la publication de l’article privé Jupiter.

Vérifications : syntaxe Python/Jinja/TOML et inspection statique. Aucun essai
applicatif, achat, mail, génération IA ou création de compte exécuté par l’agent.
