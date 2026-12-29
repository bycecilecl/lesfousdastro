"""Interprétation du nakshatra de la Lune natale enregistrée dans le profil."""
import json
from math import isfinite

from utils.calculs_astrologiques import SIGNES_ZODIAC, get_nakshatra_name
from utils.synthese_trio_natal import synthese_trio_natal


DESCRIPTIONS = {
    "Ashwini": (
        "Ashwini, 1er nakshatra, va de 0°00' à 13°20' du Bélier sidéral, avec Ketu pour planète "
        "maîtresse et les Ashwins, médecins des dieux, pour divinités.",
        "C'est un nakshatra léger (laghu) : vif et spontané, comme la tête de cheval qui le symbolise, "
        "il fonce, initie et sait porter secours.",
        "Son élan est précieux, mais il peut tourner à l'impatience, à la précipitation et aux projets "
        "vite abandonnés.",
    ),
    "Bharani": (
        "Bharani, 2e nakshatra, va de 13°20' à 26°40' du Bélier sidéral, avec Vénus pour planète "
        "maîtresse et Yama, le dieu de la mort, pour divinité.",
        "C'est un nakshatra féroce (ugra) : comme la matrice qui le symbolise, il porte, transforme et "
        "donne naissance, avec courage et intensité.",
        "Il sait assumer de lourdes charges, mais peut basculer dans les excès, la possessivité ou le "
        "tout ou rien.",
    ),
    "Krittika": (
        "Krittika, 3e nakshatra, va de 26°40' du Bélier à 10°00' du Taureau sidéral, avec le Soleil "
        "pour planète maîtresse et Agni, le dieu du feu, pour divinité.",
        "C'est un nakshatra mixte (mishra) : comme la lame qui le symbolise, il tranche, purifie et va "
        "à l'essentiel, avec franchise et détermination.",
        "Sa chaleur nourrit et protège, mais ses mots peuvent aussi brûler et blesser.",
    ),
    "Rohini": (
        "Rohini, 4e nakshatra, va de 10°00' à 23°20' du Taureau sidéral, avec la Lune pour planète "
        "maîtresse et Brahma, le créateur, pour divinité.",
        "C'est un nakshatra fixe (dhruva) : comme le char qui le symbolise, il transporte les "
        "richesses, fait croître ce qu'il entreprend et aime la beauté, avec charme et sensualité.",
        "Son besoin de stabilité est une force, mais il peut mener à l'attachement, à la jalousie et à "
        "la résistance au changement.",
    ),
    "Mrigashira": (
        "Mrigashira, 5e nakshatra, va de 23°20' du Taureau à 6°40' des Gémeaux sidéraux, avec Mars "
        "pour planète maîtresse et Soma, le dieu lunaire, pour divinité.",
        "C'est un nakshatra doux (mridu) : comme la tête de cerf qui le symbolise, il explore, flaire "
        "et cherche, avec curiosité et délicatesse.",
        "Sa quête le fait avancer, mais elle peut le rendre insatisfait, méfiant et instable.",
    ),
    "Ardra": (
        "Ardra, 6e nakshatra, va de 6°40' à 20°00' des Gémeaux sidéraux, avec Rahu pour planète "
        "maîtresse et Rudra, le dieu de la tempête, pour divinité.",
        "C'est un nakshatra tranchant (tikshna) : comme la larme qui le symbolise, il vit des émotions "
        "intenses et des bouleversements qui nettoient pour permettre de repartir sur du neuf.",
        "Vif et analytique, il veut comprendre le fond des choses, mais peut être agité, critique ou "
        "destructeur.",
    ),
    "Punarvasu": (
        "Punarvasu, 7e nakshatra, va de 20°00' des Gémeaux à 3°20' du Cancer sidéral, avec Jupiter "
        "pour planète maîtresse et Aditi, la mère des dieux, pour divinité.",
        "C'est un nakshatra mobile (chara) : comme le carquois qui le symbolise, il récupère ses "
        "flèches et repart, avec optimisme et générosité.",
        "Il sait toujours recommencer, mais peut se disperser, se répéter ou pécher par excès de "
        "confiance.",
    ),
    "Pushya": (
        "Pushya, 8e nakshatra, va de 3°20' à 16°40' du Cancer sidéral, avec Saturne pour planète "
        "maîtresse et Brihaspati, le maître des dieux, pour divinité.",
        "C'est un nakshatra léger (laghu) : comme le pis de la vache qui le symbolise, il nourrit, "
        "soutient et fait grandir, avec patience et dévouement.",
        "Très fiable, il peut pourtant trop porter les autres, se rigidifier ou faire la morale.",
    ),
    "Ashlesha": (
        "Ashlesha, 9e nakshatra, va de 16°40' à 30°00' du Cancer sidéral, avec Mercure pour planète "
        "maîtresse et les Nagas, les divinités serpents, pour divinités.",
        "C'est un nakshatra tranchant (tikshna) : comme le serpent enroulé qui le symbolise, il "
        "observe, pressent et perce les intentions cachées.",
        "Sa finesse est redoutable, mais elle peut virer à la méfiance, à l'emprise ou à la "
        "manipulation.",
    ),
    "Magha": (
        "Magha, 10e nakshatra, va de 0°00' à 13°20' du Lion sidéral, avec Ketu pour planète maîtresse "
        "et les Pitris, les ancêtres, pour divinités.",
        "C'est un nakshatra féroce (ugra) : comme le trône qui le symbolise, il a de la prestance, le "
        "sens de l'honneur et un lien fort avec sa lignée.",
        "Il est fait pour transmettre, mais peut tomber dans l'orgueil et le besoin de reconnaissance.",
    ),
    "Purva Phalguni": (
        "Purva Phalguni, 11e nakshatra, va de 13°20' à 26°40' du Lion sidéral, avec Vénus pour planète "
        "maîtresse et Bhaga, le dieu de la bonne fortune, pour divinité.",
        "C'est un nakshatra féroce (ugra) : comme le hamac qui le symbolise, il aime le repos, le "
        "plaisir et l'amour, avec chaleur et créativité.",
        "Il sait profiter de la vie, mais peut céder à la facilité, à la vanité ou à la "
        "procrastination.",
    ),
    "Uttara Phalguni": (
        "Uttara Phalguni, 12e nakshatra, va de 26°40' du Lion à 10°00' de la Vierge sidérale, avec le "
        "Soleil pour planète maîtresse et Aryaman, le dieu des alliances, pour divinité.",
        "C'est un nakshatra fixe (dhruva) : comme les pieds du lit qui le symbolisent, il soutient, "
        "s'engage et dure, avec loyauté et générosité.",
        "On peut compter sur lui, mais il peut avoir du mal à demander de l'aide et se montrer "
        "exigeant.",
    ),
    "Hasta": (
        "Hasta, 13e nakshatra, va de 10°00' à 23°20' de la Vierge sidérale, avec la Lune pour planète "
        "maîtresse et Savitar, le dieu solaire, pour divinité.",
        "C'est un nakshatra léger (laghu) : comme la main qui le symbolise, il saisit, façonne et "
        "répare, avec habileté, humour et ingéniosité.",
        "Il trouve des solutions à tout, mais peut s'inquiéter, ruser ou vouloir tout maîtriser.",
    ),
    "Chitra": (
        "Chitra, 14e nakshatra, va de 23°20' de la Vierge à 6°40' de la Balance sidérale, avec Mars "
        "pour planète maîtresse et Tvashtar, l'architecte divin, pour divinité.",
        "C'est un nakshatra doux (mridu) : comme le joyau qui le symbolise, il brille, crée et aime "
        "les choses belles et bien construites.",
        "Son sens esthétique est remarquable, mais il peut s'attacher aux apparences et se montrer "
        "égocentrique.",
    ),
    "Swati": (
        "Swati, 15e nakshatra, va de 6°40' à 20°00' de la Balance sidérale, avec Rahu pour planète "
        "maîtresse et Vayu, le dieu du vent, pour divinité.",
        "C'est un nakshatra mobile (chara) : il aime le changement, les déplacements et les échanges, "
        "et comme la jeune pousse qui le symbolise, il plie sans rompre, avec souplesse, indépendance "
        "et diplomatie.",
        "Son énergie a besoin de circuler, mais à force de suivre le vent, elle peut se disperser, "
        "hésiter et peiner à s'enraciner.",
    ),
    "Vishakha": (
        "Vishakha, 16e nakshatra, va de 20°00' de la Balance à 3°20' du Scorpion sidéral, avec Jupiter "
        "pour planète maîtresse et Indra et Agni pour divinités.",
        "C'est un nakshatra mixte (mishra) : comme l'arc de triomphe qui le symbolise, il vise un but "
        "et s'y tient, avec ambition et ténacité.",
        "Sa détermination mène loin, mais peut nourrir l'insatisfaction, l'envie ou l'obsession.",
    ),
    "Anuradha": (
        "Anuradha, 17e nakshatra, va de 3°20' à 16°40' du Scorpion sidéral, avec Saturne pour planète "
        "maîtresse et Mitra, le dieu de l'amitié, pour divinité.",
        "C'est un nakshatra doux (mridu) : comme le lotus qui le symbolise, il fleurit même dans la "
        "boue, avec fidélité, dévotion et persévérance.",
        "Il sait fédérer, mais reste sensible au rejet et peut souffrir en silence.",
    ),
    "Jyeshtha": (
        "Jyeshtha, 18e nakshatra, va de 16°40' à 30°00' du Scorpion sidéral, avec Mercure pour planète "
        "maîtresse et Indra, le roi des dieux, pour divinité.",
        "C'est un nakshatra tranchant (tikshna) : comme le talisman qui le symbolise, il protège, "
        "prend les responsabilités et joue le rôle de l'aîné.",
        "Intelligent et courageux, il peut tomber dans l'orgueil, la jalousie ou le contrôle.",
    ),
    "Mula": (
        "Mula, 19e nakshatra, va de 0°00' à 13°20' du Sagittaire sidéral, avec Ketu pour planète "
        "maîtresse et Nirriti, la déesse de la destruction, pour divinité.",
        "C'est un nakshatra tranchant (tikshna) : comme les racines nouées qui le symbolisent, il "
        "creuse jusqu'au fond des choses, quitte à tout déraciner.",
        "Sa quête de vérité est puissante, mais elle peut provoquer des ruptures brutales.",
    ),
    "Purva Ashadha": (
        "Purva Ashadha, 20e nakshatra, va de 13°20' à 26°40' du Sagittaire sidéral, avec Vénus pour "
        "planète maîtresse et Apas, les eaux, pour divinité.",
        "C'est un nakshatra féroce (ugra) : comme l'éventail qui le symbolise, il attise, purifie et "
        "entraîne, avec enthousiasme et force de conviction.",
        "Il se sent invincible, mais peut s'entêter et refuser de reconnaître ses torts.",
    ),
    "Uttara Ashadha": (
        "Uttara Ashadha, 21e nakshatra, va de 26°40' du Sagittaire à 10°00' du Capricorne sidéral, "
        "avec le Soleil pour planète maîtresse et les Vishvadevas, les dieux universels, pour "
        "divinités.",
        "C'est un nakshatra fixe (dhruva) : comme la défense d'éléphant qui le symbolise, il avance "
        "avec force, intégrité et persévérance.",
        "Ses réussites sont durables, mais il peut se rigidifier et s'isoler dans ses responsabilités.",
    ),
    "Shravana": (
        "Shravana, 22e nakshatra, va de 10°00' à 23°20' du Capricorne sidéral, avec la Lune pour "
        "planète maîtresse et Vishnu, le préservateur, pour divinité.",
        "C'est un nakshatra mobile (chara) : comme l'oreille qui le symbolise, il écoute, apprend et "
        "transmet, avec sagesse et sens de la relation.",
        "Très réceptif, il peut aussi trop se soucier du qu'en-dira-t-on.",
    ),
    "Dhanishta": (
        "Dhanishta, 23e nakshatra, va de 23°20' du Capricorne à 6°40' du Verseau sidéral, avec Mars "
        "pour planète maîtresse et les Vasus, divinités des éléments, pour divinités.",
        "C'est un nakshatra mobile (chara) : comme le tambour qui le symbolise, il donne le rythme, "
        "rassemble et vise la réussite.",
        "Généreux et dynamique, il peut se montrer entêté, matérialiste ou difficile en couple.",
    ),
    "Shatabhisha": (
        "Shatabhisha, 24e nakshatra, va de 6°40' à 20°00' du Verseau sidéral, avec Rahu pour planète "
        "maîtresse et Varuna, le dieu des eaux cosmiques, pour divinité.",
        "C'est un nakshatra mobile (chara) : comme le cercle vide qui le symbolise, il cherche, soigne "
        "et dévoile ce qui est caché, avec originalité et indépendance.",
        "Sa lucidité est précieuse, mais il peut se replier, cultiver le secret et s'isoler.",
    ),
    "Purva Bhadrapada": (
        "Purva Bhadrapada, 25e nakshatra, va de 20°00' du Verseau à 3°20' des Poissons sidéraux, avec "
        "Jupiter pour planète maîtresse et Aja Ekapada, le bouc à un pied, pour divinité.",
        "C'est un nakshatra féroce (ugra) : comme l'épée qui le symbolise, il tranche avec l'ancien et "
        "se transforme, avec passion et idéalisme.",
        "Son intensité peut élever, mais aussi mener aux extrêmes, à la colère ou au fanatisme.",
    ),
    "Uttara Bhadrapada": (
        "Uttara Bhadrapada, 26e nakshatra, va de 3°20' à 16°40' des Poissons sidéraux, avec Saturne "
        "pour planète maîtresse et Ahir Budhnya, le serpent des profondeurs, pour divinité.",
        "C'est un nakshatra fixe (dhruva) : comme les pieds arrière du lit funéraire qui le "
        "symbolisent, il touche à la profondeur et au lâcher-prise, avec calme, sagesse et compassion.",
        "Sa stabilité rassure, mais elle peut tourner à l'inertie ou au retrait.",
    ),
    "Revati": (
        "Revati, 27e nakshatra, va de 16°40' à 30°00' des Poissons sidéraux, avec Mercure pour planète "
        "maîtresse et Pushan, le protecteur des voyageurs, pour divinité.",
        "C'est un nakshatra doux (mridu) : comme le poisson qui le symbolise, il navigue avec "
        "intuition, bienveillance et accompagne les autres à bon port.",
        "Très généreux, il peut s'oublier, être naïf ou fuir dans le rêve.",
    ),
}


