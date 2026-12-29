from utils.auth_espace import administratrice_connectee
"""Édition locale des lectures collectives, sans génération ni envoi."""
from datetime import datetime
import os
from urllib.parse import urlsplit

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from sqlalchemy.exc import IntegrityError

from extensions import db
from models.espace_personnel import AnalyseLunaison, ReglageRappelsLunaisons, RappelRedactionLunaison, utcnow
from utils.analyses_lunaisons import (
    FUSEAU_EDITION, lunaisons_a_preparer, retrouver_lunaison, verifier_table_analyses,
)
from utils.auth_espace import jeton_csrf_espace, utilisateur_connecte, verifier_csrf_espace
from utils.cartes_lunaisons import cartes_de_la_fiche, enregistrer_carte, preparer_import, stockage_pret


admin_lunaisons_bp = Blueprint("admin_lunaisons", __name__, url_prefix="/admin/lunaisons")


def acces_administration_locale():
    return administratrice_connectee()


@admin_lunaisons_bp.app_context_processor
def contexte_admin_lunaisons():
    return {"administration_lunaisons_locale": acces_administration_locale()}


@admin_lunaisons_bp.before_request
def proteger_administration():
    if not acces_administration_locale():
        abort(404)
    if request.method == "POST":
        verifier_csrf_espace()


@admin_lunaisons_bp.after_request
def proteger_reponse(reponse):
    reponse.headers["Cache-Control"] = "private, no-store"
    reponse.headers["X-Robots-Tag"] = "noindex, nofollow"
    reponse.headers["X-Frame-Options"] = "DENY"
    reponse.headers["Content-Security-Policy"] = "frame-ancestors 'none'; form-action 'self'; base-uri 'self'"
    return reponse


@admin_lunaisons_bp.route("")
@admin_lunaisons_bp.route("/")
def index():
    mois = request.args.get("mois", datetime.now(FUSEAU_EDITION).strftime("%Y-%m"))
    try:
        duree = int(request.args.get("duree", "6"))
        groupes = lunaisons_a_preparer(mois, duree)
        calendrier = [fiche for groupe in groupes for fiche in groupe["lunaisons"]]
    except ValueError as erreur:
        abort(400, str(erreur))
    erreur_schema = None
    analyses = {}
    try:
        verifier_table_analyses()
        dates = [l["date_utc"] for l in calendrier]
        analyses = {(a.type_lunaison, a.date_utc): a for a in AnalyseLunaison.query.filter(AnalyseLunaison.date_utc.in_(dates)).all()}
    except ValueError as erreur:
        erreur_schema = str(erreur)
    for fiche in calendrier:
        fiche["analyse"] = analyses.get((fiche["type"], fiche["date_utc"]))
    debut = datetime.strptime(mois, "%Y-%m")
    index_mois = debut.year * 12 + debut.month - 1
    def mois_voisin(decalage):
        annee, mois_zero = divmod(index_mois + decalage, 12)
        return f"{annee:04d}-{mois_zero+1:02d}" if 1900 <= annee <= 2200 else None
    from utils.rappels_lunaisons import stockage_pret
    rappels_prets = stockage_pret()
    reglage = db.session.get(ReglageRappelsLunaisons, 1) if rappels_prets else None
    rappels = RappelRedactionLunaison.query.order_by(RappelRedactionLunaison.date_tentative.desc()).limit(6).all() if rappels_prets else []
    return render_template("admin/lunaisons.html", calendrier=calendrier, groupes=groupes,
                           rappels_prets=rappels_prets, reglage_rappels=reglage, rappels=rappels,
                           peut_regler_rappels=administratrice_connectee(), compte_rappels=utilisateur_connecte(),
                           mois=mois, duree=duree, precedent=mois_voisin(-1), suivant=mois_voisin(1),
                           erreur_schema=erreur_schema), (503 if erreur_schema else 200)


@admin_lunaisons_bp.route("/rappels", methods=["POST"])
def regler_rappels():
    if not administratrice_connectee():
        abort(404)
    from utils.alertes_email_admin import OPTIONS_ALERTES
    from utils.rappels_lunaisons import stockage_pret
    if not stockage_pret():
        abort(503)
    compte = utilisateur_connecte()
    if not compte.email:
        abort(400, "Ton compte doit posséder une adresse e-mail.")
    reglage = db.session.get(ReglageRappelsLunaisons, 1)
    if reglage is None:
        reglage = ReglageRappelsLunaisons(id=1, utilisateur_id=compte.id)
        db.session.add(reglage)
    maintenant = utcnow()
    for champ in OPTIONS_ALERTES.values():
        depuis = getattr(reglage, champ) if reglage.utilisateur_id == compte.id else None
        setattr(reglage, champ, (depuis or maintenant) if request.form.get(champ) == "oui" else None)
    reglage.utilisateur_id, reglage.actif = compte.id, request.form.get("actif") == "oui"
    reglage.date_modification = maintenant
    db.session.commit()
    flash("Tes préférences de rappel et d’alerte par e-mail sont enregistrées.", "success")
    return redirect(url_for("admin_lunaisons.index") + "#rappels")


