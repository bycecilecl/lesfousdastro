"""Messages entre deux abonnés consentants ; indépendants des échanges avec Cécile."""
import re
from uuid import uuid4

from flask import g
from sqlalchemy import case, func, inspect, or_, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import aliased

from extensions import db
from models.espace_personnel import (
    ConversationEntreMembres as Conversation, MessageEntreMembres as Message,
    ProfilCommunaute, ProfilMembrePartage, UtilisateurEspace, utcnow,
)
from utils.auth_espace import autoriser_tentative
from utils.profils_membres import acces, contact_ouvert, pseudo


def stockage_pret():
    if not hasattr(g, "messages_membres_prets"):
        schema = inspect(db.session.get_bind(mapper=Conversation))
        g.messages_membres_prets = all(schema.has_table(m.__tablename__) for m in
            (Conversation, Message, ProfilMembrePartage))
    return g.messages_membres_prets


def perimetre(utilisateur):
    return or_(Conversation.membre_un_id == utilisateur.id, Conversation.membre_deux_id == utilisateur.id)


def curseur(utilisateur):
    return case((Conversation.membre_un_id == utilisateur.id, Conversation.lu_un_id), else_=Conversation.lu_deux_id)


def autorisee(utilisateur, identifiant):
    # Le rôle administrateur ne donne aucun droit sur les fils des autres.
    return Conversation.query.filter(Conversation.id == str(identifiant), perimetre(utilisateur)).first_or_404()


def correspondant(conversation, utilisateur):
    return conversation.membre_deux_id if conversation.membre_un_id == utilisateur.id else conversation.membre_un_id


def nombre_non_lus(utilisateur):
    if not acces(utilisateur) or not stockage_pret():
        return 0
    return db.session.query(func.count(Message.id)).join(Conversation,
        Conversation.id == Message.conversation_id).filter(perimetre(utilisateur),
        Message.auteur_id != utilisateur.id, Message.id > curseur(utilisateur)).scalar() or 0