def _signe(position):
    signe = position.get("signe") if isinstance(position, dict) else None
    return signe if signe in SIGNES_ZODIAC else None


def _signes_tropicaux(theme):
    planetes = theme.get("planetes")
    if not isinstance(planetes, dict):
        planetes = {}

    soleil = _signe(planetes.get("Soleil"))
    ascendant = _signe(theme.get("ascendant")) or _signe(planetes.get("Ascendant"))
    lune = _signe(planetes.get("Lune"))
    return soleil, ascendant, lune


def _placements_tropicaux(soleil, ascendant, lune):
    placements = []
    if soleil and ascendant:
        placements.append(f"{soleil} ascendant {ascendant}")
    elif soleil:
        placements.append(f"Soleil en {soleil}")
    elif ascendant:
        placements.append(f"Ascendant {ascendant}")
    if lune:
        placements.append(f"Lune en {lune}")
    return " · ".join(placements)


def _theme_enregistre(theme):
    if isinstance(theme, str):
        try:
            theme = json.loads(theme)
        except ValueError:
            return {}
    return theme if isinstance(theme, dict) else {}


def _etoile_lunaire(theme):
    planetes = theme.get("planetes_vediques")
    lune = planetes.get("Lune") if isinstance(planetes, dict) else None
    if not isinstance(lune, dict):
        return None

    nom = lune.get("nakshatra")
    if not isinstance(nom, str) or nom not in DESCRIPTIONS:
        try:
            longitude = float(lune.get("degre"))
        except (TypeError, ValueError, OverflowError):
            return None
        if not isfinite(longitude) or not 0 <= longitude <= 360:
            return None
        nom = get_nakshatra_name(longitude % 360)
    return {"nom": nom, "interpretation": DESCRIPTIONS[nom]}


def etoile_lunaire(theme):
    theme = _theme_enregistre(theme)
    etoile = _etoile_lunaire(theme)
    if etoile is not None:
        etoile["placements"] = _placements_tropicaux(*_signes_tropicaux(theme))
    return etoile


def note_astrale_accueil(theme):
    theme = _theme_enregistre(theme)
    signes = _signes_tropicaux(theme)
    return {
        "placements": _placements_tropicaux(*signes),
        "synthese": synthese_trio_natal(*signes),
        "etoile_lunaire": _etoile_lunaire(theme),
    }
