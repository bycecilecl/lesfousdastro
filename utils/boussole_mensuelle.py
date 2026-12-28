"""Souscriptions mensuelles et vérification des paiements Stripe."""
from datetime import datetime, timedelta, timezone
import os
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import inspect, select

from extensions import db
from models.espace_personnel import AbonnementEspace, FactureBoussole, ProfilAstral, SouscriptionBoussole, TentativePayPalQuittee, UtilisateurEspace
from utils.acces_abonnement import acces_abonnement
from utils.mails_evenements import NATURES, _donnees_profil, signature_profil, utc
from utils.offres_mensuelles_espace import BOUSSOLE, TARIF_BOUSSOLE_HISTORIQUE, ajouter_mois, offre_mensuelle, prix_affiche
from utils.stripe_abonnement import _requete, url_session

PORTEE = "boussole_mensuelle_v1"
BASE = "https://lesfousdastro.fr"


def stockage_pret():
    schema = inspect(db.session.get_bind(mapper=SouscriptionBoussole))
    return (all(schema.has_table(m.__tablename__) for m in (SouscriptionBoussole, FactureBoussole, TentativePayPalQuittee))
            and {"formule", "montant_centimes", "reference_tarif", "tarif_lancement", "prix_garanti_jusquau"}
            <= {colonne["name"] for colonne in schema.get_columns(SouscriptionBoussole.__tablename__)}
            and {"formule", "confirmation_texte", "confirmation_email", "confirmation_statut"}
            <= {colonne["name"] for colonne in schema.get_columns(FactureBoussole.__tablename__)})


def configuration(formule=BOUSSOLE):
    production = bool(os.getenv("RAILWAY_ENVIRONMENT_ID")) or os.getenv("APP_ENV") == "production"
    cle = (os.getenv("STRIPE_SECRET_KEY") or os.getenv("STRIPE_LIVE_SECRET_KEY") or "").strip()
    offre = offre_mensuelle(formule)
    return {"ouvert": bool(production and offre["disponible"] and os.getenv(offre["cle_ouverture"], "0") == "1"
             and cle.startswith(("sk_live_", "rk_live_"))
             and os.getenv("STRIPE_PRICE_" + offre["suffixe_tarif"], "").startswith("price_")
             and os.getenv("STRIPE_PORTAL_CONFIGURATION_" + offre["suffixe"], "").startswith("bpc_")
             and os.getenv("STRIPE_WEBHOOK_SECRET_BOUSSOLE", "").startswith("whsec_")),
            "local": not production}


def _api(methode, chemin, **options):
    if configuration()["local"]:
        raise ValueError("Les paiements sont gérés uniquement sur le site en ligne.")
    return _requete(methode, chemin, sandbox=False, **options)


def _id(objet, prefixe):
    valeur = objet.get("id") if isinstance(objet, dict) else objet
    if not isinstance(valeur, str) or not valeur.startswith(prefixe) or not valeur.isascii() or not valeur.replace("_", "").isalnum():
        raise ValueError("Référence Stripe invalide ; aucun accès modifié.")
    return valeur


def _instant(valeur):
    if type(valeur) is not int:
        raise ValueError("Période de facturation manquante.")
    return datetime.fromtimestamp(valeur, timezone.utc)


def trouver(utilisateur_id, verrou=False):
    if not stockage_pret():
        return None
    requete = select(SouscriptionBoussole).where(SouscriptionBoussole.utilisateur_id == utilisateur_id)
    if verrou:
        requete = requete.with_for_update()
    return db.session.execute(requete.execution_options(populate_existing=True)).scalar_one_or_none()


def profil_pret(utilisateur):
    profil = ProfilAstral.query.filter_by(utilisateur_id=utilisateur.id).first()
    if not profil:
        raise ValueError("Complète d’abord ton profil astral et la ville de tes cycles.")
    _donnees_profil(profil)
    return profil


