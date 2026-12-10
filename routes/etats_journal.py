"""État du jour : consultation et modifications explicites du seul compte connecté."""
from flask import Blueprint, abort, current_app, flash, jsonify, redirect, render_template, request, url_for

from extensions import db
from models.espace_personnel import EtatJournalQuotidien
from utils.auth_espace import autoriser_tentative, utilisateur_connecte, verifier_csrf_espace
from utils.etats_journal import PAR_NIVEAU, cadre, contexte, effacer, enregistrer, stockage_pret, valider_jour, valider_saisie

etats_journal_bp = Blueprint("etats_journal", __name__, url_prefix="/mon-espace/journal")


def _json():
    return request.accept_mimetypes.best == "application/json"


@etats_journal_bp.before_request
def proteger():
    if utilisateur_connecte() is None:
        if _json():
            return jsonify(ok=False, erreur="Reconnecte-toi à ton espace pour retrouver ton journal."), 401
        return redirect(url_for("espace_personnel.connexion", suivant=request.full_path))
    if request.method == "POST":
        if request.content_length is not None and request.content_length > 16384:
            abort(413, "Ton texte est trop long.")
        verifier_csrf_espace()


@etats_journal_bp.after_request
def prive(reponse):
    reponse.headers["Cache-Control"] = "private, no-store"
    reponse.headers["X-Robots-Tag"] = "noindex, nofollow"
    reponse.headers["X-Content-Type-Options"] = "nosniff"
    reponse.headers["Referrer-Policy"] = "same-origin"
    return reponse


def _erreur(message, statut=400):
    if _json():
        return jsonify(ok=False, erreur=message), statut
    utilisateur = utilisateur_connecte()
    try:
        etat = contexte(utilisateur, request.form.get("date_etat"))
    except ValueError:
        etat = contexte(utilisateur)
    if etat.get("visible"):
        etat["commentaire"] = request.form.get("commentaire", "")[:1000]
        try:
            niveau = int(request.form.get("niveau", ""))
        except ValueError:
            niveau = None
        etat["niveau"] = niveau if niveau in PAR_NIVEAU else None
    return render_template("espace_personnel/etats_journal.html", etat_journal=etat,
        erreur_etat=message, etats=[], page=1, pages=1, nombre=None, libelles_etats=PAR_NIVEAU), statut


@etats_journal_bp.route("/etat-du-jour", methods=["GET", "POST"])
def etat_du_jour():
    utilisateur = utilisateur_connecte()
    if not stockage_pret():
        return _erreur("Le suivi des états est en cours de préparation.", 503)
    if request.method == "GET":
        try:
            etat = contexte(utilisateur, request.args.get("date"))
        except ValueError as exc:
            return _erreur(str(exc))
        if _json():
            return jsonify(ok=True, etat=etat)
        return redirect(url_for("espace_personnel.journal", etat_date=etat["jour"], _anchor="etat-du-jour"))
    try:
        aujourd_hui, fuseau = cadre(utilisateur)
        jour = valider_jour(request.form.get("date_etat"), aujourd_hui)
        niveau, commentaire = valider_saisie(request.form)
        if not autoriser_tentative("etat_journal", str(utilisateur.id), maximum=60, secondes=3600):
            return _erreur("Tu as fait beaucoup de modifications. Réessaie un peu plus tard.", 429)
        enregistrer(utilisateur, jour, fuseau, niveau, commentaire,
                    modifier_commentaire="commentaire" in request.form)
    except ValueError as exc:
        return _erreur(str(exc))
    except Exception:
        db.session.rollback()
        current_app.logger.warning("[ETAT JOURNAL] Enregistrement interrompu ; contenu non journalisé")
        return _erreur("L’enregistrement n’a pas abouti. Tes choix restent affichés, tu peux réessayer.", 503)
    if _json():
        return jsonify(ok=True, etat=contexte(utilisateur, jour.isoformat()))
    flash("Ton état du jour est enregistré.", "success")
    return redirect(url_for("espace_personnel.journal", etat_date=jour.isoformat(), _anchor="etat-du-jour"), code=303)


@etats_journal_bp.route("/etat-du-jour/effacer", methods=["POST"])
def effacer_etat():
    utilisateur = utilisateur_connecte()
    if not stockage_pret():
        return _erreur("Le suivi des états est en cours de préparation.", 503)
    try:
        aujourd_hui, _ = cadre(utilisateur)
        jour = valider_jour(request.form.get("date_etat"), aujourd_hui)
        if not autoriser_tentative("etat_journal", str(utilisateur.id), maximum=60, secondes=3600):
            return _erreur("Tu as fait beaucoup de modifications. Réessaie un peu plus tard.", 429)
        effacer(utilisateur, jour)
    except ValueError as exc:
        return _erreur(str(exc))
    except Exception:
        db.session.rollback()
        current_app.logger.warning("[ETAT JOURNAL] Effacement interrompu")
        return _erreur("L’état n’a pas pu être effacé. Tu peux réessayer.", 503)
    if _json():
        return jsonify(ok=True, etat=contexte(utilisateur, jour.isoformat()))
    flash("Cet état a été effacé. Tes notes sont conservées.", "success")
    return redirect(url_for("espace_personnel.journal", etat_date=jour.isoformat(), _anchor="etat-du-jour"), code=303)


@etats_journal_bp.route("/etats")
def historique():
    utilisateur = utilisateur_connecte()
    try:
        etat = contexte(utilisateur, request.args.get("etat_date"))
    except ValueError as exc:
        abort(400, description=str(exc))
    lignes, nombre, page, pages = [], 0, 1, 1
    if etat.get("visible"):
        requete = EtatJournalQuotidien.query.filter_by(utilisateur_id=utilisateur.id)
        nombre = requete.count()
        pages = max(1, (nombre + 29) // 30)
        page = min(pages, max(1, request.args.get("page", 1, type=int) or 1))
        lignes = requete.order_by(EtatJournalQuotidien.date_locale.desc()).offset((page - 1) * 30).limit(30).all()
    return render_template("espace_personnel/etats_journal.html", etat_journal=etat,
        etats=lignes, page=page, pages=pages, nombre=nombre, libelles_etats=PAR_NIVEAU)
