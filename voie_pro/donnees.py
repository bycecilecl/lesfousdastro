"""Extraction factuelle pour Ma Voie Pro.

Le module reçoit un thème déjà calculé par ``utils.calcul_theme``. Seuls les
aspects de la Part de Fortune sont complétés ici, sans modifier le thème source
ni les autres moteurs de rapports.
"""

from __future__ import annotations

import math
import re
import unicodedata

from utils.calculs_astrologiques import angle_diff, degre_vers_signe, get_maitres_ascendant
from utils.formatage import formater_positions_planetes


MAISONS_CLES = (2, 6, 10)
PLANETES_PRO = {
    "Soleil", "Lune", "Mercure", "Vénus", "Mars", "Jupiter", "Saturne",
    "Uranus", "Neptune", "Pluton", "Chiron",
}

# Choix propre à cette lecture : contacts serrés d'un point complémentaire.
ASPECTS_FORTUNE = {
    "Conjonction": 0, "Opposition": 180, "Trigone": 120,
    "Carré": 90, "Sextile": 60,
}
ORBE_FORTUNE = 3.0


def _normaliser_point(nom: str) -> str:
    return "".join(
        caractere for caractere in unicodedata.normalize("NFKD", str(nom)).casefold()
        if caractere.isalnum()
    )


POINTS_EXCLUS = frozenset({"junon", "juno", "pointdillumination", "pointillumination"})


def _aspect_retenu(aspect: dict) -> bool:
    """Exclut ces points quelle que soit leur extrémité dans un aspect."""
    return all(
        _normaliser_point(aspect.get(cle, "")) not in POINTS_EXCLUS
        for cle in ("planete1", "planete2")
    )


def contient_point_exclu(texte: str) -> bool:
    """Contrôle de sortie ; tolère accents et variantes d'apostrophe."""
    sans_accents = "".join(
        caractere for caractere in unicodedata.normalize("NFKD", texte).casefold()
        if not unicodedata.combining(caractere)
    )
    mots = " ".join(re.findall(r"[a-z0-9]+", sans_accents))
    return bool(re.search(r"\b(?:junon|juno|point d illumination|point illumination)\b", mots))


def _maison(theme: dict, numero: int) -> dict:
    donnees = (theme.get("maisons") or {}).get(f"Maison {numero}")
    if not donnees or not donnees.get("signe"):
        raise ValueError(f"Maison {numero} absente ou incomplète du thème.")
    degre = donnees.get("degre_dans_signe")
    if degre is None or not math.isfinite(float(degre)) or not 0 <= float(degre) < 30:
        raise ValueError(f"Degré de la maison {numero} absent ou invalide.")
    if not get_maitres_ascendant(donnees["signe"])[0]:
        raise ValueError(f"Signe inconnu pour la maison {numero}.")
    return dict(donnees)


def _aspects_du_point(theme: dict, point: str) -> list[dict]:
    aspects = []
    for aspect in theme.get("aspects_avec_angles") or []:
        if _aspect_retenu(aspect) and point in {aspect.get("planete1"), aspect.get("planete2")}:
            aspects.append(dict(aspect))
    return sorted(aspects, key=lambda item: float(item.get("orbe", 99)))


def _fiche_maitre(theme: dict, numero_maison: int | None, nom: str | None) -> dict | None:
    if not nom:
        return None
    donnees = (theme.get("planetes") or {}).get(nom)
    if not donnees:
        return {"nom": nom, "indisponible": True}
    return {
        "nom": nom,
        "signe": donnees.get("signe"),
        "degre_dans_signe": donnees.get("degre_dans_signe"),
        "maison": donnees.get("maison"),
        "retrograde": bool(donnees.get("retrograde")),
        "aspects": _aspects_du_point(theme, nom),
        "maison_gouvernee": numero_maison,
    }


def _analyse_maison(theme: dict, numero: int) -> dict:
    cuspide = _maison(theme, numero)
    principal, secondaire = get_maitres_ascendant(cuspide["signe"])
    planetes = []
    for nom, donnees in (theme.get("planetes") or {}).items():
        if nom in PLANETES_PRO and donnees.get("maison") == numero:
            planetes.append({"nom": nom, **dict(donnees), "aspects": _aspects_du_point(theme, nom)})
    return {
        "numero": numero,
        "signe": cuspide["signe"],
        "degre_dans_signe": cuspide.get("degre_dans_signe"),
        "planetes": planetes,
        "maitre_principal": _fiche_maitre(theme, numero, principal),
        "second_maitre": _fiche_maitre(theme, numero, secondaire),
    }


