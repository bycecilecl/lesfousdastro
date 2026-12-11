"""Réponses directement sous un mot publié, accessibles aux abonnés actifs."""
import re
from uuid import uuid4

from flask import Blueprint, abort, current_app, flash, jsonify, redirect, render_template, request, url_for

from extensions import db
from models.espace_personnel import MotAccueil, ReponseMotAccueil
from utils.auth_espace import utilisateur_connecte, verifier_csrf_espace
from utils.contenus_communaute import stockage_pret as table_prete
from utils.reponses_mot_accueil import autorise, contexte, publier, retirer_reponse, stockage_pret

reponses_mot_bp = Blueprint("reponses_mot", __name__, url_prefix="/mon-espace/mots-de-cecile")


def _json():
    return request.accept_mimetypes.best == "application/json"


@reponses_mot_bp.before_request
def proteger():
    utilisateur = utilisateur_connecte()
    if utilisateur is None:
        if _json():
            return jsonify(ok=False, erreur="Reconnecte-toi pour retrouver les réponses."), 401
        return redirect(url_for("espace_personnel.connexion", suivant=request.full_path))
    lecture_mot = request.endpoint == "reponses_mot.lire_mot" and request.method in {"GET", "HEAD"}
    if not lecture_mot and not autorise(utilisateur):
        if _json():
            return jsonify(ok=False, erreur="Ces échanges sont réservés aux abonnés actifs."), 403
        abort(403, "Ces échanges sont réservés aux abonnés actifs.")
    if request.method == "POST":
        if request.content_length is not None and request.content_length > 65536:
            abort(413, "Ta réponse est trop longue.")
        verifier_csrf_espace()


@reponses_mot_bp.after_request
def prive(reponse):
    reponse.headers["Cache-Control"] = "private, no-store"
    reponse.headers["X-Robots-Tag"] = "noindex, nofollow"
    reponse.headers["X-Content-Type-Options"] = "nosniff"
    reponse.headers["Referrer-Policy"] = "same-origin"
    return reponse


def _mot(mot_id):
    if not table_prete(MotAccueil):
        abort(503)
    requete = MotAccueil.query.filter_by(id=str(mot_id))
    if not utilisateur_connecte().est_administratrice:
        requete = requete.filter_by(publie=True)
    return requete.first_or_404()


def _rendre(mot, *, erreur=None, nouveau_nonce=False, avant=None):
    discussion = contexte(mot, utilisateur_connecte(), limite=20, avant=avant)
    nonce = request.form.get("nonce", "")
    if erreur and not nouveau_nonce and re.fullmatch(r"[a-f0-9]{32}", nonce):
        discussion["nonce"] = nonce
    return render_template("espace_personnel/mot_cecile.html", mot_accueil=mot,
        discussion_mot=discussion, erreur_reponse=erreur,
        texte_reponse=request.form.get("texte", "") if erreur else "")


def _erreur(mot, message, statut=400, *, nouveau_nonce=False):
    if _json():
        data = {"ok": False, "erreur": message}
        if nouveau_nonce:
            data["nonce"] = uuid4().hex
        return jsonify(data), statut
    return _rendre(mot, erreur=message, nouveau_nonce=nouveau_nonce), statut


@reponses_mot_bp.route("/<uuid:mot_id>")
def lire_mot(mot_id):
    avant = request.args.get("avant", type=int)
    if "avant" in request.args and (avant is None or avant < 1):
        abort(400)
    return _rendre(_mot(mot_id), avant=avant)


@reponses_mot_bp.route("/<uuid:mot_id>/reponses", methods=["GET", "POST"])
def reponses(mot_id):
    mot = _mot(mot_id)
    utilisateur = utilisateur_connecte()
    if not stockage_pret():
        return _erreur(mot, "Les réponses sont en cours de préparation.", 503)
    vue = request.values.get("vue")
    limite = 20 if vue == "mot" else 3
    if request.method == "POST":
        try:
            publier(mot, utilisateur, request.form)
        except ValueError as exc:
            db.session.rollback()
            return _erreur(mot, str(exc), nouveau_nonce=True)
        except Exception:
            db.session.rollback()
            current_app.logger.warning("[REPONSE MOT] Enregistrement interrompu ; texte non journalisé")
            return _erreur(mot, "L’enregistrement n’est pas confirmé. Ton texte est conservé ; tu peux réessayer.", 503)
        if not _json():
            flash("Ta réponse est publiée sous le mot de Cécile.", "success")
            return redirect(url_for("reponses_mot.lire_mot", mot_id=mot.id, _anchor="reponses-mot-"+mot.id), code=303)
    avant = None
    if request.method == "GET" and "avant" in request.args:
        avant = request.args.get("avant", type=int)
        if avant is None or avant < 1:
            return _erreur(mot, "La page des réponses n’est pas valide.")
    if _json():
        return jsonify(ok=True, discussion=contexte(mot, utilisateur, avant=avant, limite=limite))
    return redirect(url_for("reponses_mot.lire_mot", mot_id=mot.id, _anchor="reponses-mot-"+mot.id))


@reponses_mot_bp.route("/<uuid:mot_id>/reponses/<int:reponse_id>/retirer", methods=["POST"])
def retirer(mot_id, reponse_id):
    mot = _mot(mot_id)
    utilisateur = utilisateur_connecte()
    if not stockage_pret():
        abort(503)
    reponse = ReponseMotAccueil.query.filter_by(id=reponse_id, mot_id=mot.id).first_or_404()
    if reponse.utilisateur_id != utilisateur.id and not utilisateur.est_administratrice:
        abort(404)
    try:
        retirer_reponse(reponse, utilisateur)
    except ValueError as exc:
        db.session.rollback()
        return _erreur(mot, str(exc))
    except Exception:
        db.session.rollback()
        current_app.logger.warning("[REPONSE MOT] Retrait interrompu")
        return _erreur(mot, "La réponse n’a pas pu être retirée.", 503)
    if _json():
        return jsonify(ok=True, discussion=contexte(mot, utilisateur, limite=20 if request.form.get("vue") == "mot" else 3))
    return redirect(url_for("reponses_mot.lire_mot", mot_id=mot.id, _anchor="reponses-mot-"+mot.id), code=303)
