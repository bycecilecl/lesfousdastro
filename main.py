# 🌐 Librairies externes
from flask import Flask, render_template, request, jsonify, redirect, session, send_file, url_for, abort, Blueprint, Response
from geopy.geocoders import Nominatim
from datetime import datetime, timezone
import swisseph as swe
import pytz
import uuid
import os
import csv
from xml.sax.saxutils import escape
import openai
import atexit
import time  # <— add
from flask import current_app, g  # <— add
from flask import Response
from flask import send_from_directory

from dotenv import load_dotenv
load_dotenv()  # charge le fichier .env
openai.api_key = os.getenv("OPENAI_API_KEY")

# 🔧 Fonctions personnalisées (app)
from utils.rag_utils_optimized import cleanup_weaviate
from utils.calcul_theme import calcul_theme
from utils.openai_utils import interroger_llm
from utils.astro_utils import corriger_donnees_maisons, valider_donnees_avant_analyse
from utils.formatage import formater_positions_planetes, formater_aspects
from utils.pdf_utils import html_to_pdf
from routes.legales import legal_bp
from utils.s3_utils import presign_key
#from utils.prod_hardening import harden_app
from werkzeug.middleware.proxy_fix import ProxyFix
from routes.stripe_webhook import stripe_webhook_bp
from routes.pages import pages_bp
from routes.checkout import checkout_bp
from routes.site import site_bp
from routes.profil_amoureux_module import profil_amoureux_module
from routes.blog import charger_articles, charger_bd


from routes import register_routes
from routes.geocode import geocode_bp
from routes.paypal import payments_bp
from routes.blog import blog_bp
from routes.gift_api import gift_api_bp
from routes.gift_codes import gift_bp   


from utils.axes_majeurs import organiser_points_forts, formater_axes_majeurs
from utils.utils_points_forts import extraire_points_forts  
from routes.analyse_gratuite_api import gratuite_api_bp
from routes.point_astral_blocs import point_astral_blocs_bp
from point_astral_famille.routes import point_astral_famille_bp
from routes.transits import transits_bp
from routes.revolution_solaire_module import revolution_solaire_module
from routes.forces_defis_module import forces_defis_module_bp
from utils.karmique.karmique_score import calculer_poids_karmique
from utils.karmique.karmique_context import build_global_context
from utils.karmique.analyse_karmique_engine import KarmicEngine
from utils.karmique.analyse_karmique_interpretation import interpret_all
from utils.karmique.analyse_karmique_html import build_html_from_blocks
from routes.analyse_karmique import analyse_karmique_bp
from routes.analyse_karmique import generer_html_final_karmique_pdf

from extensions import db, migrate
from routes.versions_beta import versions_beta_bp
from models.participations_beta import ParticipationTest
# from models.abonnements import Abonnement, EvenementStripe

from routes.commande_formulaire import commande_formulaire_bp


import logging
logging.getLogger('weasyprint').setLevel(logging.CRITICAL)
logging.getLogger('fontTools').setLevel(logging.CRITICAL)
logging.getLogger('fontTools.subset').setLevel(logging.CRITICAL)
logging.getLogger('fontTools.ttLib').setLevel(logging.CRITICAL)

def env_bool(name: str, default: str = "off") -> bool:
    return (os.getenv(name, default) or "").strip().lower() in ("1", "true", "on", "yes")

print("🧭 RUN main.py depuis:", __file__)

try:
    from zoneinfo import ZoneInfo  # Python 3.9+
except ImportError:
    from backports.zoneinfo import ZoneInfo  # si besoin (pip install backports.zoneinfo)


print("📁 Répertoire courant :", os.getcwd())
print("📄 Fichier existe ?", os.path.exists("utilisateurs.csv"))



# --- FLAGS ENV GLOBAUX ---
PAYMENTS_SANDBOX = env_bool("PAYMENTS_SANDBOX", "off")
APP_MAINT = env_bool("APP_MAINTENANCE", "off")


def local_to_utc(date_str: str, heure_str: str, tzid: str) -> datetime:
    """
    Convertit date+heure locales (YYYY-MM-DD, HH:MM) avec tzid -> datetime en UTC (aware),
    via IANA tzdb (zoneinfo), plus fiable pour l'historique (Casablanca 1998 = UTC+00).
    """
    naive = datetime.fromisoformat(f"{date_str}T{heure_str}:00")
    local = naive.replace(tzinfo=ZoneInfo(tzid))
    return local.astimezone(timezone.utc)

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY")

