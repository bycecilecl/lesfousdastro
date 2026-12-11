# Nouveautés à consulter — 11 décembre 2026

Version préparée dans `/Users/cecilecl/Documents/WEBSITE_FDA_LAST`, validée par Cécile,
puis reportée de façon ciblée dans le dépôt de déploiement.

Les compteurs personnels rouges de « Les lunaisons » et « On décortique » signalent
les publications dont le membre n’a pas encore été averti. Ouvrir la rubrique
avec succès acquitte les publications actuellement disponibles, y compris les
anciennes pages des lunaisons. Il n’est pas nécessaire d’ouvrir chaque lecture.
Les points sur les cartes signalent les nouveautés à l’arrivée sur la liste ;
ils disparaissent lors de la consultation suivante. L’ouverture directe d’une
publication acquitte également sa nouveauté.

Une erreur, un refus d’accès, une image seule ou une requête HEAD de liste ne
marquent rien comme vu. Les comptes gratuits ou expirés n’acquittent aucun article
privé. Le retrait d’une publication la retire du compteur ; la modification d’un
contenu portant le même identifiant ne le remet pas en nouveauté.

Le suivi est propre à chaque membre. Le menu mobile fermé montre un point rouge
s’il reste des nouveautés. Actualisation asynchrone au chargement, au retour sur
l’onglet et toutes les 60 secondes si la page est visible. Seuls les identifiants
du catalogue Bludit sont gardés en mémoire pendant au maximum 60 secondes par
processus. Une panne ne marque rien comme vu et ne simule pas un compteur nul.

`lectures_nouveautes` conserve la clé membre/rubrique/contenu et la première date
d’acquittement. Bind SQLite `journal` en local, aucun bind en production.
La migration `scripts/migrate_nouveautes_espace.py` est intégrée au pré-déploiement
(`--production --apply`) et au démarrage (`--production --check`). Aucun texte,
média, journal ni message n’est dupliqué. Aucun appel IA ou envoi n’est déclenché.

Seules les inspections statiques et la migration ont été effectuées par l’agent.
Aucun essai fonctionnel, faux compte, changement de rôle ou génération exécuté.
