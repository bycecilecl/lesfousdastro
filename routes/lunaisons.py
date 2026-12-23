"""Lectures collectives et cartes importées par Cécile, sans génération."""
from io import BytesIO
import re

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, send_file, url_for
from sqlalchemy.exc import IntegrityError

from extensions import db
from models.espace_personnel import (AnalyseLunaison, CarteLunaison, HoroscopeLunaison,
                                    ProfilAstral, ReponseHoroscopeLunaison, utcnow)
from utils.analyses_lunaisons import FUSEAU_EDITION, TYPES_LUNAISONS, utc, verifier_table_analyses
from utils.auth_espace import (administratrice_connectee, autoriser_tentative,
                              utilisateur_connecte, verifier_csrf_espace)
from utils.cartes_lunaisons import cartes_de_la_fiche, stockage_pret

lunaisons_bp = Blueprint("lunaisons", __name__)


@lunaisons_bp.before_request
def proteger():
    if request.endpoint == "lunaisons.fichier":
        return None  # Image collective publiée : URL opaque pour les lecteurs d’e-mails.
    utilisateur = utilisateur_connecte()
    if utilisateur is None:
        return redirect(url_for("espace_personnel.connexion", suivant=request.path))
    if request.method == "POST":
        maximum = 1048576 if request.endpoint == "lunaisons.editer_horoscope" else 32768
        if request.content_length is not None and request.content_length > maximum:
            abort(413)
        verifier_csrf_espace()



@lunaisons_bp.after_request
def prive(reponse):
    if request.endpoint != "lunaisons.fichier":
        reponse.headers["Cache-Control"] = "private, no-store"
    reponse.headers["X-Robots-Tag"] = "noindex, nofollow"
    reponse.headers["X-Content-Type-Options"] = "nosniff"
    return reponse


@lunaisons_bp.route("/cartes-lunaisons/<identifiant>.png")
def fichier(identifiant):
    if not re.fullmatch(r"[0-9a-f]{64}", identifiant) or not stockage_pret():
        abort(404)
    carte = db.session.get(CarteLunaison, identifiant)
    if carte is None:
        abort(404)
    if carte.publiee_le is None:
        from routes.admin_lunaisons import acces_administration_locale
        if not administratrice_connectee() and not acces_administration_locale():
            abort(404)
    reponse = send_file(BytesIO(carte.contenu), mimetype="image/png",
        download_name="carte-lunaison.png", conditional=True, etag=carte.id)
    reponse.headers["Cache-Control"] = (
        "public, max-age=31536000, immutable" if carte.publiee_le else "private, no-store")
    reponse.headers["Content-Security-Policy"] = "sandbox; default-src 'none'; frame-ancestors 'none'"
    reponse.headers["Referrer-Policy"] = "no-referrer"
    return reponse


def _donnees(analyse):
    _, carte = cartes_de_la_fiche(analyse.type_lunaison, analyse.date_utc)
    return {"analyse": analyse, "carte": carte,
            "libelle": TYPES_LUNAISONS[analyse.type_lunaison],
            "date_locale": utc(analyse.instant_utc).astimezone(FUSEAU_EDITION)}


@lunaisons_bp.route("/mon-espace/lunaisons")
def index():
    profil = ProfilAstral.query.filter_by(utilisateur_id=utilisateur_connecte().id).first()
    from utils.lunaison_gratuite import reperes_pour_profil
    try:
        personnelles = reperes_pour_profil(profil)
    except Exception:
        current_app.logger.exception("Repères de lunaison gratuits indisponibles")
        personnelles = {"indisponible": True}
    from utils.horoscopes_lunaisons import publications, sources_publiees as sources_horoscopes, stockage_pret as horoscopes_prets
    from utils.lunaison_gratuite import evenement_verifie
    from utils.nouveautes_espace import sources_vues
    vues = sources_vues(utilisateur_connecte().id, "lunaisons")
    page_horoscopes = min(10000, max(1, request.args.get("horoscopes_page", 1, type=int)))
    publications_horoscopes = publications(page=page_horoscopes)
    horoscopes = [{"nature": h.nature, "date_utc": h.date_utc,
                   "date_locale": evenement_verifie(h.nature, h.date_utc).astimezone(FUSEAU_EDITION),
                   "nouvelle": vues is not None and "horoscope:" + str(h.id) not in vues}
                  for h in publications_horoscopes[:12]]
    contexte_horoscopes = {"horoscopes": horoscopes, "horoscopes_prets": horoscopes_prets(),
                          "horoscopes_page": page_horoscopes, "horoscopes_suite": len(publications_horoscopes) > 12}
    try:
        verifier_table_analyses()
    except ValueError:
        return render_template("espace_personnel/lunaisons.html", lunaisons=[], stockage=False,
                               lunaisons_personnelles=personnelles, **contexte_horoscopes), 503
    page = max(1, request.args.get("page", 1, type=int))
    analyses = AnalyseLunaison.query.filter(AnalyseLunaison.validee_le.isnot(None),
        AnalyseLunaison.texte_valide.isnot(None), AnalyseLunaison.texte_valide != "").order_by(
        AnalyseLunaison.instant_utc.desc()).offset((page - 1) * 12).limit(13).all()
    donnees = [_donnees(a) for a in analyses[:12]]
    for lunaison in donnees:
        lunaison["nouvelle"] = vues is not None and str(lunaison["analyse"].id) not in vues
    # Acquitter aussi les anciennes pages : le badge avertit d’une publication, pas d’une lecture à finir.
    sources_publiees = [str(identifiant) for (identifiant,) in db.session.query(AnalyseLunaison.id).filter(
        AnalyseLunaison.validee_le.isnot(None), AnalyseLunaison.texte_valide.isnot(None),
        AnalyseLunaison.texte_valide != "").all()]
    sources_publiees += sources_horoscopes()
    reponse = render_template("espace_personnel/lunaisons.html",
                           lunaisons=donnees, stockage=True,
                           lunaisons_personnelles=personnelles,
                           **contexte_horoscopes,
                           page=page, suite=len(analyses) > 12)
    if request.method == "GET":
        from utils.nouveautes_espace import marquer_vues
        marquer_vues(utilisateur_connecte().id, "lunaisons", sources_publiees)
    return reponse


