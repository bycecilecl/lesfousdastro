"""Abonnement PayPal mensuel : autorisation externe, paiement vérifié et mois payé.

Aucun débit, appel externe ou envoi à l'import. Un contrat en préparation bloque
l'autre fournisseur, sous le même verrou de compte que Stripe.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import logging
from hashlib import sha256
import os
import re
from urllib.parse import urlencode, urlsplit
from uuid import uuid4

from sqlalchemy import select
from extensions import db
from models.espace_personnel import AbonnementEspace, CommandeAbonnementEspace, RetourBetaMembre, SouscriptionBoussole, TentativePayPalQuittee, UtilisateurEspace
from utils import boussole_mensuelle as commun
from utils.offres_mensuelles_espace import BOUSSOLE, TARIF_BOUSSOLE_HISTORIQUE, offre_mensuelle


def webhook_configure():
    return bool(not commun.configuration()["local"]
        and os.getenv("PAYPAL_CLIENT_ID_LIVE") and os.getenv("PAYPAL_CLIENT_SECRET_LIVE")
        and os.getenv("PAYPAL_WEBHOOK_ID_BOUSSOLE"))


def configuration(formule=BOUSSOLE):
    offre = offre_mensuelle(formule)
    paypal_ouvert = "PAYPAL_" + offre["cle_ouverture"]
    return bool(webhook_configure() and offre["disponible"] and os.getenv(offre["cle_ouverture"]) == "1"
                and os.getenv(paypal_ouvert) == "1" and plan_configure(offre["suffixe_tarif"]).startswith("P-"))


def plan_configure(suffixe):
    return os.getenv("PAYPAL_PLAN_" + suffixe, "")


def plan_du_contrat(ligne):
    if ligne.reference_tarif:
        return ligne.reference_tarif
    # Seuls les abonnements Boussole antérieurs à la migration n'avaient pas de référence stockée.
    return plan_configure("BOUSSOLE") if ligne.formule == BOUSSOLE and ligne.montant_centimes == TARIF_BOUSSOLE_HISTORIQUE else None


def api(methode, chemin, *, donnees=None, cle=None):
    if commun.configuration()["local"]:
        raise ValueError("Les paiements sont proposés uniquement sur le site en ligne.")
    from utils.souscription_espace import _requete
    try:
        return _requete({"sandbox": False, "client_id": os.getenv("PAYPAL_CLIENT_ID_LIVE", "").strip(),
                         "base": "https://api-m.paypal.com"}, methode, chemin, donnees=donnees, cle=cle)
    except Exception as exc:
        # Conserver uniquement les codes du fournisseur, sans clé, corps de
        # requête, coordonnées ni référence du contrat. Le message public ne
        # dépend jamais d'une description libre renvoyée par PayPal.
        reponse = getattr(exc, "response", None)
        codes = []
        if reponse is not None:
            try:
                erreur = reponse.json()
                if isinstance(erreur, dict):
                    candidats = [erreur.get("name")] + [d.get("issue") for d in erreur.get("details", []) if isinstance(d, dict)]
                    codes = [c for c in candidats if isinstance(c, str) and re.fullmatch(r"[A-Z_]{1,100}", c)]
            except (ValueError, TypeError):
                pass
        operation = "annulation" if chemin.endswith("/cancel") else "lecture" if methode == "GET" else "requete"
        logging.getLogger(__name__).warning("[BOUSSOLE] PayPal %s : HTTP %s, codes=%s",
            operation, getattr(reponse, "status_code", "indisponible"), ",".join(codes) or "indisponible")
        if operation == "annulation":
            raise ValueError("PayPal n’a pas confirmé l’annulation de cette tentative. Aucun paiement Stripe n’a été ouvert. Le problème est enregistré pour Cécile.") from None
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


def montant(valeur, centimes):
    try:
        return valeur.get("currency_code") == "EUR" and Decimal(str(valeur.get("value"))) == Decimal(centimes) / 100
    except (InvalidOperation, AttributeError):
        return False


def verifier_plan(plan, reference, centimes, *, nouveau=False):
    cycles = plan.get("billing_cycles") or []
    if (plan.get("id") != reference or (nouveau and plan.get("status") != "ACTIVE")
            or len(cycles) != 1 or cycles[0].get("tenure_type") != "REGULAR"
            or cycles[0].get("total_cycles") != 0
            or cycles[0].get("frequency") != {"interval_unit": "MONTH", "interval_count": 1}
            or not montant((cycles[0].get("pricing_scheme") or {}).get("fixed_price"), centimes)
            or plan.get("quantity_supported") is True
            or Decimal(str((plan.get("payment_preferences") or {}).get("setup_fee", {}).get("value", "0"))) != 0
            or Decimal(str((plan.get("taxes") or {}).get("percentage", "0"))) != 0):
        raise ValueError("Le plan PayPal ne correspond pas au tarif mensuel attendu.")


def approbation(objet):
    url = next((x.get("href") for x in objet.get("links", []) if x.get("rel") == "approve"), "")
    cible = urlsplit(url)
    if cible.scheme != "https" or cible.netloc != "www.paypal.com" or cible.username or cible.password:
        raise ValueError("Le lien d’autorisation PayPal doit être vérifié.")
    return url


def creer(utilisateur, conditions, formule=BOUSSOLE, prix_accepte=None):
    offre = offre_mensuelle(formule)
    if not configuration(formule) or not commun.stockage_pret():
        raise ValueError("La souscription PayPal n’est pas disponible actuellement.")
    if not conditions:
        raise ValueError("Confirme les conditions et le prix du renouvellement mensuel.")
    commun.profil_pret(utilisateur)
    plan = plan_configure(offre["suffixe_tarif"])
    db.session.execute(select(UtilisateurEspace.id).where(UtilisateurEspace.id == utilisateur.id).with_for_update()).scalar_one()
    ligne = commun.trouver(utilisateur.id, verrou=True)
    commun.preparer_fournisseur(ligne, "paypal", offre, plan, utilisateur.email)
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
    commun.verifier_prix_accepte(prix_accepte, ligne.montant_centimes if ligne else offre["centimes"])
    if ligne and ligne.abonnement_paypal:
        distant = api("GET", "/v1/billing/subscriptions/" + identifiant(ligne.abonnement_paypal))
        if distant.get("custom_id") != ligne.id + ":" + ligne.tentative or distant.get("plan_id") != plan_du_contrat(ligne):
            raise ValueError("Le contrat PayPal ne correspond pas à cette souscription.")
        if distant.get("status") in {"APPROVAL_PENDING", "APPROVED"}:
            url = approbation(distant)
            db.session.commit()
            return url
        raise ValueError("Un contrat PayPal existe déjà. Actualise-le avant de souscrire à nouveau.")
    if ligne is None:
        ligne = SouscriptionBoussole(id=str(uuid4()), utilisateur_id=utilisateur.id, tentative=str(uuid4()),
            fournisseur="paypal", email_destinataire=utilisateur.email.strip().lower(),
            conditions_acceptees_le=datetime.now(timezone.utc), statut="preparation")
        commun.definir_tarif(ligne, offre, plan)
        db.session.add(ligne)
    if datetime.now(timezone.utc) - commun.utc(ligne.conditions_acceptees_le) > timedelta(hours=23):
        raise ValueError("La précédente préparation PayPal doit être vérifiée par Cécile avant de recommencer.")
    plan = plan_du_contrat(ligne)
    if not plan:
        raise ValueError("La référence du tarif PayPal est manquante.")
    verifier_plan(api("GET", "/v1/billing/plans/" + plan), plan, ligne.montant_centimes, nouveau=True)
    ligne.reference_tarif = plan
    lid, tentative = ligne.id, ligne.tentative
    db.session.commit()
    objet = api("POST", "/v1/billing/subscriptions", cle=tentative, donnees={
        "plan_id": plan, "custom_id": lid + ":" + tentative,
        "application_context": {"brand_name": "Les Fous d’Astro", "locale": "fr-FR",
            "shipping_preference": "NO_SHIPPING", "user_action": "SUBSCRIBE_NOW",
            "return_url": commun.BASE + "/mon-espace/boussole/paypal/retour",
            "cancel_url": commun.BASE + offre["chemin"] + "?retour=annulation"}})
    ref = identifiant(objet.get("id"))
    objet = api("GET", "/v1/billing/subscriptions/" + ref)
    url = approbation(objet)
    if objet.get("custom_id") != lid + ":" + tentative or objet.get("plan_id") != plan:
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
    if db.session.get(TentativePayPalQuittee, reference) is not None:
        raise ValueError("Cette tentative PayPal a été quittée. Utilise le moyen de paiement choisi dans Mon abonnement.")
    ligne = commun.trouver(uid, verrou=True)
    objet = api("GET", "/v1/billing/subscriptions/" + reference)
    plan = plan_du_contrat(ligne)
    if (ligne.fournisseur != "paypal" or objet.get("id") != reference
            or objet.get("custom_id") != ligne.id + ":" + ligne.tentative
            or not plan or objet.get("plan_id") != plan
            or objet.get("plan_overridden") is True or objet.get("quantity", "1") != "1"
            or (ligne.abonnement_paypal and ligne.abonnement_paypal != reference)):
        raise ValueError("Ce contrat PayPal ne correspond pas à l’abonnement enregistré.")
    if relire_paiement:
        verifier_plan(api("GET", "/v1/billing/plans/" + plan), plan, ligne.montant_centimes)
    ligne.reference_tarif = plan
    ligne.abonnement_paypal, ligne.etat_paypal = reference, objet.get("status")
    etat = ligne.etat_paypal
    info = objet.get("billing_info") or {}
    paiement = info.get("last_payment") or {}
    if relire_paiement and paiement and etat in {"ACTIVE", "CANCELLED", "SUSPENDED", "EXPIRED"}:
        if not montant(paiement.get("amount"), ligne.montant_centimes):
            raise ValueError("Le montant payé doit être vérifié.")
        paye = instant(paiement.get("time"))
        maintenant = datetime.now(timezone.utc)
        query = urlencode({"start_time": (paye - timedelta(seconds=2)).isoformat(), "end_time": maintenant.isoformat()})
        historique = api("GET", "/v1/billing/subscriptions/" + reference + "/transactions?" + query)
        if historique.get("total_pages", 1) > 1:
            raise ValueError("Historique PayPal incomplet ; vérification requise.")
        transactions = [x for x in historique.get("transactions", []) if x.get("status") == "COMPLETED"
            and montant((x.get("amount_with_breakdown") or {}).get("gross_amount"), ligne.montant_centimes)
            and abs((instant(x.get("time")) - paye).total_seconds()) <= 2]
        if len(transactions) != 1:
            raise ValueError("PayPal n’a pas encore confirmé une transaction mensuelle au montant attendu. Réessaie plus tard.")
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
        commun.enregistrer_facture(ligne, fid, paye, fin, paye)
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
    if ligne.statut == "abandonne":
        return ligne
    return synchroniser(ligne.id, ligne.abonnement_paypal)


def abandonner_paiement(utilisateur, tentative):
    """Quitte une autorisation non approuvée en gardant son suivi fournisseur.

    Un retour navigateur ne suffit pas. Le verrou et la tentative du formulaire
    empêchent un ancien onglet d'annuler un autre contrat. Aucun paiement, accès
    ou abonnement déjà approuvé n'est modifié par ce parcours. PayPal ne ferme
    pas cette ressource non approuvée via /cancel : elle reste donc surveillée.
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
                or objet.get("plan_id") != plan_du_contrat(ligne)
                or objet.get("plan_overridden") is True or objet.get("quantity", "1") != "1"):
            raise ValueError("La tentative PayPal ne correspond pas à ton compte.")
        info = objet.get("billing_info") or {}
        if (info.get("last_payment") or info.get("last_failed_payment")
                or any(c.get("cycles_completed", 0) != 0 for c in info.get("cycle_executions", []))):
            raise ValueError("Un paiement PayPal est déjà engagé. Actualise ton abonnement avant de payer autrement.")

    objet = api("GET", "/v1/billing/subscriptions/" + reference)
    verifier(objet)
    if objet.get("status") not in {"APPROVAL_PENDING", "CANCELLED", "EXPIRED"}:
        raise ValueError("La tentative PayPal a déjà été approuvée. Actualise ton abonnement avant de payer autrement.")
    if objet.get("status") == "APPROVAL_PENDING" and objet.get("subscriber"):
        raise ValueError("Une validation PayPal semble engagée. Termine ou ferme la fenêtre PayPal, puis actualise ton abonnement.")
    if db.session.get(TentativePayPalQuittee, reference) is None:
        db.session.add(TentativePayPalQuittee(reference=reference, souscription_id=ligne.id,
            utilisateur_id=utilisateur.id, tentative=ligne.tentative, plan_paypal=objet["plan_id"]))
    ligne.etat_paypal = objet["status"]
    ligne.statut, ligne.annulation_fin_periode = "abandonne", False
    ligne.approbation_paypal = None
    db.session.commit()
    return ligne