def contexte(utilisateur, formule=None):
    from utils.boussole_paypal import configuration as configuration_paypal
    contrat_existant = trouver(utilisateur.id)
    offre = offre_mensuelle(formule or (contrat_existant.formule if contrat_existant else BOUSSOLE))
    ligne = contrat_existant if contrat_existant and contrat_existant.formule == offre["formule"] else None
    try:
        profil_pret(utilisateur)
        pret = True
    except ValueError:
        pret = False
    profil = ProfilAstral.query.filter_by(utilisateur_id=utilisateur.id).first()
    try:
        fuseau = ZoneInfo((profil.fuseau_cycles or profil.fuseau_horaire) if profil else "Europe/Paris")
    except (ValueError, TypeError, ZoneInfoNotFoundError):
        fuseau = ZoneInfo("Europe/Paris")
    profil_modifie = bool(ligne and ligne.signature_profil and profil
                          and signature_profil(profil) != ligne.signature_profil)
    maintenant = datetime.now(timezone.utc)
    active = bool(ligne and ligne.statut in {"active", "past_due"} and ligne.fin_payee
                  and utc(ligne.fin_payee) > maintenant)
    prochains = []
    if ligne and active:
        from utils.mails_boussole import PREFIXES
        from models.espace_personnel import MailEvenementAbonne
        prochains = MailEvenementAbonne.query.filter(
            MailEvenementAbonne.utilisateur_id == utilisateur.id,
            MailEvenementAbonne.cle_evenement.startswith(PREFIXES[ligne.formule]),
            MailEvenementAbonne.date_prevue >= maintenant,
            MailEvenementAbonne.date_prevue < ligne.fin_payee,
            MailEvenementAbonne.statut.in_(("planifie", "attente_analyse", "pret")),
        ).order_by(MailEvenementAbonne.date_prevue).limit(4).all()
    abonnement = AbonnementEspace.query.filter_by(utilisateur_id=utilisateur.id).first()
    autre = bool(acces_abonnement(abonnement)["actif"] and (not ligne or abonnement.source != "boussole:" + ligne.id))
    changement_bloque = bool(contrat_existant and ligne is None and not contrat_termine(contrat_existant))
    return {"abonnement_autre": autre, "ligne": ligne, "active": active, "profil_pret": pret,
            "offre": offre, "prix_contrat": prix_affiche(ligne.montant_centimes) if ligne else offre["prix"],
            "changement_bloque": changement_bloque,
            "configuration": configuration(offre["formule"]), "stockage_pret": stockage_pret(),
            "prochains": prochains, "natures": NATURES,
            "utc": utc, "fuseau": fuseau, "profil_modifie": profil_modifie,
            "retractation": retractation_enregistree(ligne),
            "paypal_ouvert": configuration_paypal(offre["formule"]),
            "paypal": bool(ligne and ligne.fournisseur == "paypal"),
            "abandon_paypal_possible": bool(ligne and ligne.fournisseur == "paypal"
                and ligne.abonnement_paypal and ligne.etat_paypal == "APPROVAL_PENDING"
                and ligne.statut in {"preparation", "incomplete"}
                and ligne.debut_paye is None and ligne.fin_payee is None),
            "abandon_stripe_possible": bool(ligne and ligne.fournisseur == "stripe"
                and ligne.session_stripe and not ligne.abonnement_stripe
                and ligne.statut in {"preparation", "incomplete"}
                and ligne.debut_paye is None and ligne.fin_payee is None),
            "changer_moyen": bool(ligne and contrat_termine(ligne, maintenant)),
            "contrat": contrat(ligne), "paiement_prepare": bool(ligne and (ligne.session_stripe or ligne.abonnement_paypal))}


def contrat(ligne):
    return (ligne.abonnement_paypal or ligne.abonnement_stripe) if ligne else None


