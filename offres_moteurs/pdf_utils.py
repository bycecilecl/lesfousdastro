# utils/pdf_utils.py
import weasyprint
import os
from pathlib import Path
from datetime import datetime

# ─────────────────────────────────────────────────────────────────────────────
# UTIL : html_to_pdf(html_content, output_path)
# Rôle : Convertit un contenu HTML en PDF et écrit le fichier sur disque
#        en utilisant WeasyPrint.
# Entrées :
#   - html_content (str) : HTML complet (inline CSS ok)
#   - output_path (str)  : chemin du PDF de sortie (dossiers créés si besoin)
# Dépendances :
#   - weasyprint
#   - chemins relatifs résolus via base_url=os.getcwd()
# Sortie :
#   - True si succès, False si erreur (et log console).
# Où c’est utilisé :
#   - routes/point_astral.py → génération du PDF final du Flash Astral
#   - main.py → route /telecharger_point_astral/<nom_fichier>
# Remarques :
#   - Gère un CSS minimal (@page, body, section/break-inside).
#   - Idéal quand on génère d’abord un HTML propre puis on le “print” en PDF.
# ─────────────────────────────────────────────────────────────────────────────

def html_to_pdf(html_content, output_path, page_header="Les Fous d'Astro"):
    """
    Convertit du HTML en PDF en utilisant WeasyPrint
    Compatible avec votre code existant
    """
    try:
        # Créer le dossier de sortie si nécessaire
        output_dir = os.path.dirname(output_path)
        if output_dir:
            os.makedirs(output_dir, exist_ok=True)

        # DEBUG : sauvegarder exactement le HTML envoyé à WeasyPrint
        debug_path = os.path.join(
            os.path.dirname(output_path) or os.getcwd(),
            "debug_output.html"
        )

        with open(debug_path, "w", encoding="utf-8") as f:
            f.write(html_content)

        print(f"🔍 HTML de debug sauvegardé : {debug_path}")
        
        # Créer le document HTML avec WeasyPrint
        html_doc = weasyprint.HTML(
            string=html_content,
            base_url=os.getcwd()  # Pour résoudre les chemins relatifs
        )
        
        # Chaque moteur peut préciser son titre courant sans changer les autres PDF.
        safe_page_header = str(page_header).replace('\\', '\\\\').replace('"', '\\"')

        # Configuration CSS pour WeasyPrint
        css_text = """
            @page {
                size: A4;
                margin: 20mm;

                @top-center {
                    content: "__PAGE_HEADER__";
                    font-size: 10px;
                    color: #1f628e;
                }

                @bottom-left {
                    content: "© Droits réservés - Les Fous d'Astro";
                    font-size: 9px;
                    color: #666;
                }

                @bottom-right {
                    content: "Page " counter(page) " / " counter(pages);
                    font-size: 9px;
                    color: #666;
                }
            }
            
            body {
                font-family: 'DejaVu Sans', 'Arial', sans-serif;
                font-size: 11px;
                line-height: 1.6;
                color: #2c3e50;
            }
            
            .page-break {
                page-break-before: always;
            }
            
            section {
                break-inside: avoid;
            }

            h1, h2, h3 {
                page-break-after: avoid;
            }

            p, li {
                orphans: 3;
                widows: 3;
            }
            .encadre-note {
                background: #f7f3ec;
                border-left: 4px solid #b98b5f;
                padding: 16px 20px;
                margin: 20px 20px 24px;
                border-radius: 8px;
                font-size: 0.95em;
            }

            .encadre-note p {
                margin: 0 0 10px 0;
                line-height: 1.6;
                text-align: left;
                padding: 0;
            }

            .encadre-note p:last-child {
                margin-bottom: 0;
            }

            .encadre-titre {
                font-weight: 700;
                font-size: 1.05em;
                color: #144a6b;
                margin-bottom: 10px !important;
            }      
        """
        css = weasyprint.CSS(string=css_text.replace("__PAGE_HEADER__", safe_page_header))
        
        # Générer le PDF
        pdf_bytes = html_doc.write_pdf(stylesheets=[css])
        
        # Écrire le fichier
        with open(output_path, 'wb') as f:
            f.write(pdf_bytes)
            
        print(f"✅ PDF généré avec succès : {output_path}")
        return True
        
    except Exception as e:
        print(f"❌ Erreur lors de la génération du PDF : {e}")
        return False


# ─────────────────────────────────────────────────────────────────────────────
# UTIL : html_to_pdf_bytes(html_content)
# Rôle : Convertit un contenu HTML en PDF et renvoie les bytes (sans écrire
#        sur disque). Utile pour un envoi direct (email, stream HTTP).
# Entrées :
#   - html_content (str) : HTML complet (inline CSS ok)
# Dépendances :
#   - weasyprint
# Sortie :
#   - bytes du PDF si succès, None si erreur (et log console).
# Où c’est utilisé :
#   - (Optionnel) À brancher si tu veux attacher un PDF en mémoire dans un mail
#     sans créer de fichier temporaire.
# Remarques :
#   - CSS minimal appliqué ; ajoute un CSS plus riche si besoin.
# ─────────────────────────────────────────────────────────────────────────────

def html_to_pdf_bytes(html_content):
    """
    Convertit du HTML en PDF et retourne les bytes directement
    """
    try:
        html_doc = weasyprint.HTML(string=html_content, base_url=os.getcwd())
        
        css = weasyprint.CSS(string="""
            @page { size: A4; margin: 20mm; }
            body { font-family: 'DejaVu Sans', 'Arial', sans-serif; font-size: 11px; }
        """)
        
        return html_doc.write_pdf(stylesheets=[css])
        
    except Exception as e:
        print(f"❌ Erreur lors de la génération du PDF : {e}")
        return None
