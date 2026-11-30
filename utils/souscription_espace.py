"""Offre de lancement et PayPal Orders. Aucun appel externe à l’import."""
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import os
from uuid import uuid4

from utils.mails_evenements import _donnees_profil
from utils.invitations_beta import OFFRE_BETA, verifier_invitation_beta

OFFRE = OFFRE_BETA
PRIX_CENTIMES = 3500
FORMULES_BETA = {
    "espace_seul": {"prix_centimes": 3500, "prix": "35", "libelle": "Trois mois d’espace abonné", "avec_rs": False},
    "espace_et_rs": {"prix_centimes": 7400, "prix": "74", "libelle": "Trois mois d’espace abonné + une Révolution Solaire", "avec_rs": True},
}
CGV_VERSION = "lancement_2026_11_trois_mois_activation"


def formule_commande(commande):
    for code, formule in FORMULES_BETA.items():
        if commande.montant_centimes == formule["prix_centimes"]:
            return {"code": code, **formule}
    raise ValueError("Le montant de cette commande ne correspond à aucune formule bêta.")


def configuration_paiement():
    mode = os.getenv("PAYPAL_ABONNEMENTS_MODE", "sandbox").lower()
    production = bool(os.getenv("RAILWAY_ENVIRONMENT_ID")) or os.getenv("APP_ENV") == "production"
    ouvert = os.getenv("ABONNEMENTS_OUVERTS", "0") == "1"
    if mode not in {"sandbox", "live"} or (production and mode != "live"):
        return {"ouvert": False, "sandbox": True, "client_id": "", "base": ""}
    suffixe = "SANDBOX" if mode == "sandbox" else "LIVE"
    client = os.getenv("PAYPAL_CLIENT_ID_" + suffixe, "").strip()
    secret = os.getenv("PAYPAL_CLIENT_SECRET_" + suffixe, "").strip()
    if mode == "live" and not os.getenv("PAYPAL_WEBHOOK_ID_ABONNEMENTS"):
        ouvert = False
    return {"ouvert": ouvert and bool(client and secret), "sandbox": mode == "sandbox",
            "client_id": client, "base": "https://api-m.sandbox.paypal.com" if mode == "sandbox" else "https://api-m.paypal.com"}


def offre_publique():
    from utils.stripe_abonnement import configuration_stripe
    paypal, carte = configuration_paiement(), configuration_stripe()
    return {"prix": "35", "formules": FORMULES_BETA, "duree_mois": 3,
            "demarrage": "activation", "paiement": paypal, "carte": carte,
            "paiement_ouvert": paypal["ouvert"] or carte["ouvert"]}


def verifier_preparation(utilisateur):
    from models.espace_personnel import ProfilAstral
    if not utilisateur or not utilisateur.actif:
        raise ValueError("Le compte est indisponible.")
    profil = ProfilAstral.query.filter_by(utilisateur_id=utilisateur.id).first()
    if not profil:
        raise ValueError("Complète ton profil astral avant de continuer.")
    _donnees_profil(profil)
    if utilisateur.journal_mails_choix_le is None:
        raise ValueError("Choisis si tu souhaites utiliser ton journal dans les mails. Oui ou non : les deux permettent de continuer.")
    return profil


def _jeton(config):
    import requests
    from requests.auth import HTTPBasicAuth
    suffixe = "SANDBOX" if config["sandbox"] else "LIVE"
    reponse = requests.post(config["base"] + "/v1/oauth2/token", timeout=15,
        auth=HTTPBasicAuth(config["client_id"], os.environ["PAYPAL_CLIENT_SECRET_"+suffixe].strip()),
        data={"grant_type": "client_credentials"}, headers={"Accept": "application/json"})
    reponse.raise_for_status()
    jeton = reponse.json().get("access_token")
    if not jeton:
        raise ValueError("Connexion au paiement indisponible.")
    return jeton