def _liens_maitrise(theme: dict, sources: list[tuple[str, tuple]]) -> list[dict]:
    """Explicite un seul niveau de dispositaires des maîtres utiles, sans boucle."""
    roles_par_nom = {}
    for role, noms in sources:
        for nom in noms:
            if nom and role not in roles_par_nom.setdefault(nom, []):
                roles_par_nom[nom].append(role)

    liens = []
    for nom, roles in roles_par_nom.items():
        maitre = _fiche_maitre(theme, None, nom)
        if maitre.get("indisponible"):
            continue
        dispositeurs = []
        for dispositeur in get_maitres_ascendant(maitre["signe"]):
            if not dispositeur:
                continue
            fiche = _fiche_maitre(theme, None, dispositeur)
            reciproque = None if fiche.get("indisponible") else (
                dispositeur != nom and nom in get_maitres_ascendant(fiche.get("signe"))
            )
            dispositeurs.append({
                **fiche, "roles": list(roles_par_nom.get(dispositeur, [])),
                "reception_mutuelle": reciproque,
            })
        liens.append({"maitre": maitre, "roles": list(roles), "dispositeurs": dispositeurs})
    return liens


def _aspects_entre(theme: dict, points_a: set[str], points_b: set[str]) -> list[dict]:
    resultat = []
    for aspect in theme.get("aspects_avec_angles") or []:
        premier, second = aspect.get("planete1"), aspect.get("planete2")
        if _aspect_retenu(aspect) and premier != second and (
            (premier in points_a and second in points_b)
            or (second in points_a and premier in points_b)
        ):
            resultat.append(dict(aspect))
    return sorted(resultat, key=lambda item: float(item.get("orbe", 99)))


def _planete(theme: dict, nom: str) -> dict | None:
    donnees = (theme.get("planetes") or {}).get(nom)
    if not donnees:
        return None
    return {"nom": nom, **dict(donnees), "aspects": _aspects_du_point(theme, nom)}


def _longitude(fiche: dict, nom: str) -> float:
    valeur = fiche.get("degre")
    if valeur is None:
        valeur = fiche.get("longitude")
    try:
        longitude = float(valeur)
    except (TypeError, ValueError):
        raise ValueError(f"Longitude absente ou invalide pour {nom} ; aucun appel IA effectué.") from None
    if not math.isfinite(longitude) or not 0 <= longitude < 360:
        raise ValueError(f"Longitude hors limites pour {nom} ; aucun appel IA effectué.")
    return longitude


def _part_de_fortune(theme: dict) -> dict:
    """Reprend la position natale et calcule ses contacts pour ce moteur seul."""
    planetes = theme.get("planetes") or {}
    fiche = planetes.get("Part de Fortune") or theme.get("part_de_fortune") or {}
    longitude = _longitude(fiche, "Part de Fortune")
    signe, degre = degre_vers_signe(longitude)
    try:
        degre_fourni = float(fiche.get("degre_dans_signe"))
    except (TypeError, ValueError):
        raise ValueError("Degré de la Part de Fortune absent ou invalide ; aucun appel IA effectué.") from None
    if (
        fiche.get("signe") != signe
        or fiche.get("maison") not in range(1, 13)
        or not math.isclose(degre_fourni, degre, abs_tol=0.0001)
    ):
        raise ValueError("Placement de la Part de Fortune incomplet ou incohérent ; aucun appel IA effectué.")

    positions = {
        nom: _longitude(donnees, nom)
        for nom, donnees in planetes.items() if nom in PLANETES_PRO
    }
    angles = theme.get("angles_deg") or {}
    for nom in ("Ascendant", "MC"):
        valeur = angles.get(nom)
        positions[nom] = _longitude(
            {"degre": valeur} if valeur is not None else planetes.get(nom) or {}, nom
        )

    aspects = []
    for nom, position in positions.items():
        distance = angle_diff(longitude, position)
        for aspect, angle in ASPECTS_FORTUNE.items():
            orbe = abs(distance - angle)
            if orbe <= ORBE_FORTUNE:
                aspects.append({
                    "planete1": "Part de Fortune", "planete2": nom,
                    "aspect": aspect, "distance": distance,
                    "orbe": orbe, "angle_exact": angle,
                })
                break
    return {
        "nom": "Part de Fortune", **dict(fiche),
        "aspects": sorted(aspects, key=lambda item: item["orbe"]),
        "orbe_max": ORBE_FORTUNE,
    }


