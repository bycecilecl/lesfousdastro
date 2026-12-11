"""Stations exactes et boucles géocentriques, sans thème natal, BDD ou appel IA."""
from datetime import datetime, timedelta, timezone
from functools import lru_cache
import logging
from pathlib import Path
from zoneinfo import ZoneInfo

import swisseph as swe


PLANETES = {"Mercure": swe.MERCURY, "Vénus": swe.VENUS, "Mars": swe.MARS,
            "Jupiter": swe.JUPITER, "Saturne": swe.SATURN, "Uranus": swe.URANUS,
            "Neptune": swe.NEPTUNE, "Pluton": swe.PLUTO}
RAPIDES = ("Mercure", "Vénus", "Mars")  # Conservé pour les anciens imports.
SIGNES = ("Bélier", "Taureau", "Gémeaux", "Cancer", "Lion", "Vierge",
          "Balance", "Scorpion", "Sagittaire", "Capricorne", "Verseau", "Poissons")
EPHEMERIDES = str(Path(__file__).resolve().parents[1] / "ephe")


def _position(planete, instant):
    instant = instant.astimezone(timezone.utc)
    julien = instant.timestamp() / 86400 + 2440587.5
    swe.set_ephe_path(EPHEMERIDES)
    valeurs = swe.calc_ut(julien, PLANETES[planete], swe.FLG_SWIEPH | swe.FLG_SPEED)[0]
    return valeurs[0] % 360, valeurs[3]


def position_zodiacale(longitude):
    # Arrondir les minutes avant de choisir le signe évite « 29°60′ ».
    minutes = round((longitude % 360) * 60) % (360 * 60)
    dans_signe = minutes % (30 * 60)
    return f"{dans_signe // 60}°{dans_signe % 60:02d}′ {SIGNES[minutes // (30 * 60)]}"


def _racine(a, b, fonction):
    a, b = sorted((a, b))
    fa, fb = fonction(a), fonction(b)
    if fa == 0:
        return a
    if fb == 0:
        return b
    if fa * fb > 0:
        raise ValueError("La recherche ne borne pas un passage.")
    while (b - a).total_seconds() > .25:
        milieu = a + (b - a) / 2
        fm = fonction(milieu)
        if fm == 0:
            return milieu
        if (fm > 0) == (fa > 0):
            a, fa = milieu, fm
        else:
            b = milieu
    return a + (b - a) / 2


@lru_cache(maxsize=128)
def _stations_annee(planete, annee):
    debut = datetime(annee, 1, 1, tzinfo=timezone.utc)
    fin = datetime(annee + 1, 1, 1, tzinfo=timezone.utc)
    resultat = []
    a, vitesse_a = debut, _position(planete, debut)[1]
    while a < fin:
        b = min(a + timedelta(days=1), fin)
        vitesse_b = _position(planete, b)[1]
        if (vitesse_a >= 0) != (vitesse_b >= 0):
            instant = _racine(a, b, lambda t: _position(planete, t)[1])
            if debut <= instant < fin:
                resultat.append((instant, _position(planete, instant)[0],
                                 "direct" if vitesse_b > 0 else "rétrograde"))
        a, vitesse_a = b, vitesse_b
    return tuple(resultat)


def stations_entre(debut, fin, planetes=None):
    debut, fin = debut.astimezone(timezone.utc), fin.astimezone(timezone.utc)
    resultat = []
    for planete in planetes or PLANETES:
        for annee in range(debut.year, fin.year + 1):
            for instant, longitude, direction in _stations_annee(planete, annee):
                if debut <= instant < fin:
                    resultat.append({"planete": planete, "instant": instant,
                                     "longitude": longitude, "direction": direction})
    return sorted(resultat, key=lambda s: (s["instant"], s["planete"]))


def bornes_mois(annee, mois, fuseau):
    zone = ZoneInfo(fuseau)
    debut = datetime(annee, mois, 1, tzinfo=zone)
    fin = datetime(annee + (mois == 12), mois % 12 + 1, 1, tzinfo=zone)
    return debut, fin


def stations_du_mois(annee, mois, fuseau="Europe/Paris"):
    debut, fin = bornes_mois(annee, mois, fuseau)
    return [{"date": s["instant"].astimezone(debut.tzinfo).date(),
             "instant": s["instant"].isoformat(),
             "heure_locale": s["instant"].astimezone(debut.tzinfo).strftime("%H h %M"),
             "titre": f"{s['planete']} stationnaire, puis {s['direction']}",
             "planete": s["planete"], "direction": s["direction"],
             "position": position_zodiacale(s["longitude"])}
            for s in stations_entre(debut, fin)]


