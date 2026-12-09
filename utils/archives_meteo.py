"""Lecture des météos conservées : aucun calcul, appel IA ou changement en base."""
from flask import abort, url_for
from sqlalchemy import func, inspect, select

from extensions import db
from models.espace_personnel import MeteoJour


def stockage_pret():
    return inspect(db.session.get_bind(mapper=MeteoJour)).has_table(MeteoJour.__tablename__)


def _execute(requete):
    return db.session.execute(requete, bind_arguments={"mapper": MeteoJour})


def _conditions(utilisateur_id):
    return (MeteoJour.utilisateur_id == utilisateur_id,
            MeteoJour.statut == "generee", MeteoJour.texte.isnot(None),
            func.length(func.trim(MeteoJour.texte)) > 0)


def _repere(ligne):
    return {"id": ligne.id, "date": ligne.date_locale.isoformat(),
            "date_libelle": ligne.date_locale.strftime("%d/%m/%Y"),
            "url": url_for("archives_meteo.lire", meteo_id=ligne.id)}


def reperes_du_mois(utilisateur_id, debut, fin):
    if not stockage_pret():
        return {}
    # Seuls les repères sont transmis au calendrier, jamais les prompts ni les textes.
    lignes = _execute(select(MeteoJour.id, MeteoJour.date_locale).where(
        *_conditions(utilisateur_id), MeteoJour.date_locale >= debut,
        MeteoJour.date_locale < fin,
    ).order_by(MeteoJour.date_locale)).all()
    return {ligne.date_locale.isoformat(): _repere(ligne) for ligne in lignes}


def historique(utilisateur_id, page=1):
    if not stockage_pret():
        return [], 0, 1, 1
    nombre = _execute(select(func.count()).select_from(MeteoJour).where(
        *_conditions(utilisateur_id))).scalar_one()
    pages = max(1, (nombre + 29) // 30)
    page = max(1, min(page, pages))
    lignes = _execute(select(MeteoJour.id, MeteoJour.date_locale).where(
        *_conditions(utilisateur_id)).order_by(MeteoJour.date_locale.desc())
        .offset((page - 1) * 30).limit(30)).all()
    return [_repere(ligne) for ligne in lignes], nombre, page, pages


def lire(utilisateur_id, meteo_id):
    if not stockage_pret():
        abort(404)
    # Une projection explicite évite de charger les données techniques de génération.
    ligne = _execute(select(MeteoJour.id, MeteoJour.date_locale, MeteoJour.fuseau,
                            MeteoJour.texte).where(
        *_conditions(utilisateur_id), MeteoJour.id == meteo_id)).one_or_none()
    if ligne is None or not ligne.texte.strip():
        abort(404)
    from utils.presentation_meteo_jour import decouper_meteo
    return {**_repere(ligne), "fuseau": ligne.fuseau, **decouper_meteo(ligne.texte)}