def contrat_termine(ligne, maintenant=None):
    maintenant = maintenant or datetime.now(timezone.utc)
    return ((not ligne.fin_payee or utc(ligne.fin_payee) <= maintenant)
            and (ligne.statut in {"canceled", "incomplete_expired", "abandonne"}
                 or (ligne.fournisseur == "paypal" and ligne.etat_paypal in {"CANCELLED", "EXPIRED"})))


def definir_tarif(ligne, offre, reference):
    ligne.formule, ligne.montant_centimes = offre["formule"], offre["centimes"]
    ligne.reference_tarif, ligne.tarif_lancement = reference, offre["lancement"]
    ligne.prix_garanti_jusquau = None
    ligne.cgv_version = offre["cgv_version"]


def preparer_fournisseur(ligne, fournisseur, offre, reference, email):
    if ligne is None:
        return
    maintenant = datetime.now(timezone.utc)
    if contrat_termine(ligne, maintenant):
        ligne.tentative = str(uuid4())
        ligne.session_stripe = ligne.abonnement_stripe = ligne.client_stripe = None
        ligne.abonnement_paypal = ligne.approbation_paypal = ligne.etat_paypal = None
        ligne.debut_paye = ligne.fin_payee = ligne.date_planification = None
        ligne.profil_id = ligne.signature_profil = None
        ligne.annulation_fin_periode = False
        ligne.conditions_acceptees_le = maintenant
        ligne.email_destinataire = email.strip().lower()
        ligne.fournisseur, ligne.statut = fournisseur, "preparation"
        definir_tarif(ligne, offre, reference)
    if ligne.formule != offre["formule"]:
        raise ValueError("Un abonnement ou une tentative est déjà en cours. Retrouve-le dans Mon abonnement avant de changer de formule.")
    if (ligne.fournisseur or "stripe") != fournisseur:
        raise ValueError("Un parcours de paiement existe déjà avec l’autre moyen. Reprends-le ou contacte Cécile avant de changer, pour éviter deux abonnements.")


