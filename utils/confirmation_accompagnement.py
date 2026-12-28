"""Confirmation de souscription conservée à l’identique après le paiement."""
from hashlib import sha256

from sqlalchemy import select, update

from extensions import db
from models.espace_personnel import FactureBoussole
from utils.offres_mensuelles_espace import ACCOMPAGNEMENT, PARIS, prix_affiche


def ajouter_confirmation(facture, ligne):
    if ligne.formule != ACCOMPAGNEMENT or ligne.debut_paye:
        return
    from utils.mails_evenements import utc
    date_paiement = utc(facture.payee_le).astimezone(PARIS).strftime("%d/%m/%Y")
    garantie = ("Tarif de lancement garanti jusqu’au " + ligne.prix_garanti_jusquau.astimezone(PARIS).strftime("%d/%m/%Y") + ".\n"
                if ligne.prix_garanti_jusquau else "")
    reference = ligne.abonnement_paypal or ligne.abonnement_stripe
    facture.confirmation_email = ligne.email_destinataire
    facture.confirmation_statut = "a_envoyer"
    facture.confirmation_texte = (
        "Les Fous d’Astro — Confirmation de ton abonnement Accompagnement Astral\n\n"
        f"Premier paiement confirmé le {date_paiement}. Contrat {reference}.\n"
        f"Prix total par mois : {prix_affiche(facture.montant_centimes)} € TTC. "
        f"Prélèvement mensuel automatique avec {ligne.fournisseur.title()}, résiliable à tout moment.\n"
        f"{garantie}\n"
        "Ton abonnement comprend les mails lunaires, la météo astrale, les transits personnels interprétés, "
        "le bilan de ton journal (à partir de cinq notes sur 30 jours), le suivi des mécanismes et la communauté. "
        "Le rapport de Révolution Solaire est vendu séparément. Ton autorisation détermine si tes notes nourrissent tes mails.\n\n"
        "Pour arrêter les prochains prélèvements, ouvre Mon abonnement et choisis Arrêter le renouvellement. "
        "Tu gardes l’accès jusqu’à la fin de la période payée, puis ton compte gratuit et tes archives.\n"
        "https://lesfousdastro.fr/mon-espace/abonnement\n\n"
        "Tu as demandé l’accès immédiat. Pour exercer ton droit de rétractation dans les 14 jours suivant la conclusion "
        "du contrat, utilise Exercer mon droit de rétractation dans ton espace ou envoie une demande claire à "
        "contact@lesfousdastro.fr en précisant ton compte et ce contrat. Le montant éventuellement dû pour le service "
        "fourni avant ta notification est proportionnel à ce qui a été fourni.\n"
        "https://lesfousdastro.fr/mon-espace/accompagnement-astral#retractation-boussole\n\n"
        f"Conditions acceptées : {ligne.cgv_version}. https://lesfousdastro.fr/cgv#accompagnement-astral\n"
        "Les Fous d’Astro · Cécile CL · SIRET 913 234 472 00011 · contact@lesfousdastro.fr\n"
    )


def envoyer_confirmations():
    from flask import current_app
    from utils.transport_mails_evenements import envoyer_message, verifier_transport
    try:
        verifier_transport()
    except ValueError:
        return
    factures = db.session.execute(select(FactureBoussole).where(
        FactureBoussole.confirmation_statut == "a_envoyer").order_by(FactureBoussole.payee_le).limit(10)).scalars().all()
    for facture in factures:
        identifiant, destinataire, texte = facture.id, facture.confirmation_email, facture.confirmation_texte
        prise = db.session.execute(update(FactureBoussole).where(FactureBoussole.id == identifiant,
            FactureBoussole.confirmation_statut == "a_envoyer").values(confirmation_statut="en_cours"))
        db.session.commit()
        if prise.rowcount != 1:
            continue
        try:
            message_id = "contrat-" + sha256(identifiant.encode()).hexdigest()
            envoyer_message(message_id, destinataire, "Ton abonnement Accompagnement Astral", texte)
            statut = "envoyee"
        except Exception as exc:
            statut = "a_verifier"
            current_app.logger.warning("[ABONNEMENTS] Confirmation à vérifier (%s)", type(exc).__name__)
        db.session.execute(update(FactureBoussole).where(FactureBoussole.id == identifiant).values(confirmation_statut=statut))
        db.session.commit()
