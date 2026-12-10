"""Paiement vérifié, code à usage unique et génération sans relance automatique."""
import hashlib
from pathlib import Path
import hmac
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from flask import current_app, session, request
from sqlalchemy import case, update
from sqlalchemy.dialects.sqlite import insert as insert_sqlite
from sqlalchemy.dialects.postgresql import insert as insert_postgresql
from config.cadeaux import (actif, cle_stripe, mode, option, secret, url_publique)
from extensions import db
from models.cadeaux import BonCadeau, LimiteBonCadeau, maintenant


def empreinte(valeur):
    return hashlib.sha256(valeur.encode()).hexdigest()


def code_du_bon(bon):
    brut = hmac.new(secret(), ("code:" + bon.id).encode(), hashlib.sha256).hexdigest()[:32].upper()
    return "FDA-" + "-".join(brut[i:i+4] for i in range(0, 32, 4))


def normaliser_code(code):
    code = re.sub(r"[\s-]", "", str(code)).upper()
    if not re.fullmatch(r"FDA[0-9A-F]{32}", code):
        return ""
    return "FDA-" + "-".join(code[i:i+4] for i in range(3, 35, 4))


def jeton_carte(bon):
    signature = hmac.new(secret(), ("carte:" + bon.id).encode(), hashlib.sha256).hexdigest()
    return bon.id + "." + signature


