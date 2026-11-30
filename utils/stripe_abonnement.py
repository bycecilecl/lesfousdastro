"""Stripe Checkout des abonnements ; aucun appel externe à l'import."""
from datetime import datetime, timezone
import os
from urllib.parse import urlsplit

from utils.souscription_espace import OFFRE, FORMULES_BETA

VERSION_API = "2025-07-30.basil"
PORTEE = "abonnement_espace_beta"


class SignatureStripeInvalide(ValueError):
    pass


def configuration_stripe():
    mode = os.getenv("PAYPAL_ABONNEMENTS_MODE", "sandbox").lower()
    production = bool(os.getenv("RAILWAY_ENVIRONMENT_ID")) or os.getenv("APP_ENV") == "production"
    sandbox = mode != "live"
    cle = _cle(sandbox)
    cle_conforme = cle.startswith(("sk_test_", "rk_test_") if sandbox else ("sk_live_", "rk_live_"))
    possible = mode in {"sandbox", "live"} and not (production and sandbox)
    return {"ouvert": bool(possible and cle_conforme
            and os.getenv("ABONNEMENTS_OUVERTS", "0") == "1"
            and os.getenv("STRIPE_ABONNEMENTS_OUVERTS", "0") == "1"
            and os.getenv("STRIPE_WEBHOOK_SECRET_ABONNEMENTS", "").startswith("whsec_")),
            "sandbox": sandbox}


def _cle(sandbox):
    noms = (("STRIPE_SECRET_KEY_TEST", "STRIPE_TEST_SECRET_KEY") if sandbox
            else ("STRIPE_SECRET_KEY", "STRIPE_LIVE_SECRET_KEY"))
    return next((os.getenv(n, "").strip() for n in noms if os.getenv(n, "").strip()), "")


def _requete(methode, chemin, *, sandbox, donnees=None, parametres=None, cle=None):
    import requests
    secret = _cle(sandbox)
    prefixe = ("sk_test_", "rk_test_") if sandbox else ("sk_live_", "rk_live_")
    production = bool(os.getenv("RAILWAY_ENVIRONMENT_ID")) or os.getenv("APP_ENV") == "production"
    if not secret.startswith(prefixe) or (production and sandbox):
        raise ValueError("Le mode Stripe ou sa configuration ne correspond pas à cet achat.")
    entetes = {"Stripe-Version": VERSION_API}
    if cle:
        entetes["Idempotency-Key"] = cle
    try:
        reponse = requests.request(methode, "https://api.stripe.com" + chemin,
            auth=(secret, ""), headers=entetes, data=donnees, params=parametres, timeout=20)
        reponse.raise_for_status()
        resultat = reponse.json()
        if not isinstance(resultat, dict):
            raise ValueError
        return resultat
    except Exception:
        # Ne jamais exposer la clé, le corps de la réponse ou les données du payeur.
        raise ValueError("Stripe n’a pas confirmé cette opération. Vérifie ton paiement avant de recommencer.") from None


def lire_session(commande):
    identifiant = commande.fournisseur_commande_id or ""
    if commande.fournisseur != "stripe" or not identifiant.startswith("cs_") or not identifiant.isascii() or not identifiant.replace("_", "").isalnum():
        raise ValueError("La référence Stripe est indisponible. Contacte Cécile avant de recommencer.")
    return _requete("GET", "/v1/checkout/sessions/" + identifiant,
        sandbox=commande.sandbox, parametres={"expand[]": "payment_intent.latest_charge"})


def valider_session(commande, resultat):
    from utils.souscription_espace import formule_commande
    selection = formule_commande(commande)
    meta = resultat.get("metadata") or {}
    if (resultat.get("id") != commande.fournisseur_commande_id
            or resultat.get("mode") != "payment"
            or resultat.get("livemode") is not (not commande.sandbox)
            or resultat.get("client_reference_id") != commande.id
            or meta.get("portee") != PORTEE or meta.get("commande") != commande.id
            or meta.get("offre") != OFFRE or meta.get("utilisateur") != str(commande.utilisateur_id)
            or meta.get("tentative") != commande.tentative_paiement_id
            or meta.get("formule") != selection["code"]
            or resultat.get("currency") != "eur"
            or type(resultat.get("amount_total")) is not int
            or resultat["amount_total"] != commande.montant_centimes
            or resultat.get("amount_subtotal") != commande.montant_centimes):
        raise ValueError("La session Stripe ne correspond pas à l’achat enregistré.")


def url_session(resultat):
    url = resultat.get("url") or ""
    try:
        cible = urlsplit(url)
        valide = cible.scheme == "https" and cible.netloc == "checkout.stripe.com" and not cible.username and not cible.password
    except ValueError:
        valide = False
    if not valide:
        raise ValueError("La page Stripe n’a pas pu être vérifiée.")
    return url