def creer_checkout(utilisateur, conditions, formule=BOUSSOLE, prix_accepte=None):
    offre = offre_mensuelle(formule)
    if not configuration(formule)["ouvert"] or not stockage_pret():
        raise ValueError("La souscription n’est pas disponible actuellement.")
    if not conditions:
        raise ValueError("Confirme les conditions et le prix du renouvellement mensuel.")
    profil_pret(utilisateur)
    reference = _id(os.getenv("STRIPE_PRICE_" + offre["suffixe_tarif"]), "price_")
    # Le verrou du compte protège aussi la toute première insertion de souscription.
    db.session.execute(select(UtilisateurEspace.id).where(UtilisateurEspace.id == utilisateur.id).with_for_update()).scalar_one()
    from models.espace_personnel import CommandeAbonnementEspace
    from utils.souscription_espace import OFFRE
    commande_beta = CommandeAbonnementEspace.query.filter(
        CommandeAbonnementEspace.utilisateur_id == utilisateur.id,
        CommandeAbonnementEspace.offre == OFFRE,
        CommandeAbonnementEspace.sandbox.is_(False),
        CommandeAbonnementEspace.statut.notin_(("rembourse", "revoque", "active")),
    ).first()
    if commande_beta:
        raise ValueError("Une ancienne commande bêta reste à vérifier dans Mon abonnement.")
    abonnement = AbonnementEspace.query.filter_by(utilisateur_id=utilisateur.id).first()
    ligne = trouver(utilisateur.id, verrou=True)
    preparer_fournisseur(ligne, "stripe", offre, reference, utilisateur.email)
    if acces_abonnement(abonnement)["actif"] and (not ligne or abonnement.source != "boussole:" + ligne.id):
        raise ValueError("Tu disposes déjà d’un abonnement actif. Contacte Cécile avant de changer de formule.")
    if ligne and ligne.abonnement_stripe:
        raise ValueError("Un abonnement est déjà enregistré. Utilise « Actualiser mon abonnement » pour le vérifier.")
    if ligne and ligne.session_stripe:
        session = _api("GET", "/v1/checkout/sessions/" + _id(ligne.session_stripe, "cs_"))
        _verifier_meta(ligne, session)
        if session.get("status") == "open":
            verifier_prix_accepte(prix_accepte, ligne.montant_centimes)
            db.session.commit()
            return url_session(session)
        if session.get("status") == "complete":
            raise ValueError("Une session a été terminée. Actualise ton abonnement avant de payer à nouveau.")
        if session.get("status") != "expired" or session.get("subscription") or session.get("payment_status") != "unpaid":
            raise ValueError("La précédente session reste à vérifier.")
        if prix_accepte != str(offre["centimes"]):
            ligne.statut = "incomplete_expired"
            db.session.commit()
            verifier_prix_accepte(prix_accepte, offre["centimes"])
        ligne.session_stripe = None
        ligne.tentative = str(uuid4())
        ligne.abonnement_stripe = None
        ligne.conditions_acceptees_le = datetime.now(timezone.utc)
        definir_tarif(ligne, offre, reference)
    if ligne is None:
        ligne = SouscriptionBoussole(id=str(uuid4()), utilisateur_id=utilisateur.id,
            tentative=str(uuid4()), email_destinataire=utilisateur.email.strip().lower(),
            fournisseur="stripe", conditions_acceptees_le=datetime.now(timezone.utc))
        definir_tarif(ligne, offre, reference)
        db.session.add(ligne)
    verifier_prix_accepte(prix_accepte, ligne.montant_centimes)
    if not ligne.reference_tarif and ligne.formule == BOUSSOLE and ligne.montant_centimes == TARIF_BOUSSOLE_HISTORIQUE:
        ligne.reference_tarif = _id(os.getenv("STRIPE_PRICE_BOUSSOLE"), "price_")
    tarif = _api("GET", "/v1/prices/" + _id(ligne.reference_tarif, "price_"))
    if tarif.get("livemode") is not True or tarif.get("active") is not True or not _tarif_valide(tarif, ligne.montant_centimes):
        raise ValueError("Le tarif Stripe doit être vérifié avant de proposer un paiement.")
    # Un appel incertain ne doit pas créer un deuxième prélèvement après expiration
    # de la conservation des clés d'idempotence Stripe (au moins 24 heures).
    if not ligne.session_stripe and datetime.now(timezone.utc) - utc(ligne.conditions_acceptees_le) > timedelta(hours=23):
        raise ValueError("La précédente préparation doit être vérifiée par Cécile avant une nouvelle souscription.")
    ligne.statut = "preparation"
    tentative, identifiant, email = ligne.tentative, ligne.id, ligne.email_destinataire
    texte_prix = prix_affiche(ligne.montant_centimes)
    db.session.commit()
    donnees = {
        "mode": "subscription", "locale": "fr", "payment_method_types[0]": "card",
        "client_reference_id": identifiant, "customer_email": email,
        "success_url": BASE + "/mon-espace/boussole/retour?session_id={CHECKOUT_SESSION_ID}",
        "cancel_url": BASE + offre["chemin"] + "?retour=annulation",
        "line_items[0][price]": tarif["id"],
        "line_items[0][quantity]": 1,
        "custom_text[submit][message]": f"{texte_prix} € chaque mois, renouvellement automatique. Résiliation depuis Mon abonnement, avec accès jusqu’à la fin du mois payé.",
    }
    for racine in ("metadata", "subscription_data[metadata]"):
        for cle, valeur in {"portee": PORTEE, "souscription": identifiant,
                            "utilisateur": str(utilisateur.id), "tentative": tentative}.items():
            donnees[f"{racine}[{cle}]"] = valeur
    resultat = _api("POST", "/v1/checkout/sessions", donnees=donnees, cle="boussole-checkout-" + tentative)
    session_id = _id(resultat.get("id"), "cs_")
    url = url_session(resultat)
    ligne = trouver(utilisateur.id, verrou=True)
    if ligne.tentative != tentative or (ligne.session_stripe and ligne.session_stripe != session_id):
        raise ValueError("La session est à vérifier ; ne paie pas une seconde fois.")
    ligne.session_stripe = session_id
    db.session.commit()
    return url


