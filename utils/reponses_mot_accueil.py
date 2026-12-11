"""Discussion liée au mot de Cécile : comptes gratuits compris, texte seul, sans IA ni e-mail."""
from datetime import timezone
import re
from uuid import uuid4
from zoneinfo import ZoneInfo

from flask import url_for
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError

from extensions import db
from models.espace_personnel import ProfilCommunaute, ReponseMotAccueil, UtilisateurEspace, utcnow
from utils.auth_espace import autoriser_tentative

PARIS = ZoneInfo("Europe/Paris")


def autorise(utilisateur):
    """Tous les membres connectés actifs, sans condition d’abonnement payant."""
    return bool(utilisateur and utilisateur.actif == 1)


def stockage_pret():
    return inspect(db.session.get_bind(mapper=ReponseMotAccueil)).has_table(ReponseMotAccueil.__tablename__)


def identites(identifiants):
    if not identifiants:
        return {}
    comptes = db.session.query(UtilisateurEspace.id, UtilisateurEspace.prenom,
        UtilisateurEspace.est_administratrice).filter(UtilisateurEspace.id.in_(identifiants)).all()
    pseudos = {}
    if inspect(db.session.get_bind(mapper=ProfilCommunaute)).has_table(ProfilCommunaute.__tablename__):
        pseudos = dict(db.session.query(ProfilCommunaute.utilisateur_id, ProfilCommunaute.pseudo).filter(
            ProfilCommunaute.utilisateur_id.in_(identifiants)).all())
    from utils.profils_membres import liens_profils
    profils = liens_profils(identifiants)
    return {identifiant: {"profil_url": profils.get(identifiant), "pseudo": "Cécile" if admin else (pseudos.get(identifiant) or prenom or "Membre"),
                         "creatrice": bool(admin)} for identifiant, prenom, admin in comptes}


def contexte(mot, utilisateur, *, avant=None, limite=3):
    if mot is None or not autorise(utilisateur) or (not mot.publie and not utilisateur.est_administratrice):
        return {"visible": False}
    pret = stockage_pret()
    base = {"visible": True, "pret": pret, "mot_id": mot.id, "reponses": [], "nombre": 0,
            "avant": None, "peut_repondre": pret and mot.publie, "nonce": uuid4().hex,
            "vue": "mot" if limite == 20 else "accueil", "moi": identites({utilisateur.id}).get(
                utilisateur.id, {"pseudo": "Membre", "creatrice": False})}
    if not pret:
        return base
    requete = ReponseMotAccueil.query.filter_by(mot_id=mot.id, retire=False)
    base["nombre"] = requete.count()
    if avant is not None:
        requete = requete.filter(ReponseMotAccueil.id < avant)
    limite = 20 if limite == 20 else 3
    lignes = requete.order_by(ReponseMotAccueil.id.desc()).limit(limite + 1).all()
    suite = len(lignes) > limite
    lignes = list(reversed(lignes[:limite]))
    auteurs = identites({r.utilisateur_id for r in lignes})
    for reponse in lignes:
        instant = reponse.date_creation
        if instant.tzinfo is None:
            instant = instant.replace(tzinfo=timezone.utc)
        peut_retirer = utilisateur.est_administratrice or reponse.utilisateur_id == utilisateur.id
        base["reponses"].append({"id": reponse.id, "texte": reponse.texte,
            "auteur": auteurs.get(reponse.utilisateur_id, {"pseudo": "Ancien membre", "creatrice": False}),
            "date_iso": instant.isoformat(), "date_libelle": instant.astimezone(PARIS).strftime("%d/%m/%Y à %H h %M"),
            "retrait_url": url_for("reponses_mot.retirer", mot_id=mot.id, reponse_id=reponse.id) if peut_retirer else None})
    base["avant"] = lignes[0].id if lignes and suite else None
    return base


def _doublon(utilisateur, nonce, mot, texte):
    ligne = ReponseMotAccueil.query.filter_by(utilisateur_id=utilisateur.id, nonce=nonce).first()
    if ligne is None:
        return False
    if ligne.mot_id != mot.id or ligne.texte != texte:
        raise ValueError("Ce formulaire a déjà servi. Ton texte est conservé : tu peux l’envoyer à nouveau.")
    if ligne.retire:
        raise ValueError("Cette réponse a déjà été retirée. Tu peux publier une nouvelle réponse.")
    return True


def publier(mot, utilisateur, formulaire):
    if not mot.publie:
        raise ValueError("Ce mot est masqué et ne reçoit plus de réponses pour le moment.")
    texte = formulaire.get("texte", "").replace("\r\n", "\n").replace("\r", "\n").strip()
    nonce = formulaire.get("nonce", "")
    if not 1 <= len(texte) <= 2000 or "\x00" in texte:
        raise ValueError("Écris une réponse de 1 à 2 000 caractères.")
    if not re.fullmatch(r"[a-f0-9]{32}", nonce):
        raise ValueError("Recharge la page avant de publier ta réponse.")
    if _doublon(utilisateur, nonce, mot, texte):
        return
    if not autoriser_tentative("mot_accueil_reponse", str(utilisateur.id), maximum=10, secondes=60):
        raise ValueError("Tu as publié plusieurs réponses à la suite. Attends une minute avant de continuer.")
    db.session.add(ReponseMotAccueil(mot_id=mot.id, utilisateur_id=utilisateur.id, texte=texte, nonce=nonce))
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        if not _doublon(utilisateur, nonce, mot, texte):
            raise ValueError("La réponse n’a pas pu être enregistrée. Ton texte est conservé.") from None


def retirer_reponse(reponse, utilisateur):
    if reponse.utilisateur_id != utilisateur.id and not utilisateur.est_administratrice:
        raise ValueError("Cette réponse n’est pas accessible.")
    if reponse.retire:
        return
    if not autoriser_tentative("mot_accueil_moderation", str(utilisateur.id), maximum=20, secondes=60):
        raise ValueError("Attends une minute avant de retirer une autre réponse.")
    reponse.retire = True
    reponse.date_retrait = utcnow()
    reponse.retire_par = utilisateur.id
    db.session.commit()