def traiter_tentative_quittee(archive):
    """Intercepte une approbation tardive sans créditer le contrat courant.

    Annule son renouvellement lorsqu'il est actif. Si un paiement est déjà
    passé ou la fermeture reste à vérifier, crée une vraie alerte administratrice.
    Aucun remboursement ni nouveau prélèvement n'est lancé ici.
    """
    db.session.execute(select(UtilisateurEspace.id).where(
        UtilisateurEspace.id == archive.utilisateur_id).with_for_update()).scalar_one()
    objet = api("GET", "/v1/billing/subscriptions/" + identifiant(archive.reference))
    if (objet.get("id") != archive.reference or objet.get("custom_id") != archive.souscription_id + ":" + archive.tentative
            or objet.get("plan_id") != archive.plan_paypal):
        raise ValueError("Référence de tentative quittée incohérente.")
    etat = objet.get("status")
    paiement = bool((objet.get("billing_info") or {}).get("last_payment"))
    non_fermee = etat not in {"APPROVAL_PENDING", "CANCELLED", "EXPIRED"}
    if etat in {"ACTIVE", "SUSPENDED"}:
        try:
            api("POST", "/v1/billing/subscriptions/" + archive.reference + "/cancel",
                donnees={"reason": "Tentative de paiement quittee par la cliente avant approbation."})
            fermeture = api("GET", "/v1/billing/subscriptions/" + archive.reference)
            if fermeture.get("id") != archive.reference:
                raise ValueError("Fermeture de tentative à vérifier.")
            non_fermee = fermeture.get("status") not in {"CANCELLED", "EXPIRED"}
            paiement = paiement or bool((fermeture.get("billing_info") or {}).get("last_payment"))
        except ValueError:
            non_fermee = True
    if paiement or non_fermee:
        nature = "paiement" if paiement else "autorisation"
        nonce = sha256(("boussole-quittee:" + archive.reference + ":" + nature).encode()).hexdigest()[:32]
        if RetourBetaMembre.query.filter_by(nonce=nonce).first() is None:
            db.session.add(RetourBetaMembre(utilisateur_id=archive.utilisateur_id,
                objet="Abonnement mensuel : ancienne tentative PayPal à vérifier",
                texte=("Une tentative PayPal quittée avant approbation a été validée tardivement. "
                    + ("Un paiement est signalé par PayPal : vérifier et rembourser si nécessaire. " if paiement else "Aucun paiement confirmé dans cette notification. ")
                    + ("La fermeture du contrat doit être vérifiée. " if non_fermee else "Le contrat ne doit plus se renouveler. ")
                    + "Référence PayPal : " + archive.reference),
                page_concernee="Abonnement mensuel · Paiement à vérifier", nonce=nonce))
    db.session.commit()
    return "tentative_quittee_surveillee"


def resilier(utilisateur):
    ligne = commun.trouver(utilisateur.id)
    if not ligne or ligne.fournisseur != "paypal" or not ligne.abonnement_paypal:
        raise ValueError("Aucun contrat PayPal à résilier.")
    reference = identifiant(ligne.abonnement_paypal)
    objet = api("GET", "/v1/billing/subscriptions/" + reference)
    if objet.get("custom_id") != ligne.id + ":" + ligne.tentative or objet.get("plan_id") != plan_du_contrat(ligne):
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
    if not webhook_configure():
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
    archive = db.session.get(TentativePayPalQuittee, reference)
    if archive is not None:
        return traiter_tentative_quittee(archive)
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
