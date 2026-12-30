"""Géométrie de la carte privée et transits à un instant UTC, sans IA ni écriture.

Le natal et ses aspects sont lus dans le profil enregistré. Les déplacements
d'étiquettes ne modifient jamais les longitudes ou les points d'ancrage.
"""
from datetime import datetime, timedelta, timezone
from dataclasses import asdict
from functools import lru_cache
import math
from pathlib import Path
import unicodedata
from zoneinfo import ZoneInfo

import swisseph as swe

from utils.transits.calcul_transits import PLANETES_SWISSEPH, SIGNES
from utils.transits.config import ASPECTS_TRANSITS, ORBES_TRANSITS
from utils.transits.maisons import extraire_cuspides, trouver_maison


PLANETES = (
    ("Soleil", "soleil", "☉", "#b36a12"),
    ("Lune", "lune", "☽", "#286c97"),
    ("Mercure", "mercure", "☿", "#336398"),
    ("Vénus", "venus", "♀", "#9c4584"),
    ("Mars", "mars", "♂", "#bb4434"),
    ("Jupiter", "jupiter", "♃", "#2879a5"),
    ("Saturne", "saturne", "♄", "#886229"),
    ("Uranus", "uranus", "♅", "#148387"),
    ("Neptune", "neptune", "♆", "#4e62aa"),
    ("Pluton", "pluton", "♇", "#754467"),
)
POINTS_COMPLEMENTAIRES = (
    ("Lune noire", "lune-noire", "⚸", "#564569"),
    ("Chiron", "chiron", "⚷", "#4e677a"),
    ("Nœud Nord", "noeud-nord", "☊", "#755633"),
    ("Nœud Sud", "noeud-sud", "☋", "#755633"),
)
POINTS_SWISSEPH = {"Lune noire": swe.MEAN_APOG, "Chiron": swe.CHIRON, "Nœud Nord": swe.MEAN_NODE}
NOMS_POINTS_STOCKES = {"Lune noire": "Lune Noire", "Chiron": "Chiron", "Nœud Nord": "Rahu", "Nœud Sud": "Ketu"}
GLYPHES_SIGNES = ("♈", "♉", "♊", "♋", "♌", "♍", "♎", "♏", "♐", "♑", "♒", "♓")
ROMAINS = ("I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII")
PAR_NOM = {p[0]: p for p in PLANETES}
ANGLES = {"Ascendant": ("as", "AS"), "Descendant": ("dc", "DC"), "MC": ("mc", "MC"), "FC": ("fc", "FC")}
AXES_OPPOSES = {frozenset(("Ascendant", "Descendant")), frozenset(("MC", "FC"))}
ASPECTS = {
    "conjonction": ("Conjonction", "conjonction"),
    "sextile": ("Sextile", "harmonieux"),
    "carre": ("Carré", "tension"),
    "trigone": ("Trigone", "harmonieux"),
    "quinconce": ("Quinconce", "ajustement"),
    "opposition": ("Opposition", "tension"),
}
# Catalogue spécifique à la roue : les paramètres des rapports restent inchangés.
ASPECTS_TRANSITS_CARTE = {**ASPECTS_TRANSITS, "quinconce": 150, "sesqui-carré": 135}
ORBES_TRANSITS_CARTE = {**ORBES_TRANSITS, "quinconce": 2, "sesqui-carré": 2}
ASPECTS_AFFICHAGE_TRANSITS = {**ASPECTS, "sesqui-carre": ("Sesqui-carré", "tension-mineure")}
TRANSITS_PAR_DEFAUT = {"Mars", "Jupiter", "Saturne", "Uranus", "Neptune", "Pluton"}


def _nombre(valeur):
    if isinstance(valeur, bool):
        raise ValueError("Un degré du thème est invalide.")
    nombre = float(valeur)
    if not math.isfinite(nombre):
        raise ValueError("Un degré du thème est invalide.")
    return nombre % 360


def _normaliser(nom):
    return "".join(c for c in unicodedata.normalize("NFD", str(nom or "").casefold())
                   if unicodedata.category(c) != "Mn").replace("_", " ").strip()


def _nom_point(nom):
    if not isinstance(nom, str):
        return ""
    return {"milieu du ciel": "MC", "fond du ciel": "FC", "ascendant": "Ascendant",
            "descendant": "Descendant", "mc": "MC", "fc": "FC"}.get(_normaliser(nom), nom)