@app.route("/static/pdfs/Exemple_Revolution_Solaire_Cecile_2014.pdf")
def exemple_revolution_solaire_2014():
    """Conserve l'ancien lien public, même si le dossier des PDF est monté séparément."""
    return send_from_directory(
        os.path.join(app.static_folder, "exemples"),
        "Exemple_Revolution_Solaire_Cecile_2014.pdf",
    )

@app.route("/test-deploiement-beta")
def test_deploiement_beta():
    return "NOUVELLE VERSION BETA OK", 200

app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv("DATABASE_URL")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db.init_app(app)
migrate.init_app(app, db)


@app.before_request
def before_request_handler():
    """
    Gère le timer ET la maintenance en un seul endroit.
    """
    # 1️⃣ Timer pour mesurer les perfs
    g._t0 = time.perf_counter()
    
    path = request.path or "/"

    # 2️⃣ Si pas de maintenance, on laisse tout passer
    if not APP_MAINT:
        return None
    
    # 3️⃣ Routes exemptées (API, static, etc.)
    # → WooCommerce, Gift API, etc.
    if path.startswith("/api/"):
        return None

    # Notification signée par PayPal, vérifiée par la route ; aucun accès membre.
    if path in {"/mon-espace/abonnement/paypal/webhook", "/mon-espace/boussole/stripe/webhook", "/mon-espace/boussole/paypal/webhook"} and request.method == "POST":
        return None
    # La route sert uniquement les cartes collectives publiées, par URL opaque.
    if request.endpoint == "lunaisons.fichier" and request.method in {"GET", "HEAD"}:
        return None
    
    # → fichiers statiques, favicon, robots, sitemap
    if path.startswith("/static/") or path in ("/favicon.ico", "/robots.txt", "/sitemap.xml"):
        return None

    # (Optionnel mais très pratique)
    # → laisser passer l’affichage de la carte cadeau imprimable,
    # même en maintenance
    if path.startswith("/carte-cadeau/carte/"):
        return None
    
    # 4️⃣ Whitelist IP
    ALLOW_IPS = {
        ip.strip()
        for ip in os.getenv("MAINT_ALLOW_IPS", "").split(",")
        if ip.strip()
    }
    client_ip = (
        request.headers.get("X-Forwarded-For", request.remote_addr or "")
    ).split(",")[0].strip()
    
    if client_ip in ALLOW_IPS:
        return None
    
    # 5️⃣ Token bypass (URL, header, cookie)
    BYPASS = os.getenv("MAINT_BYPASS_TOKEN", "").strip()
    from utils.maintenance_access import autoriser_acces_maintenance
    if autoriser_acces_maintenance(BYPASS):
        return None
    
    # 6️⃣ Sinon → page maintenance
    return render_template("maintenance.html"), 503



@app.route('/sitemap.xml')
def sitemap():
    pages = [
        "https://lesfousdastro.fr/",
        "https://lesfousdastro.fr/analyses",
        "https://lesfousdastro.fr/blog",
        "https://lesfousdastro.fr/bd",
        "https://lesfousdastro.fr/abonnements",
        "https://lesfousdastro.fr/temoignages",
        "https://lesfousdastro.fr/prestations",
        "https://lesfousdastro.fr/contact",
    ]

    articles = charger_articles()

    for article in articles:
        pages.append(
            f"https://lesfousdastro.fr/blog/{article['slug']}"
        )

    for bd in charger_bd():
        pages.append(f"https://lesfousdastro.fr/bd/{bd['slug']}")

    sitemap_xml = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
"""

    for page in pages:
        sitemap_xml += f"""
    <url>
        <loc>{escape(page)}</loc>
    </url>
"""

    sitemap_xml += """
