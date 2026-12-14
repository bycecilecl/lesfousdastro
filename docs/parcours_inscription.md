# Inscription, relance et nettoyage des comptes vides — 14 décembre 2026

Préparé dans `/Users/cecilecl/Documents/WEBSITE_FDA_LAST`. Cécile autorise
le report ciblé et la mise en production le 14 décembre 2026. Cécile valide le principe du
parcours simplifié, des statuts, d'une relance après 48 heures et du nettoyage
après 30 jours. Aucun mail ni effacement n'a été exécuté pendant la préparation.

## Parcours public

- Après le formulaire d'inscription, une page dédiée invite à consulter sa boîte
  mail, vérifier les indésirables, corriger l'adresse ou redemander un lien.
- Pour un compte sans mot de passe ni accès, le lien d'inscription dure 24 heures.
  Les liens restent aléatoires, hachés en base, à usage unique et liés à la version
  d'authentification existante. Aucune connexion au simple clic sur le lien.
- Après le POST de première définition du mot de passe avec un lien actuel,
  la session est ouverte directement, sans conservation permanente. La destination
  demandée est validée et conservée, notamment l'abonnement ou un article privé.
- Une récupération de mot de passe existant garde ses 30 minutes et le retour à
  l'écran de connexion. Les anciens liens de connexion gardent leur fonctionnement.
- L'information sur le rappel unique et les 30 jours figure au formulaire et au
  message d'inscription. Le rappel ne contient aucune offre commerciale.

La séparation activation/récupération conserve la recommandation de connexion
normale après réinitialisation d'un mot de passe existant :
[OWASP — Forgot Password](https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html).
Le délai de 30 jours est un choix de gestion validé par Cécile, pas une durée
présentée comme une obligation légale.

## Tableau d'administration

Dans `/admin/beta-testeurs/comptes` : filtre et colonne « Parcours d'inscription »
avec « Mot de passe à définir », « Première connexion à faire » et « Compte utilisé ».
La présence d'un mot de passe est lue comme un booléen ; son empreinte n'est pas
transmise au template. « Non enregistré » devient « Aucun accès enregistré ».

Le bouton « Relancer l'inscription » relit l'éligibilité avant toute action.
En local, il prépare seulement un lien de prévisualisation, sans envoi et sans
consommer la relance. Cet aperçu exige le même contrôle local strict que les
liens d'inscription de développement et reste réservé à l'admin.

Les anciens comptes sans suivi ne rejoignent pas automatiquement les traitements.
Une relance manuelle d'une ancienne inscription vide crée son suivi avec un nouveau
délai de 30 jours. Le contrôle refuse toute reprise d'un compte avec un mot de
passe, un accès, un historique, un paiement ou un contenu lié. Les anciens envois
ne sont pas reconstruits : ils sont affichés comme non suivis.

Les états d'envoi distinguent attente, envoi engagé, remise au transport et envoi
non confirmé. « Envoyé » indique l'acceptation du transport, pas la réception
effective en boîte de réception. Un envoi engagé ou incertain n'est jamais rejoué
automatiquement. Une nouvelle demande explicite peut renvoyer le mail initial,
sans remettre à zéro le quota d'une seule relance.

## Suivi et automate

`SuiviInscriptionEspace` utilise une nouvelle table `suivis_inscriptions_espace`
(bind `journal` uniquement en local). Elle contient les dates, destination, état
d'envoi et référence d'adresse ; aucun token en clair ni rapport n'y est conservé.
La finalisation met fin au suivi. Le contrôle réel du compte reste prioritaire
même si l'enregistrement de finalisation a échoué.

`services/inscriptions_worker.py` fonctionne dans le serveur existant : aucune
nouvelle instance Railway. Il attend une heure avant le premier passage, puis
vérifie chaque heure, seulement avec PostgreSQL, Railway et activation explicite
`INSCRIPTIONS_AUTOMATIQUES_ACTIVES=1`. Il reste désactivé en local. Un verrou
PostgreSQL et des transitions conditionnelles empêchent les doubles envois entre
workers ou entre un clic admin et l'automate. Dix rappels et dix effacements au
maximum sont examinés par passage. L'inventaire des protections est partagé dans
le passage, puis reconstruit au suivant.

