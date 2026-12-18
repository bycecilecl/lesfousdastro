"""Méthode versionnée de Ma Voie Pro.

Ce fichier décrit la sélection et l'ordre des facteurs. Les interprétations
professionnelles sont sélectionnées dans la colonne PRO des CSV data/BDD ASTRO.
"""

NOM_PRODUIT = "Ma Voie Pro"
VERSION_METHODE = "0.11.0"
CIBLE_MOTS = (1600, 2100)
# Le prompt actuel choisit librement ses titres et leur ordre.
TITRES_LIBRES = True

# Ces niveaux structurent le raisonnement et sa restitution. Ils ne constituent
# ni une BDD d'interprétation, ni une table « placement = métier ».
NIVEAUX_LECTURE = (
    (
        "Fonctions et activités",
        "Identifier des actions et des problèmes à traiter : ce que la personne "
        "pourrait aimer faire, sans en déduire une compétence acquise.",
    ),
    (
        "Secteurs et objets du travail",
        "Comparer plusieurs applications des mêmes fonctions : travail sur des "
        "personnes, des informations, des systèmes, des objets ou des ressources.",
    ),
    (
        "Familles de métiers et exemples",
        "Sélectionner et hiérarchiser des pistes concrètes après comparaison "
        "des soutiens astrologiques, des nuances et des éléments manquants.",
    ),
    (
        "Conditions d'exercice et confrontation au réel",
        "Préciser le quotidien et le cadre possibles, puis ce qu'il reste à "
        "vérifier avec les intérêts, l'expérience et les contraintes de la personne.",
    ),
)

# Cet axe traverse les quatre niveaux de lecture ; il ne décrit ni une
# hiérarchie des personnes ni des étapes prédictives d'une carrière.
MODALITES_EXPRESSION = (
    (
        "Expression dans le travail courant",
        "Décrire des tâches et métiers concrets d'exécution, de production, "
        "d'organisation, de vente ou de service, avec leurs propres compétences "
        "et conditions d'accès, sans supposer de qualification déjà acquise.",
    ),
    (
        "Expression spécialisée avec des acquis appropriés",
        "Montrer les variantes qui demandent un apprentissage, une formation, "
        "une pratique ou davantage de responsabilités ; les présenter sous condition.",
    ),
    (
        "Expression éventuelle dans la transmission ou l'accompagnement",
        "L'envisager seulement si la famille professionnelle et les facteurs "
        "retenus le justifient, avec des compétences spécifiques à construire "
        "ou à vérifier, sans en faire l'aboutissement obligatoire du parcours.",
    ),
)

# Comparer d'abord la réalité du travail, sans liste de secteurs classés
# qui amorcerait systématiquement la réponse vers les mêmes professions.
DIMENSIONS_TRAVAIL = (
    "activité physique, gestes et manipulation / activité documentaire ou abstraite",
    "mobilité, déplacements et terrain / poste principalement sédentaire",
    "extérieur, atelier, chantier, lieu d'accueil ou bureau",
    "travail sur la matière, le vivant, les personnes ou les informations",
    "intervention immédiate / tâches planifiées et suivies dans la durée",
    "autonomie, consignes, hiérarchie et responsabilités",
    "contact avec un public, coopération en équipe ou concentration solitaire",
)

# Catalogue historique des parties ; non imposé lorsque TITRES_LIBRES est vrai.
SECTIONS = (
    {
        "id": "travail_quotidien",
        "titre": "Ton travail au quotidien",
        "facteurs": (
            "Maison VI", "signe de la Maison VI", "planètes en Maison VI",
            "maître principal de VI", "second maître éventuel de VI",
            "signe, maison, aspects et rétrogradation des maîtres de VI",
        ),
    },
    {
        "id": "vocation",
        "titre": "Ta vocation et ta direction professionnelle",
        "facteurs": (
            "Maison X / MC", "signe de la Maison X", "planètes en Maison X",
            "maître principal de X", "second maître éventuel de X",
            "signe, maison, aspects et rétrogradation des maîtres de X",
        ),
    },
    {
        "id": "coherence",
        "titre": "Comment concilier métier et vocation",
        "facteurs": (
            "aspects entre maîtres de VI et X", "signes des maîtres",
            "maisons des maîtres", "tensions ou complémentarités",
        ),
    },
    {
        "id": "ressources_et_voie",
        "titre": "Tes ressources et tes conditions de réussite",
        "facteurs": (
            "Maison II, son signe et son maître", "Mercure", "Saturne",
            "interceptions", "rétrogradations des maîtres de II, VI et X",
            "Part de Fortune : signe, maison, maîtres du signe et contacts serrés",
            "Nœuds lunaires : axe Nord–Sud et contribution explicite des placements et aspects de ses maîtres",
            "Chiron si fourni : signe, maison, maître du signe et aspects",
        ),
    },
    {
        "id": "confrontation_natal",
        "titre": "Comment ton profil natal nuance ces pistes",
        "facteurs": (
            "confrontation après l'étude professionnelle et avant les métiers",
            "Ascendant et ses deux maîtres éventuels",
            "Soleil, Lune, Mercure, Vénus, Mars et Saturne en signe, maison et aspects",
            "tempérament, action, sécurité, autonomie et rapport au cadre",
            "écarts entre les hypothèses professionnelles et le fonctionnement natal",
        ),
    },
    {
        "id": "pistes_professionnelles",
        "titre": "Les pistes professionnelles qui te correspondent le mieux",
        "facteurs": (
            "synthèse prioritaire du MC et de ses maîtres",
            "pistes confrontées au profil natal avant sélection des métiers",
            "croisement avec VI, II, Mercure et Saturne",
            "Part de Fortune corrélée aux pistes comme complément d'épanouissement",
            "fonctions, secteurs, familles de métiers et conditions d'exercice",
            "expressions courantes et spécialisées, selon les acquis réels",
            "comparaison d'hypothèses et convergences distinctes",
        ),
    },
)