def bon_par_jeton(jeton):
    if not isinstance(jeton, str) or len(jeton) > 110:
        return None
    identifiant, _, signature = jeton.partition(".")
    attendu = hmac.new(secret(), ("carte:" + identifiant).encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(attendu, signature):
        return None
    return db.session.get(BonCadeau, identifiant)


def bon_par_code(code):
    code = normaliser_code(code)
    if not code:
        return None
    return BonCadeau.query.filter_by(code_hash=empreinte(code), mode=mode()).first()


def proprietaire():
    if "cadeau_proprietaire" not in session:
        session["cadeau_proprietaire"] = secrets.token_urlsafe(32)
    return empreinte(session["cadeau_proprietaire"])


def limiter(action, maximum=15, secondes=900):
    valeur = action + ":" + (request.remote_addr or "inconnue")
    cle = hmac.new(secret(), valeur.encode(), hashlib.sha256).hexdigest()
    date = maintenant()
    borne = date - timedelta(seconds=secondes)
    table = LimiteBonCadeau.__table__
    inserer = insert_postgresql if db.engine.dialect.name == "postgresql" else insert_sqlite
    nouvelle = table.c.debut <= borne
    requete = inserer(table).values(cle=cle, debut=date, nombre=1)
    requete = requete.on_conflict_do_update(index_elements=[table.c.cle], set_={
        "debut": case((nouvelle, date), else_=table.c.debut),
        "nombre": case((nouvelle, 1), else_=table.c.nombre + 1),
    }).returning(table.c.nombre)
    nombre = db.session.execute(requete).scalar_one()
    db.session.commit()
    return nombre <= maximum


def stripe_api(chemin, donnees=None, idempotence=None):
    import requests
    headers = {"Stripe-Version": "2025-07-30.basil"}
    if idempotence:
        headers["Idempotency-Key"] = idempotence
    methode = requests.get if donnees is None else requests.post
    arguments = {"auth": (cle_stripe(), ""), "headers": headers, "timeout": 25}
    arguments["params" if donnees is None else "data"] = (
        {"expand[]": "payment_intent.latest_charge"} if donnees is None else donnees
    )
    reponse = methode("https://api.stripe.com/v1/" + chemin, **arguments)
    if not reponse.ok:
        # Pas de corps Stripe dans les logs : il peut contenir des données personnelles.
        raise RuntimeError("Le paiement est momentanément indisponible.")
    return reponse.json()


def creer_session(bon):
    donnees = {
        "mode": "payment", "payment_method_types[0]": "card",
        "customer_email": bon.email_acheteur,
        "client_reference_id": bon.id,
        "metadata[usage]": "bon_cadeau", "metadata[bon_id]": bon.id,
        "payment_intent_data[metadata][usage]": "bon_cadeau",
        "payment_intent_data[metadata][bon_id]": bon.id,
        "line_items[0][price_data][currency]": "eur",
        "line_items[0][price_data][unit_amount]": str(bon.montant),
        "line_items[0][price_data][product_data][name]": "Bon cadeau — " + bon.libelle,
        "line_items[0][quantity]": "1",
        "success_url": url_publique("cadeaux.retour", jeton=jeton_carte(bon)),
        "cancel_url": url_publique("cadeaux.offrir", annule="1"),
        "locale": "fr",
    }
    paiement = stripe_api("checkout/sessions", donnees, "cadeau-" + bon.id)
    bon.stripe_session = paiement["id"]
    db.session.commit()
    return paiement["url"]


def confirmer_paiement(identifiant):
    paiement = stripe_api("checkout/sessions/" + identifiant)
    metadata = paiement.get("metadata") or {}
    if metadata.get("usage") != "bon_cadeau":
        return None
    bon = db.session.get(BonCadeau, metadata.get("bon_id"))
    if not bon or bon.mode != mode():
        raise ValueError("Bon inconnu dans cet environnement.")
    intention = paiement.get("payment_intent") or {}
    if not isinstance(intention, dict):
        raise ValueError("Paiement non confirmé.")
    charge = intention.get("latest_charge") or {}
    if not isinstance(charge, dict):
        raise ValueError("Charge non confirmée.")
    attendu_live = bon.mode == "live"
    if not all((
        paiement.get("id") == bon.stripe_session,
        paiement.get("client_reference_id") == bon.id,
        paiement.get("mode") == "payment",
        paiement.get("livemode") is attendu_live,
        paiement.get("status") == "complete",
        paiement.get("payment_status") == "paid",
        paiement.get("amount_total") == bon.montant,
        paiement.get("currency") == "eur",
        intention.get("status") == "succeeded",
        intention.get("amount_received") == bon.montant,
        intention.get("currency") == "eur",
        intention.get("livemode") is attendu_live,
        charge.get("paid") is True,
        charge.get("amount_refunded") == 0,
        not charge.get("disputed"),
    )):
        raise ValueError("Le paiement n’est pas confirmé ou a été annulé.")
    db.session.execute(update(BonCadeau).where(
        BonCadeau.id == bon.id, BonCadeau.etat == "pending",
    ).values(etat="paid", paye_le=maintenant(), stripe_payment=intention["id"]))
    db.session.commit()
    db.session.refresh(bon)
    envoyer_carte(bon)
    return bon


def envoyer_carte(bon):
    if not actif("CADEAUX_EMAILS_ENABLED") or bon.etat in {"pending", "revoked"}:
        return False
    if bon.mode == "test" and not option("CADEAUX_EMAIL_TEST"):
        return False
    reclamation = db.session.execute(update(BonCadeau).where(
        BonCadeau.id == bon.id, BonCadeau.email_etat == "pending",
    ).values(email_etat="sending", email_tente_le=maintenant()))
    db.session.commit()
    if reclamation.rowcount != 1:
        return False
    from utils.email_sender import envoyer_email_avec_analyse
    lien = url_publique("cadeaux.carte", jeton=jeton_carte(bon))
    texte = ("Ton bon cadeau est prêt !\n\n" + bon.libelle + "\n\n"
             "Ouvre cette carte pour l’imprimer ou l’enregistrer en PDF :\n" + lien + "\n\n"
             "Le code figure sur la carte. Tu peux ensuite l’offrir ; la personne renseignera "
             "elle-même ses données de naissance sur lesfousdastro.fr, en cliquant sur « Utiliser un bon cadeau ».\n\n"
             "Garde ce lien privé : il donne accès au bon.\nLes Fous d’Astro")
    try:
        succes = envoyer_email_avec_analyse(
            destinataire=option("CADEAUX_EMAIL_TEST") if bon.mode == "test" else bon.email_acheteur,
            sujet=("[TEST] " if bon.mode == "test" else "") + "Ton bon cadeau — Les Fous d’Astro",
            contenu_txt=texte, smtp_timeout=15,
        )
    except Exception:
        succes = False
    db.session.execute(update(BonCadeau).where(BonCadeau.id == bon.id).values(
        email_etat="sent" if succes else "failed"))
    db.session.commit()
    return succes


def valider_infos(formulaire):
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    cles = ("nom", "email", "gender", "date_naissance", "heure_naissance", "lieu_naissance", "lat", "lon", "tzid")
    infos = {cle: formulaire.get(cle, "").strip() for cle in cles}
    if not formulaire.get("consentement"):
        raise ValueError("Ton accord est nécessaire pour générer ton analyse.")
    if any(c in infos["nom"] for c in ("/", "\\")) or any(ord(c) < 32 for c in infos["nom"]):
        raise ValueError("Le prénom contient un caractère invalide.")
    if not all(infos.values()) or any(len(v) > 254 for v in infos.values()):
        raise ValueError("Renseigne toutes tes données de naissance et sélectionne ta ville dans la liste.")
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", infos["email"]) or infos["gender"] not in {"female", "male"}:
        raise ValueError("Vérifie ton email et les champs du formulaire.")
    try:
        date = datetime.strptime(infos["date_naissance"] + " " + infos["heure_naissance"], "%Y-%m-%d %H:%M")
        if date.date() > maintenant().date() or date.year < 1800:
            raise ValueError()
        latitude, longitude = float(infos["lat"]), float(infos["lon"])
        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            raise ValueError()
        ZoneInfo(infos["tzid"])
    except (ValueError, ZoneInfoNotFoundError):
        raise ValueError("Vérifie la date, l’heure et le lieu de naissance.") from None
    return infos


def reserver(bon, infos):
    from services.cadeaux_commandes import reserver_commande
    return reserver_commande(bon, infos)


def generer(bon):
    from services.cadeaux_commandes import lancer
    try:
        lancer(bon)
    except Exception:
        db.session.rollback()
        reference = str(uuid.uuid4())
        db.session.execute(update(BonCadeau).where(
            BonCadeau.id == bon.id, BonCadeau.etat == "running",
        ).values(etat="review", reference_incident=reference))
        db.session.commit()
        current_app.logger.error("Bon cadeau %s : contrôle requis, incident %s", bon.id, reference)