def creer_session(commande, utilisateur):
    from flask import url_for
    from utils.souscription_espace import formule_commande
    selection = formule_commande(commande)
    meta = {"portee": PORTEE, "commande": commande.id, "offre": OFFRE,
        "utilisateur": str(utilisateur.id), "formule": selection["code"], "tentative": commande.tentative_paiement_id}
    retour = url_for("abonnement_client.retour_stripe", _external=True)
    donnees = {"mode": "payment", "payment_method_types[0]": "card", "locale": "fr",
        "success_url": retour + "?session_id={CHECKOUT_SESSION_ID}",
        "cancel_url": url_for("abonnement_client.annuler_stripe", _external=True),
        "client_reference_id": commande.id, "customer_email": utilisateur.email,
        "line_items[0][price_data][currency]": "eur",
        "line_items[0][price_data][unit_amount]": commande.montant_centimes,
        "line_items[0][price_data][product_data][name]": selection["libelle"],
        "line_items[0][quantity]": 1}
    for nom, valeur in meta.items():
        donnees["metadata[" + nom + "]"] = valeur
        donnees["payment_intent_data[metadata][" + nom + "]"] = valeur
    resultat = _requete("POST", "/v1/checkout/sessions", sandbox=commande.sandbox,
        donnees=donnees, cle="abonnement-" + commande.id + "-" + commande.tentative_paiement_id)
    identifiant = resultat.get("id", "")
    if not isinstance(identifiant, str) or not identifiant.startswith("cs_") or len(identifiant) > 255:
        raise ValueError("La référence Stripe n’a pas été confirmée.")
    return resultat


def expirer_session(commande, resultat):
    valider_session(commande, resultat)
    if resultat.get("payment_status") == "paid" or resultat.get("status") == "complete":
        raise ValueError("Un paiement est déjà confirmé ou en cours. Vérifie-le avant de changer de moyen de paiement.")
    if resultat.get("status") == "expired":
        return
    if resultat.get("status") != "open" or resultat.get("payment_status") != "unpaid":
        raise ValueError("Le paiement Stripe reste à vérifier.")
    expiree = _requete("POST", "/v1/checkout/sessions/" + commande.fournisseur_commande_id + "/expire",
        sandbox=commande.sandbox, cle="expiration-" + commande.tentative_paiement_id)
    valider_session(commande, expiree)
    if expiree.get("status") != "expired" or expiree.get("payment_status") != "unpaid":
        raise ValueError("La fermeture de la précédente page de paiement n’est pas confirmée.")


def verifier_paiement_stripe(commande):
    """Relit Stripe et confirme une seule fois ; ne crée ni ne débite un paiement."""
    from sqlalchemy import select
    from extensions import db
    from models.espace_personnel import CommandeAbonnementEspace
    from utils.souscription_espace import _enregistrer_commande_confirmee
    resultat = lire_session(commande)
    commande = db.session.execute(select(CommandeAbonnementEspace).where(
        CommandeAbonnementEspace.id == commande.id).with_for_update().execution_options(populate_existing=True)).scalar_one()
    if commande.fournisseur != "stripe":
        raise ValueError("Le moyen de paiement a changé. Recharge ton abonnement.")
    valider_session(commande, resultat)
    if resultat.get("payment_status") != "paid" or resultat.get("status") != "complete":
        if commande.statut == "verification_requise" and resultat.get("payment_status") == "unpaid" and resultat.get("status") in {"open", "expired"}:
            commande.statut, commande.erreur = "prete", None
            db.session.commit()
            return commande
        raise ValueError("Le paiement par carte n’est pas encore confirmé. Cette vérification ne débite rien.")
    intention = resultat.get("payment_intent") or {}
    if (not isinstance(intention, dict) or not intention.get("id") or intention.get("status") != "succeeded"
            or intention.get("currency") != "eur" or intention.get("amount_received") != commande.montant_centimes
            or intention.get("livemode") is not (not commande.sandbox)
            or (intention.get("metadata") or {}).get("commande") != commande.id
            or (intention.get("metadata") or {}).get("tentative") != commande.tentative_paiement_id):
        raise ValueError("Le règlement définitif ne correspond pas à cet achat.")
    charge = intention.get("latest_charge") or {}
    if (not isinstance(charge, dict) or charge.get("paid") is not True or charge.get("captured") is not True
            or charge.get("currency") != "eur" or charge.get("amount") != commande.montant_centimes
            or charge.get("livemode") is not (not commande.sandbox)
            or type(charge.get("amount_refunded")) is not int):
        raise ValueError("L’encaissement par carte reste à vérifier.")
    if charge["amount_refunded"] >= commande.montant_centimes:
        if commande.fournisseur_paiement_id:
            _traiter_remboursement(charge, not commande.sandbox)
        raise ValueError("Ce règlement a été remboursé.")
    return _enregistrer_commande_confirmee(commande, intention["id"])


