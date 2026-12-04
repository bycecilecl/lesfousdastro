"""Deux parties lisibles ; le séparateur relève de l’affichage, pas du texte IA."""
import re


def decouper_meteo(texte):
    texte = (texte or "").replace("\r\n", "\n").strip()
    parties = re.split(r"\n[ \t]*\n", texte, maxsplit=1)
    return {"texte_jour": parties[0].strip(),
            "texte_fond": parties[1].strip() if len(parties) > 1 else ""}