def _horoscope(nature, date_utc):
    from utils.horoscopes_lunaisons import stockage_pret as horoscopes_prets
    from utils.lunaison_gratuite import verifier_reference
    try:
        verifier_reference(nature, date_utc)
    except (ValueError, TypeError):
        abort(404)
    if not horoscopes_prets():
        abort(503)
    requete = HoroscopeLunaison.query.filter_by(nature=nature, date_utc=date_utc).filter(
        HoroscopeLunaison.publie_le.isnot(None), HoroscopeLunaison.textes_publies.isnot(None))
    if request.method == "POST":
        requete = requete.with_for_update()
    return requete.first_or_404()


def _rendre_horoscope(horoscope, *, erreur=None):
    from utils.horoscopes_lunaisons import SIGNES, discussion, lire_textes
    from utils.lunaison_gratuite import evenement_verifie
    avant = request.args.get("avant", type=int)
    if "avant" in request.args and (avant is None or avant < 1):
        abort(400)
    fil = discussion(horoscope, utilisateur_connecte(), avant=avant)
    nonce = request.form.get("nonce", "")
    if erreur and re.fullmatch(r"[a-f0-9]{32}", nonce):
        fil["nonce"] = nonce  # Réessayer un envoi incertain ne doit pas le dupliquer.
    return render_template("espace_personnel/horoscope_lunaison.html", horoscope=horoscope,
        signes=SIGNES, textes=lire_textes(horoscope.textes_publies), discussion=fil,
        date_locale=evenement_verifie(horoscope.nature, horoscope.date_utc).astimezone(FUSEAU_EDITION),
        libelle=TYPES_LUNAISONS[horoscope.nature], erreur_reponse=erreur,
        texte_reponse=request.form.get("texte", "") if erreur else "")


@lunaisons_bp.route("/mon-espace/lunaisons/horoscope/<nature>/<date_utc>")
def horoscope(nature, date_utc):
    publication = _horoscope(nature, date_utc)
    reponse = _rendre_horoscope(publication)
    if request.method == "GET":
        from utils.nouveautes_espace import marquer_vue
        marquer_vue(utilisateur_connecte().id, "lunaisons", "horoscope:" + str(publication.id))
    return reponse


@lunaisons_bp.route("/mon-espace/lunaisons/horoscope/<nature>/<date_utc>/reponses", methods=["POST"])
def commenter_horoscope(nature, date_utc):
    horoscope = _horoscope(nature, date_utc)
    from utils.horoscopes_lunaisons import commenter
    try:
        commenter(horoscope, utilisateur_connecte(), request.form)
    except ValueError as exc:
        db.session.rollback()
        return _rendre_horoscope(horoscope, erreur=str(exc)), 400
    except Exception:
        db.session.rollback()
        current_app.logger.warning("[HOROSCOPE] Réponse non confirmée ; texte non journalisé")
        return _rendre_horoscope(horoscope, erreur="L’enregistrement n’est pas confirmé. Ton texte est conservé ; tu peux réessayer."), 503
    flash("Ta réponse est publiée sous cette lunaison.", "success")
    return redirect(url_for("lunaisons.horoscope", nature=nature, date_utc=date_utc, _anchor="commentaires"), code=303)


@lunaisons_bp.route("/mon-espace/lunaisons/horoscope/<nature>/<date_utc>/reponses/<int:reponse_id>/retirer", methods=["POST"])
def retirer_commentaire(nature, date_utc, reponse_id):
    horoscope = _horoscope(nature, date_utc)
    utilisateur = utilisateur_connecte()
    reponse = ReponseHoroscopeLunaison.query.filter_by(id=reponse_id, horoscope_id=horoscope.id).first_or_404()
    if reponse.utilisateur_id != utilisateur.id and not utilisateur.est_administratrice:
        abort(404)
    if not autoriser_tentative("horoscope_lunaison_moderation", str(utilisateur.id), maximum=20, secondes=60):
        abort(429, description="Attends une minute avant de retirer une autre réponse.")
    reponse.retire = True
    reponse.date_retrait = utcnow()
    reponse.retire_par = utilisateur.id
    db.session.commit()
    return redirect(url_for("lunaisons.horoscope", nature=nature, date_utc=date_utc, _anchor="commentaires"), code=303)


