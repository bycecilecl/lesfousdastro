"""Alerte Cécile après un nouveau message privé ou feedback enregistré."""
from datetime import datetime, timezone
from types import SimpleNamespace

from sqlalchemy import inspect, literal, or_, select
from sqlalchemy.exc import IntegrityError

from extensions import db
from models.espace_personnel import (
    AlerteEmailAdmin, ConversationPrivee, MessagePrive, ReglageRappelsLunaisons, RetourBetaMembre,
)
from utils.analyses_lunaisons import utc
from utils.rappels_lunaisons import compte_administratrice, reglages_prets

OPTIONS_ALERTES = {"message_prive": "messages_prives_depuis", "feedback": "feedbacks_depuis"}


def _alerte_absente(nature, source):
    return ~select(AlerteEmailAdmin.source_id).where(
        AlerteEmailAdmin.nature == nature, AlerteEmailAdmin.source_id == source,
    ).exists()


def _candidats(schema, reglage, administratrice_id):
    lignes = []
    if reglage.messages_prives_depuis and all(schema.has_table(m.__tablename__) for m in (MessagePrive, ConversationPrivee)):
        messages = select(literal("message_prive").label("nature"), MessagePrive.id.label("source_id"),
                          MessagePrive.date_creation, ConversationPrivee.id.label("conversation_id")).select_from(MessagePrive).join(
            ConversationPrivee, MessagePrive.conversation_id == ConversationPrivee.id,
        ).where(
            ConversationPrivee.administratrice_id == administratrice_id,
            MessagePrive.auteur_id == ConversationPrivee.membre_id,
            MessagePrive.date_creation >= reglage.messages_prives_depuis,
            _alerte_absente("message_prive", MessagePrive.id),
        ).order_by(MessagePrive.date_creation, MessagePrive.id).limit(10)
        lignes.extend(db.session.execute(messages, bind_arguments={"mapper": MessagePrive}).mappings())
    if reglage.feedbacks_depuis and schema.has_table(RetourBetaMembre.__tablename__):
        feedbacks = select(literal("feedback").label("nature"), RetourBetaMembre.id.label("source_id"),
                           RetourBetaMembre.date_creation).where(
            RetourBetaMembre.utilisateur_id != administratrice_id,
            RetourBetaMembre.date_creation >= reglage.feedbacks_depuis,
            or_(RetourBetaMembre.page_concernee.is_(None), RetourBetaMembre.page_concernee != "Carte natale · demande"),
            _alerte_absente("feedback", RetourBetaMembre.id),
        ).order_by(RetourBetaMembre.date_creation, RetourBetaMembre.id).limit(10)
        lignes.extend(db.session.execute(feedbacks, bind_arguments={"mapper": RetourBetaMembre}).mappings())
    return sorted(lignes, key=lambda ligne: utc(ligne["date_creation"]))


def _message(ligne):
    if ligne["nature"] == "message_prive":
        objet = "Nouveau message privé dans ton Espace Astral"
        chemin = f"/mon-espace/messages/{ligne['conversation_id']}"
    else:
        objet = "Nouveau feedback dans ton Espace Astral"
        chemin = f"/admin/retours-beta?retour={ligne['source_id']}"
    return SimpleNamespace(
        id=f"alerte-admin-{ligne['nature'].replace('_', '-')}-{ligne['source_id']}",
        objet=objet,
        contenu_texte=f"Bonjour Cécile,\n\n{objet}.\n\nPour le lire : https://lesfousdastro.fr{chemin}\n",
        contenu_html=None,
    )


def passer_alertes(maintenant=None):
    if not reglages_prets():
        return 0
    schema = inspect(db.session.get_bind(mapper=AlerteEmailAdmin))
    if not schema.has_table(AlerteEmailAdmin.__tablename__):
        return 0
    reglage = db.session.get(ReglageRappelsLunaisons, 1, populate_existing=True)
    compte = compte_administratrice(reglage)
    if compte is None:
        return 0
    administratrice_id = compte.id
    candidats = _candidats(schema, reglage, administratrice_id)
    if not candidats:
        return 0
    from utils.transport_mails_evenements import envoyer_evenement, verifier_transport
    verifier_transport()
    maintenant = utc(maintenant or datetime.now(timezone.utc))
    envoyes = 0
    for ligne in candidats:
        alerte = AlerteEmailAdmin(nature=ligne["nature"], source_id=ligne["source_id"],
                                 administratrice_id=administratrice_id, statut="envoi_en_cours", date_tentative=maintenant)
        db.session.add(alerte)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            continue
        reglage = db.session.get(ReglageRappelsLunaisons, 1, populate_existing=True)
        compte = compte_administratrice(reglage)
        depuis = getattr(reglage, OPTIONS_ALERTES[ligne["nature"]], None)
        if not compte or compte.id != administratrice_id or not depuis or utc(ligne["date_creation"]) < utc(depuis):
            alerte.statut = "annule"
            db.session.commit()
            continue
        try:
            alerte.identifiant_transport = envoyer_evenement(_message(ligne), compte.email.strip().lower(),
                                                           notification_administratrice=True)
        except Exception:
            db.session.rollback()
            alerte.statut = "envoi_incertain"
        else:
            alerte.statut, alerte.date_envoi = "envoye", datetime.now(timezone.utc)
            envoyes += 1
        db.session.commit()
    return envoyes
