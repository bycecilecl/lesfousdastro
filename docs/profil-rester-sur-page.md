# Rester sur Mon profil après l’enregistrement

Modification préparée dans `/Users/cecilecl/Documents/WEBSITE_FDA_LAST`, puis reportée dans le dépôt Git sur demande de mise en production de Cécile.

- L’enregistrement des données de naissance reste sur « Mon profil », y compris après une première saisie, depuis l’abonnement ou depuis une lunaison.
- L’enregistrement de la ville des cycles revient également sur cette page, à la section correspondante.
- Les liens explicites permettent de revenir à l’inscription ou d’ouvrir la lecture de la lunaison après avoir fini de compléter le profil.
- Le formulaire du pseudo ne transmet plus de demande de retour automatique au tchat ou à la publication. Son enregistrement revient à la section du pseudo sur « Mon profil ».
- La situation actuelle, l’avatar et le choix concernant le journal dans les mails restaient déjà sur cette page.
- Aucun changement au calcul du thème, aux droits, aux données enregistrées ou aux moteurs de rapports.

Les syntaxes Python et Jinja sont vérifiées statiquement. Aucun formulaire de profil n’a été soumis par l’agent et aucun thème personnel n’a été recalculé.

Vérification par Cécile : sur son serveur local habituel, compléter puis enregistrer les données de naissance et la ville des cycles, y compris depuis un lien « Compléter mon profil » de l’abonnement. La page doit rester sur « Mon profil ». Vérifier aussi l’enregistrement du pseudo après une arrivée depuis le tchat. Les liens de retour à l’inscription et d’ouverture de la lunaison restent des actions explicites.