</urlset>
"""

    return Response(sitemap_xml, mimetype='application/xml')


# ───────────────────────────────
# 🕒 Mesure du temps de réponse (ajoute ici)
# ───────────────────────────────
# @app.before_request
# def _start_timer():
#     g._t0 = time.perf_counter()

@app.after_request
def _log_time(resp):
    try:
        dt = (time.perf_counter() - g._t0) * 1000
        current_app.logger.info(
            "⏱️ %s %s -> %d in %.1f ms",
            request.method, request.url_rule.rule if request.url_rule else "<sans route>", resp.status_code, dt
        )
    except Exception:
        pass
    return resp


@app.context_processor
def inject_paypal_config():
    is_sandbox = PAYMENTS_SANDBOX and APP_MAINT  # <— réutilise les flags existants
    paypal_mode = "sandbox" if is_sandbox else "live"

    client_id = (
        os.getenv("PAYPAL_CLIENT_ID_SANDBOX") if is_sandbox
        else (os.getenv("PAYPAL_CLIENT_ID_LIVE") or os.getenv("PAYPAL_CLIENT_ID"))
    )
    # ✅ Log pour debug
    print(f"💳 [PayPal Config] mode={paypal_mode} | sandbox={is_sandbox} | client_id={'SET' if client_id else 'MISSING'}")
    
    return {
        "PAYPAL_MODE": paypal_mode,
        "PAYPAL_CLIENT_ID": client_id,
        "PAYPAL_CURRENCY": os.getenv("PAYPAL_CURRENCY", "EUR"),
        "PAYMENTS_SANDBOX": is_sandbox,
    }

# Rendre les flags visibles dans les templates
app.jinja_env.globals['PAYMENTS_SANDBOX'] = PAYMENTS_SANDBOX
app.jinja_env.globals['APP_MAINTENANCE'] = APP_MAINT


# ⚙️ Sécurité cookies et URLs
app.config.update(
    SESSION_COOKIE_SECURE=True,        # cookies seulement en HTTPS
    SESSION_COOKIE_HTTPONLY=True,      # inaccessible en JS
    SESSION_COOKIE_SAMESITE="Lax",
    REMEMBER_COOKIE_SECURE=True,
    REMEMBER_COOKIE_HTTPONLY=True,
    PREFERRED_URL_SCHEME="https",
)

# ✅ Indique à Flask les en-têtes du proxy Railway (X-Forwarded-*)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_port=1, x_prefix=1)

# --- Blueprint principal: créer -> définir routes -> enregistrer
main_bp = Blueprint("main", __name__)



@app.route('/robots.txt')
def robots():
    return app.send_static_file('robot.txt')

# --- Blueprints tiers d'abord si tu veux, peu importe l'ordre entre eux
app.register_blueprint(geocode_bp)
from routes.nouvelles_offres import nouvelles_offres_bp
app.register_blueprint(nouvelles_offres_bp)
app.register_blueprint(gratuite_api_bp)
app.register_blueprint(point_astral_blocs_bp)
app.register_blueprint(point_astral_famille_bp)
app.register_blueprint(transits_bp)
app.register_blueprint(revolution_solaire_module)
app.register_blueprint(payments_bp)
app.register_blueprint(legal_bp)
app.register_blueprint(stripe_webhook_bp)
app.register_blueprint(pages_bp)
app.register_blueprint(forces_defis_module_bp)
app.register_blueprint(checkout_bp)
app.register_blueprint(blog_bp)
app.register_blueprint(site_bp)
# Optional conversion telemetry may not be included in this deployment.
try:
    from routes.conversion import conversion_bp
except ModuleNotFoundError as exc:
    if exc.name != "routes.conversion":
        raise
    app.logger.warning("Suivi conversion absent : démarrage sans statistiques conversion.")
else:
    app.register_blueprint(conversion_bp)
app.register_blueprint(profil_amoureux_module)
app.register_blueprint(gift_api_bp)
app.register_blueprint(gift_bp)
from routes.cadeaux import cadeaux_bp
app.register_blueprint(cadeaux_bp)
app.register_blueprint(analyse_karmique_bp)
app.register_blueprint(versions_beta_bp)
app.register_blueprint(commande_formulaire_bp)
from routes.point_astral_manuel import point_astral_manuel_bp
app.register_blueprint(point_astral_manuel_bp)


# ========== ANALYSE KARMIQUE ==========
@app.route('/analyse_karmique', methods=['POST'])
def analyse_karmique_route():
    try:
        form_data = request.form

        if not form_data.get("consentement"):
            return "Consentement obligatoire pour générer l'analyse", 400

        nom = form_data.get("nom", "Analyse Anonyme")
        date_naissance = form_data.get("date_naissance")
        heure_naissance = form_data.get("heure_naissance")
        lieu_naissance = form_data.get("lieu_naissance")
        email = form_data.get("email", "")
        genre = form_data.get("genre") or form_data.get("gender") or ""

        lat = form_data.get("lat")
        lon = form_data.get("lon")
        tzid = form_data.get("tzid")

        if not all([nom, date_naissance, heure_naissance, lieu_naissance]):
            return "Toutes les informations de naissance sont requises", 400

        session["infos_utilisateur"] = {
            "nom": nom,
            "date_naissance": date_naissance,
            "heure_naissance": heure_naissance,
            "lieu_naissance": lieu_naissance,
            "email": email,
            "genre": genre,
            "lat": lat,
            "lon": lon,
            "tzid": tzid,
        }

        return redirect(url_for("analyse_karmique.analyse_karmique_complete"))

    except Exception as e:
        print(f"❌ Erreur dans analyse_karmique_route : {e}")
        return render_template(
            "erreur.html",
            titre="Erreur dans l'analyse karmique",
            message=f"Une erreur s'est produite : {str(e)}",
            details="Veuillez vérifier vos données de naissance et réessayer."
        ), 500


# ========== REDIRECTIONS POUR COMPATIBILITÉ ==========
# Dans ton app.py ou main.py
@app.route("/debug-full")
def debug_full():
    import json
    
    debug_info = {
        "session_keys": list(session.keys()),
        "paiement_valide": session.get("paiement_valide"),
        "ordered_products": session.get("ordered_products"),
        "pending_generation": session.get("pending_generation"),
        "last_payment": session.get("last_payment"),
        "infos_utilisateur": session.get("infos_utilisateur"),
        "generated_analyses": session.get("generated_analyses"),
        
        # Variables d'env critiques
        "ANALYSE_SANDBOX": os.getenv("ANALYSE_SANDBOX"),
        "ANALYSIS_SANDBOX": os.getenv("ANALYSIS_SANDBOX"),
        "ANTI_RELOAD": os.getenv("ANTI_RELOAD"),
        "APP_MAINTENANCE": os.getenv("APP_MAINTENANCE"),
    }
    
    return f"<pre>{json.dumps(debug_info, indent=2, default=str)}</pre>"

@app.route('/flash_astral')
def redirect_flash_astral():
    """Redirection vers l'accueil avec scroll vers Point Astral"""
    return redirect('/#flash_astral', code=302)

