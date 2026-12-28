"""Échanges privés entre Cécile et un membre, ouverts par l'un ou l'autre."""
import re
from datetime import timezone
from uuid import uuid4
from zoneinfo import ZoneInfo

from flask import Blueprint, abort, current_app, flash, jsonify, redirect, render_template, request, url_for

from extensions import db
from models.espace_personnel import ConversationPrivee, UtilisateurEspace
from utils.auth_espace import administratrice_connectee, utilisateur_connecte, verifier_csrf_espace
from utils.messages_prives import (
    conversation_autorisee, envoyer, lire_messages, lister_conversations,
    marquer_lus, nombre_non_lus, stockage_pret, administratrice_contact,
)

messagerie_bp = Blueprint("messagerie", __name__)
PARIS = ZoneInfo("Europe/Paris")


def _date(instant):
    if instant.tzinfo is None:
        instant = instant.replace(tzinfo=timezone.utc)
    return instant.astimezone(PARIS).strftime("%d/%m/%Y à %H h %M")


@messagerie_bp.before_request
def proteger():
    utilisateur = utilisateur_connecte()
    if utilisateur is None:
        if request.accept_mimetypes.best == "application/json":
            return jsonify(erreur="Reconnecte-toi à ton espace."), 401
        return redirect(url_for("espace_personnel.connexion", suivant=request.full_path))
    if request.path.startswith("/admin/") and not administratrice_connectee():
        abort(404)
    if request.method == "POST":
        if request.content_length is not None and request.content_length > 65536:
            abort(413, "Ton message est trop volumineux.")
        verifier_csrf_espace()


@messagerie_bp.after_request
def prive(reponse):
    reponse.headers["Cache-Control"] = "private, no-store"
    reponse.headers["X-Robots-Tag"] = "noindex, nofollow"
    reponse.headers["X-Content-Type-Options"] = "nosniff"
    reponse.headers["Referrer-Policy"] = "same-origin"
    return reponse


@messagerie_bp.app_context_processor
def contexte_messagerie():
    utilisateur = utilisateur_connecte()
    return {"nombre_messages_prives": nombre_non_lus(utilisateur)}


@messagerie_bp.route("/mon-espace/messages")
def index():
    utilisateur = utilisateur_connecte()
    pret = stockage_pret()
    from utils.messages_entre_membres import lister as lister_contacts, stockage_pret as contacts_stockage
    from utils.profils_membres import acces
    contacts_prets = acces(utilisateur) and contacts_stockage()
    contacts, contacts_page, contacts_pages = (lister_contacts(utilisateur,
        request.args.get("contacts_page", 1, type=int) or 1) if contacts_prets else ([], 1, 1))
    lignes, page, pages, conversation_cecile = [], 1, 1, None
    if pret:
        if not utilisateur.est_administratrice:
            conversation_cecile = ConversationPrivee.query.filter_by(membre_id=utilisateur.id).first()
            if conversation_cecile and not contacts_prets:
                return redirect(url_for("messagerie.fil", conversation_id=conversation_cecile.id))
        else:
            lignes, page, pages = lister_conversations(utilisateur, request.args.get("page", 1, type=int) or 1)
    return render_template("messagerie/index.html", pret=pret, conversations=lignes,
        page=page, pages=pages, date_message=_date, conversation_cecile=conversation_cecile,
        cecile_disponible=bool(pret and not utilisateur.est_administratrice and administratrice_contact()),
        contacts_prets=contacts_prets, contacts=contacts, contacts_page=contacts_page, contacts_pages=contacts_pages)


