"""Lecture des transits depuis le journal, même calcul et mêmes orbes que la roue."""
from datetime import date
import json
import re

from utils.roue_natale import instant_de_la_carte, preparer_roue


def preparer_transits_journal(profil, jour, heure="12:00"):
    if not isinstance(jour, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", jour):
        raise ValueError("Choisis une date valide.")
    selection = date.fromisoformat(jour)
    if not 1900 <= selection.year <= 2100:
        raise ValueError("Choisis une date entre 1900 et 2100.")
    if not isinstance(heure, str) or not re.fullmatch(r"\d{2}:\d{2}", heure):
        raise ValueError("Choisis une heure valide.")
    if not profil or not profil.theme_natal:
        raise ValueError("Complète ton profil de naissance pour voir tes transits personnels.")
    try:
        theme = json.loads(profil.theme_natal)
    except (ValueError, TypeError):
        raise ValueError("Réenregistre ton profil de naissance pour préparer tes transits.") from None
    instant = instant_de_la_carte(profil, jour + "T" + heure)
    roue = preparer_roue(theme, instant_transits=instant)
    # Les dix sources sont présentées, y compris les rapides décochées par défaut sur la roue.
    groupes = []
    for planete in roue["transits"]:
        aspects = [a for a in roue["aspects"] if a["source"] == planete["nom"]]
        groupes.append({"planete": planete["nom"], "maison": planete["maison"],
                        "position": planete["position"]["libelle"], "retrograde": planete["retrograde"],
                        "aspects": [{"libelle": a["libelle"], "orbe": a["orbe_libelle"]} for a in aspects]})
    return {"jour": jour, "heure": heure, "date_libelle": selection.strftime("%d.%m.%Y"),
            "fuseau": roue["fuseau"], "instant": roue["instant_formulaire"],
            "groupes": groupes, "nombre_aspects": len(roue["aspects"]), "orbes": roue["orbes_transits"]}
