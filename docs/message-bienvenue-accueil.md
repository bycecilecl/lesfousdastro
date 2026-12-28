# Message de bienvenue et calendrier Boussole

Préparé dans `/Users/cecilecl/Documents/WEBSITE_FDA_LAST`, puis reporté dans le dépôt Git sur demande explicite de Cécile de passer directement en production.

## Comportement

- L’accueil présente le message de bienvenue aux comptes gratuits comme aux abonnés tant qu’ils ne l’ont pas masqué.
- Le lien « Renseigner mon profil » ouvre le profil de naissance du compte connecté.
- « Ne plus afficher ce message » enregistre un choix privé dans la configuration existante de `preferences_accueil`. Aucun nouveau champ SQL ni migration.
- « Personnaliser mon accueil » permet de réafficher le message. L’ordre et la visibilité des autres blocs restent conservés. Une réinitialisation de la disposition conserve le choix concernant le message.
- Les écritures utilisent le compte connecté, la protection CSRF et la révision des préférences. Une modification concurrente demande de reprendre les derniers réglages.
- Le lien pour écrire à Cécile ouvre directement la messagerie de l’espace. Un membre peut envoyer le premier message, même avec un compte gratuit ; le fil est créé à l’envoi et reste privé.
- Le cadeau d’anniversaire est une mention de l’offre ; aucun automatisme d’envoi de cadeau n’est ajouté.

## Droits des transits

- Nouveau droit `transits_calendrier` : Boussole, Accompagnement Astral et bêta, pendant la période active. Il reste fermé au compte gratuit et à un abonnement expiré.
- Boussole voit les dates, les aspects et les passages exacts dans le calendrier, et peut ouvrir une note liée au contact sélectionné.
- Les lectures de transits ne sont pas enrichies dans le calendrier Boussole : aucun champ `lecture_courte` n’est préparé. Les vues réservées à la RS ne sont pas proposées à Boussole.
- Le droit existant `transits_personnalises` reste réservé à Accompagnement Astral et à la bêta. Il protège toujours la roue en mode transits, ses interprétations et le panneau des transits depuis le journal.
- Aucun nouvel appel IA, génération, envoi de mail ni changement aux moteurs de rapports, à la météo ou au rapport de Révolution Solaire.
- Le comparatif des offres et les présentations de Boussole indiquent la distinction calendrier / interprétations.

## Vérification par Cécile

Aucun test fonctionnel, calcul astronomique ou appel IA n’a été lancé par l’agent. Seules les syntaxes Python et Jinja sont vérifiées statiquement.

1. Sur le serveur local habituel, ouvre `http://127.0.0.1:5050/mon-espace/` : vérifie le texte et les liens, sur ordinateur et téléphone.
2. Masque le message, recharge l’accueil, puis réaffiche-le dans « Personnaliser mon accueil ». Les autres blocs doivent garder leur disposition.
3. Avec un compte local Boussole, ouvre le calendrier : les transits sont disponibles sans leurs interprétations. « Noter en lien avec ce transit » ouvre le journal à la bonne date.
4. Le même compte Boussole ne doit pas obtenir les interprétations dans « Mes transits personnels », ni la météo du jour. Le compte gratuit conserve son calendrier collectif.

Cécile a demandé directement la mise en production le 28 décembre 2026. Aucun test fonctionnel n’a été exécuté par l’agent. Le commit, le push et le statut du déploiement doivent être confirmés séparément.