def _requete(config, methode, chemin, *, cle=None, donnees=None):
    import requests
    entetes = {"Authorization": "Bearer " + _jeton(config), "Content-Type": "application/json"}
    if chemin.startswith("/v2/checkout/orders"):
        entetes["Prefer"] = "return=representation"  # Les contrôles exigent les montants et références.
    if cle:
        entetes["PayPal-Request-Id"] = cle
    reponse = requests.request(methode, config["base"]+chemin, headers=entetes, json=donnees, timeout=20)
    reponse.raise_for_status()
    return {} if reponse.status_code == 204 else reponse.json()


def _configuration_ouverte():
    config = configuration_paiement()
    if not config["ouvert"]:
        raise ValueError("La souscription n’est pas encore ouverte.")
    return config


def creer_commande(utilisateur, accepter, formule="espace_seul"):
    from utils.paiements_abonnement import preparer_commande
    verifier_preparation(utilisateur)
    commande, _ = preparer_commande(utilisateur, accepter, formule, "paypal")
    return commande


def _verifier_capture(commande, resultat):
    if commande.fournisseur != "paypal":
        raise ValueError("Ce paiement ne dépend pas de PayPal.")
    if resultat.get("id") != commande.fournisseur_commande_id or resultat.get("status") != "COMPLETED":
        raise ValueError("Le paiement n’est pas confirmé.")
    unites = resultat.get("purchase_units") or []
    if len(unites) != 1 or unites[0].get("custom_id") != commande.id or unites[0].get("reference_id") != commande.id:
        raise ValueError("La référence du paiement est incorrecte.")
    captures = (unites[0].get("payments") or {}).get("captures") or []
    if len(captures) != 1 or captures[0].get("status") != "COMPLETED" or not captures[0].get("id"):
        raise ValueError("Le paiement n’est pas définitivement confirmé.")
    montant = captures[0].get("amount") or {}
    try:
        valeur = Decimal(str(montant.get("value"))) * 100
        formule_commande(commande)
        if montant.get("currency_code") != commande.devise or commande.devise != "EUR" or valeur != commande.montant_centimes:
            raise ValueError
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError("Le montant du paiement ne correspond pas à l’offre.") from None
    marchand = os.getenv("PAYPAL_MERCHANT_ID_ABONNEMENTS")
    if marchand and (unites[0].get("payee") or {}).get("merchant_id") != marchand:
        raise ValueError("Le destinataire du paiement ne correspond pas.")
    return captures[0]["id"]


def enregistrer_paiement(commande_id, resultat):
    """Conserve la capture vérifiée avant de préparer l'accompagnement."""
    from sqlalchemy import select
    from extensions import db
    from models.espace_personnel import CommandeAbonnementEspace
    commande = db.session.execute(select(CommandeAbonnementEspace).where(CommandeAbonnementEspace.id == commande_id).with_for_update().execution_options(populate_existing=True)).scalar_one()
    capture = _verifier_capture(commande, resultat)
    return _enregistrer_commande_confirmee(commande, capture)


def _enregistrer_commande_confirmee(commande, paiement_id):
    """Sous verrou, après validation complète auprès du fournisseur uniquement."""
    from extensions import db
    from models.espace_personnel import RevolutionSolairePackBeta, UtilisateurEspace
    if commande.statut in {"rembourse", "revoque"}:
        raise ValueError("Cet achat a été annulé.")
    if commande.fournisseur_paiement_id and commande.fournisseur_paiement_id != paiement_id:
        raise ValueError("Un autre règlement est déjà enregistré pour cet achat.")
    if commande.statut == "active":
        return commande
    commande.fournisseur_paiement_id = paiement_id
    commande.date_paiement = commande.date_paiement or datetime.now(timezone.utc)
    commande.statut = "payee"
    if formule_commande(commande)["avec_rs"] and db.session.get(RevolutionSolairePackBeta, commande.id) is None:
        db.session.add(RevolutionSolairePackBeta(commande_id=commande.id, utilisateur_id=commande.utilisateur_id, statut="a_preparer"))
    commande.erreur = "Ton paiement est confirmé. Complète tes informations pour activer ton accompagnement, sans payer à nouveau."
    db.session.commit()
    utilisateur = db.session.get(UtilisateurEspace, commande.utilisateur_id)
    return activer_apres_profil(utilisateur) or commande



