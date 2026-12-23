"""Textes de la base locale pour l'affichage des transits ; aucun calcul ni appel IA."""
import csv
from functools import lru_cache
import logging
from pathlib import Path
import unicodedata

BASE_ASPECTS = Path(__file__).resolve().parents[1] / "data/transits_personnels/aspects.csv"
BASE_MAISONS = Path(__file__).resolve().parents[1] / "data/transits/transits_maisons.csv"
COLONNES = ("PLANETE_TRANSIT", "ASPECT", "PLANETE_NATALE", "INTERPRETATION")
logger = logging.getLogger(__name__)

# Vocabulaire de contextualisation, indépendant des textes complets de la base.
# Les maisons viennent uniquement de la planète natale touchée.
MOUVEMENTS = {
    "soleil": "mettre en lumière tes priorités et ta façon de prendre ta place",
    "lune": "accentuer ta sensibilité, tes besoins ou tes réactions du moment",
    "mercure": "stimuler les échanges, soulever des questions ou amener une réflexion",
    "venus": "mettre en lumière tes attachements, tes valeurs et ce qui te fait plaisir",
    "mars": "réveiller l’envie d’agir, de t’affirmer ou de faire face à une tension",
    "jupiter": "amplifier tes envies, ton enthousiasme ou ton besoin d’élargir tes possibilités",
    "saturne": "faire apparaître des limites, des responsabilités ou un besoin de structurer",
    "uranus": "bousculer tes repères, amener de l’imprévu ou réveiller un besoin de liberté",
    "neptune": "apporter du flou, accentuer une idéalisation ou ouvrir un espace d’inspiration",
    "pluton": "faire émerger des enjeux de contrôle, de remise en question ou de transformation",
}
DOMAINES_MAISONS = {
    1: "l’identité, l’autonomie et la façon de prendre sa place",
    2: "les revenus, les ressources et la sécurité matérielle",
    3: "les échanges, les apprentissages et l’entourage proche",
    4: "le foyer, les racines et la vie privée",
    5: "la créativité, les enfants et les plaisirs",
    6: "le travail, les habitudes et le rythme quotidien",
    7: "le couple, les associations et les engagements",
    8: "l’intimité, les ressources partagées et les transformations",
    9: "les études, les voyages et les convictions",
    10: "la carrière, la place sociale et la direction de vie",
    11: "les amitiés, les réseaux et les projets collectifs",
    12: "le retrait, la vie intérieure et ce qui se vit en coulisses",
}
DOMAINES_ANGLES = {
    "ascendant": "l’identité, la façon de se présenter et de prendre sa place",
    "descendant": "les relations, le couple et la place de l’autre",
    "milieu du ciel": "la carrière, la place sociale et la direction de vie",
    "fond du ciel": "le foyer, les racines et la vie privée",
}


def _normaliser(valeur):
    texte = str(valeur or "").strip().casefold().replace("_", " ")
    texte = "".join(c for c in unicodedata.normalize("NFD", texte)
                    if unicodedata.category(c) != "Mn")
    texte = " ".join(texte.split())
    return {"mc": "milieu du ciel", "fc": "fond du ciel"}.get(texte, texte)


@lru_cache(maxsize=4)
def _lire_base(chemin, signature):
    # La signature (date de modification et taille) renouvelle le cache dès
    # qu'une mise à jour de la base est déposée, sans figer les anciens textes.
    base = {}
    with Path(chemin).open(encoding="utf-8-sig", newline="") as fichier:
        lecteur = csv.DictReader(fichier)
        if not set(COLONNES).issubset(lecteur.fieldnames or []):
            raise ValueError("Colonnes de la base des transits incomplètes.")
        for ligne in lecteur:
            texte = (ligne.get("INTERPRETATION") or "").strip()
            cle = tuple(_normaliser(ligne.get(colonne)) for colonne in COLONNES[:3])
            if texte and all(cle):
                base[cle] = texte
    return base


def _numero_maison(valeur):
    if isinstance(valeur, bool):
        return None
    texte = str(valeur or "").strip()
    if not texte.isascii() or not texte.isdigit():
        return None
    numero = int(texte)
    return numero if numero in DOMAINES_MAISONS else None


def _lecture_theme(transit, planete):
    mouvement = MOUVEMENTS.get(_normaliser(planete))
    cible = transit.get("planete_natale")
    if not mouvement or not cible:
        return None
    angle = DOMAINES_ANGLES.get(_normaliser(cible))
    if angle:
        return {"introduction": f"{planete} peut {mouvement} dans le domaine associé à ton {cible} natal :",
                "domaines": [{"maison": None, "texte": angle}], "position": None}
    gouvernees = sorted({numero for domaine in transit.get("maisons_dirigees_cible", [])
                         if (numero := _numero_maison(domaine.get("maison"))) is not None})
    maison = _numero_maison(transit.get("maison_cible"))
    if gouvernees:
        return {
            "introduction": f"{planete} peut {mouvement} dans les domaines gouvernés par {cible} :",
            "domaines": [{"maison": numero, "texte": DOMAINES_MAISONS[numero]} for numero in gouvernees],
            "position": {"planete": cible, "maison": maison, "texte": DOMAINES_MAISONS[maison],
                         "deja_citee": maison in gouvernees} if maison else None,
        }
    if maison:
        return {"introduction": f"{planete} peut {mouvement} dans le domaine occupé par {cible} dans ton thème natal :",
                "domaines": [{"maison": maison, "texte": DOMAINES_MAISONS[maison]}], "position": None}
    return None