def _code(nom):
    return PAR_NOM[nom][1] if nom in PAR_NOM else ANGLES[nom][0]


def _position(longitude):
    # Arrondir l'ensemble avant de séparer signe/degré évite les libellés 30°00'.
    minutes = round(longitude * 60) % (360 * 60)
    indice, dans_signe = divmod(minutes, 30 * 60)
    degre, minute = divmod(dans_signe, 60)
    return {"signe": SIGNES[indice], "degre": f"{degre}°{minute:02d}′",
            "libelle": f"{degre}°{minute:02d}′ {SIGNES[indice]}"}


def _xy(longitude, rayon, ascendant):
    # SVG a un axe y vers le bas : le signe moins garde la progression antihoraire.
    angle = math.radians(180 + longitude - ascendant)
    return {"x": round(500 + rayon * math.cos(angle), 3),
            "y": round(500 - rayon * math.sin(angle), 3)}


def _secteur(debut, fin, ascendant):
    a, b = _xy(debut, 315, ascendant), _xy(fin, 315, ascendant)
    c, d = _xy(fin, 240, ascendant), _xy(debut, 240, ascendant)
    return (f"M {a['x']} {a['y']} A 315 315 0 0 0 {b['x']} {b['y']} "
            f"L {c['x']} {c['y']} A 240 240 0 0 1 {d['x']} {d['y']} Z")


def _angles_etiquettes(positions, separation=12):
    """Écarte les textes en ordre circulaire, en gardant leurs vrais ancrages."""
    if not positions:
        return {}
    lignes = sorted(positions.items(), key=lambda p: p[1]["longitude"])
    n = len(lignes)
    coupure = max(range(n), key=lambda i: (lignes[(i + 1) % n][1]["longitude"] - lignes[i][1]["longitude"]) % 360)
    lignes = lignes[coupure + 1:] + lignes[:coupure + 1]
    longitudes, groupes = [], []
    for i, (_, position) in enumerate(lignes):
        angle = position["longitude"]
        if i and angle < longitudes[-1]:
            angle += 360
        longitudes.append(angle)
        groupes.append({"somme": angle - i * separation, "n": 1})
        while len(groupes) > 1 and groupes[-2]["somme"] / groupes[-2]["n"] > groupes[-1]["somme"] / groupes[-1]["n"]:
            dernier = groupes.pop()
            groupes[-1]["somme"] += dernier["somme"]
            groupes[-1]["n"] += dernier["n"]
    resultat, i = {}, 0
    for groupe in groupes:
        for _ in range(groupe["n"]):
            resultat[lignes[i][0]] = (groupe["somme"] / groupe["n"] + i * separation) % 360
            i += 1
    return resultat


def _etiquettes(positions, cuspides, ascendant, *, couche, rayon, selection):
    angles = _angles_etiquettes(positions)
    resultat = []
    for nom, code, glyphe, couleur in PLANETES + POINTS_COMPLEMENTAIRES:
        if nom not in positions:
            continue
        p = positions[nom]
        longitude = p["longitude"]
        point = _xy(longitude, 326, ascendant)
        coude = _xy(longitude, rayon - 36, ascendant)
        attache = _xy(angles[nom], rayon - 18, ascendant)
        etiquette = _xy(angles[nom], rayon, ascendant)
        position = _position(longitude)
        maison = trouver_maison(longitude, cuspides)
        libelle = f"{nom} · {'transit' if couche == 'transit' else 'natal'} · {position['libelle']}"
        if maison:
            libelle += f" · maison natale {maison}"
        if p.get("retrograde"):
            libelle += " · rétrograde"
        resultat.append({"nom": nom, "code": code, "glyphe": glyphe, "couleur": couleur,
            "couche": couche, "longitude": longitude, "position": position, "maison": maison,
            "retrograde": bool(p.get("retrograde")), "libelle": libelle, "etiquette": etiquette,
            "trait": f"{point['x']},{point['y']} {coude['x']},{coude['y']} {attache['x']},{attache['y']}",
            "actif": nom in selection, "complementaire": nom not in PAR_NOM})
    return resultat


