"""Horoscopes par signe et discussion de membres, texte seul, sans IA ni mail."""
from datetime import timezone
import json
import re
from uuid import uuid4

from flask import current_app, g
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from extensions import db
from models.espace_personnel import HoroscopeLunaison, ReponseHoroscopeLunaison, utcnow
from utils.auth_espace import autoriser_tentative
from utils.lunaison_gratuite import PARIS


SIGNES = (
    {"cle": "belier", "nom": "Bélier", "ton": "feu"},
    {"cle": "taureau", "nom": "Taureau", "ton": "terre"},
    {"cle": "gemeaux", "nom": "Gémeaux", "ton": "air"},
    {"cle": "cancer", "nom": "Cancer", "ton": "eau"},
    {"cle": "lion", "nom": "Lion", "ton": "feu"},
    {"cle": "vierge", "nom": "Vierge", "ton": "terre"},
    {"cle": "balance", "nom": "Balance", "ton": "air"},
    {"cle": "scorpion", "nom": "Scorpion", "ton": "eau"},
    {"cle": "sagittaire", "nom": "Sagittaire", "ton": "feu"},
    {"cle": "capricorne", "nom": "Capricorne", "ton": "terre"},
    {"cle": "verseau", "nom": "Verseau", "ton": "air"},
    {"cle": "poissons", "nom": "Poissons", "ton": "eau"},
)


def stockage_pret():
    if not hasattr(g, "horoscopes_lunaisons_prets"):
        moteur = db.session.get_bind(mapper=HoroscopeLunaison)
        g.horoscopes_lunaisons_prets = all(inspect(moteur).has_table(m.__tablename__)
            for m in (HoroscopeLunaison, ReponseHoroscopeLunaison))
    return g.horoscopes_lunaisons_prets


def lire_textes(valeur):
    try:
        textes = json.loads(valeur or "{}")
    except (TypeError, ValueError):
        textes = {}
    if not isinstance(textes, dict):
        textes = {}
    return {e["cle"]: textes.get(e["cle"], "")
            if isinstance(textes.get(e["cle"]), str) and len(textes[e["cle"]]) <= 5000 else ""
            for e in SIGNES}


def publications(limite=13, page=1):
    if not stockage_pret():
        return []
    return HoroscopeLunaison.query.filter(HoroscopeLunaison.publie_le.isnot(None),
        HoroscopeLunaison.textes_publies.isnot(None)).order_by(
        HoroscopeLunaison.date_utc.desc(), HoroscopeLunaison.id.desc()).offset((page - 1) * 12).limit(limite).all()


def publications_disponibles():
    """Annonce seulement du contenu effectivement publié, jamais un brouillon."""
    if not hasattr(g, "horoscopes_lunaisons_publications_disponibles"):
        try:
            g.horoscopes_lunaisons_publications_disponibles = bool(stockage_pret() and
                db.session.query(HoroscopeLunaison.id).filter(
                    HoroscopeLunaison.publie_le.isnot(None),
                    HoroscopeLunaison.textes_publies.isnot(None)).first() is not None)
        except SQLAlchemyError:
            db.session.rollback()
            current_app.logger.warning("[HOROSCOPES] Vérification des publications indisponible ; annonces masquées.")
            g.horoscopes_lunaisons_publications_disponibles = False
    return g.horoscopes_lunaisons_publications_disponibles


def sources_publiees():
    if not stockage_pret():
        return []
    return ["horoscope:" + str(identifiant) for (identifiant,) in db.session.query(HoroscopeLunaison.id).filter(
        HoroscopeLunaison.publie_le.isnot(None), HoroscopeLunaison.textes_publies.isnot(None)).all()]