def abandonner_checkout(utilisateur, tentative):
    """Ferme une session Stripe impayée, puis rend le choix du fournisseur."""
    if configuration()["local"] or not stockage_pret():
        raise ValueError("Le choix du paiement est géré uniquement sur le site en ligne.")
    db.session.execute(select(UtilisateurEspace.id).where(
        UtilisateurEspace.id == utilisateur.id).with_for_update()).scalar_one()
    ligne = trouver(utilisateur.id, verrou=True)
    if (not ligne or ligne.fournisseur != "stripe" or not tentative or ligne.tentative != tentative
            or not ligne.session_stripe or ligne.abonnement_stripe
            or ligne.debut_paye is not None or ligne.fin_payee is not None):
        raise ValueError("Ce paiement a changé. Actualise ton abonnement avant de choisir un autre moyen.")
    sid = _id(ligne.session_stripe, "cs_")

    def verifier(session):
        _verifier_meta(ligne, session)
        if (session.get("id") != sid or session.get("client_reference_id") != ligne.id
                or session.get("mode") != "subscription"):
            raise ValueError("Cette page Stripe ne correspond pas à ton compte.")
        if session.get("subscription") or session.get("payment_status") != "unpaid":
            raise ValueError("Un paiement Stripe est déjà engagé. Actualise ton abonnement avant de payer autrement.")

    session = _api("GET", "/v1/checkout/sessions/" + sid)
    verifier(session)
    if session.get("status") == "open":
        _api("POST", "/v1/checkout/sessions/" + sid + "/expire", cle="boussole-expire-" + ligne.tentative)
        session = _api("GET", "/v1/checkout/sessions/" + sid)
        verifier(session)
    if session.get("status") != "expired":
        raise ValueError("Cette page Stripe n’est pas encore fermée. Actualise ton abonnement avant de payer autrement.")
    # L'ancienne page ne peut plus être payée. Une nouvelle tentative sera
    # créée sous verrou lors du choix suivant, avec ses propres métadonnées.
    ligne.statut, ligne.annulation_fin_periode = "abandonne", False
    db.session.commit()
    return ligne


def _verifier_meta(ligne, objet):
    meta = objet.get("metadata") or {}
    if (ligne.fournisseur != "stripe" or objet.get("livemode") is not True or meta.get("portee") != PORTEE
            or meta.get("souscription") != ligne.id or meta.get("tentative") != ligne.tentative
            or meta.get("utilisateur") != str(ligne.utilisateur_id)):
        raise ValueError("Ce paiement ne correspond pas à cette souscription.")


def verifier_prix_accepte(prix_accepte, centimes):
    if prix_accepte != str(centimes):
        raise ValueError("Le prix doit être confirmé. Recharge la page et vérifie le tarif affiché.")


def _tarif_valide(prix, centimes):
    recurrence = prix.get("recurring") or {}
    return (prix.get("currency") == "eur" and prix.get("unit_amount") == centimes
            and recurrence.get("interval") == "month" and recurrence.get("interval_count") == 1)


def enregistrer_facture(ligne, identifiant, debut, fin, payee_le):
    if ligne.tarif_lancement and ligne.prix_garanti_jusquau is None:
        ligne.prix_garanti_jusquau = ajouter_mois(debut, 12)
    if db.session.get(FactureBoussole, identifiant) is None:
        from utils.confirmation_accompagnement import ajouter_confirmation
        facture = FactureBoussole(id=identifiant, souscription_id=ligne.id, utilisateur_id=ligne.utilisateur_id,
            formule=ligne.formule, debut=debut, fin=fin, montant_centimes=ligne.montant_centimes, payee_le=payee_le)
        ajouter_confirmation(facture, ligne)
        db.session.add(facture)
    if ligne.fin_payee is None or fin > utc(ligne.fin_payee):
        ligne.debut_paye, ligne.fin_payee, ligne.date_planification = debut, fin, None


