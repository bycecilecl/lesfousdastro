"""Compteurs de contenus non ouverts, propres à chaque membre.

Seuls les identifiants du catalogue Bludit sont gardés brièvement en mémoire.
Le texte et les images privés ne sont jamais chargés par les compteurs.
Une modification d'un contenu déjà vu ne le rend pas à nouveau non lu.
"""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import logging
from threading import Lock
from time import monotonic

from sqlalchemy import String, cast, func, inspect, select
from sqlalchemy.exc import SQLAlchemyError

from extensions import db
from models.espace_personnel import AnalyseLunaison, HoroscopeLunaison, LectureNouveaute


RUBRIQUES = {"lunaisons", "on_decortique"}
_verrou = Lock()
_catalogue = {"cle": None, "jusqua": 0.0, "ids": None}


def stockage_pret():
    return inspect(db.session.get_bind(mapper=LectureNouveaute)).has_table(LectureNouveaute.__tablename__)


def _cle_catalogue():
    from services.articles_abonnes import configuration_articles
    config = configuration_articles()
    return (config[0], sha256(config[1].encode()).hexdigest()) if config else None


def _ids_articles(articles):
    return tuple(sorted({a["id"] for a in articles if isinstance(a, dict) and isinstance(a.get("id"), str)}))


def memoriser_catalogue_articles(articles):
    """Réutilise pour les badges les identifiants déjà lus par la page catalogue."""
    cle = _cle_catalogue()
    if cle:
        with _verrou:
            _catalogue.update(cle=cle, jusqua=monotonic() + 60, ids=_ids_articles(articles))


def _articles_publies():
    from services.articles_abonnes import ArticlesIndisponibles, catalogue_articles
    cle = _cle_catalogue()
    if cle is None:
        return None
    with _verrou:
        maintenant = monotonic()
        if _catalogue["cle"] == cle and maintenant < _catalogue["jusqua"]:
            return _catalogue["ids"]
        try:
            ids = _ids_articles(catalogue_articles(acces=False))
        except ArticlesIndisponibles:
            # Ne pas annoncer zéro nouveauté si la source ne répond pas.
            _catalogue.update(cle=cle, jusqua=maintenant + 15, ids=None)
            return None
        _catalogue.update(cle=cle, jusqua=maintenant + 60, ids=ids)
        return ids


def marquer_vues(utilisateur_id, rubrique, source_ids):
    """Accuse réception des publications après le rendu réussi d'une rubrique."""
    if not utilisateur_id or rubrique not in RUBRIQUES:
        return False
    ids = set(source_ids)
    if any(not isinstance(identifiant, str) or not 1 <= len(identifiant) <= 80 for identifiant in ids):
        return False
    if not ids:
        return True
    try:
        if not stockage_pret():
            return False
        dialecte = db.session.get_bind(mapper=LectureNouveaute).dialect.name
        if dialecte == "postgresql":
            from sqlalchemy.dialects.postgresql import insert
        elif dialecte == "sqlite":
            from sqlalchemy.dialects.sqlite import insert
        else:
            return False
        instant = datetime.now(timezone.utc)
        ids = sorted(ids)
        for debut in range(0, len(ids), 200):
            requete = insert(LectureNouveaute).values([
                {"utilisateur_id": utilisateur_id, "rubrique": rubrique,
                 "source_id": identifiant, "vue_le": instant}
                for identifiant in ids[debut:debut + 200]])
            db.session.execute(requete.on_conflict_do_nothing(
                index_elements=("utilisateur_id", "rubrique", "source_id")),
                bind_arguments={"mapper": LectureNouveaute})
        db.session.commit()
        return True
    except SQLAlchemyError:
        db.session.rollback()
        logging.getLogger(__name__).warning("[NOUVEAUTES] État de consultation indisponible ; lecture conservée.")
        return False


def marquer_vue(utilisateur_id, rubrique, source_id):
    """L'ouverture directe d'une publication acquitte aussi sa nouveauté."""
    return marquer_vues(utilisateur_id, rubrique, [source_id])


def sources_vues(utilisateur_id, rubrique):
    """Identifiants personnels pour repérer les contenus à ouvrir dans une liste."""
    if not utilisateur_id or rubrique not in RUBRIQUES:
        return None
    try:
        if not stockage_pret():
            return None
        return set(db.session.execute(select(LectureNouveaute.source_id).where(
            LectureNouveaute.utilisateur_id == utilisateur_id,
            LectureNouveaute.rubrique == rubrique),
            bind_arguments={"mapper": LectureNouveaute}).scalars())
    except SQLAlchemyError:
        db.session.rollback()
        return None


def compteurs(utilisateur):
    """Ne renvoie que des nombres, sans identifiant ni donnée d'un autre membre."""
    resultat = {"lunaisons": None, "on_decortique": None}
    if not utilisateur or utilisateur.actif != 1 or not stockage_pret():
        return resultat
    schema = inspect(db.session.get_bind(mapper=AnalyseLunaison))
    if schema.has_table(AnalyseLunaison.__tablename__):
        deja_vue = select(LectureNouveaute.source_id).where(
            LectureNouveaute.utilisateur_id == utilisateur.id,
            LectureNouveaute.rubrique == "lunaisons",
            LectureNouveaute.source_id == cast(AnalyseLunaison.id, String),
        ).exists()
        requete = select(func.count(AnalyseLunaison.id)).where(
            AnalyseLunaison.validee_le.isnot(None), AnalyseLunaison.texte_valide.isnot(None),
            AnalyseLunaison.texte_valide != "", ~deja_vue)
        resultat["lunaisons"] = db.session.execute(requete,
            bind_arguments={"mapper": AnalyseLunaison}).scalar_one()
    if schema.has_table(HoroscopeLunaison.__tablename__):
        deja_vu = select(LectureNouveaute.source_id).where(
            LectureNouveaute.utilisateur_id == utilisateur.id,
            LectureNouveaute.rubrique == "lunaisons",
            LectureNouveaute.source_id == "horoscope:" + cast(HoroscopeLunaison.id, String),
        ).exists()
        requete = select(func.count(HoroscopeLunaison.id)).where(
            HoroscopeLunaison.publie_le.isnot(None), HoroscopeLunaison.textes_publies.isnot(None), ~deja_vu)
        nombre = db.session.execute(requete, bind_arguments={"mapper": HoroscopeLunaison}).scalar_one()
        resultat["lunaisons"] = (resultat["lunaisons"] or 0) + nombre
    from services.articles_abonnes import acces_articles_abonnes
    if not acces_articles_abonnes(utilisateur):
        resultat["on_decortique"] = 0
        return resultat
    ids = _articles_publies()
    if ids is not None:
        vues = set(db.session.execute(select(LectureNouveaute.source_id).where(
            LectureNouveaute.utilisateur_id == utilisateur.id,
            LectureNouveaute.rubrique == "on_decortique"),
            bind_arguments={"mapper": LectureNouveaute}).scalars())
        resultat["on_decortique"] = len(set(ids) - vues)
    return resultat
