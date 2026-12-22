# Carte natale et transits dans l’espace membre

Développement et validation dans `/Users/cecilecl/Documents/WEBSITE_FDA_LAST`.
Report autorisé par Cécile dans `/Users/cecilecl/Documents/GitHub/lesfousdastro`
pour la mise en production de la roue et de ses interprétations réunies.

## Données et représentation

La route privée `/mon-espace/ciel-natal` lit le profil du compte connecté. Elle
n’accepte aucun identifiant de profil dans l’URL. Le natal, ses douze maisons,
ses angles et ses aspects sont ceux déjà enregistrés ; aucune nouvelle naissance
n’est calculée et aucune donnée n’est copiée de la production. Une inspection
SQL en lecture seule confirme que le compte admin local dispose de son thème.

Le rendu SVG est construit en Python dans `utils/roue_natale.py`, avec :

- les signes tropicaux dans leur couronne, en ordre antihoraire ;
- l’Ascendant à gauche et le MC à sa longitude réelle, sans le forcer en haut ;
- les douze maisons de tailles réelles, avec leurs cuspides et chiffres romains ;
- les dix planètes du Soleil à Pluton à l’extérieur du zodiaque ;
- les degrés et rétrogradations, et les aspects au centre ;
- un trait vers le degré exact lorsque deux étiquettes doivent être espacées.

Les autres points du profil restent consultables dans « Tous les placements de
mon profil ». La carte déjà importée et la demande de carte à Cécile restent
disponibles dans un volet séparé. Ce nouveau rendu n’est pas publié sur les profils
communautaires et ne remplace pas leur mécanisme de masquage/consentement.

## Superposition des transits

La carte natale seule est accessible aux comptes gratuits avec un profil complet.
La vue `?vue=transits` reste soumise au droit `transits_personnalises`, avec accès
admin. Le contrôle a lieu côté serveur avant le calcul des transits.

La date et l’heure sont interprétées dans le fuseau des cycles du membre, ou à
défaut dans son fuseau de naissance, puis converties en UTC avant Swiss Ephemeris.
Le fuseau, le décalage UTC et l’instant UTC sont affichés. Les dates vont de 1900
à 2200. Une heure inexistante ou ambiguë au changement d’heure est refusée
explicitement ; elle n’est pas remplacée par une heure supposée.

Les positions sont géocentriques tropicales. Le cache mémoire ne contient que les
positions collectives par instant UTC, jamais les données ou aspects d’un membre.
Les aspects transit/natal sont détectés une seule fois par le détecteur existant,
avec les positions UTC de la roue et les dix planètes/angles natals affichés.
Ces résultats alimentent à la fois le SVG et les lectures. Les orbes de la carte
sont explicitement consultables : conjonction et
opposition 5°, carré et trigone 4°, sextile 3°. Les calendriers mensuels ont leur
propre sélection de périodes ; cette page est une photographie à l’heure choisie.
Les orbes, moteurs et rapports existants ne sont pas modifiés.

En superposition, toutes les planètes natales restent visibles dans la première
rangée extérieure. La seconde rangée turquoise correspond aux transits. Mars et
les cinq planètes lentes sont cochés par défaut ; Soleil, Lune, Mercure et Vénus
peuvent aussi être affichés depuis les filtres. Les aspects affichés relient une
planète transitante à une planète ou un angle natal, sans inverser leurs rôles.

## Interaction

Le JavaScript masque/affiche des groupes SVG déjà préparés, sans requête réseau :
choix des planètes, des aspects, maisons, traits, degrés, sélection au clavier ou
au clic, et agrandissement avec défilement. Les mêmes positions et aspects sont
disponibles en tableaux textuels. Les SVG et les données restent dans la réponse
privée sans cache public. Aucune image personnelle n’est enregistrée dans `static`.
Les glyphes utilisent la police DejaVu Sans déjà présente dans le projet.

## Une page pour la carte et les interprétations

