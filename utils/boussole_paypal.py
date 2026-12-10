"""Abonnement PayPal mensuel : autorisation externe, paiement vérifié et mois payé.

Aucun débit, appel externe ou envoi à l'import. Un contrat en préparation bloque
l'autre fournisseur, sous le même verrou de compte que Stripe.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import os
from urllib.parse import urlencode, urlsplit
from uuid import uuid4

from sqlalchemy import select
from extensions import db
from models.espace_personnel import AbonnementEspace, CommandeAbonnementEspace, FactureBoussole, SouscriptionBoussole, UtilisateurEspace
from utils import boussole_mensuelle as commun


def configuration():
    return bool(not commun.configuration()["local"] and os.getenv("BOUSSOLE_OUVERTE") == "1"
        and os.getenv("PAYPAL_BOUSSOLE_OUVERTE") == "1"
        and os.getenv("PAYPAL_CLIENT_ID_LIVE") and os.getenv("PAYPAL_CLIENT_SECRET_LIVE")
        and os.getenv("PAYPAL_PLAN_BOUSSOLE", "").startswith("P-")
        and os.getenv("PAYPAL_WEBHOOK_ID_BOUSSOLE"))


def api(methode, chemin, *, donnees=None, cle=None):
    if commun.configuration()["local"]:
        raise ValueError("Les paiements sont proposés uniquement sur le site en ligne.")
    from utils.souscription_espace import _requete
    try:
        return _requete({"sandbox": False, "client_id": os.getenv("PAYPAL_CLIENT_ID_LIVE", "").strip(),
                         "base": "https://api-m.paypal.com"}, methode, chemin, donnees=donnees, cle=cle)
    except Exception:
        raise ValueError("PayPal n’a pas confirmé cette opération. Actualise ton abonnement avant de recommencer.") from None


def identifiant(valeur):
    if not isinstance(valeur, str) or not valeur.startswith("I-") or not valeur.replace("-", "").isalnum() or not valeur.isascii():
        raise ValueError("Référence d’abonnement PayPal invalide.")
    return valeur


def instant(valeur):
    try:
        d = datetime.fromisoformat(valeur.replace("Z", "+00:00"))
        if d.tzinfo is None:
            raise ValueError
        return d.astimezone(timezone.utc)
    except (ValueError, TypeError, AttributeError):
        raise ValueError("La date PayPal doit être vérifiée.") from None


def montant(valeur):
    try:
        return valeur.get("currency_code") == "EUR" and Decimal(str(valeur.get("value"))) == Decimal("4.99")
    except (InvalidOperation, AttributeError):
        return False


def verifier_plan(plan):
    cycles = plan.get("billing_cycles") or []
    if (plan.get("id") != os.getenv("PAYPAL_PLAN_BOUSSOLE") or plan.get("status") != "ACTIVE"
            or len(cycles) != 1 or cycles[0].get("tenure_type") != "REGULAR"
            or cycles[0].get("total_cycles") != 0
            or cycles[0].get("frequency") != {"interval_unit": "MONTH", "interval_count": 1}
            or not montant((cycles[0].get("pricing_scheme") or {}).get("fixed_price"))
            or plan.get("quantity_supported") is True
            or Decimal(str((plan.get("payment_preferences") or {}).get("setup_fee", {}).get("value", "0"))) != 0
            or Decimal(str((plan.get("taxes") or {}).get("percentage", "0"))) != 0):
        raise ValueError("Le tarif PayPal doit correspondre à 4,99 € par mois, sans frais supplémentaires.")


def approbation(objet):
    url = next((x.get("href") for x in objet.get("links", []) if x.get("rel") == "approve"), "")
    cible = urlsplit(url)
    if cible.scheme != "https" or cible.netloc != "www.paypal.com" or cible.username or cible.password:
        raise ValueError("Le lien d’autorisation PayPal doit être vérifié.")
    return url


def creer(utilisateur, conditions):
    if not configuration() or not commun.stockage_pret():
        raise ValueError("Le paiement PayPal de Boussole n’est pas encore ouvert.")
    if not conditions:
        raise ValueError("Accepte les conditions et le renouvellement à 4,99 € par mois.")
    commun.profil_pret(utilisateur)
    verifier_plan(api("GET", "/v1/billing/plans/" + os.environ["PAYPAL_PLAN_BOUSSOLE"]))
    db.session.execute(select(UtilisateurEspace.id).where(UtilisateurEspace.id == utilisateur.id).with_for_update()).scalar_one()
    ligne = commun.trouver(utilisateur.id, verrou=True)
    commun.preparer_fournisseur(ligne, "paypal")
    abonnement = AbonnementEspace.query.filter_by(utilisateur_id=utilisateur.id).first()
    from utils.souscription_espace import OFFRE
    if CommandeAbonnementEspace.query.filter(CommandeAbonnementEspace.utilisateur_id == utilisateur.id,
            CommandeAbonnementEspace.offre == OFFRE, CommandeAbonnementEspace.sandbox.is_(False),
            CommandeAbonnementEspace.statut.notin_(("rembourse", "revoque", "active"))).first():
        raise ValueError("Une commande bêta est déjà enregistrée. Vérifie Mon abonnement avant de continuer.")
    if commun.acces_abonnement(abonnement)["actif"]:
        raise ValueError("Tu disposes déjà d’un abonnement actif. Aucun second paiement nécessaire.")
    if ligne and (ligne.fournisseur or "stripe") != "paypal":
        raise ValueError("Un parcours carte existe déjà. Reprends-le ou contacte Cécile avant de changer de moyen de paiement.")
    if ligne and ligne.abonnement_paypal:
        distant = api("GET", "/v1/billing/subscriptions/" + identifiant(ligne.abonnement_paypal))
        if distant.get("status") in {"APPROVAL_PENDING", "APPROVED"}:
            url = approbation(distant)
            db.session.commit()
            return url
        raise ValueError("Un contrat PayPal existe déjà. Actualise-le avant de souscrire à nouveau.")
    if ligne is None:
        ligne = SouscriptionBoussole(id=str(uuid4()), utilisateur_id=utilisateur.id, tentative=str(uuid4()),
            fournisseur="paypal", email_destinataire=utilisateur.email.strip().lower(),
            cgv_version=commun.CGV_VERSION, conditions_acceptees_le=datetime.now(timezone.utc), statut="preparation")
        db.session.add(ligne)
    if datetime.now(timezone.utc) - commun.utc(ligne.conditions_acceptees_le) > timedelta(hours=23):
        raise ValueError("La précédente préparation PayPal doit être vérifiée par Cécile avant de recommencer.")
    lid, tentative = ligne.id, ligne.tentative
    db.session.commit()
    objet = api("POST", "/v1/billing/subscriptions", cle=tentative, donnees={
        "plan_id": os.environ["PAYPAL_PLAN_BOUSSOLE"], "custom_id": lid + ":" + tentative,
        "application_context": {"brand_name": "Les Fous d’Astro", "locale": "fr-FR",
            "shipping_preference": "NO_SHIPPING", "user_action": "SUBSCRIBE_NOW",
            "return_url": commun.BASE + "/mon-espace/boussole/paypal/retour",
            "cancel_url": commun.BASE + "/mon-espace/boussole?retour=annulation"}})
    ref = identifiant(objet.get("id"))
    objet = api("GET", "/v1/billing/subscriptions/" + ref)
    url = approbation(objet)
    if objet.get("custom_id") != lid + ":" + tentative or objet.get("plan_id") != os.environ["PAYPAL_PLAN_BOUSSOLE"]:
        raise ValueError("Le contrat PayPal ne correspond pas à cette souscription.")
    ligne = commun.trouver(utilisateur.id, verrou=True)
    if ligne.tentative != tentative or (ligne.abonnement_paypal and ligne.abonnement_paypal != ref):
        raise ValueError("Une préparation concurrente doit être vérifiée.")
    ligne.abonnement_paypal, ligne.approbation_paypal, ligne.etat_paypal = ref, url, objet.get("status")
    db.session.commit()
    return url


def synchroniser(ligne_id, reference, *, relire_paiement=True):
    reference = identifiant(reference)
    uid = db.session.execute(select(SouscriptionBoussole.utilisateur_id).where(SouscriptionBoussole.id == ligne_id)).scalar_one()
    db.session.execute(select(UtilisateurEspace.id).where(UtilisateurEspace.id == uid).with_for_update()).scalar_one()
    ligne = commun.trouver(uid, verrou=True)
    objet = api("GET", "/v1/billing/subscriptions/" + reference)
    if (ligne.fournisseur != "paypal" or objet.get("id") != reference
            or objet.get("custom_id") != ligne.id + ":" + ligne.tentative
            or objet.get("plan_id") != os.getenv("PAYPAL_PLAN_BOUSSOLE")
            or objet.get("plan_overridden") is True or objet.get("quantity", "1") != "1"
            or (ligne.abonnement_paypal and ligne.abonnement_paypal != reference)):
        raise ValueError("Ce contrat PayPal ne correspond pas à Boussole.")
    verifier_plan(api("GET", "/v1/billing/plans/" + objet["plan_id"]))
    ligne.abonnement_paypal, ligne.etat_paypal = reference, objet.get("status")
    etat = ligne.etat_paypal
    info = objet.get("billing_info") or {}
    paiement = info.get("last_payment") or {}
    if relire_paiement and paiement and etat in {"ACTIVE", "CANCELLED", "SUSPENDED", "EXPIRED"}:
        if not montant(paiement.get("amount")):
            raise ValueError("Le montant payé doit être vérifié.")
        paye = instant(paiement.get("time"))
        maintenant = datetime.now(timezone.utc)
        query = urlencode({"start_time": (paye - timedelta(seconds=2)).isoformat(), "end_time": maintenant.isoformat()})
        historique = api("GET", "/v1/billing/subscriptions/" + reference + "/transactions?" + query)
        if historique.get("total_pages", 1) > 1:
            raise ValueError("Historique PayPal incomplet ; vérification requise.")
        transactions = [x for x in historique.get("transactions", []) if x.get("status") == "COMPLETED"
            and montant((x.get("amount_with_breakdown") or {}).get("gross_amount"))
            and abs((instant(x.get("time")) - paye).total_seconds()) <= 2]
        if len(transactions) != 1:
            raise ValueError("PayPal n’a pas encore confirmé une transaction mensuelle unique de 4,99 €. Réessaie d’actualiser plus tard.")
        fid = "paypal:" + transactions[0]["id"]
        fin = instant(info["next_billing_time"]) if info.get("next_billing_time") else None
        if fin is None and (ligne.fin_payee is None or commun.utc(ligne.fin_payee) <= paye):
            from calendar import monthrange
            cycles = info.get("cycle_executions") or []
            reg = [c for c in cycles if c.get("tenure_type") == "REGULAR"]
            if len(reg) != 1 or not isinstance(reg[0].get("cycles_completed"), int) or reg[0]["cycles_completed"] < 1:
                raise ValueError("La fin de période PayPal doit être vérifiée.")
            origine = instant(objet.get("start_time"))
            nombre = origine.year * 12 + origine.month - 1 + reg[0]["cycles_completed"]
            annee, mois = nombre // 12, nombre % 12 + 1
            fin = origine.replace(year=annee, month=mois, day=min(origine.day, monthrange(annee, mois)[1]))
        fin = fin or commun.utc(ligne.fin_payee)
        if not paye < fin or fin - paye > timedelta(days=32):
            raise ValueError("La période PayPal ne correspond pas à un mois payé.")
        if db.session.get(FactureBoussole, fid) is None:
            db.session.add(FactureBoussole(id=fid, souscription_id=ligne.id, utilisateur_id=uid,
                debut=paye, fin=fin, montant_centimes=499, payee_le=paye))
        if ligne.fin_payee is None or fin > commun.utc(ligne.fin_payee):
            ligne.debut_paye, ligne.fin_payee, ligne.date_planification = paye, fin, None
    ligne.annulation_fin_periode = etat in {"CANCELLED", "EXPIRED"}
    # PayPal arrête le contrat immédiatement ; l'accès au mois déjà payé est conservé.
    ligne.statut = ({"ACTIVE": "active", "SUSPENDED": "past_due", "CANCELLED": "active", "EXPIRED": "active"}
                    .get(etat, "incomplete"))
    commun._appliquer_droits(ligne)
    db.session.commit()
    return ligne


def actualiser(utilisateur):
    ligne = commun.trouver(utilisateur.id)
    if not ligne or ligne.fournisseur != "paypal" or not ligne.abonnement_paypal:
        raise ValueError("La préparation PayPal doit être vérifiée avant de recommencer.")
    return synchroniser(ligne.id, ligne.abonnement_paypal)


def abandonner_paiement(utilisateur, tentative):
    """Ferme chez PayPal une autorisation inachevée, avant de rendre le choix.

    Un retour navigateur ne suffit pas. Le verrou et la tentative du formulaire
    empêchent un ancien onglet d'annuler un autre contrat. Aucun paiement, accès
    ou abonnement déjà approuvé n'est modifié par ce parcours.
    """
    if commun.configuration()["local"] or not commun.stockage_pret():
        raise ValueError("Le choix du paiement est géré uniquement sur le site en ligne.")
    db.session.execute(select(UtilisateurEspace.id).where(
        UtilisateurEspace.id == utilisateur.id).with_for_update()).scalar_one()
    ligne = commun.trouver(utilisateur.id, verrou=True)
    if (not ligne or ligne.fournisseur != "paypal" or not ligne.abonnement_paypal
            or not tentative or ligne.tentative != tentative
            or ligne.debut_paye is not None or ligne.fin_payee is not None):
        raise ValueError("Ce paiement a changé. Actualise ton abonnement avant de choisir un autre moyen.")
    reference = identifiant(ligne.abonnement_paypal)

    def verifier(objet):
        if (objet.get("id") != reference or objet.get("custom_id") != ligne.id + ":" + ligne.tentative
                or objet.get("plan_id") != os.getenv("PAYPAL_PLAN_BOUSSOLE")
                or objet.get("plan_overridden") is True or objet.get("quantity", "1") != "1"):
            raise ValueError("La tentative PayPal ne correspond pas à ton compte.")
        info = objet.get("billing_info") or {}
        if (info.get("last_payment") or info.get("last_failed_payment")
                or any(c.get("cycles_completed", 0) != 0 for c in info.get("cycle_executions", []))):
            raise ValueError("Un paiement PayPal est déjà engagé. Actualise ton abonnement avant de payer autrement.")

    objet = api("GET", "/v1/billing/subscriptions/" + reference)
    verifier(objet)
    if objet.get("status") == "APPROVAL_PENDING":
        api("POST", "/v1/billing/subscriptions/" + reference + "/cancel",
            donnees={"reason": "Paiement non approuvé : choix d’un autre moyen demandé par la cliente."},
            cle="abandon-boussole-" + ligne.tentative)
        objet = api("GET", "/v1/billing/subscriptions/" + reference)
        verifier(objet)
    if objet.get("status") not in {"CANCELLED", "EXPIRED"}:
        raise ValueError("PayPal n’a pas confirmé l’annulation. Le choix reste bloqué pour éviter deux abonnements ; actualise ton abonnement.")
    # Conserve la référence fermée pour les webhooks. Le prochain paiement crée
    # une nouvelle tentative via preparer_fournisseur, sous le même verrou.
    ligne.etat_paypal = objet["status"]
    ligne.statut, ligne.annulation_fin_periode = "canceled", True
    ligne.approbation_paypal = None
    db.session.commit()
    return ligne


def resilier(utilisateur):
    ligne = commun.trouver(utilisateur.id)
    if not ligne or ligne.fournisseur != "paypal" or not ligne.abonnement_paypal:
        raise ValueError("Aucun contrat PayPal à résilier.")
    reference = identifiant(ligne.abonnement_paypal)
    objet = api("GET", "/v1/billing/subscriptions/" + reference)
    if objet.get("custom_id") != ligne.id + ":" + ligne.tentative or objet.get("plan_id") != os.getenv("PAYPAL_PLAN_BOUSSOLE"):
        raise ValueError("Ce contrat ne correspond pas à ton abonnement.")
    if objet.get("status") not in {"CANCELLED", "EXPIRED"}:
        if objet.get("status") not in {"ACTIVE", "SUSPENDED"}:
            raise ValueError("Ce contrat doit être vérifié avant de résilier.")
        api("POST", "/v1/billing/subscriptions/" + reference + "/cancel",
            donnees={"reason": "Arrêt du renouvellement demandé par la cliente depuis son espace."})
    # La résiliation reste possible si une transaction récente attend sa confirmation.
    # Aucune nouvelle période n'est créditée par ce chemin.
    return synchroniser(ligne.id, reference, relire_paiement=False)


def notification(evenement, entetes):
    if not configuration():
        raise ValueError("Notifications PayPal non configurées.")
    verification = api("POST", "/v1/notifications/verify-webhook-signature", donnees={
        "auth_algo": entetes.get("PAYPAL-AUTH-ALGO"), "cert_url": entetes.get("PAYPAL-CERT-URL"),
        "transmission_id": entetes.get("PAYPAL-TRANSMISSION-ID"), "transmission_sig": entetes.get("PAYPAL-TRANSMISSION-SIG"),
        "transmission_time": entetes.get("PAYPAL-TRANSMISSION-TIME"),
        "webhook_id": os.environ["PAYPAL_WEBHOOK_ID_BOUSSOLE"], "webhook_event": evenement})
    if verification.get("verification_status") != "SUCCESS":
        raise ValueError("Notification PayPal non authentifiée.")
    ressource = evenement.get("resource") or {}
    nature = evenement.get("event_type", "")
    reference = ressource.get("id") if nature.startswith("BILLING.SUBSCRIPTION.") else ressource.get("billing_agreement_id")
    if not reference or not str(reference).startswith("I-"):
        return "ignore"
    ligne = SouscriptionBoussole.query.filter_by(abonnement_paypal=reference, fournisseur="paypal").first()
    if ligne is None:
        # La notification peut précéder l'enregistrement de la réponse de création.
        objet = api("GET", "/v1/billing/subscriptions/" + identifiant(reference))
        custom = (objet.get("custom_id") or "").split(":")
        if len(custom) != 2:
            return "autre_paiement"
        ligne = db.session.get(SouscriptionBoussole, custom[0])
        if not ligne or ligne.fournisseur != "paypal" or ligne.tentative != custom[1]:
            return "autre_paiement"
    synchroniser(ligne.id, reference)
    return "synchronise"