def lister(utilisateur, page=1):
    if not acces(utilisateur) or not stockage_pret():
        return [], 1, 1
    requete = Conversation.query.filter(perimetre(utilisateur))
    pages = max(1, (requete.count() + 19) // 20)
    page = max(1, min(pages, page))
    statistiques = db.session.query(Message.conversation_id.label("conversation_id"),
        func.max(Message.id).label("dernier_id"),
        func.sum(case(((Message.auteur_id != utilisateur.id) &
            (Message.id > curseur(utilisateur)), 1), else_=0)).label("non_lus")).select_from(Message).join(
        Conversation, Conversation.id == Message.conversation_id).filter(perimetre(utilisateur)).group_by(
        Message.conversation_id).subquery()
    dernier = aliased(Message)
    lignes = db.session.query(Conversation, dernier, statistiques.c.non_lus).select_from(Conversation).join(
        statistiques, statistiques.c.conversation_id == Conversation.id).join(dernier,
        dernier.id == statistiques.c.dernier_id).filter(perimetre(utilisateur)).order_by(
        statistiques.c.dernier_id.desc()).offset((page - 1) * 20).limit(20).all()
    autres = {correspondant(fil, utilisateur) for fil, _, _ in lignes}
    noms = dict(db.session.query(ProfilCommunaute.utilisateur_id, ProfilCommunaute.pseudo).filter(
        ProfilCommunaute.utilisateur_id.in_(autres)).all()) if autres else {}
    return [{"conversation": fil, "pseudo": noms.get(correspondant(fil, utilisateur), "Membre"),
             "non_lus": non_lus or 0, "dernier": message} for fil, message, non_lus in lignes], page, pages



def curseur_valeur(conversation, utilisateur):
    return conversation.lu_un_id if conversation.membre_un_id == utilisateur.id else conversation.lu_deux_id


def lire(conversation, avant=None):
    requete = db.session.query(Message.id, Message.auteur_id, Message.texte, Message.date_creation).filter(
        Message.conversation_id == conversation.id)
    if avant is not None:
        requete = requete.filter(Message.id < avant)
    lignes = requete.order_by(Message.id.desc()).limit(51).all()
    return list(reversed(lignes[:50])), len(lignes) > 50


def marquer_lus(utilisateur, conversation, messages):
    borne = max((m.id for m in messages if m.auteur_id != utilisateur.id), default=0)
    if borne <= curseur_valeur(conversation, utilisateur):
        return
    colonne = Conversation.lu_un_id if conversation.membre_un_id == utilisateur.id else Conversation.lu_deux_id
    db.session.execute(update(Conversation).where(Conversation.id == conversation.id,
        perimetre(utilisateur)).values({colonne.key: case((colonne < borne, borne), else_=colonne)}))
    db.session.commit()


def envoyer(utilisateur, autre_id, texte, nonce):
    texte = texte.strip()
    if not 1 <= len(texte) <= 5000 or "\x00" in texte:
        raise ValueError("Écris un message de 1 à 5 000 caractères.")
    if not re.fullmatch(r"[a-f0-9]{32}", nonce):
        raise ValueError("Recharge la page avant d’envoyer ton message.")
    if utilisateur.id == autre_id:
        raise ValueError("Choisis un autre membre pour ouvrir un échange.")
    autre = db.session.get(UtilisateurEspace, autre_id)
    if not acces(utilisateur) or not acces(autre):
        raise ValueError("Ces échanges sont réservés aux abonnés actifs.")
    un, deux = sorted((utilisateur.id, autre_id))
    existant = Message.query.filter_by(auteur_id=utilisateur.id, nonce=nonce).first()
    if existant:
        fil = Conversation.query.filter_by(id=existant.conversation_id, membre_un_id=un, membre_deux_id=deux).first()
        if not fil or existant.texte != texte:
            raise ValueError("Ce formulaire a déjà servi. Recharge la page avant un nouvel envoi.")
        return fil.id
    if not autoriser_tentative("message_entre_membres", str(utilisateur.id), maximum=30, secondes=3600):
        raise ValueError("Tu as envoyé beaucoup de messages. Garde ton texte et réessaie un peu plus tard.")
    try:
        # Verrous pris dans le même ordre que la paire. Un retrait de consentement
        # ne peut pas être contourné par un onglet ou un formulaire resté ouvert.
        for identifiant in (un, deux):
            resultat = db.session.execute(update(ProfilMembrePartage).where(
                ProfilMembrePartage.utilisateur_id == identifiant, ProfilMembrePartage.visible.is_(True),
                ProfilMembrePartage.accepter_messages.is_(True)).values(
                    date_modification=ProfilMembrePartage.date_modification))
            if resultat.rowcount != 1:
                raise ValueError("L’un de vous a fermé les contacts privés. Aucun message n’a été envoyé.")
        if not contact_ouvert(un) or not contact_ouvert(deux):
            raise ValueError("Cet échange ne peut plus recevoir de message pour le moment.")
        dialecte = db.session.get_bind(mapper=Conversation).dialect.name
        if dialecte == "postgresql":
            from sqlalchemy.dialects.postgresql import insert
        elif dialecte == "sqlite":
            from sqlalchemy.dialects.sqlite import insert
        else:
            raise ValueError("La messagerie est momentanément indisponible.")
        maintenant = utcnow()
        db.session.execute(insert(Conversation).values(id=str(uuid4()), membre_un_id=un,
            membre_deux_id=deux, lu_un_id=0, lu_deux_id=0, date_creation=maintenant,
            date_dernier_message=maintenant).on_conflict_do_nothing(
                index_elements=("membre_un_id", "membre_deux_id")), bind_arguments={"mapper": Conversation})
        fil = Conversation.query.filter_by(membre_un_id=un, membre_deux_id=deux).first()
        if fil is None:
            raise ValueError("Cet échange n’est pas accessible.")
        db.session.execute(update(Conversation).where(Conversation.id == fil.id,
            perimetre(utilisateur)).values(date_dernier_message=maintenant))
        db.session.add(Message(conversation_id=fil.id, auteur_id=utilisateur.id, texte=texte,
            nonce=nonce, date_creation=maintenant))
        identifiant = fil.id
        db.session.commit()
        return identifiant
    except IntegrityError:
        db.session.rollback()
        existant = Message.query.join(Conversation, Conversation.id == Message.conversation_id).filter(
            Message.auteur_id == utilisateur.id, Message.nonce == nonce,
            Conversation.membre_un_id == un, Conversation.membre_deux_id == deux).first()
        if existant and existant.texte == texte:
            return existant.conversation_id
        raise ValueError("L’envoi n’a pas pu être confirmé. Ton texte est conservé.") from None
    except Exception:
        db.session.rollback()
        raise