@admin_lunaisons_bp.route("/<nature>/<date_utc>", methods=["GET", "POST"])
def editer(nature, date_utc):
    try:
        fiche = retrouver_lunaison(nature, date_utc)
    except ValueError as erreur:
        abort(404, str(erreur))
    try:
        verifier_table_analyses()
    except ValueError as erreur:
        return render_template("admin/lunaisons.html", calendrier=[],
                               mois=fiche["date_locale"].strftime("%Y-%m"), erreur_schema=str(erreur)), 503
    analyse = AnalyseLunaison.query.filter_by(type_lunaison=nature, date_utc=date_utc).first()
    formulaire = {"titre": analyse.titre if analyse else "", "texte": analyse.texte if analyse else ""}
    erreur = None
    code = 200
    if request.method == "POST":
        formulaire = {cle: request.form.get(cle, "").strip() for cle in ("titre", "texte")}
        action = request.form.get("action")
        try:
            try:
                revision = int(request.form.get("revision", ""))
            except ValueError as exc:
                raise ValueError("La version du formulaire est absente. Copie ton texte, puis recharge la fiche.") from exc
            if revision != (analyse.revision if analyse else 0):
                raise RuntimeError("La fiche a changé dans un autre onglet. Ton texte est conservé ci-dessous : copie-le avant de recharger la dernière version.")
            if action not in {"enregistrer", "valider", "retirer"}:
                raise ValueError("Choisis une action disponible.")
            if action == "retirer" and (analyse is None or analyse.validee_le is None):
                raise ValueError("Cette fiche n'a pas de version validée à retirer.")
            if len(formulaire["titre"]) > 200:
                raise ValueError("Le titre doit tenir en 200 caractères.")
            if action == "valider" and not formulaire["texte"]:
                raise ValueError("Ajoute ton analyse avant de la valider pour les mails.")
            nouvel_import = preparer_import(request.files.get("carte_lunaison"))
            retirer_carte = request.form.get("retirer_carte") == "oui"
            if nouvel_import and retirer_carte:
                raise ValueError("Choisis une nouvelle carte ou le retrait de la carte actuelle, pas les deux.")
            maintenant = utcnow()
            valeurs = {**formulaire, "revision": revision + 1, "date_modification": maintenant}
            if action == "valider":
                valeurs.update(titre_valide=formulaire["titre"], texte_valide=formulaire["texte"],
                               validee_le=maintenant, revision_validee=(analyse.revision_validee if analyse else 0) + 1)
            elif action == "retirer":
                valeurs.update(titre_valide=None, texte_valide=None, validee_le=None)
            if analyse is None:
                db.session.add(AnalyseLunaison(type_lunaison=nature, date_utc=date_utc,
                                               instant_utc=fiche["instant"], **valeurs))
            else:
                nombre = AnalyseLunaison.query.filter_by(id=analyse.id, revision=revision).update(valeurs, synchronize_session=False)
                if nombre != 1:
                    raise RuntimeError("La fiche a changé pendant l'enregistrement. Ton texte est conservé ci-dessous : copie-le avant de recharger.")
            db.session.flush()
            enregistrer_carte(nature, date_utc, action, nouvel_import=nouvel_import, retirer=retirer_carte)
            db.session.commit()
        except (ValueError, RuntimeError, IntegrityError) as exc:
            db.session.rollback()
            erreur = str(exc) if not isinstance(exc, IntegrityError) else "Une autre fiche vient d'être enregistrée pour cette lunaison. Copie ton texte avant de recharger."
            code = 409 if isinstance(exc, (RuntimeError, IntegrityError)) else 400
        else:
            messages = {
                "enregistrer": "Brouillon et éventuelle carte enregistrés. La version validée reste celle des mails et de l’espace.",
                "valider": "Analyse et éventuelle carte validées pour les prochains mails et l’espace. Aucun mail généré ou envoyé.",
                "retirer": "Validation retirée. Ton texte et ta carte restent en brouillon. Les mails déjà envoyés sont conservés.",
            }
            flash(messages[action], "success")
            return redirect(url_for("admin_lunaisons.editer", nature=nature, date_utc=date_utc))
    carte_brouillon, carte_validee = cartes_de_la_fiche(nature, date_utc)
    return render_template("admin/analyse_lunaison.html", fiche=fiche, analyse=analyse,
                           cartes_pretes=stockage_pret(), carte_brouillon=carte_brouillon, carte_validee=carte_validee,
                           formulaire=formulaire, erreur=erreur, conflit=(code == 409),
                           csrf_lunaisons=jeton_csrf_espace()), code