def _noeuds_lunaires(theme: dict) -> dict:
    """Reprend l'axe natal et les maîtres de ses signes, sans nouveau calcul."""
    noeuds, longitudes = {}, {}
    for cle, nom, libelle in (
        ("nord", "Rahu", "Nœud Nord"),
        ("sud", "Ketu", "Nœud Sud"),
    ):
        fiche = _planete(theme, nom) or {}
        longitude = _longitude(fiche, libelle)
        signe, degre = degre_vers_signe(longitude)
        try:
            degre_fourni = float(fiche.get("degre_dans_signe"))
        except (TypeError, ValueError):
            raise ValueError(f"Degré du {libelle} absent ou invalide ; aucun appel IA effectué.") from None
        if (
            fiche.get("signe") != signe
            or fiche.get("maison") not in range(1, 13)
            or not math.isclose(degre_fourni, degre, abs_tol=0.0001)
        ):
            raise ValueError(f"Placement du {libelle} incomplet ou incohérent ; aucun appel IA effectué.")
        principal, secondaire = get_maitres_ascendant(signe)
        noeuds[cle] = {
            **fiche, "libelle": libelle,
            "aspects": [
                aspect for aspect in fiche.get("aspects") or []
                if {aspect.get("planete1"), aspect.get("planete2")} != {"Rahu", "Ketu"}
            ],
            "maitre_principal": _fiche_maitre(theme, None, principal),
            "second_maitre": _fiche_maitre(theme, None, secondaire),
        }
        longitudes[cle] = longitude
    if not math.isclose(angle_diff(longitudes["nord"], longitudes["sud"]), 180, abs_tol=0.0001):
        raise ValueError("Axe des Nœuds lunaires incohérent ; aucun appel IA effectué.")
    return noeuds


def _chiron(theme: dict) -> dict | None:
    """Complète la fiche de Chiron s'il est fourni par le calcul natal partagé."""
    fiche = _planete(theme, "Chiron")
    if not fiche:
        return None
    signe, degre = degre_vers_signe(_longitude(fiche, "Chiron"))
    try:
        degre_fourni = float(fiche.get("degre_dans_signe"))
    except (TypeError, ValueError):
        raise ValueError("Degré de Chiron absent ou invalide ; aucun appel IA effectué.") from None
    if (
        fiche.get("signe") != signe
        or fiche.get("maison") not in range(1, 13)
        or not math.isclose(degre_fourni, degre, abs_tol=0.0001)
    ):
        raise ValueError("Placement de Chiron incomplet ou incohérent ; aucun appel IA effectué.")
    principal, secondaire = get_maitres_ascendant(signe)
    return {
        **fiche,
        "maitre_principal": _fiche_maitre(theme, None, principal),
        "second_maitre": _fiche_maitre(theme, None, secondaire),
    }


