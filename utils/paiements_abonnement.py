"""Une commande d'abonnement, un seul parcours de paiement ouvert à la fois."""
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from extensions import db
from models.espace_personnel import AbonnementEspace, CommandeAbonnementEspace, InscriptionMailsBeta, SouscriptionBoussole, UtilisateurEspace
from utils.invitations_beta import verifier_invitation_beta
from utils.souscription_espace import OFFRE, FORMULES_BETA, CGV_VERSION, configuration_paiement, _requete

MESSAGE_VERIFIER = "Le paiement reste à vérifier dans Mon abonnement. Ne paie pas une seconde fois."


def _verrouiller(identifiant):
    return db.session.execute(select(CommandeAbonnementEspace).where(CommandeAbonnementEspace.id == identifiant)
        .with_for_update().execution_options(populate_existing=True)).scalar_one()


def _configuration(fournisseur):
    if fournisseur == "stripe":
        from utils.stripe_abonnement import configuration_stripe
        config = configuration_stripe()
    elif fournisseur == "paypal":
        config = configuration_paiement()
    else:
        raise ValueError("Choisis un moyen de paiement proposé.")
    if not config["ouvert"]:
        raise ValueError("Ce moyen de paiement n’est pas encore ouvert.")
    return config


def _paypal_non_regle(commande):
    config = configuration_paiement()
    if config["sandbox"] != commande.sandbox:
        raise ValueError(MESSAGE_VERIFIER)
    resultat = _requete(config, "GET", "/v2/checkout/orders/" + commande.fournisseur_commande_id)
    unites = resultat.get("purchase_units") or []
    if (resultat.get("id") != commande.fournisseur_commande_id or len(unites) != 1
            or resultat.get("intent") != "CAPTURE"
            or unites[0].get("custom_id") != commande.id or unites[0].get("reference_id") != commande.id):
        raise ValueError(MESSAGE_VERIFIER)
    montant = unites[0].get("amount") or {}
    try:
        conforme = montant.get("currency_code") == commande.devise == "EUR" and Decimal(str(montant.get("value"))) * 100 == commande.montant_centimes
    except (InvalidOperation, TypeError, ValueError):
        conforme = False
    if not conforme:
        raise ValueError(MESSAGE_VERIFIER)
    paiements = unites[0].get("payments") or {}
    captures = paiements.get("captures") or []
    if not isinstance(captures, list) or any(not isinstance(c, dict) for c in captures):
        raise ValueError(MESSAGE_VERIFIER)
    if resultat.get("status") == "COMPLETED" and any(c.get("status") == "COMPLETED" for c in captures):
        from utils.souscription_espace import enregistrer_paiement
        enregistrer_paiement(commande.id, resultat)
        raise ValueError("Ton paiement est déjà confirmé. Recharge ton abonnement.")
    # PENDING, remboursement et statut inconnu bloquent tout nouvel achat.
    if any(c.get("status") not in {"DECLINED", "FAILED"} for c in captures) or set(paiements) - {"captures"}:
        raise ValueError(MESSAGE_VERIFIER)
    ouvert = resultat.get("status") in {"CREATED", "APPROVED", "PAYER_ACTION_REQUIRED"}
    refuse = resultat.get("status") == "COMPLETED" and bool(captures)
    ferme = resultat.get("status") == "VOIDED" and not captures
    if not (ouvert or refuse or ferme):
        raise ValueError(MESSAGE_VERIFIER)
    return resultat