def activer_apres_profil(utilisateur):
    """Active seulement un paiement déjà confirmé. Aucun appel PayPal, IA ou envoi."""
    from sqlalchemy import select
    from extensions import db
    from models.espace_personnel import AbonnementEspace, CommandeAbonnementEspace
    from utils.mails_evenements import inscrire_beta
    if not utilisateur or not utilisateur.actif:
        return None
    commande = db.session.execute(select(CommandeAbonnementEspace).where(
        CommandeAbonnementEspace.utilisateur_id == utilisateur.id,
        CommandeAbonnementEspace.offre == OFFRE,
        CommandeAbonnementEspace.sandbox == configuration_paiement()["sandbox"],
        CommandeAbonnementEspace.statut == "payee",
        CommandeAbonnementEspace.fournisseur_paiement_id.isnot(None),
        CommandeAbonnementEspace.fournisseur_paiement_id != "",
        CommandeAbonnementEspace.date_paiement.isnot(None),
    ).with_for_update().execution_options(populate_existing=True)).scalar_one_or_none()
    if commande is None:
        return None
    try:
        verifier_preparation(utilisateur)
        inscription = inscrire_beta(utilisateur)
    except ValueError:
        commande.erreur = "Paiement confirmé. Complète ton profil pour activer ton accès, sans payer à nouveau."
    else:
        abonnement = AbonnementEspace.query.filter_by(utilisateur_id=utilisateur.id).one()
        abonnement.source = commande.fournisseur + ":" + commande.id
        commande.statut, commande.date_activation, commande.erreur = "active", inscription.debut, None
    db.session.commit()
    return commande



def verifier_ou_capturer(commande, *, capturer=False, montant_attendu=None):
    from sqlalchemy import update
    from extensions import db
    from models.espace_personnel import CommandeAbonnementEspace, UtilisateurEspace
    config = configuration_paiement()
    if commande.fournisseur != "paypal":
        raise ValueError("Ce paiement ne dépend pas de PayPal.")
    if config["sandbox"] != commande.sandbox or not config["client_id"]:
        raise ValueError("Le mode du paiement ne correspond plus à la configuration.")
    if commande.statut == "active":
        return commande
    if capturer and (montant_attendu is None or montant_attendu != commande.montant_centimes):
        raise ValueError("L’option a changé depuis la préparation du paiement. Recharge la page avant de payer.")
    if not commande.fournisseur_commande_id:
        raise ValueError("Cette commande nécessite une vérification par Cécile.")
    chemin = "/v2/checkout/orders/" + commande.fournisseur_commande_id
    if capturer and commande.statut == "prete":
        verifier_invitation_beta(db.session.get(UtilisateurEspace, commande.utilisateur_id))
        _configuration_ouverte()
        reservation = db.session.execute(update(CommandeAbonnementEspace).where(
            CommandeAbonnementEspace.id == commande.id, CommandeAbonnementEspace.statut == "prete",
            CommandeAbonnementEspace.fournisseur_commande_id == commande.fournisseur_commande_id,
            CommandeAbonnementEspace.montant_centimes == montant_attendu,
        ).values(statut="capture_en_cours"))
        db.session.commit()
        if reservation.rowcount != 1:
            raise ValueError("Paiement déjà en cours. Vérifie son état depuis ton abonnement.")
        try:
            resultat = _requete(config, "POST", chemin+"/capture", cle="capture-"+commande.id+("-"+commande.tentative_paiement_id if commande.tentative_paiement_id else ""), donnees={})
        except Exception:
            db.session.rollback()
            commande.statut, commande.erreur = "capture_incertaine", "Vérifie le paiement ; aucun second débit automatique."
            db.session.commit()
            raise ValueError("La confirmation n’a pas abouti. Utilise « Vérifier mon paiement » ; ne paie pas une seconde fois.") from None
    else:
        resultat = _requete(config, "GET", chemin)  # Contrôle seulement, jamais de débit.
    try:
        return enregistrer_paiement(commande.id, resultat)
    except ValueError:
        identifiant = commande.id
        db.session.rollback()
        db.session.execute(update(CommandeAbonnementEspace).where(
            CommandeAbonnementEspace.id == identifiant,
            CommandeAbonnementEspace.statut == "capture_en_cours",
            CommandeAbonnementEspace.fournisseur == "paypal",
        ).values(statut="capture_incertaine", erreur="Le paiement reste à vérifier avant de reprendre ou changer de moyen de paiement."))
        db.session.commit()
        raise