def _appliquer_droits(ligne):
    maintenant = datetime.now(timezone.utc)
    compte = db.session.get(UtilisateurEspace, ligne.utilisateur_id)
    abonnement = AbonnementEspace.query.filter_by(utilisateur_id=ligne.utilisateur_id).first()
    source = "boussole:" + ligne.id
    active = bool(compte and compte.actif == 1 and ligne.statut in {"active", "past_due"}
                  and ligne.fin_payee and utc(ligne.fin_payee) > maintenant)
    if active:
        # Un upgrade ou un droit offert par Cécile n'est jamais écrasé par un ancien webhook.
        if abonnement and abonnement.source != source and acces_abonnement(abonnement)["actif"]:
            return
        if abonnement is None:
            abonnement = AbonnementEspace(utilisateur_id=ligne.utilisateur_id)
            db.session.add(abonnement)
        abonnement.formule, abonnement.statut, abonnement.source = ligne.formule, "actif", source
        abonnement.date_debut, abonnement.date_fin = ligne.debut_paye, ligne.fin_payee
    elif abonnement and abonnement.source == source:
        abonnement.statut = "inactif"
        abonnement.date_fin = min(utc(abonnement.date_fin), maintenant) if abonnement.date_fin else maintenant


def synchroniser_abonnement(ligne_id, abonnement_id):
    abonnement_id = _id(abonnement_id, "sub_")
    proprietaire_id = db.session.execute(select(SouscriptionBoussole.utilisateur_id).where(
        SouscriptionBoussole.id == ligne_id)).scalar_one()
    db.session.execute(select(UtilisateurEspace.id).where(UtilisateurEspace.id == proprietaire_id).with_for_update()).scalar_one()
    ligne = db.session.execute(select(SouscriptionBoussole).where(SouscriptionBoussole.id == ligne_id)
        .with_for_update().execution_options(populate_existing=True)).scalar_one()
    if ligne.abonnement_stripe and ligne.abonnement_stripe != abonnement_id:
        raise ValueError("Ancienne souscription ; aucun accès modifié.")
    # Relecture de l'état courant sous verrou, plutôt que réutilisation d'un ancien événement.
    distant = _api("GET", "/v1/subscriptions/" + abonnement_id, parametres={"expand[]": "latest_invoice"})
    _verifier_meta(ligne, distant)
    elements = distant.get("items") or {}
    items = elements.get("data") or []
    if elements.get("has_more") or len(items) != 1:
        raise ValueError("La formule Stripe ne correspond pas au contrat enregistré.")
    item = items[0]
    prix = item.get("price") or {}
    if (not _tarif_valide(prix, ligne.montant_centimes) or item.get("quantity") != 1
            or (ligne.reference_tarif and prix.get("id") != ligne.reference_tarif)):
        raise ValueError("Le tarif Stripe ne correspond pas au contrat enregistré.")
    ligne.reference_tarif = _id(prix, "price_")
    client = _id(distant.get("customer"), "cus_")
    if ligne.client_stripe and ligne.client_stripe != client:
        raise ValueError("Le client Stripe a changé ; vérification requise.")
    ligne.abonnement_stripe, ligne.client_stripe = abonnement_id, client
    ligne.statut = distant.get("status") or "incomplete"
    ligne.annulation_fin_periode = distant.get("cancel_at_period_end") is True
    facture = distant.get("latest_invoice") or {}
    if isinstance(facture, dict) and facture.get("status") == "paid" and ligne.statut == "active":
        lignes = facture.get("lines") or {}
        details = lignes.get("data") or []
        parent = (facture.get("parent") or {}).get("subscription_details") or {}
        ref = parent.get("subscription") or facture.get("subscription")
        if (facture.get("livemode") is not True or _id(ref, "sub_") != abonnement_id
                or _id(facture.get("customer"), "cus_") != client
                or facture.get("currency") != "eur" or facture.get("amount_paid") != ligne.montant_centimes
                or facture.get("total") != ligne.montant_centimes or len(details) != 1 or lignes.get("has_more")):
            raise ValueError("La facture doit être vérifiée avant d’ouvrir l’accès.")
        periode = details[0].get("period") or {}
        debut, fin = _instant(periode.get("start")), _instant(periode.get("end"))
        if debut >= fin or debut != _instant(item.get("current_period_start")) or fin != _instant(item.get("current_period_end")):
            raise ValueError("La période payée ne correspond pas au mois courant.")
        enregistrer_facture(ligne, _id(facture.get("id"), "in_"), debut, fin,
                            _instant((facture.get("status_transitions") or {}).get("paid_at")))
    _appliquer_droits(ligne)
    db.session.commit()
    return ligne