def _reprendre_ou_fermer(commande, fournisseur, montant):
    """Appelé sous réservation : aucune capture PayPal concurrente n'est permise."""
    meme_achat = commande.fournisseur == fournisseur and commande.montant_centimes == montant
    if commande.fournisseur == "stripe":
        from utils.stripe_abonnement import lire_session, valider_session, expirer_session, url_session, verifier_paiement_stripe
        resultat = lire_session(commande)
        valider_session(commande, resultat)
        if resultat.get("payment_status") == "paid" or resultat.get("status") == "complete":
            verifier_paiement_stripe(commande)
            raise ValueError("Ton paiement est déjà confirmé. Recharge ton abonnement.")
        if meme_achat and resultat.get("status") == "open" and resultat.get("payment_status") == "unpaid":
            return url_session(resultat)
        expirer_session(commande, resultat)
    elif commande.fournisseur == "paypal":
        resultat = _paypal_non_regle(commande)
        paiements = (resultat.get("purchase_units") or [{}])[0].get("payments") or {}
        if meme_achat and resultat.get("status") in {"CREATED", "APPROVED", "PAYER_ACTION_REQUIRED"} and not paiements:
            return True
        # L'intention CAPTURE ne permet pas au navigateur de débiter seul.
        # Les routes de capture refusent la réservation, puis l'ancienne référence.
    else:
        raise ValueError(MESSAGE_VERIFIER)
    return None


def preparer_commande(utilisateur, accepter, formule, fournisseur):
    verifier_invitation_beta(utilisateur)
    config = _configuration(fournisseur)
    if not accepter or formule not in FORMULES_BETA:
        raise ValueError("Choisis ton offre et accepte les conditions avant de continuer.")
    # Partage le verrou du compte avec le checkout mensuel Boussole.
    db.session.execute(select(UtilisateurEspace.id).where(UtilisateurEspace.id == utilisateur.id).with_for_update()).scalar_one()
    from utils.acces_abonnement import acces_abonnement
    abonnement = AbonnementEspace.query.filter_by(utilisateur_id=utilisateur.id).first()
    if acces_abonnement(abonnement)["code"] == "boussole_lunaire":
        raise ValueError("Tu as déjà Boussole. Contacte Cécile pour passer à Espace Astral sans payer deux abonnements en parallèle.")
    from utils.boussole_mensuelle import stockage_pret as boussole_prete
    if boussole_prete():
        mensuel = SouscriptionBoussole.query.filter_by(utilisateur_id=utilisateur.id).first()
        if mensuel and mensuel.statut not in {"canceled", "incomplete_expired"}:
            raise ValueError("Une souscription Boussole est déjà enregistrée. Vérifie-la avant de choisir une autre offre.")
    selection = FORMULES_BETA[formule]
    inscription = db.session.get(InscriptionMailsBeta, utilisateur.id)
    if inscription and inscription.actif:
        raise ValueError("Ton inscription est déjà active. Aucun nouveau paiement nécessaire.")
    commande = db.session.execute(select(CommandeAbonnementEspace).where(
        CommandeAbonnementEspace.utilisateur_id == utilisateur.id,
        CommandeAbonnementEspace.offre == OFFRE,
        CommandeAbonnementEspace.sandbox == config["sandbox"]).with_for_update()
        .execution_options(populate_existing=True)).scalar_one_or_none()
    if commande is None:
        commande = CommandeAbonnementEspace(id=str(uuid4()), utilisateur_id=utilisateur.id, offre=OFFRE,
            montant_centimes=selection["prix_centimes"], devise="EUR", sandbox=config["sandbox"],
            fournisseur=fournisseur, tentative_paiement_id=str(uuid4()), statut="creation_en_cours",
            cgv_version=CGV_VERSION, cgv_acceptees_le=datetime.now(timezone.utc))
        db.session.add(commande)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            raise ValueError("Une autre fenêtre prépare déjà ton paiement. Recharge ton abonnement.") from None
    else:
        if commande.statut not in {"prete", "modification_incertaine", "capture_incertaine"} or not commande.fournisseur_commande_id:
            raise ValueError(MESSAGE_VERIFIER)
        commande.statut = "changement_en_cours"
        db.session.commit()  # Réservation visible par les autres requêtes avant l'appel réseau.
        try:
            reprendre = _reprendre_ou_fermer(commande, fournisseur, selection["prix_centimes"])
            commande = _verrouiller(commande.id)
            if commande.statut != "changement_en_cours":
                raise ValueError(MESSAGE_VERIFIER)
            if reprendre:
                commande.statut, commande.erreur = "prete", None
                commande.cgv_version, commande.cgv_acceptees_le = CGV_VERSION, datetime.now(timezone.utc)
                db.session.commit()
                return commande, reprendre if isinstance(reprendre, str) else None
            commande.fournisseur = fournisseur
            commande.fournisseur_commande_id = None
            commande.montant_centimes = selection["prix_centimes"]
            commande.tentative_paiement_id = str(uuid4())
            commande.cgv_version, commande.cgv_acceptees_le = CGV_VERSION, datetime.now(timezone.utc)
            commande.statut, commande.erreur = "creation_en_cours", None
            db.session.commit()
        except Exception as erreur:
            identifiant = commande.id
            db.session.rollback()
            commande = _verrouiller(identifiant)
            if commande.statut == "changement_en_cours":
                commande.statut, commande.erreur = "verification_requise", MESSAGE_VERIFIER
                db.session.commit()
            raise ValueError(str(erreur) if isinstance(erreur, ValueError) else MESSAGE_VERIFIER) from None
    tentative = commande.tentative_paiement_id
    identifiant = commande.id
    try:
        if fournisseur == "stripe":
            from utils.stripe_abonnement import creer_session, valider_session, url_session
            resultat = creer_session(commande, utilisateur)
            retour = url_session(resultat)
        else:
            resultat = _requete(config, "POST", "/v2/checkout/orders",
                cle="abonnement-" + identifiant + "-" + tentative,
                donnees={"intent": "CAPTURE", "purchase_units": [{"reference_id": identifiant,
                    "custom_id": identifiant, "description": selection["libelle"],
                    "amount": {"currency_code": "EUR", "value": f"{commande.montant_centimes / 100:.2f}"}}],
                    "payment_source": {"paypal": {"experience_context": {"shipping_preference": "NO_SHIPPING", "user_action": "PAY_NOW"}}}})
            retour = None
        reference = resultat.get("id")
        if not isinstance(reference, str) or not reference or len(reference) > 255:
            raise ValueError("La référence de paiement n’a pas été confirmée.")
        commande = _verrouiller(identifiant)
        if commande.fournisseur != fournisseur or commande.tentative_paiement_id != tentative:
            raise ValueError(MESSAGE_VERIFIER)
        if commande.fournisseur_commande_id not in {None, reference}:
            raise ValueError(MESSAGE_VERIFIER)
        commande.fournisseur_commande_id = reference
        if fournisseur == "stripe":
            valider_session(commande, resultat)
        if commande.statut == "creation_en_cours":
            commande.statut, commande.erreur = "prete", None
        db.session.commit()
        return commande, retour
    except Exception:
        db.session.rollback()
        commande = _verrouiller(identifiant)
        if commande.statut == "creation_en_cours" and commande.tentative_paiement_id == tentative:
            commande.statut, commande.erreur = "creation_incertaine", MESSAGE_VERIFIER
            db.session.commit()
        raise ValueError("La préparation du paiement reste à vérifier. Aucun nouvel essai automatique ; contacte Cécile avant de recommencer.") from None