# ✅ AJOUTER CE DEBUG
print("\n" + "="*60)
print("📋 LISTE DES ROUTES ENREGISTRÉES :")
print("="*60)
for rule in app.url_map.iter_rules():
    if 'forces' in str(rule) or 'astral' in str(rule):
        print(f"  → {rule.endpoint:50s} {rule.rule}")
print("="*60 + "\n")

# 5) Headers de sécurité (après enregistrement des routes)
from security_headers import add_security_headers
add_security_headers(app)

@app.before_request
def enforce_https_and_root():
    # Forcer HTTPS
    if not request.is_secure:
        return redirect(request.url.replace("http://", "https://", 1), code=301)

    # Forcer le domaine racine (sans www)
    host = request.headers.get("Host", "")
    if host == "www.lesfousdastro.fr":
        return redirect(request.url.replace("://www.lesfousdastro.fr", "://lesfousdastro.fr", 1), code=301)


@main_bp.route("/")
def index():
    infos = session.get("infos_utilisateur", {})
    from config.products import presentation_offre_rs
    from config.approfondissement_rapport import APPROFONDISSEMENT_RAPPORT
    return render_template(
        "astro_form.html", infos=infos, **presentation_offre_rs(),
        approfondissement=APPROFONDISSEMENT_RAPPORT,
    )

@main_bp.route("/analyses")
def analyses():
    # alias si tu veux que /analyses affiche la même page d’accueil “Analyses cosmiques”
    return render_template("index.html")

app.register_blueprint(main_bp)
#app.register_blueprint(main_bp, name='main')

@app.get("/index.html")
@app.get("/home", strict_slashes=False)
def ancienne_adresse_accueil():
    """Préserver les anciens liens vers l'accueil après les migrations."""
    return redirect(url_for("main.index"), code=301)


@app.get("/static/Exemple_Flash_Astral_Cecile.pdf")
@app.get("/static/Exemple_Forces_Defis.pdf")
def ancienne_adresse_exemple_pdf():
    # Ces deux exemples publics ont été déplacés dans static/pdfs.
    filename = request.path.rsplit("/", 1)[-1]
    return redirect(url_for("static", filename=f"pdfs/{filename}"), code=301)


@app.get("/dl/<path:key>")
def dl_presign(key):
    try:
        url = presign_key(key)   # génère une URL S3 présignée à la volée
        return redirect(url, code=302)
    except Exception as e:
        print(f"dl_presign error: {e}")
        return "Lien indisponible ou expiré. Réessaie depuis ton espace.", 410


print("=== URL MAP ===")
print(app.url_map)

print("🔎 Main URL MAP")
for r in app.url_map.iter_rules():
    print(f"{r.endpoint:45} -> {r.rule}")

# === ROUTES ===

# ────────────────────────────────────────────────
# ROUTE : /generer_theme
# Objectif : Récupère les infos du formulaire, calcule le thème astrologique
# via calcul_theme(), puis affiche le résultat dans resultat.html.
# Cette route sert à générer un thème complet à partir des données de naissance.
# ────────────────────────────────────────────────

