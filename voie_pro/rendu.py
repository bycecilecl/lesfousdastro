"""Habillage HTML commun aux deux nouvelles offres, sans appel IA."""
import base64
from html import escape
from pathlib import Path
import re


def _inline(texte):
    texte = escape(texte)
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", texte)


def contenu_rapport_html(texte):
    lignes, paragraphe, liste = [], [], False

    def terminer():
        if paragraphe:
            lignes.append("<p>" + _inline(" ".join(paragraphe)) + "</p>")
            paragraphe.clear()

    for brut in texte.splitlines():
        ligne = brut.strip()
        titre_ligne = re.fullmatch(r"(#{1,6})\s+(.+)", ligne)
        puce = re.match(r"^[-*]\s+(.+)", ligne)
        if not puce and liste:
            lignes.append("</ul>")
            liste = False
        if titre_ligne:
            terminer()
            niveau = max(2, min(len(titre_ligne[1]), 6))
            lignes.append(f"<h{niveau}>" + _inline(titre_ligne[2]) + f"</h{niveau}>")
        elif puce:
            terminer()
            if not liste:
                lignes.append("<ul>")
                liste = True
            lignes.append("<li>" + _inline(puce[1]) + "</li>")
        elif ligne:
            paragraphe.append(ligne)
        else:
            terminer()
    terminer()
    if liste:
        lignes.append("</ul>")
    return "".join(lignes)


def rapport_html(texte, titre, nom, infos=None):
    from utils.rapport_pdf_commun import html_rapport_pdf
    logo = Path(__file__).resolve().parents[1] / "static/images/logo_les_fous_dastro.webp"
    image = base64.b64encode(logo.read_bytes()).decode() if logo.exists() else ""
    contenu = '<div class="section-content">' + contenu_rapport_html(texte) + '</div>'
    description = DESCRIPTION_VOIE_PRO if titre == "Ma Voie Pro" else None
    return html_rapport_pdf(contenu, {**(infos or {}), "nom": nom}, image,
        titre=titre, description_html=description, icone="🔎" if titre == "Ma Voie Pro" else "💗")

DESCRIPTION_VOIE_PRO = '<div class="disclaimer">\n<p><strong>À propos de Ma Voie Pro :</strong> cette lecture de ton thème natal explore tes motivations, ta façon de travailler, tes ressources et tes pistes professionnelles.</p>\n<p>Les pistes proposées sont à mettre en regard de ton parcours, de tes compétences, de tes envies et de tes contraintes.</p>\n<p>Une consultation permet de relier ces repères à ton vécu. <a href="https://lesfousdastro.fr/prestations" target="_blank" rel="noopener noreferrer">Découvrir les consultations</a>.</p>\n</div>'