def verifier_commande(commande):
    if commande.fournisseur == "stripe":
        from utils.stripe_abonnement import verifier_paiement_stripe
        return verifier_paiement_stripe(commande)
    if commande.fournisseur != "paypal":
        raise ValueError(MESSAGE_VERIFIER)
    if commande.statut in {"verification_requise", "capture_incertaine", "capture_en_cours"}:
        en_cours = commande.statut == "capture_en_cours"
        try:
            resultat = _paypal_non_regle(commande)
            if en_cours and not ((resultat.get("purchase_units") or [{}])[0].get("payments") or {}).get("captures"):
                # Une capture encore en cours ne peut pas être remplacée sur la seule absence de réponse.
                raise ValueError(MESSAGE_VERIFIER)
        except ValueError:
            db.session.rollback()
            courante = db.session.get(CommandeAbonnementEspace, commande.id, populate_existing=True)
            if courante.statut in {"payee", "active"}:
                return courante
            raise
        commande = _verrouiller(commande.id)
        if commande.statut in {"verification_requise", "capture_incertaine", "capture_en_cours"} and commande.fournisseur == "paypal":
            commande.statut, commande.erreur = "prete", None
            db.session.commit()
            return commande
    from utils.souscription_espace import verifier_ou_capturer
    return verifier_ou_capturer(commande)
