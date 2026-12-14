# Menu mobile et alerte des retours bêta — 14 décembre 2026

Préparé dans `/Users/cecilecl/Documents/WEBSITE_FDA_LAST` à la demande de Cécile.
Cécile autorise le report ciblé et la mise en production le 14 décembre 2026.
Le déploiement ne constitue pas un essai fonctionnel sur téléphone.

## Menu de l'espace sur téléphone et tablette

Sous 1 100 pixels, le menu « Mon espace » est une barre fixe en bas de l'écran,
fermée au chargement, disponible pendant toute la lecture. Elle conserve les
compteurs de messages, notifications admin et nouveautés. Son panneau défile
indépendamment du contenu et reste sous le menu général. Sa hauteur tient compte
du bandeau général, du résumé et de la hauteur dynamique de la fenêtre. La zone
de sécurité du téléphone est prise en compte et un espace en fin de page permet
de faire remonter les derniers boutons au-dessus de la barre.

Un clic extérieur, Échap ou le choix d'un lien ferme le panneau sur mobile.
Échap ramène le focus sur « Mon espace ». Aucun blocage du défilement de la page,
aucune fenêtre modale et aucune préférence stockée dans le navigateur. Sur
ordinateur, la barre latérale fixe et ouverte est conservée. Sans JavaScript,
le menu reste utilisable comme un élément `details` natif, initialement ouvert.

L'ancien script intégré est remplacé par `static/espace-navigation.js` pour
regrouper l'adaptation mobile et l'actualisation des alertes. Le template charge
une nouvelle version des fichiers CSS et JS.

## Compteur sur « Retours bêta »

Un badge rouge affiche les retours non lus uniquement pour l'administratrice.
Il est calculé au rendu et actualisé toutes les 60 secondes lorsque l'onglet est
visible, à son retour au premier plan et après restauration depuis l'historique.
En cas de panne réseau, les derniers chiffres et les liens restent disponibles.

Le total et le nombre de feedbacks proviennent d'une seule requête groupée du
suivi `NotificationAdminLue` existant. Le point d'accès admin renvoie maintenant
`non_lues` et `retours_beta`. Son contrôle d'accès et les réponses privées sont
conservés. Aucun contenu de feedback n'est transmis par le compteur.

Ouvrir « Retours bêta » marque comme lus les 30 retours réellement chargés sur
cette page, ou uniquement le retour ciblé si un lien précis a été ouvert. La
31e ligne servant à détecter une page suivante reste non lue. Un retour arrivé
après cette lecture reste non lu. L'état appartient à l'admin connecté ; les
messages, autres notifications et contenus d'origine ne sont pas modifiés.

Il n'y a pas de nouvelle table, de migration, d'e-mail ni d'appel IA. Les retours
anciens sans état de lecture restent comptés jusqu'à consultation. Les demandes
de carte natale déjà conservées dans les retours suivent le même fonctionnement.

## Vérification

Inspection statique uniquement : syntaxe Python, Jinja et JavaScript. L'agent
n'a lancé ni serveur, ni essai sur téléphone, ni soumission de feedback, ni
modification d'un état de lecture en base. Vérification à effectuer par Cécile :

- Sur téléphone, descendre une longue page puis ouvrir « Mon espace » ; parcourir
  le panneau jusqu'aux derniers liens et changer de rubrique. Vérifier aussi
  l'orientation paysage, les formulaires et la fermeture du menu.
- Sur ordinateur, vérifier que le menu latéral demeure ouvert et fixe.
- Avec le compte admin, consulter les retours existants et constater la baisse
  du compteur. Un nouveau retour doit réapparaître au chargement ou à la prochaine
  actualisation, sans réinitialiser les autres notifications.

Le report porte uniquement sur les fonctions et liens modifiés dans
les fichiers divergents `routes/admin_beta.py`, `routes/outils_membres.py` et
`templates/espace_personnel/_navigation.html`. La rubrique Lives en préparation
locale n'appartient pas à cette correction.