PRINCIPES = (
    "La colonne PRO est le référentiel professionnel ; sélectionner les entrées correspondant au thème, conserver leurs sources et croiser leur contenu sans recopier une succession de fiches.",
    "Les Nœuds lunaires complètent les facteurs professionnels : expliciter comment les placements et aspects de leurs maîtres renforcent ou nuancent II, VI, MC/X et le natal, sans destin professionnel imposé ni double comptage des contacts symétriques.",
    "Chiron complète les pistes par son signe, sa maison, les maîtres de son signe et ses aspects ; ne supposer ni blessure vécue ni vocation thérapeutique.",
    "Une réception mutuelle exige que chaque planète soit dans un signe gouverné par l'autre selon les maîtres retenus ; une maîtrise à sens unique ou deux maîtres de la même maison ne suffisent pas.",
    "La Part de Fortune complète la lecture de l'épanouissement : croiser son signe, sa maison, ses maîtres et ses contacts avec II, VI, MC/X et le natal ; elle ne suffit ni à choisir un métier ni à promettre des revenus.",
    "La Part de Fortune ne gouverne aucune maison ; son calcul à partir des luminaires et de l'Ascendant et les contacts répétés ne constituent pas des confirmations indépendantes.",
    "Un métier précis ne doit jamais être affirmé comme une certitude.",
    "Les domaines et métiers sont proposés seulement lorsqu'ils sont confirmés par plusieurs facteurs.",
    "Comparer des applications professionnelles différentes avant de sélectionner les pistes ; aucun secteur n'est privilégié par défaut.",
    "Décrire et comparer la réalité du travail : terrain ou sédentarité, gestes ou abstraction, outils, rythme et relations ; ne déduire aucune préférence avec certitude.",
    "Retenir au plus trois pistes, avec au plus deux exemples de métiers par piste ; aucune obligation de remplir un quota.",
    "Le thème natal ne mesure ni le niveau de conscience, ni l'expérience, ni la capacité à accompagner ; les variantes de métier restent conditionnelles aux acquis réels.",
    "Les métiers courants ont une valeur et des compétences propres ; l'expertise, la direction ou l'accompagnement ne sont pas un accomplissement supérieur obligatoire.",
    "Relationnel, sensibilité et profondeur ne suffisent pas à conclure à l'accompagnement ; technique et numérique exigent aussi des convergences, sans équivalence automatique avec une planète.",
    "L'interception se lit comme un axe avec ses deux signes, leurs maisons, leurs maîtres et leurs liens professionnels, même sans planète dans l'un des signes.",
    "Le maître d'une maison peut être plus parlant que le signe de la cuspide.",
    "Une rétrogradation décrit une relation plus intérieure, indirecte ou à retravailler avec la fonction de la planète ; elle ne constitue pas un échec annoncé.",
    "Une interception est une piste complémentaire et ne suffit pas à elle seule à annoncer une réorientation future.",
    "Pour une cuspide en Scorpion, Verseau ou Poissons, analyser systématiquement les deux maîtres : Pluton et Mars ; Uranus et Saturne ; Neptune et Jupiter.",
)

DOUBLES_MAITRES = {
    "Scorpion": ("Pluton", "Mars"),
    "Verseau": ("Uranus", "Saturne"),
    "Poissons": ("Neptune", "Jupiter"),
}

# Contrat canonique avec les colonnes PRO des CSV ``data/BDD ASTRO``.
# ``maitre_mdc`` et ``maitre_de_10`` sont deux alias du même rôle dans ces fichiers.
# Les maîtres sont volontairement recherchés par leur rôle (``maitre_de_6``),
# jamais par la planète qui l'occupe. Ainsi le texte décrit sa fonction dans le
# thème professionnel, qu'il s'agisse de Jupiter, Saturne ou toute autre planète.
RECHERCHES_BDD = {
    "placements": (
        {"TYPE": "maison_2", "DONNEE": "Signe", "VALEUR": "{signe}", "COLONNE": "PRO"},
        {"TYPE": "maison_6", "DONNEE": "Signe", "VALEUR": "{signe}", "COLONNE": "PRO"},
        {"TYPE": "maison_10", "DONNEE": "Signe", "VALEUR": "{signe}", "COLONNE": "PRO"},
        {"TYPE": "maitre_de_2", "DONNEE": "Signe", "VALEUR": "{signe}", "COLONNE": "PRO"},
        {"TYPE": "maitre_de_2", "DONNEE": "Maison", "VALEUR": "{maison}", "COLONNE": "PRO"},
        {"TYPE": "maitre_de_6", "DONNEE": "Signe", "VALEUR": "{signe}", "COLONNE": "PRO"},
        {"TYPE": "maitre_de_6", "DONNEE": "Maison", "VALEUR": "{maison}", "COLONNE": "PRO"},
        {"TYPE": "maitre_de_10", "DONNEE": "Signe", "VALEUR": "{signe}", "COLONNE": "PRO"},
        {"TYPE": "maitre_de_10", "DONNEE": "Maison", "VALEUR": "{maison}", "COLONNE": "PRO"},
    ),
    "aspects": (
        {"PLANETE_1": "maitre_de_2", "ASPECT": "{aspect}", "PLANETE_2": "{facteur}", "COLONNE": "PRO"},
        {"PLANETE_1": "maitre_de_6", "ASPECT": "{aspect}", "PLANETE_2": "{facteur}", "COLONNE": "PRO"},
        {"PLANETE_1": "maitre_de_10", "ASPECT": "{aspect}", "PLANETE_2": "{facteur}", "COLONNE": "PRO"},
    ),
}
