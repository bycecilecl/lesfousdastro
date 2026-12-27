"""Consultation seule, sur le thème du compte connecté ; aucun enregistrement ni IA."""
from flask import Blueprint, current_app, jsonify, request

from models.espace_personnel import ProfilAstral
from utils.auth_espace import administratrice_connectee, utilisateur_connecte
from utils.acces_abonnement import droits_pour_compte
from utils.journal_transits import preparer_transits_journal

journal_transits_bp = Blueprint("journal_transits", __name__, url_prefix="/mon-espace/journal")


@journal_transits_bp.after_request
def prive(reponse):
    reponse.headers["Cache-Control"] = "private, no-store"
    reponse.headers["X-Robots-Tag"] = "noindex, nofollow"
    reponse.headers["X-Content-Type-Options"] = "nosniff"
    reponse.headers["Referrer-Policy"] = "same-origin"
    return reponse


@journal_transits_bp.route("/transits", methods=["GET"])
def lire():
    compte = utilisateur_connecte()
    if compte is None:
        return jsonify(ok=False, erreur="Reconnecte-toi à ton espace pour voir tes transits."), 401
    if not (administratrice_connectee() or droits_pour_compte(compte.id).get("transits_personnalises")):
        return jsonify(ok=False, erreur="Les transits personnels font partie d’Accompagnement Astral."), 403
    profil = ProfilAstral.query.filter_by(utilisateur_id=compte.id).first()
    try:
        donnees = preparer_transits_journal(profil, request.args.get("date"), request.args.get("heure", "12:00"))
    except ValueError as exc:
        return jsonify(ok=False, erreur=str(exc)), 400
    except Exception:
        current_app.logger.warning("[JOURNAL] Lecture des transits indisponible ; aucune note modifiée.")
        return jsonify(ok=False, erreur="Les transits ne sont pas disponibles pour le moment. Ton journal reste accessible."), 503
    return jsonify(ok=True, **donnees)
