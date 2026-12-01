"""Relie une note à une météo déjà générée, sans appel IA ni écriture à la lecture."""
from datetime import date
import json

from flask import abort


def reference_meteo(meteo):
    return {"id": meteo.id, "date": meteo.date_locale.isoformat(),
            "date_libelle": meteo.date_locale.strftime("%d/%m/%Y"),
            "fuseau": meteo.fuseau, "texte": meteo.texte}


def meteo_du_membre(meteo_id, utilisateur_id):
    from sqlalchemy import inspect
    from extensions import db
    from models.espace_personnel import MeteoJour
    if not isinstance(meteo_id, str) or not 1 <= len(meteo_id) <= 80:
        abort(404)
    if not inspect(db.session.get_bind(mapper=MeteoJour)).has_table(MeteoJour.__tablename__):
        abort(404)
    meteo = MeteoJour.query.filter_by(id=meteo_id, utilisateur_id=utilisateur_id, statut="generee").first_or_404()
    if not (meteo.texte or "").strip():
        abort(404)
    return reference_meteo(meteo)


def reference_entree(entree):
    """La copie conservée avec la note reste lisible après le changement de jour."""
    if not entree or not entree.transits_actifs:
        return None
    try:
        source = json.loads(entree.transits_actifs).get("meteo_journal")
        if not isinstance(source, dict):
            return None
        jour = date.fromisoformat(source.get("date", ""))
        identifiant, texte = source.get("id"), source.get("texte")
        if (not isinstance(identifiant, str) or not 1 <= len(identifiant) <= 80
                or not isinstance(texte, str) or not texte.strip() or len(texte) > 20000):
            return None
        return {"id": identifiant, "date": jour.isoformat(), "date_libelle": jour.strftime("%d/%m/%Y"),
                "texte": texte, "fuseau": source.get("fuseau")}
    except (ValueError, TypeError, AttributeError):
        return None