def actualiser(utilisateur, session_id=None):
    ligne = trouver(utilisateur.id)
    if ligne and ligne.fournisseur == "paypal":
        from utils.boussole_paypal import actualiser as actualiser_paypal
        return actualiser_paypal(utilisateur)
    if ligne is None:
        raise ValueError("Aucun abonnement mensuel n’est enregistré pour ton compte.")
    if session_id or (not ligne.abonnement_stripe and ligne.session_stripe):
        sid = _id(session_id or ligne.session_stripe, "cs_")
        if sid != ligne.session_stripe:
            raise ValueError("Cette session ne t’appartient pas.")
        distant = _api("GET", "/v1/checkout/sessions/" + sid)
        _verifier_meta(ligne, distant)
        if distant.get("client_reference_id") != ligne.id or distant.get("mode") != "subscription":
            raise ValueError("La session ne correspond pas au contrat enregistré.")
        if distant.get("status") != "complete" or distant.get("payment_status") != "paid":
            raise ValueError("Le premier paiement n’est pas encore confirmé. Aucun débit supplémentaire n’est lancé.")
        return synchroniser_abonnement(ligne.id, distant.get("subscription"))
    if ligne.abonnement_stripe:
        return synchroniser_abonnement(ligne.id, ligne.abonnement_stripe)
    raise ValueError("La préparation reste à vérifier. Contacte Cécile avant de recommencer.")


def resilier(utilisateur):
    ligne = trouver(utilisateur.id)
    if ligne and ligne.fournisseur == "paypal":
        from utils.boussole_paypal import resilier as resilier_paypal
        return resilier_paypal(utilisateur)
    ligne = actualiser(utilisateur)
    if ligne.statut not in {"active", "past_due", "unpaid"}:
        raise ValueError("Cet abonnement n’est plus renouvelé.")
    if ligne.annulation_fin_periode:
        return ligne
    _api("POST", "/v1/subscriptions/" + _id(ligne.abonnement_stripe, "sub_"),
         donnees={"cancel_at_period_end": "true"})
    return synchroniser_abonnement(ligne.id, ligne.abonnement_stripe)


def portail(utilisateur):
    ligne = trouver(utilisateur.id)
    if ligne and ligne.fournisseur == "paypal":
        return "https://www.paypal.com/myaccount/autopay/"
    ligne = actualiser(utilisateur)
    offre = offre_mensuelle(ligne.formule)
    resultat = _api("POST", "/v1/billing_portal/sessions", donnees={
        "customer": _id(ligne.client_stripe, "cus_"), "return_url": BASE + offre["chemin"],
        "configuration": _id(os.getenv("STRIPE_PORTAL_CONFIGURATION_" + offre["suffixe"]), "bpc_")})
    from urllib.parse import urlsplit
    url = resultat.get("url") or ""
    if urlsplit(url).scheme != "https" or urlsplit(url).netloc != "billing.stripe.com":
        raise ValueError("Le portail de facturation n’a pas pu être vérifié.")
    return url