def retrogradations_du_mois(annee, mois, fuseau="Europe/Paris"):
    debut, fin = bornes_mois(annee, mois, fuseau)
    stations = stations_entre(debut, fin)
    resultat = []
    for planete in PLANETES:
        retrograde = _position(planete, debut)[1] < 0
        commencement = None
        for station in (s for s in stations if s["planete"] == planete):
            if station["direction"] == "rétrograde":
                retrograde, commencement = True, station["instant"]
            elif retrograde:
                resultat.append({"planete": planete,
                    "debut": commencement.astimezone(debut.tzinfo).date() if commencement else debut.date(),
                    "fin": station["instant"].astimezone(debut.tzinfo).date(),
                    "avant_mois": commencement is None, "apres_mois": False,
                    "debut_exact": commencement.isoformat() if commencement else None,
                    "fin_exact": station["instant"].isoformat()})
                retrograde, commencement = False, None
        if retrograde:
            resultat.append({"planete": planete,
                "debut": commencement.astimezone(debut.tzinfo).date() if commencement else debut.date(),
                "fin": (fin - timedelta(days=1)).date(),
                "avant_mois": commencement is None, "apres_mois": True,
                "debut_exact": commencement.isoformat() if commencement else None, "fin_exact": None})
    return sorted(resultat, key=lambda p: (p["debut"], p["planete"]))


def _passage_direct(planete, cible, depart, sens):
    """Cherche le premier passage sur la même branche directe, sans confondre 0°/360°."""
    ecart = lambda t: (_position(planete, t)[0] - cible + 180) % 360 - 180
    a, fa = depart, ecart(depart)
    for _ in range(366):
        b = a + timedelta(days=sens)
        fb = ecart(b)
        if fa * fb <= 0 and abs(fa - fb) < 180:
            instant = _racine(a, b, ecart)
            if _position(planete, instant)[1] > 0:
                return instant
        # Ne pas traverser une autre rétrogradation pour fabriquer une borne.
        if _position(planete, b)[1] < -1e-6:
            break
        a, fa = b, fb
    raise ValueError(f"Borne de la boucle de {planete} introuvable sur la branche directe.")


@lru_cache(maxsize=256)
def _boucle(planete, retro, longitude_retro, direct, longitude_direct):
    # Une borne manquante ne doit pas faire disparaître les stations connues,
    # ni empêcher l'affichage des autres planètes et du calendrier.
    try:
        entree = _passage_direct(planete, longitude_direct, retro, -1)
    except ValueError:
        entree = None
    try:
        sortie = _passage_direct(planete, longitude_retro, direct, 1)
    except ValueError:
        sortie = None
    if entree is not None and entree >= retro:
        entree = None
    if sortie is not None and sortie <= direct:
        sortie = None
    if entree is None or sortie is None:
        logging.getLogger(__name__).warning("[BOUCLE RETROGRADE] Une borne reste indisponible pour %s.", planete)
    return ((entree, longitude_direct), (retro, longitude_retro),
            (direct, longitude_direct), (sortie, longitude_retro))


def boucles_du_mois(annee, mois, fuseau="Europe/Paris"):
    debut, fin = bornes_mois(annee, mois, fuseau)
    resultat = []
    titres = ("Entrée dans la boucle", "Départ rétrograde", "Retour direct", "Sortie de la boucle")
    for planete in PLANETES:
        stations = sorted(s for an in range(annee - 1, annee + 2) for s in _stations_annee(planete, an))
        for retro, longitude_retro, direction in stations:
            if direction != "rétrograde" or retro < debut - timedelta(days=366) or retro > fin + timedelta(days=366):
                continue
            suivantes = stations + list(_stations_annee(planete, retro.year + 1))
            suivante = next((s for s in sorted(set(suivantes)) if s[0] > retro and s[2] == "direct"), None)
            if suivante is None:
                continue
            direct, longitude_direct, _ = suivante
            etapes = _boucle(planete, retro, longitude_retro, direct, longitude_direct)
            if (etapes[0][0] or retro) >= fin or (etapes[-1][0] or direct) < debut:
                continue
            resultat.append({"id": planete + ":" + retro.date().isoformat(), "planete": planete,
                "debut": (etapes[0][0] or retro).astimezone(debut.tzinfo).date().isoformat(),
                "fin": (etapes[-1][0] or direct).astimezone(debut.tzinfo).date().isoformat(),
                "complete": etapes[0][0] is not None and etapes[-1][0] is not None,
                "zone": position_zodiacale(longitude_direct) + " → " + position_zodiacale(longitude_retro),
                "etapes": [{"titre": titre, "instant": instant.isoformat() if instant else None,
                            "date": instant.astimezone(debut.tzinfo).date().isoformat() if instant else None,
                            "position": position_zodiacale(longitude)}
                           for titre, (instant, longitude) in zip(titres, etapes)]})
    return sorted(resultat, key=lambda b: (b["debut"], b["planete"]))
