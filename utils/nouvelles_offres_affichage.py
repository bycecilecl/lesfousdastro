"""Affichage des nouveaux rapports dans la présentation habituelle."""
import base64
from pathlib import Path
from flask import current_app, render_template


def afficher_rapport(infos, contenu_html, pdf_url, produit):
    logo = Path(current_app.static_folder) / 'images/logo_les_fous_dastro.webp'
    return render_template('voie_pro_result.html' if produit == 'voie_pro' else 'profil_amoureux_result.html',
        nom=infos.get('nom', ''), infos=infos, html_content=contenu_html,
        pdf_url=pdf_url, nom_fichier='', warnings=[],
        logo_base64=base64.b64encode(logo.read_bytes()).decode() if logo.exists() else '')