def ajouter_lectures(groupes, theme_natal=None):
    """Copie les groupes d'affichage sans toucher aux photos ou notes enregistrées.

    La clé conserve strictement l'ordre planète transitante / aspect / cible
    natale. Aucun échange des planètes ni équivalence entre axes n'est utilisé.
    """
    try:
        statut = BASE_ASPECTS.stat()
        base = _lire_base(str(BASE_ASPECTS), (statut.st_mtime_ns, statut.st_size))
        disponible = True
    except (OSError, UnicodeError, csv.Error, ValueError):
        logger.warning("[TRANSITS PERSONNELS] Lectures locales indisponibles ; transits conservés.")
        base, disponible = {}, False
    theme = theme_natal if isinstance(theme_natal, dict) else {}
    maitre = theme.get("maitre_ascendant")
    if isinstance(maitre, dict):
        maitre = maitre.get("nom")
    nom_maitre = _normaliser(maitre)
    resultat = dict(groupes, interpretations_disponibles=disponible)
    for rubrique in ("climat_fond", "declencheurs"):
        copies = []
        for groupe in groupes.get(rubrique, []):
            aspects = []
            for transit in groupe.get("aspects", []):
                planete = transit.get("planete_transit") or groupe.get("planete")
                cible = _normaliser(transit.get("planete_natale"))
                cle = (_normaliser(planete), _normaliser(transit.get("aspect")), cible)
                aspects.append(dict(transit,
                    interpretation_base=base.get(cle),
                    interpretation_theme=_lecture_theme(transit, planete),
                    cible_maitre_ascendant=bool(nom_maitre and cible == nom_maitre),
                    cible_ascendant=cible == "ascendant"))
            copies.append(dict(groupe, aspects=aspects))
        resultat[rubrique] = copies
    return resultat


@lru_cache(maxsize=4)
def _lire_maisons(chemin, signature):
    base = {}
    with Path(chemin).open(encoding="utf-8-sig", newline="") as fichier:
        lecteur = csv.DictReader(fichier)
        if not {"PLANETE", "DONNEE", "VALEUR", "INTERPRETATION"}.issubset(lecteur.fieldnames or []):
            raise ValueError("Colonnes de la base des passages en maisons incomplètes.")
        for ligne in lecteur:
            maison = _numero_maison(ligne.get("VALEUR"))
            texte = (ligne.get("INTERPRETATION") or "").strip()
            if _normaliser(ligne.get("DONNEE")) == "maison" and maison and texte:
                base[(_normaliser(ligne.get("PLANETE")), maison)] = texte
    return base


def ajouter_passages_maisons(groupes, positions):
    """Affichage de la roue uniquement : conserver même les planètes sans aspect.

    Les maisons et positions sont celles déjà calculées pour l'instant de la
    roue. Aucun calcul, appel IA ou modification du moteur de rapports.
    """
    try:
        statut = BASE_MAISONS.stat()
        base = _lire_maisons(str(BASE_MAISONS), (statut.st_mtime_ns, statut.st_size))
    except (OSError, UnicodeError, csv.Error, ValueError):
        logger.warning("[ROUE NATALE] Textes des passages en maisons indisponibles.")
        base = {}
    resultat = dict(groupes)
    rubriques = {cle: {groupe["planete"]: dict(groupe) for groupe in groupes.get(cle, [])}
                 for cle in ("climat_fond", "declencheurs")}
    for position in positions:
        nom = position["nom"]
        rubrique = "climat_fond" if nom in {"Jupiter", "Saturne", "Uranus", "Neptune", "Pluton"} else "declencheurs"
        groupe = rubriques[rubrique].setdefault(nom, {"planete": nom, "aspects": []})
        maison = _numero_maison(position.get("maison"))
        groupe.update(carte_source=position["code"], carte_actif=position["actif"],
                      position_transit=position["position"]["libelle"], retrograde=position["retrograde"],
                      maison_transitee=maison, theme_maison_transitee=DOMAINES_MAISONS.get(maison),
                      interpretation_maison=base.get((_normaliser(nom), maison)))
    for rubrique, groupes_par_nom in rubriques.items():
        resultat[rubrique] = list(groupes_par_nom.values())
    return resultat