- Relance : après 48 heures depuis la dernière demande, une seule tentative pour
  cette inscription, après contrôle du compte et de ses données. Son lien ne
  révoque pas un lien plus récent demandé par la personne.
- Nettoyage : après 30 jours depuis la dernière demande, uniquement si le compte
  est actif, non admin, sans mot de passe ni ancienne date de modification de mot
  de passe, sans connexion ni visite, et avec le même e-mail que le suivi.
- Les tables existantes sont inspectées pour rechercher identifiants de membre,
  clés étrangères au compte et colonnes d'adresse e-mail. Toute donnée trouvée
  bloque l'effacement, y compris un ancien achat référencé par adresse e-mail,
  une carte, une note, un message ou un profil. Les corps de mails ne sont pas
  parcourus. Une erreur d'inspection ou de requête bloque le traitement.
- Le contrôle et l'effacement PostgreSQL prennent des verrous sur les tables
  concernées pour empêcher une écriture entre les deux. Attente limitée à une
  seconde par verrou ; requêtes limitées à trois secondes. Si une opération est
  occupée, ce compte n'est pas supprimé pendant ce passage.
- Un lien d'activation/récupération encore valide suspend l'effacement. Seuls
  le compte vide, son suivi et ses deux types de liens expirés sont supprimés.
- Les cas protégés sont signalés à vérifier et sortent des lots automatiques,
  sans bloquer indéfiniment les inscriptions suivantes. Aucun rapport, paiement
  ou contenu personnel n'est supprimé.

## État de la préparation

La migration locale a ajouté uniquement cette table, après sauvegarde :
`instance/journal.db.backup-inscriptions-20261214T114505392454Z`.
Ni compteur de relance ni compte existant modifié par cette migration.
Syntaxes Python et Jinja vérifiées statiquement. Aucun serveur lancé, aucun
formulaire soumis, aucun mail envoyé, aucun compte supprimé et aucun appel IA.

À vérifier par Cécile avec son propre compte d'essai :

1. `/mon-espace/inscription` : page de confirmation, lien local de 24 heures,
   première définition et entrée directe dans l'espace. Essayer un lien déjà
   utilisé et un lien expiré ; ils ne doivent pas ouvrir de session.
2. Mot de passe oublié sur un compte existant : conserver le retour à la connexion,
   sans connexion automatique ni modification des droits.
3. Comptes admin : statuts, filtre, aperçu local de relance. Un compte avec du
   contenu doit être refusé pour la relance/nettoyage, sans modifier ce contenu.
4. Les transitions concurrentes et l'effacement PostgreSQL restent à valider
   fonctionnellement avant activation du programme ; aucun effacement local n'est
   proposé et aucun essai destructif en production n'a été lancé par l'agent.

Commande de suivi en lecture seule, sans démarrer le site ni ses autres workers :

```sh
env/bin/python script/executer_suivi_inscriptions.py
```

Sur Railway, le même lanceur avec `--production` reste en lecture seule.
`--production --executer` engage les relances et le nettoyage réels et exige le
drapeau d'activation. Ne pas l'utiliser comme test. La migration dédiée est :

```sh
env/bin/python scripts/migrate_suivi_inscriptions.py --apply
```

## Futur report en production

Le report autorisé porte sur les seuls fragments de routes, modèle et bootstrap
concernés. Ne pas copier `main.py`, le modèle complet ou les routes locales
divergentes. Le modèle PostgreSQL doit rester sans bind. Conserver les protections
publiques et le transport e-mail de production. Ajouter la migration dédiée aux
commandes Railway `preDeployCommand` (`--production --apply`) et `startCommand`
(`--production --check`), puis le démarrage du worker dans `espace_wsgi.py`.
L'activation de l'automate est configurée séparément avec le drapeau Railway ;
elle peut envoyer des mails et effacer des inscriptions suivies par la suite. Les anciens comptes sans suivi
ne sont pas intégrés à une campagne en masse.