def extraire_donnees_voie_pro(theme: dict) -> dict:
    """Sélectionne les faits natals et complète les seuls aspects de Fortune."""
    for nom in sorted(PLANETES_PRO - {"Chiron"}):
        fiche = (theme.get("planetes") or {}).get(nom) or {}
        if not fiche.get("signe") or fiche.get("maison") not in range(1, 13):
            raise ValueError(f"Placement incomplet pour {nom} ; aucun appel IA effectué.")
        degre = fiche.get("degre_dans_signe")
        if degre is None or not math.isfinite(float(degre)) or not 0 <= float(degre) < 30:
            raise ValueError(f"Degré dans le signe invalide pour {nom}.")

    fortune = _part_de_fortune(theme)
    # Copie locale : les contacts figurent aussi dans les fiches des maîtres,
    # occupants et repères natals, sans muter le thème partagé ou son archive.
    theme = {
        **theme,
        "aspects_avec_angles": [
            dict(aspect) for aspect in theme.get("aspects_avec_angles") or []
            if "Part de Fortune" not in {aspect.get("planete1"), aspect.get("planete2")}
        ] + fortune["aspects"],
    }
    principal_fortune, secondaire_fortune = get_maitres_ascendant(fortune["signe"])
    fortune["maitre_principal"] = _fiche_maitre(theme, None, principal_fortune)
    fortune["second_maitre"] = _fiche_maitre(theme, None, secondaire_fortune)

    noeuds = _noeuds_lunaires(theme)
    sources_noeuds = [
        (f"maître du {noeud['libelle']}", tuple(
            fiche["nom"] for fiche in (noeud["maitre_principal"], noeud["second_maitre"])
            if fiche
        ))
        for noeud in noeuds.values()
    ]

    chiron = _chiron(theme)
    sources_chiron = [("maître du signe de Chiron", tuple(
        fiche["nom"] for fiche in (chiron["maitre_principal"], chiron["second_maitre"])
        if fiche
    ))] if chiron else []

    maison_2 = _analyse_maison(theme, 2)
    maison_6 = _analyse_maison(theme, 6)
    maison_10 = _analyse_maison(theme, 10)
    maitres_6 = {
        fiche["nom"] for fiche in (maison_6["maitre_principal"], maison_6["second_maitre"])
        if fiche and not fiche.get("indisponible")
    }
    maitres_10 = {
        fiche["nom"] for fiche in (maison_10["maitre_principal"], maison_10["second_maitre"])
        if fiche and not fiche.get("indisponible")
    }
    interceptions = theme.get("interceptions") or {}

    mc_deg = (theme.get("angles_deg") or {}).get("MC")
    if mc_deg is None or not math.isfinite(float(mc_deg)):
        raise ValueError("MC calculé absent ou invalide ; aucun appel IA effectué.")
    signe_mc, degre_mc = degre_vers_signe(float(mc_deg) % 360)
    # Le calcul partagé utilise Placidus : MC et cuspide X doivent coïncider.
    cuspide_10 = _maison(theme, 10)
    if signe_mc != cuspide_10["signe"] or not math.isclose(
        float(cuspide_10["degre_dans_signe"]), degre_mc, abs_tol=0.0001
    ):
        raise ValueError("MC et cuspide X incohérents dans le thème Placidus fourni.")

    placements = {}
    for nom, fiche in (theme.get("planetes") or {}).items():
        if nom in PLANETES_PRO or nom == "Ascendant":
            # Le formateur partagé privilégie « degre » (longitude absolue dans
            # calcul_theme). On lui donne explicitement le degré dans le signe.
            placements[nom] = {**fiche, "degre": fiche.get("degre_dans_signe")}
    placements["Part de Fortune"] = {**fortune, "degre": fortune["degre_dans_signe"]}

    details_interceptions = []
    for signe in interceptions.get("signes_interceptes") or []:
        principal, secondaire = get_maitres_ascendant(signe)
        details_interceptions.append({
            "signe": signe,
            "maison": (interceptions.get("maisons_interceptées") or {}).get(signe),
            "maitre_principal": _fiche_maitre(theme, None, principal),
            "second_maitre": _fiche_maitre(theme, None, secondaire),
            "planetes": [nom for nom, fiche in placements.items()
                         if nom in PLANETES_PRO and fiche.get("signe") == signe],
        })

    ascendant = _maison(theme, 1)
    principal_asc, secondaire_asc = get_maitres_ascendant(ascendant["signe"])

    return {
        "placements_formates": formater_positions_planetes(placements),
        "part_de_fortune": fortune,
        "noeuds_lunaires": noeuds,
        "chiron": chiron,
        "liens_maitrise": _liens_maitrise(theme, [
            ("maître de II", tuple(
                fiche["nom"] for fiche in (maison_2["maitre_principal"], maison_2["second_maitre"])
                if fiche
            )),
            ("maître de VI", tuple(sorted(maitres_6))),
            ("maître de X", tuple(sorted(maitres_10))),
            ("maître de l’Ascendant", (principal_asc, secondaire_asc)),
            ("maître de la Part de Fortune", (principal_fortune, secondaire_fortune)),
        ] + sources_noeuds + sources_chiron),
        "mc": {"signe": signe_mc, "degre_dans_signe": degre_mc,
               "aspects": _aspects_du_point(theme, "MC")},
        "maison_6": maison_6,
        "maison_10": maison_10,
        "maison_2": maison_2,
        "coherence_6_10": {
            "maitres_6": sorted(maitres_6),
            "maitres_10": sorted(maitres_10),
            "maitres_communs": sorted(maitres_6 & maitres_10),
            "aspects_entre_maitres": _aspects_entre(theme, maitres_6, maitres_10),
        },
        "mercure": _planete(theme, "Mercure"),
        "saturne": _planete(theme, "Saturne"),
        "profil_natal": {
            "ascendant": ascendant,
            "maitre_principal_ascendant": _fiche_maitre(theme, 1, principal_asc),
            "second_maitre_ascendant": _fiche_maitre(theme, 1, secondaire_asc),
            "planetes_personnelles_et_saturne": [
                _planete(theme, nom)
                for nom in ("Soleil", "Lune", "Mercure", "Vénus", "Mars", "Saturne")
            ],
        },
        "interceptions": {
            "signes": list(interceptions.get("signes_interceptes") or []),
            "maisons": dict(interceptions.get("maisons_interceptées") or {}),
            "details": details_interceptions,
        },
    }