@app.route('/generer_theme', methods=['POST'])
def generer_theme():
    nom = request.form.get('nom')
    date_naissance = request.form.get('date_naissance')
    heure_naissance = request.form.get('heure_naissance')
    lieu_naissance = request.form.get('lieu_naissance')

    theme_data = calcul_theme(nom, date_naissance, heure_naissance, lieu_naissance)

    return render_template('resultat.html', data=theme_data)

# ────────────────────────────────────────────────
# ROUTE : /
# Objectif : Affiche la page d’accueil avec le formulaire de saisie.
# Si des informations utilisateur existent déjà en session (nom, date, heure, lieu),
# elles sont passées au template pour préremplir le formulaire.
# ────────────────────────────────────────────────



def preparer_donnees_analyse(data):
    """
    Range les 'points_forts' existants en Axes Majeurs et prépare un bloc texte
    prêt à injecter dans le Point Astral.
    """
    # 0) Sécurité : si points_forts manquants, on tente de les extraire
    raw_pf = data.get("points_forts")
    if not raw_pf:
        try:
            raw_pf = extraire_points_forts(data)
            data["points_forts"] = raw_pf
        except Exception as e:
            print(f"⚠️ Impossible d'extraire points_forts: {e}")
            raw_pf = []

    # 1) Normalisation (liste propre)
    if isinstance(raw_pf, str):
        lignes = [l.strip("•-–—* ").strip() for l in raw_pf.splitlines() if l.strip()]
        points_forts_list = [l for l in lignes if l]
    else:
        points_forts_list = list(raw_pf) if raw_pf else []

    # 2) Organisation Axes Majeurs
    axes = organiser_points_forts(points_forts_list)
    axes_str = formater_axes_majeurs(axes)

    # 3) Stockage
    data["axes_majeurs"] = axes
    data["axes_majeurs_str"] = axes_str

    # 4) Occidental : Rahu/Ketu → Nœud Nord/Sud
    data["axes_majeurs_str"] = (
        data["axes_majeurs_str"]
        .replace("Rahu", "Nœud Nord")
        .replace("Ketu", "Nœud Sud")
    )
    return data

# ------------------------------------------------------------
# preparer_donnees_analyse(data)
# ------------------------------------------------------------
# But :
#   Préparer les données pour l'analyse complète (Point Astral).
#   - Vérifie ou extrait les "points forts" depuis le thème.
#   - Nettoie et normalise la liste.
#   - Classe ces points forts en "axes majeurs" grâce à organiser_points_forts.
#   - Formate le texte final (axes_majeurs_str) pour affichage.
#   - Remplace Rahu/Ketu par Nœud Nord/Sud pour l'astrologie occidentale.
#   - Ajoute ces données à "data" avant retour.
#
# Entrée :
#   data (dict) : contient toutes les données astrologiques d'un thème
#
# Sortie :
#   dict : même objet data, enrichi avec "axes_majeurs" et "axes_majeurs_str"
# ------------------------------------------------------------

