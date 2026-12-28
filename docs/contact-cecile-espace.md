# Contacter Cécile depuis l’espace

Le lien du message de bienvenue ouvre `/mon-espace/messages/cecile`. La rubrique « Messages de Cécile » propose « Écrire à Cécile » aux membres qui n’ont pas encore de conversation. Un fil existant est réutilisé.

## Fonctionnement

- Accessible aux comptes connectés actifs, gratuits compris.
- Le serveur choisit l’unique administratrice active. Le formulaire ne choisit ni destinataire ni membre propriétaire du fil.
- L’ouverture de la page ne crée pas de conversation vide. Le premier message crée le fil privé et son message dans la même transaction.
- L’unicité du fil par membre et du couple auteur / nonce conserve la protection contre les doubles envois et les envois simultanés.
- Le contrôle CSRF, la limite de 5 000 caractères, la limitation du nombre d’envois, l’échappement HTML et les règles de lecture des conversations restent en place.
- Un message initié par un membre arrive dans la liste des échanges de l’administratrice et compte comme non lu pour elle. Les anciens échanges et leurs réponses restent disponibles.
- Si l’administratrice est indisponible, aucun premier message n’est enregistré ; le texte soumis reste dans le formulaire.
- Aucun e-mail, appel IA, pièce jointe ni migration SQL ajouté.

## Vérification par Cécile

Sur le serveur local habituel, ouvre « Messages de Cécile » avec un compte membre actif. Le bouton « Écrire à Cécile » et le lien de bienvenue doivent ouvrir le formulaire privé. Avec un compte ayant déjà échangé, ces liens doivent retrouver la conversation existante. Après un premier message de ton choix, le compte administrateur doit voir ce fil et son compteur non lu, puis pouvoir répondre.

L’agent n’a exécuté aucun test fonctionnel, créé aucun compte et envoyé aucun message. Les syntaxes Python et Jinja sont vérifiées statiquement.
