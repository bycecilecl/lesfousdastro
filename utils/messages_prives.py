"""Échanges Cécile/membre : texte seul, sans IA, pièce jointe ni e-mail."""
import re
from uuid import uuid4

from flask import g
from sqlalchemy import case, func, inspect, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import aliased

from extensions import db
from models.espace_personnel import ConversationPrivee, MessagePrive, UtilisateurEspace, utcnow
from utils.auth_espace import autoriser_tentative


def stockage_pret():
    if not hasattr(g, "messages_prives_prets"):
        schema = inspect(db.session.get_bind(mapper=ConversationPrivee))
        g.messages_prives_prets = all(schema.has_table(m.__tablename__) for m in (ConversationPrivee, MessagePrive))
    return g.messages_prives_prets


def administratrice_contact():
    """Le destinataire des premiers messages est choisi uniquement côté serveur."""
    return UtilisateurEspace.query.filter_by(actif=1, est_administratrice=True).one_or_none()


def _perimetre(utilisateur):
    return (ConversationPrivee.administratrice_id == utilisateur.id if utilisateur.est_administratrice
            else ConversationPrivee.membre_id == utilisateur.id)


def _curseur(utilisateur):
    return (ConversationPrivee.dernier_lu_admin_id if utilisateur.est_administratrice
            else ConversationPrivee.dernier_lu_membre_id)


def conversation_autorisee(utilisateur, identifiant):
    return ConversationPrivee.query.filter(ConversationPrivee.id == str(identifiant), _perimetre(utilisateur)).first_or_404()


def nombre_non_lus(utilisateur):
    if utilisateur is None:
        return 0
    nombre = 0
    if stockage_pret():
        nombre = db.session.query(func.count(MessagePrive.id)).join(
            ConversationPrivee, ConversationPrivee.id == MessagePrive.conversation_id
        ).filter(_perimetre(utilisateur), MessagePrive.auteur_id != utilisateur.id,
                 MessagePrive.id > _curseur(utilisateur)).scalar() or 0
    from utils.messages_entre_membres import nombre_non_lus as non_lus_membres
    return nombre + non_lus_membres(utilisateur)