@app.route('/tous_les_placements', methods=['POST'])
def tous_les_placements():
    nom = request.form.get('nom')
    date_naissance = request.form.get('date_naissance')   # "1998-03-04"
    heure_naissance = request.form.get('heure_naissance') # "03:15"
    lieu_naissance = request.form.get('lieu_naissance')

    print(f"📍 Main Lieu saisi : {lieu_naissance}")

    # ⬇️ NOUVEAU : on récupère les champs cachés
    lat = request.form.get('lat')
    lon = request.form.get('lon')
    tzid = request.form.get('tzid')

    print(f"🧭 Main Coords reçues : lat={lat}, lon={lon}, tzid={tzid}")

    # Sécurités légères
    try:
        lat = float(lat) if lat is not None else None
        lon = float(lon) if lon is not None else None
    except ValueError:
        lat = lon = None

    dt_utc = None
    if tzid and date_naissance and heure_naissance:
        try:
            dt_utc = local_to_utc(date_naissance, heure_naissance, tzid)
        except Exception as e:
            print(f"⚠️ Conversion locale->UTC échouée: {e}")
            dt_utc = None

    # ✅ Appel du calculateur
    # On tente d'abord avec de nouveaux kwargs (si ton calcul_theme les supporte déjà),
    # sinon on retombe sur l'ancien appel intact.

    print(f"➡️ Main ENTRÉE CALCUL: lat={lat}, lon={lon}, tzid={tzid}, dt_utc={dt_utc}")
    try:
        data = calcul_theme(
            nom=nom,
            date_naissance=date_naissance,
            heure_naissance=heure_naissance,
            lieu_naissance=lieu_naissance,
            lat=lat, lon=lon, dt_naissance_utc=dt_utc,
            tzid=tzid  
        )
    except TypeError:
        # Compat: ancienne signature (ton code continue de marcher)
        data = calcul_theme(
            nom=nom,
            date_naissance=date_naissance,
            heure_naissance=heure_naissance,
            lieu_naissance=lieu_naissance
        )
        # On glisse quand même les infos (utile pour debug/affichage)
        data["_coords"] = {
            "lat": lat, "lon": lon, "tzid": tzid,
            "dt_utc": dt_utc.isoformat() if dt_utc else None
        }

        print("=" * 50)
        print("🔍 Main DEBUG INTERCEPTIONS")
        print("=" * 50)
        print("🧩 Main CLÉS DATA:", sorted(list(data.keys())))
        print("🔎 Main Interceptions présentes ?", "interceptions" in data or "axes_interceptes" in data)
        
        print("🧪 Main Aperçu interceptions:", data.get("interceptions") or data.get("axes_interceptes"))

        if "interceptions" in data:
            interceptions_data = data["interceptions"]
            print(f"📋 Main Type interceptions: {type(interceptions_data)}")
            print(f"📋 Main Contenu interceptions: {interceptions_data}")
            
            if isinstance(interceptions_data, dict):
                for cle, valeur in interceptions_data.items():
                    print(f"   {cle}: {valeur}")
        else:
            print("❌ Main Clé 'interceptions' manquante dans data")
            
            # Chercher d'autres noms possibles
            autres_cles = [cle for cle in data.keys() if 'intercept' in cle.lower()]
            if autres_cles:
                print(f"🔍 Main Clés similaires trouvées: {autres_cles}")
                for cle in autres_cles:
                    print(f"   {cle}: {data[cle]}")
            else:
                print("🔍 Aucune clé contenant 'intercept' trouvée")
        
        print("🧪 Main Aperçu complet data keys:")
        for cle in sorted(data.keys()):
            valeur = data[cle]
            if isinstance(valeur, dict):
                print(f"   {cle}: dict avec {len(valeur)} éléments")
            elif isinstance(valeur, list):
                print(f"   {cle}: list avec {len(valeur)} éléments")
            else:
                print(f"   {cle}: {type(valeur).__name__}")
        print("=" * 50)
    # FIN DU DEBUG


    # 🔹 Calcul des axes majeurs - à enlever si ça ne fonctionne pas
    try:
        # Utiliser la fonction preparer_donnees_analyse qui existe déjà
        data = preparer_donnees_analyse(data)
        axes_majeurs_str = data.get("axes_majeurs_str", "")
        print(f"✅ Axes majeurs calculés : {len(axes_majeurs_str)} caractères")
    except Exception as e:
        print(f"⚠️ Impossible de calculer les axes majeurs: {e}")
        axes_majeurs_str = ""
    # 🔹 Calcul des axes majeurs -fin


    return render_template(
        'resultat.html',
        nom=data['nom'],
        date=data['date'],
        planetes=data['planetes'],
        maisons=data['maisons'],
        maisons_vediques=data['maisons_vediques'],
        aspects=data['aspects'],
        maitre_ascendant=data['maitre_ascendant'],
        ascendant_sidereal=data['ascendant_sidereal'],
        maitre_ascendant_vedique=data['maitre_ascendant_vedique'],
        planetes_vediques=data['planetes_vediques'],
        points_forts=data['points_forts'],
        axes_majeurs_str=axes_majeurs_str,
        interceptions=data.get('interceptions', {})
    )



# -----------------------------------------------------------
# ROUTE /placements
# -----------------------------------------------------------
# 🔹 Objectif :
#   Affiche la page "tous_les_placements.html" avec tous les
#   éléments calculés du thème astral (planètes, maisons, aspects,
#   points forts, axes majeurs, interceptions...).
#
# 🔹 Fonctionnement :
#   1. Récupère les paramètres du thème depuis l’URL (GET).
#   2. Convertit éventuellement l’heure locale en UTC si tzid fourni.
#   3. Appelle calcul_theme() pour produire toutes les données.
#   4. Calcule et formate les axes majeurs avec preparer_donnees_analyse().
#   5. Passe toutes les données au template "tous_les_placements.html".
#
# 🔹 Utilité :
#   - Utile pour afficher une vue complète du thème sans passer par
#     l’analyse gratuite ou le Point Astral.
#   - Pratique pour visualiser ou déboguer les calculs bruts.
# -----------------------------------------------------------

