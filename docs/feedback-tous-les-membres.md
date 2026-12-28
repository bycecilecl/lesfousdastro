# Feedback pour tous les membres

Préparé dans `/Users/cecilecl/Documents/WEBSITE_FDA_LAST`, pour report en production à la demande de Cécile.

- Les comptes connectés actifs peuvent envoyer un retour : gratuit, Boussole, Accompagnement Astral et bêta existante. Une souscription n’est plus requise.
- Le menu affiche « Ton avis » puis « Ton feedback ». L’administration affiche « Feedbacks reçus ».
- Les retours restent privés et consultables uniquement par l’administratrice. L’auteur vient du compte connecté et non d’un champ du formulaire.
- Les notifications et leur compteur de non-lus utilisent déjà tous les retours enregistrés ; aucun nouveau système de notification n’est nécessaire.
- Les anciennes adresses et données sont conservées. Aucune migration, génération IA ni envoi d’e-mail ajouté.
- Contrôle CSRF, limites de longueur, unicité du nonce et échappement du texte conservés. Une limite de taille de requête et de dix nouveaux retours par heure et par compte encadre l’ouverture du formulaire.

Syntaxes Python et Jinja vérifiées statiquement. Aucun feedback de test ni compte créé par l’agent. Cécile vérifie la présence du lien avec les différentes formules et, si elle le souhaite, soumet un retour puis consulte son compteur et sa lecture côté administration.