« Mes transits personnels » du menu ouvre directement la vue
`/mon-espace/ciel-natal?vue=transits`. Les anciens liens `/energies-du-moment`
redirigent vers cette vue, en conservant une date/heure `instant` éventuelle.
Les droits sont relus sur la page de destination, avant le calcul des transits.

La seconde liste brute des transits est remplacée par les cartes interprétées :
climat de fond et déclencheurs rapides, texte général de la base CSV, maisons et
maîtrises de la cible natale, et lien vers le journal à la date locale choisie.
Les règles de lecture des maîtrises ne sont pas modifiées. La photo du journal,
les bilans, les moteurs de rapports et la RS ne sont pas changés.

Les filtres agissent sur les traits et les lectures ensemble. Un groupe ou une
rubrique sans résultat visible est masqué, et les compteurs suivent les filtres.
Le clic sur un trait ou sa sélection au clavier ouvre la lecture correspondante ;
le bouton « Voir sur la carte » retrouve le même aspect par son identifiant.
Il n’y a pas de seuil d’importance supplémentaire qui masquerait une lecture
alors que son aspect est affiché sur la roue.

Les regroupements et textes sont fournis par les utilitaires existants
`_selectionner_transits_visibles` et `ajouter_lectures`, sans appel IA, sans second
calcul astronomique et sans substitution de l’heure par « maintenant » ou midi.

## À regarder par Cécile

### Correction locale du clic sur une planète

Cette correction a été autorisée par Cécile pour le report dans le dépôt Git
et la mise en production, après sa préparation dans `WEBSITE_FDA_LAST`.

Les traits de repérage des planètes ne captent plus les clics. La zone active est
limitée au symbole et à son étiquette. En double roue, N identifie le natal et T
le transit. Sélectionner une planète ouvre et limite les lectures aux aspects
correspondants : pour N, les transits reçus par cette planète natale ; pour T,
les aspects émis par cette planète transitante. Le contexte est écrit au-dessus
de la liste. Une absence d’aspects ou un masquage par les filtres sont distingués.

Le bouton « Voir [planète] en transit » permet de passer explicitement du natal
au transit de la même planète ; l’inverse est aussi proposé. « Effacer la
sélection » rétablit la liste correspondant aux filtres en cours. Aucun degré,
orbe, interprétation ou calcul astronomique n’est modifié par cette correction.

À essayer : cliquer sur Saturne N, puis « Voir Saturne en transit », puis sur
Saturne T directement. Vérifier les libellés, les blocs ouverts et le cas sans
aspect. Vérifier aussi qu’un trait passant à proximité d’un symbole ne sélectionne
plus une autre planète. Aucun de ces parcours n’a été exécuté par l’agent.

### Parcours de la carte

Ouvrir, une fois connectée à ton compte admin local :

- `http://127.0.0.1:5050/mon-espace/ciel-natal` pour ta carte natale ;
- `http://127.0.0.1:5050/mon-espace/ciel-natal?vue=transits` pour la superposition.

Comparer les positions du tableau avec celles du profil et de la carte importée ;
vérifier le sens des signes, les cuspides, les angles et les planètes regroupées.
Essayer l’agrandissement et les filtres, puis une date et une heure choisies avec
les boutons Veille / Maintenant / Lendemain. Un compte gratuit doit pouvoir lire
sa roue natale, sans accéder au calcul des transits en changeant simplement l’URL.
Vérifier aussi les correspondances trait/interprétation, les compteurs après
filtrage et la date du lien vers le journal. Le texte CSV et les domaines gouvernés
doivent toujours se rapporter à la planète natale touchée, dans le sens du transit.

L’agent n’a lancé ni serveur, ni rendu de carte, ni appel astronomique d’essai, ni
test fonctionnel. Seuls la lecture statique et les contrôles de syntaxe sont faits.
Aucun appel IA, génération de rapport, envoi, écriture BDD ou déploiement.
