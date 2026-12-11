# Boucles de rétrogradation dans le calendrier

Le calendrier affiche les boucles de Mercure, Vénus, Mars, Jupiter, Saturne,
Uranus, Neptune et Pluton, indépendamment des contacts avec le thème natal.

Les quatre repères sont calculés avec Swiss Ephemeris : premier passage direct
au degré du futur retour direct, station rétrograde, station directe, puis
passage direct au degré du départ rétrograde. Les stations sont cherchées par
changement de signe de vitesse, puis affinées par bissection. Les passages aux
bornes restent sur leur branche directe ; aucun passage d'une autre rétrogradation
n'est utilisé comme remplacement. Dates, années et horaires sont affichés dans
le fuseau du calendrier, avec les positions en degrés et minutes zodiacales.

L'affichage est disponible dans les détails d'une station, les rétrogradations
du ciel collectif et un récapitulatif repliable sous le calendrier. Les bandes
de rétrogradation sont cliquables. Les quatre dates permettent de revenir au
calendrier ou d'ouvrir le journal.

Le moteur est isolé dans `utils/boucles_retrogrades.py`. Le report de production
ajoute ses résultats à la route du calendrier sans remplacer `ciel_collectif.py`,
les calculs de transits personnels ou les moteurs de rapports. Aucun thème natal,
orbe, donnée d'abonnement, mail ou appel IA n'intervient dans le calcul des boucles.

Une borne non trouvée reste explicitement indisponible : les stations connues
restent affichées. Si le module entier échoue, les autres repères du calendrier
sont conservés et l'indisponibilité des boucles est indiquée. Les stations et
résultats de boucles sont mis en cache en mémoire, sans nouvelle table ni migration.

Inspections statiques Python, Jinja et JavaScript par l'agent uniquement.
Aucun essai de calcul ni appel IA lancé. Cécile effectue les essais dans l'interface :
ouvrir décembre 2026, sélectionner la station de Saturne, puis déplier sa boucle
et vérifier les quatre repères, leur fuseau et les liens de dates.
