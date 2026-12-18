"""Habillage PDF repris du Profil amoureux, sans calcul ni appel IA."""
from html import escape

def html_rapport_pdf(
    texte_modules_html: str,
    infos_personnelles: dict,
    logo_base64: str = "",
    *, titre="Mon Profil Amoureux", description_html=None, icone="💗", css_personnalise="",
) -> str:
    """HTML final pour le PDF de l'Analyse Amoureuse (titre + disclaimers)."""

    nom = escape(str(infos_personnelles.get("nom", "Analyse Anonyme")))
    date_naissance = escape(str(infos_personnelles.get("date_naissance", "")))
    heure_naissance = escape(str(infos_personnelles.get("heure_naissance", "")))
    lieu_naissance = escape(str(infos_personnelles.get("lieu_naissance", "")))

    logo_html = (
        f'<img src="data:image/webp;base64,{logo_base64}" '
        f'alt="Logo Les Fous d&#39;Astro" class="logo">'
        if logo_base64 else ""
    )

    titre = escape(str(titre))
    presentation = description_html if description_html is not None else '    <div class="disclaimer">\n        <p><strong>⚠️ À propos de cette analyse amoureuse :</strong><br>\n        Ce document est une lecture automatisée de ton thème natal centrée sur ta manière d\'aimer,\n        ce qui t\'attire, ta dynamique de couple et ton rapport à l\'intimité. \n        Il ne prédit pas si tu vas « finir en couple » ou non, ni avec qui.</p>\n\n        <p>Il parle de <u>tendances intérieures</u>, de scénarios fréquents, de blessures et de forces.\n        La façon dont tu les vis dépend de ton niveau de conscience, de ton histoire, de tes choix.\n        Tu peux t\'y reconnaître totalement, partiellement, ou pas encore — certains thèmes se révèlent avec le temps.</p>\n\n        <p>Cette analyse n\'est pas un verdict sur ta vie affective, ni un avis médical ou psychologique.\n        C\'est un miroir symbolique pour t\'aider à comprendre ce qui se joue en toi dans le lien amoureux,\n        afin de reprendre du pouvoir sur tes choix et tes relations.</p>\n\n        <p><strong>💬 Pour aller plus loin :</strong> rien ne remplacera un échange en direct \n        pour croiser ton vécu, ton histoire et ton thème. \n        Tu peux réserver une séance personnalisée sur \n        <a href="https://bycecilecl.com" target="_blank">bycecilecl.com</a>.</p>\n    </div>\n\n'
    html = f"""<!DOCTYPE html>
<html lang="fr">
<head>
    <meta charset="utf-8">
    <title>{titre} : {nom}</title>
    <style>
        body {{
            font-family: Georgia, serif;
            margin: 0;
            padding: 40px;
            background: #ffffff;
            color: #2c3e50;
            line-height: 1.6;
        }}
        .container {{ max-width: 800px; margin: 0 auto; }}
        .header {{
            text-align: center;
            margin-bottom: 40px;
            padding-bottom: 20px;
            border-bottom: 1px solid #eee;
        }}
        .logo {{
            width: 90px !important;
            max-width: 90px !important;
            max-height: 80px;
            width: 90px;
            height: auto;
            object-fit: contain;
            margin-bottom: 12px;
        }}
        .personal-info {{
            text-align: center !important;
            margin: 2px 0 0 0;
            font-size: 0.9em;
            color: #666;
        }}
        main {{ margin: 0; }}
        h1 {{
            color: #2c3e50;
            text-align: center;
            margin-bottom: 12px;
            font-size: 2.0em;
        }}
        h2 {{
            color: #34495e;
            border-bottom: 2px solid #e91e63;
            padding-bottom: 5px;
            margin-top: 40px;
            page-break-after: avoid;
        }}
        h3 {{ color: #34495e; margin-top: 30px; }}
        .section-content h3, .section-content h4,
        .section-content h5, .section-content h6 {{
            color: #34495e;
            line-height: 1.35;
            margin: 24px 0 12px;
            page-break-after: avoid;
        }}
        .section-content h3 {{ font-size: 1.25em; }}
        .section-content h4 {{ font-size: 1.1em; }}
        main p {{ margin-bottom: 15px; text-align: justify; }}
        .section {{ margin-bottom: 40px; page-break-inside: avoid; }}
        .disclaimer {{
            background: #f8f9fa;
            border: 1px solid #dee2e6;
            padding: 20px;
            margin: 30px 0;
            border-radius: 8px;
            font-size: 14px;
            line-height: 1.5;
            page-break-inside: avoid;
        }}
        footer {{
            text-align: center;
            margin-top: 50px;
            padding-top: 20px;
            border-top: 1px solid #eee;
            font-size: 0.9em;
            color: #7f8c8d;
        }}
        @media print {{
            body {{ background: white; padding: 20px; }}
            .container {{ max-width: none; }}
            .header {{ page-break-after: avoid; }}
        }}
        {css_personnalise}
    </style>
</head>
<body>
    <div class="header">
        {logo_html}
        <h1>{icone} {titre} : {nom}</h1>
        <div class="personal-info">
            <p>{date_naissance}, {heure_naissance}, {lieu_naissance}</p>
        </div>
    </div>

    {presentation}

    <main>
        {texte_modules_html}
    </main>

    <footer>
        <p><strong>Les Fous d'Astro</strong>. {titre}</p>
        <p>lesfousdastro.fr | bycecilecl.com | contact@lesfousdastro.fr</p>
        <p>IG : @lesfousdastro • @bycecilecl</p>
    </footer>
</body>
</html>"""
    return html
