"""Habillage HTML commun aux deux nouvelles offres, sans appel IA."""
import base64
from html import escape
from pathlib import Path
import re


def _inline(texte):
    texte = escape(texte)
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", texte)


def _contenu_rapport_html_simple(texte):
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


def _proposition_html(texte):
    """Met en valeur le conseil ou le rôle, avant son explication."""
    if texte.startswith('**'):
        return _inline(texte)
    limite = re.search(r':\s|\.(?=\s|$)|[!?](?=\s|$)', texte)
    if limite:
        fin = limite.start() + (0 if texte[limite.start()] == ':' else 1)
        proposition, suite = texte[:fin], texte[fin:]
    else:
        proposition, suite = texte, ''
    return '<strong>' + _inline(proposition) + '</strong>' + _inline(suite)


def _contenu_professionnel_html(texte, nom):
    blocs, paragraphe, puce = [], [], []
    liste_ouverte, premier_titre, espace = False, True, False

    def terminer_paragraphe():
        if paragraphe:
            blocs.append('<p>' + _inline(' '.join(paragraphe)) + '</p>')
            paragraphe.clear()

    def terminer_puce():
        if puce:
            blocs.append('<li>' + _proposition_html(' '.join(puce)) + '</li>')
            puce.clear()

    def fermer_liste():
        nonlocal liste_ouverte
        terminer_puce()
        if liste_ouverte:
            blocs.append('</ul>')
            liste_ouverte = False

    for brut in texte.splitlines():
        ligne = brut.strip()
        if not ligne:
            terminer_paragraphe()
            espace = True
            continue
        # This line came from the old presentation footer, not from the analysis.
        if re.fullmatch(r"Les Fous d[’']Astro\s*[—–-]\s*lesfousdastro\.fr\.?", ligne):
            fermer_liste()
            terminer_paragraphe()
            continue
        titre = re.fullmatch(r'(#{1,6})\s+(.+?)(?:\s+#+)?', ligne)
        titre_gras = re.fullmatch(r'\*\*(.+?)\*\*', ligne)
        if titre or titre_gras:
            fermer_liste()
            terminer_paragraphe()
            libelle = titre[2] if titre else titre_gras[1]
            niveau = max(2, min(len(titre[1]), 6)) if titre else 2
            if premier_titre:
                if len(libelle.split()) > 10 or re.match(r'^.+?,\s*voil[àa]\b', libelle, re.I):
                    libelle = (nom + ', ta voie professionnelle') if nom else 'Ta voie professionnelle'
                premier_titre = False
            blocs.append(f'<h{niveau}>' + _inline(libelle) + f'</h{niveau}>')
            espace = False
            continue
        debut_puce = re.match(r'^(?:[-*+•▪●]|[–—])\s+(.+)', ligne)
        if debut_puce:
            terminer_paragraphe()
            terminer_puce()
            if not liste_ouverte:
                blocs.append('<ul>')
                liste_ouverte = True
            puce.append(debut_puce[1])
            espace = False
            continue
        if puce:
            fin = ' '.join(puce).rstrip()
            continuation = (not espace or len(brut) - len(brut.lstrip()) >= 2
                            or not re.search(r'[.!?;][»”\"\')]*$', fin)
                            or ligne[0].islower())
            if continuation:
                puce.append(ligne)
                espace = False
                continue
            fermer_liste()
        elif liste_ouverte:
            fermer_liste()
        paragraphe.append(ligne)
        espace = False
    fermer_liste()
    terminer_paragraphe()
    return ''.join(blocs)


def contenu_rapport_html(texte, *, professionnel=False, nom=''):
    if professionnel:
        return _contenu_professionnel_html(texte, nom)
    return _contenu_rapport_html_simple(texte)


CSS_VOIE_PRO_PDF = '''
@page {
    @top-center { color: #6b4423; }
    @bottom-center { content: "© Droits réservés. Les Fous d’Astro"; color: #77563e; }
}
body { font-size: 12px !important; color: #3f352f; }
main { width: 100%; max-width: 100%; }
h1 { font-size: 1.8em; color: #6b4423; }
h2, h3, .section-content h3, .section-content h4 { color: #6b4423; border-color: #8b5e3c; }
h2 { font-size: 1.35em; margin-top: 26px; }
main p, main li { white-space: normal; overflow-wrap: break-word; line-height: 1.6; }
main p { text-align: left; margin: 0 0 10px; }
main ul, main ol { padding-left: 22px; margin: 10px 0 18px; list-style-position: outside; }
main li { padding-left: 2px; margin: 0 0 8px; break-inside: avoid; page-break-inside: avoid; }
main li p { margin: 0; padding: 0; }
main li strong { color: #6b4423; }
.disclaimer { background: #f7f1eb; border-color: #decdbd; font-size: 11px; }
a { color: #6b4423; }
'''


def rapport_html(texte, titre, nom, infos=None):
    from utils.rapport_pdf_commun import html_rapport_pdf
    logo = Path(__file__).resolve().parents[1] / "static/images/logo_les_fous_dastro.webp"
    image = base64.b64encode(logo.read_bytes()).decode() if logo.exists() else ""
    contenu = '<div class="section-content">' + contenu_rapport_html(texte, professionnel=titre == "Ma Voie Pro", nom=nom) + '</div>'
    description = DESCRIPTION_VOIE_PRO if titre == "Ma Voie Pro" else None
    return html_rapport_pdf(contenu, {**(infos or {}), "nom": nom}, image,
        titre=titre, description_html=description, icone="🔎" if titre == "Ma Voie Pro" else "💗",
        css_personnalise=CSS_VOIE_PRO_PDF if titre == "Ma Voie Pro" else "")

DESCRIPTION_VOIE_PRO = '<div class="disclaimer">\n<p><strong>À propos de Ma Voie Pro :</strong> cette lecture de ton thème natal explore tes motivations, ta façon de travailler, tes ressources et tes pistes professionnelles.</p>\n<p>Les pistes proposées sont à mettre en regard de ton parcours, de tes compétences, de tes envies et de tes contraintes.</p>\n<p>Une consultation permet de relier ces repères à ton vécu. <a href="https://lesfousdastro.fr/prestations" target="_blank" rel="noopener noreferrer">Découvrir les consultations</a>.</p>\n</div>'