def traiter_notification_stripe(contenu, signature):
    """Signature Stripe + relecture API ; les événements d'autres achats sont ignorés."""
    import stripe
    from extensions import db
    from models.espace_personnel import CommandeAbonnementEspace
    secret = os.getenv("STRIPE_WEBHOOK_SECRET_ABONNEMENTS", "").strip()
    if not secret.startswith("whsec_"):
        raise RuntimeError("Notifications Stripe non configurées.")
    try:
        evenement = stripe.Webhook.construct_event(contenu, signature, secret, tolerance=300)
    except (ValueError, stripe.error.SignatureVerificationError):
        raise SignatureStripeInvalide("Notification Stripe non authentifiée.") from None
    nature = evenement.get("type")
    if nature not in {"checkout.session.completed", "checkout.session.async_payment_succeeded", "charge.refunded"}:
        return "ignore"
    objet = evenement["data"]["object"]
    if nature == "charge.refunded":
        return _traiter_remboursement(objet, evenement.get("livemode"))
    meta = objet.get("metadata") or {}
    if meta.get("portee") != PORTEE or meta.get("offre") != OFFRE:
        return "autre_paiement"
    commande = db.session.get(CommandeAbonnementEspace, meta.get("commande", ""))
    if commande is None or commande.fournisseur != "stripe":
        return "autre_paiement"
    if evenement.get("livemode") is not (not commande.sandbox):
        raise ValueError("Mode de notification incorrect.")
    # Stripe peut notifier très vite, avant l'enregistrement de la réponse de création.
    if commande.fournisseur_commande_id is None and commande.statut == "creation_en_cours":
        from sqlalchemy import select
        commande = db.session.execute(select(CommandeAbonnementEspace).where(CommandeAbonnementEspace.id == commande.id)
            .with_for_update().execution_options(populate_existing=True)).scalar_one()
        if commande.fournisseur == "stripe" and commande.tentative_paiement_id == meta.get("tentative") and commande.fournisseur_commande_id is None:
            commande.fournisseur_commande_id = objet.get("id")
            valider_session(commande, objet)
            db.session.commit()
    if objet.get("id") != commande.fournisseur_commande_id:
        return "ancienne_session"
    if commande.statut in {"rembourse", "revoque"}:
        return "deja_annule"
    return verifier_paiement_stripe(commande).statut


def _traiter_remboursement(objet, livemode):
    from sqlalchemy import select
    from extensions import db
    from models.espace_personnel import AbonnementEspace, CommandeAbonnementEspace, InscriptionMailsBeta
    intention = objet.get("payment_intent")
    if not isinstance(intention, str):
        return "autre_paiement"
    commande = CommandeAbonnementEspace.query.filter_by(fournisseur="stripe", fournisseur_paiement_id=intention).first()
    if commande is None:
        return "autre_paiement"
    if livemode is not (not commande.sandbox):
        raise ValueError("Mode de remboursement incorrect.")
    identifiant = objet.get("id", "")
    if not isinstance(identifiant, str) or not identifiant.startswith("ch_") or not identifiant.replace("_", "").isalnum():
        raise ValueError("Référence de remboursement incorrecte.")
    charge = _requete("GET", "/v1/charges/" + identifiant, sandbox=commande.sandbox)
    if (charge.get("payment_intent") != intention or charge.get("currency") != "eur"
            or charge.get("amount") != commande.montant_centimes or charge.get("livemode") is not (not commande.sandbox)):
        raise ValueError("Le remboursement ne correspond pas à cet achat.")
    if charge.get("refunded") is not True or charge.get("amount_refunded") != commande.montant_centimes:
        return "remboursement_partiel_ou_en_attente"
    commande = db.session.execute(select(CommandeAbonnementEspace).where(CommandeAbonnementEspace.id == commande.id)
        .with_for_update().execution_options(populate_existing=True)).scalar_one()
    commande.statut = "rembourse"
    abonnement = AbonnementEspace.query.filter_by(utilisateur_id=commande.utilisateur_id).first()
    if abonnement and abonnement.source == "stripe:" + commande.id:
        abonnement.statut, abonnement.date_fin = "inactif", datetime.now(timezone.utc)
        inscription = db.session.get(InscriptionMailsBeta, commande.utilisateur_id)
        if inscription:
            inscription.actif = False
    db.session.commit()
    return "rembourse"