def _aspects_natals(theme, points):
    resultat, vus = [], set()
    lignes = []
    for cle in ("aspects", "aspects_avec_angles"):
        if isinstance(theme.get(cle), list):
            lignes.extend(theme[cle])
    for aspect in lignes:
        if not isinstance(aspect, dict):
            continue
        a, b = _nom_point(aspect.get("planete1")), _nom_point(aspect.get("planete2"))
        genre = _normaliser(aspect.get("aspect"))
        if a not in points or b not in points or a == b or genre not in ASPECTS:
            continue
        # Deux extrémités d'un même axe : ne pas les présenter comme un aspect natal.
        if genre == "opposition" and frozenset((a, b)) in AXES_OPPOSES:
            continue
        cle = (tuple(sorted((a, b))), genre)
        if cle in vus:
            continue
        try:
            orbe = float(aspect["orbe"])
            if not math.isfinite(orbe) or orbe < 0:
                continue
        except (ValueError, KeyError, TypeError):
            continue
        vus.add(cle)
        resultat.append({"source": a, "cible": b, "genre": genre, "orbe": orbe})
    return resultat


def _positions_ephemerides(instant, codes, *, facultatif=False):
    swe.set_ephe_path(str(Path(__file__).resolve().parents[1] / "ephe"))
    jd = swe.julday(instant.year, instant.month, instant.day,
                   instant.hour + instant.minute / 60 + instant.second / 3600)
    resultat = []
    for nom, code in codes.items():
        try:
            coordonnees = swe.calc_ut(jd, code, swe.FLG_SWIEPH | swe.FLG_SPEED)[0]
        except swe.Error:
            if not facultatif:
                raise
            continue
        resultat.append((nom, float(coordonnees[0]) % 360, float(coordonnees[3])))
    return tuple(resultat)


@lru_cache(maxsize=128)
def _positions_transits(instant_utc, *, complementaires=False):
    # Ce cache ne contient que les positions du ciel en transit.
    instant = datetime.fromisoformat(instant_utc).astimezone(timezone.utc)
    codes = POINTS_SWISSEPH if complementaires else PLANETES_SWISSEPH
    return _positions_ephemerides(instant, codes, facultatif=complementaires)


def _completer_axe_nodal(positions):
    nord = positions.get("Nœud Nord")
    sud = positions.get("Nœud Sud")
    if nord is not None:
        positions["Nœud Sud"] = {**nord, "longitude": (nord["longitude"] + 180) % 360}
    elif sud is not None:
        positions["Nœud Nord"] = {**sud, "longitude": (sud["longitude"] + 180) % 360}


def _points_complementaires_natals(planetes, profil):
    positions = {}
    for nom, cle in NOMS_POINTS_STOCKES.items():
        point = planetes.get(cle)
        if not isinstance(point, dict):
            continue
        try:
            longitude = _nombre(point.get("longitude", point.get("degre")))
        except (ValueError, TypeError, OverflowError):
            continue
        positions[nom] = {"longitude": longitude, "retrograde": bool(point.get("retrograde"))}
    _completer_axe_nodal(positions)

    manquants = {nom: code for nom, code in POINTS_SWISSEPH.items() if nom not in positions}
    if manquants:
        from utils.calcul_theme import _local_to_utc

        try:
            naissance = datetime.combine(profil.date_naissance, profil.heure_naissance)
            _, instant = _local_to_utc(naissance, profil.fuseau_horaire)
        except (ValueError, TypeError):
            return positions
        for nom, longitude, vitesse in _positions_ephemerides(instant, manquants, facultatif=True):
            positions[nom] = {"longitude": longitude, "retrograde": vitesse < 0}
        _completer_axe_nodal(positions)
    return positions


def _aspects_transits(positions, points, cuspides, theme):
    # Une seule détection nourrit les traits de la roue et les interprétations.
    from utils.transits.detecteurs import detecter_aspects
    natales = {nom: {"longitude": longitude, "maison": trouver_maison(longitude, cuspides)}
               for nom, longitude in points.items() if nom in PAR_NOM}
    angles = {nom: longitude for nom, longitude in points.items() if nom in ANGLES}
    maitre = theme.get("maitre_ascendant")
    if isinstance(maitre, dict):
        maitre = maitre.get("nom")
    aspects = detecter_aspects(positions, natales, cuspides, theme.get("house_rulers_map") or {},
                              maitre_ascendant=maitre, angles_deg=angles,
                              aspects_config=ASPECTS_TRANSITS_CARTE, orbes_config=ORBES_TRANSITS_CARTE)
    resultat = []
    for aspect in aspects:
        cible = _nom_point(aspect.planete_natale)
        if cible not in points or aspect.planete_transit not in positions:
            continue
        distance = abs((positions[aspect.planete_transit]["longitude"] - points[cible] + 180) % 360 - 180)
        resultat.append({"source": aspect.planete_transit, "cible": cible,
            "genre": _normaliser(aspect.aspect), "orbe": abs(distance - ASPECTS_TRANSITS_CARTE[aspect.aspect]),
            "lecture": asdict(aspect)})
    return resultat


