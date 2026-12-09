"""Dernière visite privée, distincte de l'identification par mot de passe."""
from datetime import timedelta, timezone

from flask import current_app, request, session
from sqlalchemy import or_, update

from extensions import db
from models.espace_personnel import UtilisateurEspace, utcnow
from utils.auth_espace import utilisateur_connecte


def enregistrer_visite_espace(reponse):
    """Une navigation HTML réussie au plus toutes les dix minutes par compte."""
    if (request.method != "GET" or not 200 <= reponse.status_code < 300
            or reponse.mimetype != "text/html" or session.get("connexion_dev_espace")
            or request.blueprint not in {"espace_personnel", "abonnement_client", "communaute", "outils_membres", "lunaisons", "archives_meteo"}):
        return reponse
    # Écarter les sondages, ressources et cadres chargés en arrière-plan.
    if request.headers.get("Sec-Fetch-Mode") not in {None, "navigate"}:
        return reponse
    if request.headers.get("Sec-Fetch-Dest") not in {None, "document"}:
        return reponse
    if request.endpoint and request.endpoint.rsplit(".", 1)[-1] in {
        "connexion", "inscription", "mot_de_passe_oublie", "definir_mot_de_passe", "valider_connexion",
    }:
        return reponse
    try:
        utilisateur = utilisateur_connecte()
        if utilisateur is None:
            return reponse
        maintenant = utcnow()
        borne = maintenant - timedelta(minutes=10)
        precedent = utilisateur.derniere_visite_le
        if precedent and (precedent.replace(tzinfo=timezone.utc) if precedent.tzinfo is None else precedent) >= borne:
            return reponse
        table = UtilisateurEspace.__table__
        # Une transaction indépendante ne valide jamais les changements d'une route.
        moteur = db.session.get_bind(mapper=UtilisateurEspace)
        with moteur.begin() as connexion:
            connexion.execute(update(table).where(
                table.c.id == utilisateur.id, table.c.actif == 1,
                table.c.version_auth == session.get("version_auth_espace"),
                or_(table.c.derniere_visite_le.is_(None), table.c.derniere_visite_le < borne),
            ).values(derniere_visite_le=maintenant))
    except Exception as erreur:
        # Le suivi ne doit jamais empêcher l'accès ni exposer une erreur de connexion.
        current_app.logger.warning("Dernière visite non enregistrée (%s)", type(erreur).__name__)
    return reponse
