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
opposition 5°, carré et trigone 4°, sextile 3°. La version locale du 23 décembre
ajoute quinconce et sesqui-carré à 2°, pour la roue uniquement. Les calendriers mensuels ont leur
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

### Planètes transitantes et passages en maisons — correction locale du 23 décembre

Version préparée dans `WEBSITE_FDA_LAST`, puis validée par Cécile pour le report
Git et la mise en production des planètes, maisons, aspects mineurs et du glyphe.

Dans la vue avec les transits, le clic sur le symbole d’une planète (rangée N ou
T) sélectionne désormais toujours **cette planète transitante**. Saturne ouvre
Saturne en transit, jamais une liste des transits reçus par Saturne natal. Le
bouton de bascule entre les deux rôles est retiré. Le clic sur un trait conserve
son rôle précis : ouvrir l’aspect représenté, avec sa source et sa cible.
La vue natale seule conserve sa sélection des aspects natals.

Un sélecteur nommé présente les dix planètes du Soleil à Pluton. Sélectionner une
planète l’active aussi dans les filtres de la roue. Les six planètes cochées par
défaut restent inchangées. « Vue d’ensemble » et « Effacer la sélection » enlèvent
la sélection ponctuelle et conservent les cases et types d’aspects choisis.

Les groupes de lecture sont complétés à partir des dix positions **déjà
calculées pour la roue**. Chaque planète garde une fiche même sans aspect : degré,
signe, rétrogradation éventuelle, maison natale actuellement traversée, domaines
correspondants et texte de la base `data/transits/transits_maisons.csv`. Cette base
contient douze textes pour chacune des dix planètes. Les textes restent échappés
et consultables sous « Comprendre ce passage en maison… ». Aucun texte n’est
inventé si la base est absente ; le placement et les domaines restent visibles.

Les aspects transit/natal utilisent toujours le détecteur, les orbes et les
interprétations existants. Un groupe sélectionné sans aspect est conservé et
explique cette absence. Un masquage par les types d’aspects est signalé séparément.
Les traits, les groupes et les compteurs suivent la même sélection.

Aucun calcul supplémentaire, appel IA, changement des orbes, écriture BDD ou
modification des moteurs de rapports/RS. Seule la route privée de la roue utilise
l’enrichissement des passages en maisons ; les autres appelants d’`ajouter_lectures`
restent inchangés.

À regarder par Cécile : choisir Saturne puis Jupiter, avec ou sans aspects ;
comparer le degré et la maison à la table de positions ; lire un passage en maison
et un aspect ; choisir Soleil depuis le sélecteur ; cliquer sur Saturne N et T ;
cliquer sur le trait Neptune/Saturne puis revenir à Saturne ; essayer les cases
des filtres et la vue natale seule. L’agent n’a exécuté aucun de ces parcours.

### Quinconce et sesqui-carré — ajout local du 23 décembre

Pour la roue avec transits, le catalogue ajoute le quinconce (150°) et le
sesqui-carré (135°), avec une orbe maximale inclusive de 2° chacun. Les orbes des
cinq autres aspects sont conservées. Les sept types sont toujours proposés dans
les filtres, même sans occurrence à l’instant affiché. Les deux nouveaux types
sont cochés initialement, comme les autres, et peuvent être désactivés séparément.

Le calcul utilise les mêmes longitudes, cibles natales et angles que les aspects
majeurs. Un catalogue et des orbes propres à la roue sont passés explicitement au
détecteur. Ses valeurs par défaut et `utils/transits/config.py` sont inchangés :
aucun ajout aux calendriers, météos, moteurs de rapports ou Révolution Solaire.
La vue natale conserve ses aspects enregistrés et son catalogue précédent.

Les traits des quinconces sont verts en pointillés ; ceux des sesqui-carrés sont
violets avec un tireté distinct. Les légendes et les orbes affichées incluent les
deux types. Les filtres existants s’appliquent aux traits, compteurs, groupes et
lectures via les mêmes codes `quinconce` et `sesqui-carre`.

La base CSV n’a pas de texte général pour ces deux aspects : aucun carré ou autre
aspect n’est substitué. La fiche signale le texte manquant, tout en conservant
les domaines liés à la cible natale lorsque disponibles. Aucun texte n’est ajouté
à la base et aucun appel IA n’est effectué.

À regarder par Cécile : choisir une date avec un quinconce ou un sesqui-carré ;
comparer l’orbe affichée ; cocher et décocher chaque type ; suivre un trait vers
sa lecture ; vérifier que la liste et les compteurs suivent les cases, y compris
lorsqu’une planète n’a plus d’aspect visible. Aucun de ces parcours n’a été lancé
par l’agent. Cette version est validée par Cécile pour sa mise en production.

### Glyphe de Pluton — présentation locale

Sur les deux rangées de la roue et les fiches des transits, le monogramme PL est
remplacé par la forme cercle au-dessus du croissant et de la croix. Le tracé SVG
commun est dans `partials/glyphe_pluton.html`, car la police de la carte ne possède
pas le caractère Unicode correspondant (U+2BD3). Aucun ajout de police ou requête
externe n’est nécessaire. Couleur de la planète natale, turquoise des transits,
zone de clic, sélection et degrés sont conservés. Le nom Pluton reste présent
dans les libellés accessibles.

Ce changement de présentation, sans changement des données, calculs ou rapports,
est validé par Cécile pour la mise en production.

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
Aucun appel IA, génération de rapport, envoi ou écriture BDD. La correction du
23 décembre a été validée par Cécile pour le report Git et la mise en production.
Le déploiement effectif est vérifié séparément dans Railway.
