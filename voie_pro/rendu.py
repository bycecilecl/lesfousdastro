"""Habillage HTML commun aux deux nouvelles offres, sans appel IA."""
import base64
from html import escape
from pathlib import Path
import re


def _inline(texte):
    texte = escape(texte)
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", texte)


def rapport_html(texte, titre, nom):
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
    logo = Path(__file__).resolve().parents[1] / "static/images/logo_les_fous_dastro.webp"
    image = ('<img alt="Les Fous d’Astro" width="120" src="data:image/webp;base64,'
             + base64.b64encode(logo.read_bytes()).decode() + '">') if logo.exists() else ""
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(titre)} — {escape(nom)}</title>
<style>body{{font:17px/1.7 Georgia,serif;color:#254457;background:#fff;margin:auto;padding:32px;max-width:820px}}
header{{text-align:center;border-bottom:2px solid #00a8a8;padding-bottom:24px}}
h1,h2,h3{{color:#1f628e;line-height:1.3;break-after:avoid}}h2{{margin-top:32px}}
p,li{{orphans:3;widows:3}}footer{{border-top:1px solid #ddd;margin-top:32px;padding-top:12px;font-size:13px}}
@media print{{body{{padding:0;font-size:11pt}}}}</style></head>
<body><header>{image}<h1>{escape(titre)}</h1><p>{escape(nom)}</p></header>
<main>{''.join(lignes)}</main><footer>Les Fous d’Astro — lesfousdastro.fr</footer></body></html>"""