def enregistrer(horoscope, utilisateur, nature, jour, formulaire):
    if not utilisateur.est_administratrice:
        raise ValueError("Cette édition est réservée à l’admin.")
    action = formulaire.get("action")
    try:
        revision = int(formulaire.get("revision", ""))
    except (ValueError, TypeError):
        raise ValueError("Recharge l’éditeur avant d’enregistrer.") from None
    if revision != (horoscope.revision if horoscope else 0):
        raise ValueError("Une autre version a été enregistrée. Copie tes textes avant de recharger la page.")
    if action not in {"brouillon", "publier", "retirer"}:
        raise ValueError("Choisis une action disponible.")
    textes = {e["cle"]: formulaire.get(e["cle"], "").replace("\r\n", "\n").replace("\r", "\n").strip()
              for e in SIGNES}
    if any(len(texte) > 5000 or "\x00" in texte for texte in textes.values()):
        raise ValueError("Chaque lecture doit tenir en 5 000 caractères, en texte simple.")
    if action == "publier" and not all(textes.values()):
        raise ValueError("Renseigne les douze signes avant de publier.")
    if action == "retirer" and (horoscope is None or horoscope.publie_le is None):
        raise ValueError("Cet horoscope n’est pas publié.")
    maintenant = utcnow()
    valeurs = {"textes": json.dumps(textes, ensure_ascii=False), "revision": revision + 1,
               "auteur_id": utilisateur.id, "date_modification": maintenant}
    if action == "publier":
        valeurs.update(textes_publies=valeurs["textes"], publie_le=maintenant)
    elif action == "retirer":
        valeurs.update(textes_publies=None, publie_le=None)
    if horoscope is None:
        db.session.add(HoroscopeLunaison(nature=nature, date_utc=jour, **valeurs))
    elif HoroscopeLunaison.query.filter_by(id=horoscope.id, revision=revision).update(
            valeurs, synchronize_session=False) != 1:
        raise ValueError("Une autre version vient d’être enregistrée. Copie tes textes avant de recharger.")
    db.session.commit()


def discussion(horoscope, utilisateur, avant=None):
    from utils.reponses_mot_accueil import identites
    requete = ReponseHoroscopeLunaison.query.filter_by(horoscope_id=horoscope.id, retire=False)
    nombre = requete.count()
    if avant is not None:
        requete = requete.filter(ReponseHoroscopeLunaison.id < avant)
    lignes = requete.order_by(ReponseHoroscopeLunaison.id.desc()).limit(21).all()
    suite = len(lignes) > 20
    lignes = list(reversed(lignes[:20]))
    auteurs = identites({r.utilisateur_id for r in lignes})
    reponses = []
    for r in lignes:
        instant = r.date_creation
        if instant.tzinfo is None:
            instant = instant.replace(tzinfo=timezone.utc)
        reponses.append({"id": r.id, "texte": r.texte,
            "auteur": auteurs.get(r.utilisateur_id, {"pseudo": "Ancien membre", "creatrice": False}),
            "date": instant.astimezone(PARIS),
            "peut_retirer": utilisateur.est_administratrice or r.utilisateur_id == utilisateur.id})
    return {"reponses": reponses, "nombre": nombre, "nonce": uuid4().hex,
            "avant": lignes[0].id if lignes and suite else None}


def commenter(horoscope, utilisateur, formulaire):
    if utilisateur.actif != 1 or horoscope.publie_le is None:
        raise ValueError("Les réponses sont ouvertes aux membres actifs sous les horoscopes publiés.")
    texte = formulaire.get("texte", "").replace("\r\n", "\n").replace("\r", "\n").strip()
    nonce = formulaire.get("nonce", "")
    if not 1 <= len(texte) <= 2000 or "\x00" in texte:
        raise ValueError("Écris une réponse de 1 à 2 000 caractères.")
    if not re.fullmatch(r"[a-f0-9]{32}", nonce):
        raise ValueError("Recharge la page avant de publier ta réponse.")

    def deja_publie():
        ligne = ReponseHoroscopeLunaison.query.filter_by(utilisateur_id=utilisateur.id, nonce=nonce).first()
        if ligne is None:
            return False
        if ligne.horoscope_id != horoscope.id or ligne.texte != texte or ligne.retire:
            raise ValueError("Ce formulaire a déjà servi. Copie ton texte, puis recharge la page.")
        return True

    if deja_publie():
        return
    if not autoriser_tentative("horoscope_lunaison_reponse", str(utilisateur.id), maximum=10, secondes=60):
        raise ValueError("Attends une minute avant de publier une nouvelle réponse.")
    db.session.add(ReponseHoroscopeLunaison(horoscope_id=horoscope.id,
        utilisateur_id=utilisateur.id, texte=texte, nonce=nonce))
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        if not deja_publie():
            raise ValueError("La réponse n’a pas pu être enregistrée. Ton texte est conservé.") from None