def traiter_notification_paypal(entetes, evenement):
    """Authentifie chez PayPal, puis relit l’achat ; aucune confiance au navigateur."""
    from sqlalchemy import or_, select
    from extensions import db
    from models.espace_personnel import AbonnementEspace, CommandeAbonnementEspace, InscriptionMailsBeta
    config = configuration_paiement()
    webhook_id = os.getenv("PAYPAL_WEBHOOK_ID_ABONNEMENTS", "")
    if not webhook_id or not config["client_id"]:
        raise ValueError("Notifications PayPal non configurées.")
    verification = _requete(config, "POST", "/v1/notifications/verify-webhook-signature", donnees={
        "auth_algo": entetes.get("PAYPAL-AUTH-ALGO"), "cert_url": entetes.get("PAYPAL-CERT-URL"),
        "transmission_id": entetes.get("PAYPAL-TRANSMISSION-ID"),
        "transmission_sig": entetes.get("PAYPAL-TRANSMISSION-SIG"),
        "transmission_time": entetes.get("PAYPAL-TRANSMISSION-TIME"),
        "webhook_id": webhook_id, "webhook_event": evenement})
    if verification.get("verification_status") != "SUCCESS":
        raise ValueError("Notification non authentifiée.")
    nature = evenement.get("event_type")
    if nature not in {"PAYMENT.CAPTURE.COMPLETED", "PAYMENT.CAPTURE.REFUNDED", "PAYMENT.CAPTURE.REVERSED"}:
        return "ignore"
    ressource = evenement.get("resource") or {}
    liens = (ressource.get("supplementary_data") or {}).get("related_ids") or {}
    criteres = []
    if liens.get("order_id"):
        criteres.append(CommandeAbonnementEspace.fournisseur_commande_id == liens["order_id"])
    capture_id = liens.get("capture_id") or (ressource.get("id") if nature != "PAYMENT.CAPTURE.REFUNDED" else None)
    if capture_id:
        criteres.append(CommandeAbonnementEspace.fournisseur_paiement_id == capture_id)
    if not criteres:
        return "autre_paiement"
    commande = CommandeAbonnementEspace.query.filter(or_(*criteres), CommandeAbonnementEspace.sandbox == config["sandbox"],
        CommandeAbonnementEspace.fournisseur == "paypal").first()
    if commande is None:
        return "autre_paiement"
    if nature == "PAYMENT.CAPTURE.COMPLETED":
        if commande.statut in {"rembourse", "revoque"}:
            return "deja_annule"
        return verifier_ou_capturer(commande).statut
    if not commande.fournisseur_paiement_id:
        raise ValueError("Capture à vérifier avant d’annuler l’accès.")
    etat = _requete(config, "GET", "/v2/payments/captures/"+commande.fournisseur_paiement_id)
    if etat.get("id") != commande.fournisseur_paiement_id:
        raise ValueError("Capture différente de l’achat enregistré.")
    annuler = etat.get("status") == "REFUNDED" or (nature == "PAYMENT.CAPTURE.REVERSED" and capture_id == commande.fournisseur_paiement_id)
    if not annuler:
        return "remboursement_partiel_ou_en_attente"
    commande = db.session.execute(select(CommandeAbonnementEspace).where(CommandeAbonnementEspace.id == commande.id).with_for_update().execution_options(populate_existing=True)).scalar_one()
    commande.statut = "rembourse" if nature == "PAYMENT.CAPTURE.REFUNDED" else "revoque"
    abonnement = AbonnementEspace.query.filter_by(utilisateur_id=commande.utilisateur_id).first()
    if abonnement and abonnement.source == "paypal:"+commande.id:
        abonnement.statut, abonnement.date_fin = "inactif", datetime.now(timezone.utc)
        inscription = db.session.get(InscriptionMailsBeta, commande.utilisateur_id)
        if inscription:
            inscription.actif = False
    db.session.commit()
    return commande.statut