def instant_de_la_carte(profil, valeur=None, maintenant=None):
    try:
        zone = ZoneInfo((profil.fuseau_cycles or profil.fuseau_horaire) if profil else "Europe/Paris")
    except (ValueError, TypeError, KeyError):
        zone = ZoneInfo("Europe/Paris")
    if valeur is None:
        instant = (maintenant or datetime.now(timezone.utc)).astimezone(zone).replace(second=0, microsecond=0)
    else:
        try:
            if not isinstance(valeur, str) or len(valeur) != 16:
                raise ValueError
            sans_zone = datetime.strptime(valeur, "%Y-%m-%dT%H:%M")
            if not 1900 <= sans_zone.year <= 2200:
                raise ValueError
            instant = sans_zone.replace(tzinfo=zone)
            retour = instant.astimezone(timezone.utc).astimezone(zone).replace(tzinfo=None)
            if retour != sans_zone or instant.utcoffset() != instant.replace(fold=1).utcoffset():
                raise ValueError
        except (TypeError, ValueError):
            raise ValueError("Choisis une date entre 1900 et 2200 et une heure valide dans le fuseau indiqué, hors changement d’heure.") from None
    return instant


def preparer_roue(theme, instant_transits=None, *, profil=None):
    if not isinstance(theme, dict):
        raise ValueError("Le thème natal doit être réenregistré depuis ton profil.")
    try:
        cuspides = extraire_cuspides(theme)
        if any(not math.isfinite(c) or not 0 <= c < 360 for c in cuspides):
            raise ValueError
        arcs = [(cuspides[(i + 1) % 12] - c) % 360 for i, c in enumerate(cuspides)]
        if any(arc <= 0 for arc in arcs) or not math.isclose(sum(arcs), 360, abs_tol=0.001):
            raise ValueError
        angles_stockes = theme.get("angles_deg") or {}
        angles = {nom: _nombre(angles_stockes.get(nom, cuspides[i]))
                  for nom, i in (("Ascendant", 0), ("FC", 3), ("Descendant", 6), ("MC", 9))}
        planetes_stockees = theme.get("planetes", {})
        natales = {}
        for nom, *_ in PLANETES:
            p = planetes_stockees.get(nom)
            if isinstance(p, dict):
                natales[nom] = {"longitude": _nombre(p.get("longitude", p.get("degre"))),
                                "retrograde": bool(p.get("retrograde"))}
        if len(natales) != 10:
            raise ValueError
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
        raise ValueError("Les dix planètes et les douze maisons du thème ne sont pas toutes disponibles. Réenregistre ton profil pour préparer la roue.") from None
    ascendant = angles["Ascendant"]
    points = {**{nom: p["longitude"] for nom, p in natales.items()}, **angles}
    mode_transits = instant_transits is not None
    selection = TRANSITS_PAR_DEFAUT if mode_transits else set(natales)
    if profil is not None:
        natales.update(_points_complementaires_natals(planetes_stockees, profil))
    resultat = {"mode": "transits" if mode_transits else "natal", "signes": [], "maisons": [],
                "graduations": [], "axes": [], "natales": [], "transits": [], "aspects": [],
                "points_transit": []}
    for i, (nom, glyphe) in enumerate(zip(SIGNES, GLYPHES_SIGNES)):
        resultat["signes"].append({"nom": nom, "glyphe": glyphe, "couleur": i % 4,
                                   "secteur": _secteur(i * 30, (i + 1) * 30, ascendant),
                                   "point": _xy(i * 30 + 15, 277, ascendant)})
    for degre in range(360):
        resultat["graduations"].append({"debut": _xy(degre, 315, ascendant),
            "fin": _xy(degre, 326 if degre % 30 == 0 else 322 if degre % 5 == 0 else 318, ascendant),
            "majeure": degre % 30 == 0})
    for i, cuspide in enumerate(cuspides):
        milieu = (cuspide + arcs[i] / 2) % 360
        resultat["maisons"].append({"numero": i + 1, "romain": ROMAINS[i],
            "debut": _xy(cuspide, 230, ascendant), "fin": _xy(cuspide, 334, ascendant),
            "libelle": _xy(milieu, 341, ascendant), "position": _position(cuspide)})
    for nom, longitude in angles.items():
        code, court = ANGLES[nom]
        resultat["axes"].append({"nom": nom, "court": court,
            "debut": _xy(longitude, 230, ascendant), "fin": _xy(longitude, 334, ascendant),
            "point": _xy(longitude, 341, ascendant)})
    resultat["natales"] = _etiquettes(natales, cuspides, ascendant, couche="natal",
        rayon=374 if mode_transits else 400, selection=set(natales))
    if mode_transits:
        if instant_transits.tzinfo is None:
            raise ValueError("L’instant des transits doit inclure son fuseau horaire.")
        utc = instant_transits.astimezone(timezone.utc)
        positions = {nom: {"longitude": lon, "retrograde": vitesse < 0, "vitesse": vitesse}
                     for nom, lon, vitesse in _positions_transits(utc.isoformat())}
        points_transit = {}
        if profil is not None:
            points_transit = {nom: {"longitude": lon, "retrograde": vitesse < 0}
                              for nom, lon, vitesse in _positions_transits(utc.isoformat(), complementaires=True)}
            _completer_axe_nodal(points_transit)
        positions_affichees = {**positions, **points_transit}
        etiquettes = _etiquettes(positions_affichees, cuspides, ascendant,
            couche="transit", rayon=461, selection=selection.union(points_transit))
        resultat["transits"] = [p for p in etiquettes if not p["complementaire"]]
        resultat["points_transit"] = [p for p in etiquettes if p["complementaire"]]
        filtres = etiquettes
        aspects = _aspects_transits(positions, points, cuspides, theme)
        source_points = {nom: p["longitude"] for nom, p in positions.items()}
        resultat["date_locale"] = instant_transits.strftime("%d.%m.%Y à %H h %M")
        resultat["instant_formulaire"] = instant_transits.strftime("%Y-%m-%dT%H:%M")
        resultat["fuseau"] = str(instant_transits.tzinfo)
        resultat["decalage_utc"] = instant_transits.strftime("%z")
        resultat["instant_utc"] = utc.strftime("%d.%m.%Y à %H h %M UTC")
        resultat["jour_precedent"] = (instant_transits - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M")
        resultat["jour_suivant"] = (instant_transits + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M")
    else:
        filtres = resultat["natales"]
        aspects = _aspects_natals(theme, points)
        source_points = points
    resultat["filtres"] = [{"nom": p["nom"], "code": p["code"], "selectionne": p["actif"]} for p in filtres]
    catalogue_aspects = ASPECTS_AFFICHAGE_TRANSITS if mode_transits else ASPECTS
    for i, aspect in enumerate(sorted(aspects, key=lambda a: a["orbe"])):
        nom, famille = catalogue_aspects[aspect["genre"]]
        a, b = aspect["source"], aspect["cible"]
        orbe_minutes = round(aspect["orbe"] * 60)
        libelle = (f"{a} en transit · {nom.lower()} · {b} (natal)" if mode_transits
                   else f"{a} · {nom.lower()} · {b}")
        resultat["aspects"].append({**aspect, "id": i, "code_source": _code(a), "code_cible": _code(b),
            "nom": nom, "famille": famille, "libelle": libelle,
            "debut": _xy(source_points[a], 230, ascendant), "fin": _xy(points[b], 230, ascendant),
            "orbe_libelle": f"{orbe_minutes // 60}°{orbe_minutes % 60:02d}′",
            "actif": not mode_transits or a in selection})
    genres_utilises = {a["genre"] for a in resultat["aspects"]}
    resultat["types_aspects"] = [{"code": code, "nom": nom, "famille": famille}
        for code, (nom, famille) in catalogue_aspects.items() if mode_transits or code in genres_utilises]
    resultat["resume"] = [dict(nom=nom, **_position(longitude))
        for nom, longitude in (("Soleil", points["Soleil"]), ("Lune", points["Lune"]), ("Ascendant", ascendant))]
    resultat["orbes_transits"] = [{"nom": nom, "orbe": orbe} for nom, orbe in ORBES_TRANSITS_CARTE.items()]
    return resultat