@app.route("/placements", methods=["GET"])
def placements():
    nom = request.args.get("nom")
    date_naissance = request.args.get("date")           # ex: 1998-03-04
    heure_naissance = request.args.get("heure", "10:00")
    lieu_naissance = request.args.get("lieu", "Paris")

    if not nom or not date_naissance:
        return "Erreur : paramètres manquants dans l'URL.", 400

    # NEW: récup des coords/fuseau depuis l’URL si fournis
    tzid = request.args.get("tzid")
    lat = request.args.get("lat")
    lon = request.args.get("lon")
    try:
        lat = float(lat) if lat is not None else None
        lon = float(lon) if lon is not None else None
    except ValueError:
        lat = lon = None

    # NEW: conversion locale -> UTC si on a tzid
    dt_utc = None
    if tzid and heure_naissance:
        try:
            dt_utc = local_to_utc(date_naissance, heure_naissance, tzid)
        except Exception as e:
            print(f"⚠️ GET /placements: conversion UTC échouée: {e}")

    print(f"➡️ Main GET /placements → lat={lat}, lon={lon}, tzid={tzid}, dt_utc={dt_utc}")

    # Appel du moteur de thème (on passe les overrides)
    data = calcul_theme(
        nom=nom,
        date_naissance=date_naissance,
        heure_naissance=heure_naissance,
        lieu_naissance=lieu_naissance,
        lat=lat, lon=lon,
        tzid=tzid,
        dt_naissance_utc=dt_utc
    )

# ✅ AJOUT : Calcul des axes majeurs
    try:
        data = preparer_donnees_analyse(data)
        axes_majeurs_str = data.get("axes_majeurs_str", "")
    except Exception as e:
        print(f"⚠️ Erreur calcul axes majeurs dans /placements: {e}")
        axes_majeurs_str = ""


    return render_template(
        'tous_les_placements.html',
        nom=data['nom'],
        date=data['date'],
        planetes=data['planetes'],
        maisons=data['maisons'],
        maisons_vediques=data['maisons_vediques'],
        aspects=data['aspects'],
        maitre_ascendant=data['maitre_ascendant'],
        ascendant_sidereal=data['ascendant_sidereal'],
        maitre_ascendant_vedique=data['maitre_ascendant_vedique'],
        planetes_vediques=data['planetes_vediques'],
        points_forts=data['points_forts'],
        axes_majeurs_str=axes_majeurs_str,
        interceptions=data.get('interceptions', {})
    )


# 📡 Route POST /json
# -------------------------------------------
# Reçoit les données de naissance depuis un formulaire
# (nom, date, heure, lieu) et retourne le thème natal
# calculé par calcul_theme() au format JSON.
# Utile pour un usage API ou pour des appels AJAX
# depuis le front-end, sans passer par un template HTML.

@app.route('/json', methods=['POST'])
def resultat_json():
    data = calcul_theme(
        nom=request.form['nom'],
        date_naissance=request.form['date_naissance'],
        heure_naissance=request.form['heure_naissance'],
        lieu_naissance=request.form['lieu_naissance']
    )
    return jsonify(data)

    

@app.route("/analyse", methods=["POST"])
def analyse_post():
    form_data = request.form
    type_analyse = form_data.get("type_analyse")
    version = form_data.get("version_analyse", "classique")
    
    if not form_data.get("consentement"):
        return "Consentement obligatoire", 400
    
    if type_analyse == "point_astral":
        if version == "blocs":
            return redirect("/analyse_point_astral_blocs", code=307)
        else:
            return redirect("/analyse_point_astral", code=307)
    


# 🚀 Point d’entrée principal (si exécution directe de main.py)
# -------------------------------------------
# - Récupère le port depuis la variable d’environnement PORT (par défaut 5050)
# - Affiche dans la console la liste des routes Flask disponibles (debug)
# - Lance l’application Flask en mode debug, accessible sur toutes les IP locales (0.0.0.0)
    
#renommé en_old 5/12/2025
@app.route("/paiement/effectue")
def paiement_effectue_old():
    return render_template("paiement_effectue.html")

        