def lister_conversations(utilisateur, page):
    """Une seule requête pour les aperçus et compteurs, sans charger tout l'historique."""
    requete = ConversationPrivee.query.filter(_perimetre(utilisateur))
    nombre = requete.count()
    pages = max(1, (nombre + 29) // 30)
    page = min(pages, max(1, page))
    statistiques = db.session.query(
        MessagePrive.conversation_id.label("conversation_id"),
        func.max(MessagePrive.id).label("dernier_id"),
        func.sum(case(((MessagePrive.auteur_id != utilisateur.id) &
                       (MessagePrive.id > _curseur(utilisateur)), 1), else_=0)).label("non_lus"),
    ).select_from(MessagePrive).join(ConversationPrivee, ConversationPrivee.id == MessagePrive.conversation_id).filter(
        _perimetre(utilisateur)).group_by(MessagePrive.conversation_id).subquery()
    dernier = aliased(MessagePrive)
    lignes = db.session.query(ConversationPrivee, UtilisateurEspace, dernier, statistiques.c.non_lus).select_from(
        ConversationPrivee).outerjoin(UtilisateurEspace, UtilisateurEspace.id == ConversationPrivee.membre_id).join(
        statistiques, statistiques.c.conversation_id == ConversationPrivee.id).join(
        dernier, dernier.id == statistiques.c.dernier_id).filter(_perimetre(utilisateur)).order_by(
        statistiques.c.dernier_id.desc()).offset((page - 1) * 30).limit(30).all()
    return lignes, page, pages


def lire_messages(conversation, avant=None):
    # Des lignes de valeurs restent disponibles après le commit du curseur de
    # lecture, sans recharger un par un les messages dans le rendu HTML.
    requete = db.session.query(MessagePrive.id, MessagePrive.auteur_id,
        MessagePrive.texte, MessagePrive.date_creation).filter(MessagePrive.conversation_id == conversation.id)
    if avant is not None:
        requete = requete.filter(MessagePrive.id < avant)
    lignes = requete.order_by(MessagePrive.id.desc()).limit(51).all()
    return list(reversed(lignes[:50])), len(lignes) > 50


def marquer_lus(utilisateur, conversation, messages):
    borne = max((m.id for m in messages if m.auteur_id != utilisateur.id), default=0)
    colonne = _curseur(utilisateur)
    if borne <= getattr(conversation, colonne.key):
        return
    # Une ouverture simultanée d'une page ancienne ne fait jamais reculer la lecture.
    db.session.execute(update(ConversationPrivee).where(
        ConversationPrivee.id == conversation.id, _perimetre(utilisateur)
    ).values({colonne.key: case((colonne < borne, borne), else_=colonne)}))
    db.session.commit()


def _envoi_existant(utilisateur, nonce, membre_id):
    return MessagePrive.query.join(ConversationPrivee, ConversationPrivee.id == MessagePrive.conversation_id).filter(
        MessagePrive.auteur_id == utilisateur.id, MessagePrive.nonce == nonce,
        ConversationPrivee.membre_id == membre_id, _perimetre(utilisateur)).first()


def _verifier_doublon(message, texte):
    if message.texte != texte:
        raise ValueError("Ce formulaire a déjà servi pour un autre message. Ton nouveau texte est conservé : tu peux l’envoyer à nouveau.")
    return message.conversation_id


def envoyer(utilisateur, membre, texte, nonce, *, conversation=None):
    """Le destinataire vient de la route autorisée, jamais d'un champ du formulaire."""
    texte = texte.strip()
    if not 1 <= len(texte) <= 5000 or "\x00" in texte:
        raise ValueError("Écris un message de 1 à 5 000 caractères.")
    if not re.fullmatch(r"[a-f0-9]{32}", nonce):
        raise ValueError("Recharge la page avant d’envoyer ton message.")
    if membre is None or membre.actif != 1 or membre.est_administratrice:
        raise ValueError("Ce membre ne peut pas recevoir de message pour le moment.")
    if utilisateur is None or utilisateur.actif != 1:
        raise ValueError("Reconnecte-toi à ton espace avant d’envoyer un message.")
    if utilisateur.est_administratrice:
        administratrice_id = utilisateur.id
        if conversation is not None and (conversation.administratrice_id != utilisateur.id
                                         or conversation.membre_id != membre.id):
            raise ValueError("Cet échange n’est pas accessible.")
    else:
        if membre.id != utilisateur.id or (conversation is not None
                                            and conversation.membre_id != utilisateur.id):
            raise ValueError("Tu peux uniquement écrire dans ton échange avec Cécile.")
        administratrice = administratrice_contact()
        if administratrice is None:
            raise ValueError("Cécile ne peut pas recevoir de message pour le moment. Ton texte est conservé.")
        administratrice_id = administratrice.id
        if conversation is not None and conversation.administratrice_id != administratrice_id:
            raise ValueError("Cet échange ne peut pas recevoir de message pour le moment.")
    existant = _envoi_existant(utilisateur, nonce, membre.id)
    if existant:
        return _verifier_doublon(existant, texte)
    if not autoriser_tentative("message_prive", str(utilisateur.id), maximum=60 if utilisateur.est_administratrice else 30, secondes=3600):
        raise ValueError("Tu as envoyé beaucoup de messages récemment. Garde ton texte et réessaie un peu plus tard.")
    maintenant = utcnow()
    try:
        if conversation is None:
            # L'unicité sur le membre protège aussi la création depuis deux onglets.
            dialecte = db.session.get_bind(mapper=ConversationPrivee).dialect.name
            if dialecte == "postgresql":
                from sqlalchemy.dialects.postgresql import insert
            elif dialecte == "sqlite":
                from sqlalchemy.dialects.sqlite import insert
            else:
                raise ValueError("La messagerie est momentanément indisponible.")
            db.session.execute(insert(ConversationPrivee).values(
                id=str(uuid4()), membre_id=membre.id, administratrice_id=administratrice_id,
                dernier_lu_membre_id=0, dernier_lu_admin_id=0,
                date_creation=maintenant, date_dernier_message=maintenant,
            ).on_conflict_do_nothing(index_elements=("membre_id",)))
            conversation = ConversationPrivee.query.filter_by(membre_id=membre.id, administratrice_id=administratrice_id).first()
            if conversation is None:
                raise ValueError("Cet échange n’est pas accessible.")
        # Sérialise les envois du fil AVANT l'allocation de l'identifiant du message.
        # Un message qui termine plus tard ne peut ainsi passer sous un curseur lu.
        resultat = db.session.execute(update(ConversationPrivee).where(
            ConversationPrivee.id == conversation.id, _perimetre(utilisateur)
        ).values(date_dernier_message=maintenant))
        if resultat.rowcount != 1:
            raise ValueError("Cet échange n’est pas accessible.")
        message = MessagePrive(conversation_id=conversation.id, auteur_id=utilisateur.id,
                               texte=texte, nonce=nonce, date_creation=maintenant)
        db.session.add(message)
        identifiant = conversation.id
        db.session.commit()
        return identifiant
    except IntegrityError:
        db.session.rollback()
        existant = _envoi_existant(utilisateur, nonce, membre.id)
        if existant:
            return _verifier_doublon(existant, texte)
        raise ValueError("Le message n’a pas pu être enregistré. Ton texte est conservé ci-dessous.") from None
    except Exception:
        db.session.rollback()
        raise