@messagerie_bp.route("/mon-espace/messages/cecile", methods=["GET", "POST"])
def contacter_cecile():
    """Aucun fil vide à la visite ; le premier envoi crée l'échange privé."""
    utilisateur = utilisateur_connecte()
    if utilisateur.est_administratrice:
        return redirect(url_for("messagerie.index"))
    conversation = (ConversationPrivee.query.filter_by(membre_id=utilisateur.id).first()
                    if stockage_pret() else None)
    if conversation and request.method == "GET":
        return redirect(url_for("messagerie.fil", conversation_id=conversation.id, _anchor="message-prive"))
    return _afficher_fil(utilisateur, utilisateur, conversation)


@messagerie_bp.route("/mon-espace/messages/compteur")
def compteur():
    return jsonify(non_lus=nombre_non_lus(utilisateur_connecte()))


def _afficher_fil(utilisateur, membre, conversation):
    pret = stockage_pret()
    erreur = None
    texte = ""
    recu = request.form.get("nonce", "")
    nonce = recu if re.fullmatch(r"[a-f0-9]{32}", recu) else uuid4().hex
    destinataire_actif = bool(membre and membre.actif == 1)
    if not utilisateur.est_administratrice:
        administratrice = administratrice_contact() if pret else None
        destinataire_actif = bool(destinataire_actif and administratrice
            and membre.id == utilisateur.id
            and (conversation is None or conversation.administratrice_id == administratrice.id))
    peut_envoyer = pret and destinataire_actif
    if request.method == "POST":
        if not pret:
            abort(503, "La messagerie est en cours de préparation.")
        texte = request.form.get("texte", "")
        try:
            if not peut_envoyer:
                raise ValueError("Cet échange ne peut pas recevoir de message pour le moment.")
            identifiant = envoyer(utilisateur, membre, texte, recu, conversation=conversation)
            flash("Ton message a été envoyé.", "success")
            return redirect(url_for("messagerie.fil", conversation_id=identifiant, _anchor="dernier-message"), code=303)
        except ValueError as exc:
            db.session.rollback()
            erreur = str(exc)
            nonce = uuid4().hex
        except Exception:
            db.session.rollback()
            current_app.logger.warning("[MESSAGERIE] Enregistrement interrompu ; texte non journalisé")
            erreur = "Le message n’a pas pu être enregistré. Ton texte est conservé ci-dessous."
    messages, anciens = (lire_messages(conversation, request.args.get("avant", type=int))
                          if conversation is not None and pret else ([], False))
    # Seuls les identifiants effectivement chargés sont pris en compte ; une réponse
    # qui arrive après cette lecture conservera son badge de nouveau message.
    if request.method == "GET" and conversation is not None:
        marquer_lus(utilisateur, conversation, messages)
    return render_template("messagerie/fil.html", pret=pret, membre=membre,
        conversation=conversation, messages=messages, anciens=anciens,
        avant=request.args.get("avant", type=int), peut_envoyer=peut_envoyer,
        texte=texte, nonce=nonce, erreur=erreur, date_message=_date)


@messagerie_bp.route("/admin/membres/<int:membre_id>/message", methods=["GET", "POST"])
def ecrire(membre_id):
    utilisateur = utilisateur_connecte()
    membre = db.session.get(UtilisateurEspace, membre_id)
    if membre is None or membre.est_administratrice or membre.id == utilisateur.id:
        abort(404)
    conversation = (ConversationPrivee.query.filter_by(membre_id=membre.id,
        administratrice_id=utilisateur.id).first() if stockage_pret() else None)
    if conversation and request.method == "GET":
        return redirect(url_for("messagerie.fil", conversation_id=conversation.id))
    return _afficher_fil(utilisateur, membre, conversation)


@messagerie_bp.route("/mon-espace/messages/<uuid:conversation_id>", methods=["GET", "POST"])
def fil(conversation_id):
    if not stockage_pret():
        abort(503, "La messagerie est en cours de préparation.")
    utilisateur = utilisateur_connecte()
    conversation = conversation_autorisee(utilisateur, conversation_id)
    membre = db.session.get(UtilisateurEspace, conversation.membre_id)
    return _afficher_fil(utilisateur, membre, conversation)