# Génération de l'analyse Point Astral par BLOC
@app.route("/analyse_point_astral", methods=["POST"])
def analyse_point_astral_route():
    """Route pour générer l'analyse Point Astral - VERSION BLOCS (5 prompts)"""
    try:
        form_data = request.form
        
        # Vérification du consentement
        if not form_data.get("consentement"):
            return "Consentement obligatoire pour générer l'analyse", 400

        # Récupération des données du formulaire
        infos_personnelles = {
            'nom': form_data.get('nom', 'Analyse Anonyme'),
            'date_naissance': form_data.get('date_naissance'),
            'heure_naissance': form_data.get('heure_naissance'),
            'lieu_naissance': form_data.get('lieu_naissance'),
            'email': form_data.get('email'),
            'gender': form_data.get('gender'),
            'lat': form_data.get('lat'),
            'lon': form_data.get('lon'),
            'tzid': form_data.get('tzid')
        }

        # Validation des données obligatoires
        if not all([infos_personnelles['nom'], infos_personnelles['date_naissance'], 
                   infos_personnelles['heure_naissance'], infos_personnelles['lieu_naissance']]):
            return "Toutes les informations de naissance sont requises", 400

        app.logger.info("Démarrage génération Point Astral")
        
        # Stockage en session
        session["infos_utilisateur"] = infos_personnelles
        
        # Redirection vers la version blocs
        return redirect('/point_astral_blocs/complet')

    except Exception as e:
        print(f"❌ Main Erreur dans analyse_point_astral_route : {e}")
        import traceback
        traceback.print_exc()

        return render_template(
            'erreur.html',
            titre="Erreur dans l'analyse Point Astral",
            message=f"Une erreur s'est produite lors de la génération : {str(e)}",
            details="Veuillez vérifier vos données de naissance et réessayer."
        ), 500
    

# 📝 Route GET /telecharger_point_astral/<nom_fichier>
# ----------------------------------------------------
# Sert à télécharger le Point Astral sous forme de fichier PDF.
# Étapes :
# 1. Récupère le HTML de l’analyse en session (clé : "html_point_astral_<nom_fichier>").
# 2. Si absent → retourne une erreur 404.
# 3. Utilise html_to_pdf() pour convertir le HTML en PDF.
# 4. Sauvegarde le PDF dans "generated_pdfs/".
# 5. Envoie le fichier PDF en téléchargement au navigateur.
# En cas d’échec → retourne une erreur 500.


@app.route("/telecharger_point_astral/<nom_fichier>")
def telecharger_point_astral(nom_fichier):
    """Route pour télécharger le PDF du Point Astral"""
    try:
        # Récupérer le contenu HTML de la session
        html_content = session.get(f"html_point_astral_{nom_fichier}")
        
        if not html_content:
            return "Fichier non trouvé ou expiré", 404

        # Générer le PDF
        from utils.pdf_utils import html_to_pdf
        
        # Créer le répertoire de sortie si nécessaire
        import os
        from utils.client_pdf_storage import private_pdf_path
        pdf_path = private_pdf_path()
        
        # Conversion HTML vers PDF
        success = html_to_pdf(html_content, pdf_path)
        
        if not success or not os.path.exists(pdf_path):
            print(f"❌ Échec de la génération PDF : {pdf_path}")
            return "Erreur lors de la génération du PDF", 500

        print(f"✅ PDF généré : {pdf_path}")

        # Retourner le fichier PDF
        return send_file(
            pdf_path,
            as_attachment=True,
            download_name=f"{nom_fichier}.pdf",
            mimetype='application/pdf'
        )

    except Exception as e:
        print(f"❌ Erreur dans telecharger_point_astral : {e}")
        import traceback
        traceback.print_exc()
        return f"Erreur lors du téléchargement : {str(e)}", 500


# 📝 Route GET /apercu_point_astral/<nom_fichier>
# ------------------------------------------------
# Sert à afficher un aperçu HTML du Point Astral dans le navigateur.
# Étapes :
# 1. Récupère le HTML de l’analyse en session.
# 2. Si absent → retourne une erreur 404.
# 3. Retourne directement le HTML (pas de conversion en PDF).
# En cas d’échec → retourne une erreur 500.


@app.route("/apercu_point_astral/<nom_fichier>")
def apercu_point_astral(nom_fichier):
    """Route pour prévisualiser le Point Astral en HTML"""
    try:
        # Récupérer le contenu HTML de la session
        html_content = session.get(f"html_point_astral_{nom_fichier}")
        
        if not html_content:
            return "Aperçu non trouvé ou expiré", 404

        # Retourner directement le HTML pour prévisualisation
        return html_content

    except Exception as e:
        print(f"❌ Erreur dans apercu_point_astral : {e}")
        return f"Erreur lors de l'aperçu : {str(e)}", 500


from services.generation_access import install_generation_guards
install_generation_guards(app)
from services.pdf_access import install_pdf_access
install_pdf_access(app)

atexit.register(cleanup_weaviate)

if __name__ == "__main__":
    # Ce bloc ne sera exécuté que quand tu lances localement avec "python main.py"
    port = int(os.environ.get("PORT", 5050))

    # ✅ N’afficher qu’une seule fois malgré le reloader Flask
    if os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        print("\n📍 Liste des endpoints Flask enregistrés :")
        for rule in app.url_map.iter_rules():
            print(f"{rule.endpoint:35} ➝ {rule.methods} ➝ {rule.rule}")
    app.run(debug=True, host="0.0.0.0", port=port)
