"""Lecture des compteurs personnels ; aucune génération, aucun envoi."""
from flask import Blueprint, jsonify
from sqlalchemy.exc import SQLAlchemyError

from extensions import db
from utils.auth_espace import utilisateur_connecte


nouveautes_bp = Blueprint("nouveautes", __name__, url_prefix="/mon-espace/nouveautes")


@nouveautes_bp.after_request
def prive(reponse):
    reponse.headers["Cache-Control"] = "private, no-store"
    reponse.headers["Vary"] = "Cookie"
    reponse.headers["X-Robots-Tag"] = "noindex, nofollow"
    reponse.headers["X-Content-Type-Options"] = "nosniff"
    return reponse


@nouveautes_bp.route("/compteurs")
def compteurs():
    utilisateur = utilisateur_connecte()
    if utilisateur is None:
        return jsonify(erreur="connexion_requise"), 401
    from utils.nouveautes_espace import compteurs as compteurs_personnels
    try:
        return jsonify(compteurs_personnels(utilisateur))
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify(lunaisons=None, on_decortique=None), 503
