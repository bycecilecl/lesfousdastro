"""Archives privées des météos déjà générées. Consultation uniquement."""
from flask import Blueprint, redirect, render_template, request, url_for

from utils.auth_espace import utilisateur_connecte
from utils import archives_meteo

archives_meteo_bp = Blueprint("archives_meteo", __name__, url_prefix="/mon-espace/mes-meteos")


@archives_meteo_bp.before_request
def proteger():
    if utilisateur_connecte() is None:
        return redirect(url_for("espace_personnel.connexion", suivant=request.full_path))
    # Une ancienne météo appartient au membre même après la fin de son abonnement.
    # La génération du jour conserve ses propres règles d'abonnement.


@archives_meteo_bp.after_request
def prive(reponse):
    reponse.headers["Cache-Control"] = "private, no-store"
    reponse.headers["X-Robots-Tag"] = "noindex, nofollow"
    reponse.headers["X-Content-Type-Options"] = "nosniff"
    reponse.headers["Referrer-Policy"] = "same-origin"
    return reponse


@archives_meteo_bp.route("")
def historique():
    utilisateur = utilisateur_connecte()
    lignes, nombre, page, pages = archives_meteo.historique(
        utilisateur.id, request.args.get("page", 1, type=int) or 1)
    return render_template("espace_personnel/meteos.html", meteos=lignes,
                           nombre=nombre, page=page, pages=pages,
                           pret=archives_meteo.stockage_pret())


@archives_meteo_bp.route("/<uuid:meteo_id>")
def lire(meteo_id):
    meteo = archives_meteo.lire(utilisateur_connecte().id, str(meteo_id))
    return render_template("espace_personnel/meteo_archive.html", meteo=meteo)
