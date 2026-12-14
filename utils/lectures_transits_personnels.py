"""Textes de la base locale pour l'affichage des transits ; aucun calcul ni appel IA."""
import csv
from functools import lru_cache
import logging
from pathlib import Path
import unicodedata

BASE_ASPECTS = Path(__file__).resolve().parents[1] / "data/transits_personnels/aspects.csv"
COLONNES = ("PLANETE_TRANSIT", "ASPECT", "PLANETE_NATALE", "INTERPRETATION")
logger = logging.getLogger(__name__)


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
                cible = _normaliser(transit.get("planete_natale"))
                cle = (_normaliser(transit.get("planete_transit") or groupe.get("planete")),
                       _normaliser(transit.get("aspect")), cible)
                aspects.append(dict(transit,
                    interpretation_base=base.get(cle),
                    cible_maitre_ascendant=bool(nom_maitre and cible == nom_maitre),
                    cible_ascendant=cible == "ascendant"))
            copies.append(dict(groupe, aspects=aspects))
        resultat[rubrique] = copies
    return resultat