def traiter_notification(contenu, signature):
    import stripe
    evenement = stripe.Webhook.construct_event(contenu, signature,
        os.environ["STRIPE_WEBHOOK_SECRET_BOUSSOLE"].strip(), tolerance=300)
    if evenement.get("livemode") is not True:
        raise ValueError("Les événements de test ne modifient pas les accès réels.")
    nature = evenement.get("type", "")
    objet = evenement["data"]["object"]
    abonnement_id = None
    if nature.startswith("customer.subscription."):
        abonnement_id = objet.get("id")
    elif nature.startswith("invoice."):
        abonnement_id = ((objet.get("parent") or {}).get("subscription_details") or {}).get("subscription") or objet.get("subscription")
    elif nature in {"checkout.session.completed", "checkout.session.async_payment_succeeded"} and objet.get("mode") == "subscription":
        abonnement_id = objet.get("subscription")
    if not abonnement_id:
        return "ignore"
    abonnement_id = _id(abonnement_id, "sub_")
    distant = _api("GET", "/v1/subscriptions/" + abonnement_id)
    meta = distant.get("metadata") or {}
    if meta.get("portee") != PORTEE:
        return "autre_paiement"
    ligne = db.session.get(SouscriptionBoussole, meta.get("souscription", ""))
    if ligne is None or ligne.tentative != meta.get("tentative"):
        return "ancienne_session"
    synchroniser_abonnement(ligne.id, abonnement_id)
    return "synchronise"


def _nonce_retractation(ligne):
    import hashlib
    return hashlib.sha256(("retractation-boussole:" + str(ligne.utilisateur_id) + ":" +
                           (contrat(ligne) or "")).encode()).hexdigest()[:32]


def retractation_enregistree(ligne):
    from models.espace_personnel import RetourBetaMembre
    if not ligne or not contrat(ligne):
        return None
    return RetourBetaMembre.query.filter_by(utilisateur_id=ligne.utilisateur_id,
                                           nonce=_nonce_retractation(ligne)).first()


def enregistrer_retractation(utilisateur):
    from models.espace_personnel import RetourBetaMembre
    from sqlalchemy.exc import IntegrityError
    ligne = trouver(utilisateur.id)
    if not ligne or not contrat(ligne) or not ligne.debut_paye:
        raise ValueError("Aucun contrat mensuel payé n’est enregistré pour ce compte.")
    ancien = retractation_enregistree(ligne)
    if ancien:
        return ancien, False
    maintenant = datetime.now(timezone.utc)
    libelle = offre_mensuelle(ligne.formule)["libelle"]
    retour = RetourBetaMembre(utilisateur_id=utilisateur.id, objet=f"Rétractation de {libelle}",
        page_concernee=f"{libelle} · Rétractation",
        nonce=_nonce_retractation(ligne), date_creation=maintenant,
        texte=(f"Je notifie ma rétractation du contrat {libelle} à {prix_affiche(ligne.montant_centimes)} €/mois.\n"
               f"Compte : {utilisateur.email}\nContrat {ligne.fournisseur} : {contrat(ligne)}\n"
               f"Notification reçue le {maintenant.isoformat()}.\n"
               "Cécile doit traiter la fin du contrat et le remboursement applicable chez le prestataire de paiement."))
    try:
        db.session.add(retour)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        retour = retractation_enregistree(ligne)
        if retour is None:
            raise
        return retour, False
    return retour, True


def accuse_retractation(retour):
    return ("Les Fous d’Astro — Accusé de réception de rétractation\n\n"
            + retour.texte + "\n\nTa notification est enregistrée. Cécile te confirmera son traitement et le remboursement applicable.\n")