@lunaisons_bp.route("/mon-espace/lunaisons/horoscopes/administration/<nature>/<date_utc>", methods=["GET", "POST"])
def editer_horoscope(nature, date_utc):
    if not administratrice_connectee():
        abort(404)
    from utils.horoscopes_lunaisons import SIGNES, enregistrer, lire_textes, stockage_pret as horoscopes_prets
    from utils.lunaison_gratuite import evenement_verifie
    try:
        instant = evenement_verifie(nature, date_utc)
    except (ValueError, TypeError):
        abort(404)
    pret = horoscopes_prets()
    horoscope = HoroscopeLunaison.query.filter_by(nature=nature, date_utc=date_utc).first() if pret else None
    textes = lire_textes(horoscope.textes if horoscope else None)
    erreur, statut = None, 200
    if request.method == "POST":
        textes = {e["cle"]: request.form.get(e["cle"], "") for e in SIGNES}
        if not pret:
            erreur, statut = "Le stockage des horoscopes doit être initialisé avant l’enregistrement.", 503
        else:
            try:
                enregistrer(horoscope, utilisateur_connecte(), nature, date_utc, request.form)
            except (ValueError, IntegrityError) as exc:
                db.session.rollback()
                erreur = str(exc) if isinstance(exc, ValueError) else "Une autre version existe. Copie tes textes avant de recharger."
                statut = 409
            else:
                flash({"brouillon": "Brouillon enregistré. Les membres voient toujours la dernière version publiée.",
                       "publier": "Les douze lectures sont publiées pour tous les membres connectés. Les commentaires sont ouverts.",
                       "retirer": "Publication retirée. Le brouillon et les commentaires sont conservés."}[request.form["action"]], "success")
                return redirect(url_for("lunaisons.editer_horoscope", nature=nature, date_utc=date_utc), code=303)
    return render_template("espace_personnel/editer_horoscope_lunaison.html", horoscope=horoscope,
        signes=SIGNES, textes=textes, nature=nature, date_utc=date_utc, stockage=pret,
        date_locale=instant.astimezone(FUSEAU_EDITION), libelle=TYPES_LUNAISONS[nature],
        erreur=erreur, revision=request.form.get("revision") if erreur else (horoscope.revision if horoscope else 0)), statut


@lunaisons_bp.route("/mon-espace/lunaisons/mon-theme/<nature>/<date_utc>")
def personnelle(nature, date_utc):
    """Repère gratuit, réservé au profil du membre connecté ; aucun rapport ni envoi."""
    from utils.lunaison_gratuite import evenement_verifie, lecture_pour_profil
    try:
        instant = evenement_verifie(nature, date_utc)
    except (ValueError, TypeError):
        abort(404)
    profil = ProfilAstral.query.filter_by(utilisateur_id=utilisateur_connecte().id).first()
    try:
        lecture = lecture_pour_profil(profil, nature, instant)
    except Exception:
        current_app.logger.exception("Lecture gratuite de lunaison indisponible")
        abort(503)
    collective = None
    try:
        verifier_table_analyses()
    except ValueError:
        pass
    else:
        collective = AnalyseLunaison.query.filter_by(type_lunaison=nature, date_utc=date_utc).filter(
            AnalyseLunaison.validee_le.isnot(None), AnalyseLunaison.texte_valide.isnot(None),
            AnalyseLunaison.texte_valide != "").first()
    return render_template("espace_personnel/lunaison_personnelle.html",
                           lunaison_personnelle=lecture, analyse_collective=collective)


@lunaisons_bp.route("/mon-espace/lunaisons/<nature>/<date_utc>")
def fiche(nature, date_utc):
    if nature not in TYPES_LUNAISONS or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_utc):
        abort(404)
    try:
        verifier_table_analyses()
    except ValueError:
        abort(503)
    analyse = AnalyseLunaison.query.filter_by(type_lunaison=nature, date_utc=date_utc).filter(
        AnalyseLunaison.validee_le.isnot(None), AnalyseLunaison.texte_valide.isnot(None),
        AnalyseLunaison.texte_valide != "").first_or_404()
    from utils.lunaison_gratuite import lecture_pour_profil
    profil = ProfilAstral.query.filter_by(utilisateur_id=utilisateur_connecte().id).first()
    try:
        personnelle = lecture_pour_profil(profil, nature, utc(analyse.instant_utc))
    except Exception:
        current_app.logger.exception("Repère natal de lunaison indisponible")
        personnelle = {"statut": "indisponible"}
    reponse = render_template("espace_personnel/lunaison.html", **_donnees(analyse),
                             lunaison_personnelle=personnelle)
    from utils.nouveautes_espace import marquer_vue
    marquer_vue(utilisateur_connecte().id, "lunaisons", str(analyse.id))
    return reponse
