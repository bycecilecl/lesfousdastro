"""Une phrase d’accueil à partir du Soleil, de l’ascendant et de la Lune."""


PHRASES_PAR_TRIO = {
    ("Balance", "Balance", "Scorpion"): (
        "Tu as le tact pour aborder les sujets qui fâchent, quitte à bousculer un peu l’équilibre "
        "pour retrouver une relation plus sincère."
    ),
    ("Capricorne", "Gémeaux", "Cancer"): (
        "Quand quelqu’un que tu aimes perd pied, tu sais trouver les mots qui détendent l’atmosphère "
        "et prendre les choses en main pour l’aider à retrouver ses repères."
    ),
}

SITUATIONS_LUNAIRES = {
    "Bélier": ("feu", "une décision qui te tient à cœur tarde à se prendre"),
    "Taureau": ("terre", "tes habitudes changent et que tu dois retrouver ton rythme"),
    "Gémeaux": ("air", "tu entends plusieurs versions de la même histoire"),
    "Cancer": ("eau", "un proche a besoin de retrouver ses repères"),
    "Lion": ("feu", "tu as envie de partager quelque chose qui te tient à cœur"),
    "Vierge": ("terre", "plusieurs petits soucis s’accumulent"),
    "Balance": ("air", "un désaccord menace un lien auquel tu tiens"),
    "Scorpion": ("eau", "tu sens que quelque chose d’important reste sous silence"),
    "Sagittaire": ("feu", "une situation s’enlise et que tu as besoin d’un nouvel élan"),
    "Capricorne": ("terre", "d’autres personnes comptent sur toi"),
    "Verseau": ("air", "les attentes du groupe te laissent peu de marge"),
    "Poissons": ("eau", "l’ambiance autour de toi devient pesante"),
}

REACTIONS_ASCENDANT = {
    "Bélier": "prends les devants",
    "Taureau": "prends le temps de voir sur quoi tu peux t’appuyer",
    "Gémeaux": "poses les questions que la situation appelle",
    "Cancer": "fais d’abord une place à ce que chacun ressent",
    "Lion": "oses dire tout haut ce que tu crois possible",
    "Vierge": "repères le détail sur lequel tu peux agir",
    "Balance": "cherches un point d’entente",
    "Scorpion": "vas droit au sujet que les autres évitent",
    "Sagittaire": "regardes la situation dans un contexte plus large",
    "Capricorne": "mets de l’ordre dans les priorités",
    "Verseau": "proposes une autre façon de faire",
    "Poissons": "prêtes attention aux réactions les plus discrètes",
}

# Le signe solaire donne une direction à la réaction, selon le contexte lunaire.
INTENTIONS_SOLAIRES = {
    "Bélier": {
        "feu": "donner une suite concrète à ce qui t’anime",
        "terre": "débloquer la situation par une première décision",
        "air": "aider chacun à dire clairement ce qu’il veut",
        "eau": "faire le premier pas dans une conversation difficile",
    },
    "Taureau": {
        "feu": "consacrer ton énergie à quelque chose qui dure",
        "terre": "recréer des habitudes sur lesquelles tu peux compter",
        "air": "ramener la discussion à ce qui est faisable",
        "eau": "offrir un appui concret à ceux qui en ont besoin",
    },
    "Gémeaux": {
        "feu": "explorer les possibilités qui s’ouvrent à toi",
        "terre": "trouver plusieurs façons de rendre le quotidien plus simple",
        "air": "faire circuler les informations qui manquent à la discussion",
        "eau": "mettre des mots sur une impression encore floue",
    },
    "Cancer": {
        "feu": "faire une place à ceux avec qui tu as envie de partager cet élan",
        "terre": "préserver les habitudes qui te ressourcent",
        "air": "aider les personnes concernées à se sentir entendues",
        "eau": "créer un climat où l’on peut parler en confiance",
    },
    "Lion": {
        "feu": "donner aux autres l’envie de prendre part à ce que tu lances",
        "terre": "remettre un peu de plaisir dans ce qui est devenu mécanique",
        "air": "défendre une idée à laquelle tu crois",
        "eau": "rappeler aux personnes concernées ce qu’elles peuvent apporter",
    },
    "Vierge": {
        "feu": "transformer un élan en étapes réalisables",
        "terre": "simplifier concrètement ce qui te complique la vie",
        "air": "distinguer les faits des suppositions",
        "eau": "trouver le geste concret qui pourrait soulager la situation",
    },
    "Balance": {
        "feu": "trouver comment avancer ensemble",
        "terre": "construire un arrangement que chacun pourra tenir",
        "air": "faire une place aux différents points de vue dans la décision",
        "eau": "aborder le fond tout en préservant le lien",
    },
    "Scorpion": {
        "feu": "aller au bout de ce qui compte vraiment pour toi",
        "terre": "changer ce qui entretient la difficulté",
        "air": "comprendre ce qui motive vraiment les réactions",
        "eau": "savoir sur quelles relations tu peux compter",
    },
    "Sagittaire": {
        "feu": "donner à ton élan une direction qui a du sens pour toi",
        "terre": "retrouver de la liberté dans ta façon de t’organiser",
        "air": "élargir la discussion à des idées jusque-là écartées",
        "eau": "faire entrevoir des possibilités à quelqu’un qui se sent coincé",
    },
    "Capricorne": {
        "feu": "donner une direction et une échéance à ce que tu veux entreprendre",
        "terre": "poser des bases solides pour la suite",
        "air": "faire déboucher les échanges sur une décision tenable",
        "eau": "organiser un soutien qui tienne dans la durée",
    },
    "Verseau": {
        "feu": "mettre une idée neuve à l’épreuve du réel",
        "terre": "repenser une habitude qui a perdu son utilité",
        "air": "laisser de la place à des choix différents dans un cadre commun",
        "eau": "trouver un appui collectif qui respecte l’autonomie de chacun",
    },
    "Poissons": {
        "feu": "donner forme à quelque chose que tu avais d’abord pressenti",
        "terre": "redonner une place à l’imagination dans ton quotidien",
        "air": "comprendre ce que chacun cherche à exprimer à sa manière",
        "eau": "accueillir ce qui se passe avec un peu plus de douceur",
    },
}


def synthese_trio_natal(soleil, ascendant, lune):
    if not (soleil and ascendant and lune):
        return None

    phrase = PHRASES_PAR_TRIO.get((soleil, ascendant, lune))
    if phrase:
        return phrase

    element, situation = SITUATIONS_LUNAIRES[lune]
    reaction = REACTIONS_ASCENDANT[ascendant]
    intention = INTENTIONS_SOLAIRES[soleil][element]
    return f"Quand {situation}, tu {reaction} pour {intention}."
