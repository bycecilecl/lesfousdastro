# Notes étendues et transits depuis le journal — local

Version développée et validée dans `/Users/cecilecl/Documents/WEBSITE_FDA_LAST`, puis reportée dans `/Users/cecilecl/Documents/GitHub/lesfousdastro` pour la production. Le blueprint de lecture est enregistré par `espace_wsgi.py` en production, au lieu de `main.py` dans le local.

## Une note de période, un ruban

La note conserve sa seule entrée existante, avec ses dates de début et de fin. Aucun nouveau champ, aucune création de note par journée, aucune fusion ou suppression des anciennes notes.

Dans le calendrier, une note de période apparaît sous forme d'un ruban vert de la première à la dernière date incluse. S'il traverse une semaine ou un mois, il se poursuit sur la ligne ou la page suivante, avec des flèches de continuation ; les fragments ouvrent la même entrée. Les périodes superposées occupent des lignes distinctes. Les périodes ouvertes « toujours en cours » vont jusqu'au jour actuel.

Le comportement vaut pour les vues personnelle, rapide, RS, ciel collectif et agenda lunaire. Le filtre Journal masque aussi les rubans. Les compteurs quotidiens sont réservés aux notes de journée ; une période n'y est plus répétée. Cliquer sur une date peut toujours montrer la période correspondante dans le détail du jour, avec ses dates complètes.

## Les transits de la date de la note

Dans le journal, le volet **Les transits de cette date** est disponible à l'écriture, à la modification et à la relecture. Il est réservé aux mêmes accès que la carte des transits : Accompagnement Astral ou administration. Le compte gratuit et Boussole ne gagnent pas les transits personnels complets.

- À l'écriture, il suit la date de l'observation. Pour une période, sa date de consultation peut être choisie entre le début et la fin, sans changer les dates de la note.
- Le repère est fixé par défaut à **12 h dans le fuseau du profil**, avec une heure réglable. C'est une photographie à l'heure indiquée, pas l'ensemble des contacts traversés pendant les 24 h. La précision est affichée dans le volet ; la Lune peut changer de contacts dans la journée.
- Les dix planètes sont affichées, y compris Soleil, Lune, Mercure et Vénus, avec leurs maisons de passage et tous leurs aspects retenus aux planètes/angles natals. Les planètes sans aspect gardent leur passage en maison.
- Les calculs utilisent directement `preparer_roue` : mêmes positions, mêmes sept types d'aspects et mêmes orbes, dont quinconce et sesqui-carré à 2°. Aucun autre point, aucun calcul IA, aucune interprétation inventée.
- Un lien ouvre la carte au même instant. Les lectures recalculées utilisent le thème actuel ; elles ne remplacent pas les anciennes photos astrologiques conservées dans `transits_actifs`.
- Le calcul ne commence qu'à l'ouverture du volet. Changer de date ou d'heure annule la lecture précédente et évite qu'une réponse retardée remplace la bonne date. Le texte en cours n'est pas rechargé.
- Le endpoint GET `/mon-espace/journal/transits` est privé : compte actif connecté, contrôle de formule côté serveur, uniquement le profil de ce compte, aucune écriture de journal, aucun appel extérieur, aucun appel IA. Les réponses ne sont pas mises en cache.

## Vérification par Cécile

L'agent a seulement inspecté et vérifié la syntaxe. Aucun serveur lancé, test, calcul astronomique, appel IA ou enregistrement de note exécuté.

Dans le local :

1. Créer une note « Maroc », type « Une période », du 1er au 14 février ; ouvrir février au calendrier. Un ruban doit relier les dates, sans compteur quotidien pour cette période seule. Les fragments des semaines ouvrent la même entrée.
2. Vérifier une période à cheval sur deux mois, une période toujours en cours et deux périodes qui se chevauchent. Tester aussi le filtre Journal et la vue Agenda lunaire.
3. Créer une note de journée sur une date couverte par Maroc : seul ce nouveau jour doit avoir un compteur quotidien.
4. Dans le journal, ouvrir Les transits de cette date. Vérifier les dix planètes et l'heure/fuseau affichés ; comparer le lien « Voir cette date sur ma carte » au même instant, avec tous les filtres de planètes cochés.
5. Pour Maroc, choisir un autre jour entre le 1er et le 14, puis modifier l'heure. Le texte et les dates de la note doivent rester intacts. Revenir au journal après sauvegarde et ouvrir le même volet.
6. Vérifier qu'un compte gratuit ou Boussole ne peut pas appeler le endpoint des transits personnels.

Les tests unitaires préparés (sources fictives et calcul de roue simulé, sans données réelles ni IA) peuvent être lancés par Cécile avec :

```sh
env/bin/python -m unittest discover -s tests -p test_journal_transits.py
node --test tests/test_calendrier_notes_periodes.cjs
```
