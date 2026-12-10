"""Réparation ciblée, sans modifier l'abonnement et sans relance IA implicite."""
from datetime import datetime, timedelta, timezone
from sqlalchemy import select
from extensions import db
from models.espace_personnel import AbonnementEspace, InscriptionMailsBeta, MailEvenementAbonne, ProfilAstral, UtilisateurEspace
from utils.mails_evenements import planifier_inscription, signature_profil, utc


def sans_tentative(mail):
    return not any((mail.prompt, mail.reponse_brute, mail.date_generation, mail.date_envoi,
                    mail.reference_transport, mail.contenu_texte, mail.contenu_html))


def controler_calendriers():
    """Suspend les rendez-vous désynchronisés, une seule fois ; aucun appel externe."""
    from utils.automatisation_mails_evenements import verifier_destinataire
    maintenant = datetime.now(timezone.utc)
    total = 0
    for inscription in InscriptionMailsBeta.query.filter_by(actif=True).filter(InscriptionMailsBeta.fin > maintenant).all():
        mail = MailEvenementAbonne.query.filter(
            MailEvenementAbonne.utilisateur_id == inscription.utilisateur_id,
            MailEvenementAbonne.cle_evenement.startswith("beta-dec2026:"),
            MailEvenementAbonne.statut.in_(("planifie", "attente_analyse")),
        ).order_by(MailEvenementAbonne.date_prevue).first()
        if mail is None:
            continue
        deja_signale = MailEvenementAbonne.query.filter(
            MailEvenementAbonne.utilisateur_id == inscription.utilisateur_id,
            MailEvenementAbonne.cle_evenement.startswith("beta-dec2026:"),
            MailEvenementAbonne.signature_profil == inscription.signature_profil,
            MailEvenementAbonne.statut == "bloque",
        ).first()
        if deja_signale is not None:
            continue
        try:
            verifier_destinataire(mail, maintenant)
        except ValueError as exc:
            from utils.automatisation_mails_evenements import _transition
            if _transition(mail.id, ("planifie", "attente_analyse"), "bloque", erreur=str(exc)):
                total += 1
    return total


def resynchroniser(email):
    """Accord administratrice explicite ; dates payées et source du paiement conservées."""
    from utils.acces_abonnement import acces_abonnement
    from utils.mails_evenements import _donnees_profil
    compte = db.session.execute(select(UtilisateurEspace).where(
        UtilisateurEspace.email == email.strip().lower()).with_for_update()).scalar_one()
    inscription = db.session.execute(select(InscriptionMailsBeta).where(
        InscriptionMailsBeta.utilisateur_id == compte.id).with_for_update()).scalar_one()
    abonnement = AbonnementEspace.query.filter_by(utilisateur_id=compte.id).one()
    maintenant = datetime.now(timezone.utc)
    if not compte.actif or not inscription.actif or not utc(inscription.debut) <= maintenant < utc(inscription.fin):
        raise ValueError("Inscription indisponible ou période terminée ; aucun droit modifié.")
    if not acces_abonnement(abonnement)["actif"]:
        raise ValueError("L'abonnement n'est pas actif ; aucun droit modifié.")
    profil = ProfilAstral.query.filter_by(utilisateur_id=compte.id).one()
    _donnees_profil(profil)
    avant = {"signature": inscription.signature_profil, "profil_id": inscription.profil_id,
             "date_planification": inscription.date_planification, "debut": inscription.debut, "fin": inscription.fin}
    inscription.profil_id, inscription.signature_profil = profil.id, signature_profil(profil)
    inscription.email_destinataire = compte.email.strip().lower()
    inscription.date_planification = None
    nouveaux = planifier_inscription(inscription)
    db.session.commit()
    print("[RÉPARATION MAILS] Calendrier resynchronisé ; période payée et paiement inchangés.", flush=True)
    return compte, inscription, avant, nouveaux


def rattraper(email, mail_id):
    """Une seule génération/envoi autorisée ; aucune tentative échouée n'est rejouée."""
    from utils.automatisation_mails_evenements import _tracer, traiter_evenement
    mail = db.session.get(MailEvenementAbonne, mail_id)
    compte = UtilisateurEspace.query.filter_by(email=email.strip().lower()).one()
    if not mail or mail.utilisateur_id != compte.id or not mail.cle_evenement.startswith("beta-dec2026:"):
        raise ValueError("Le rendez-vous ne correspond pas au compte ciblé.")
    if mail.statut == "envoye" or mail.date_envoi or mail.reference_transport:
        return {"statut": "deja_envoye", "id": mail.id}
    maintenant = datetime.now(timezone.utc)
    if utc(mail.instant_evenement) > maintenant or maintenant - utc(mail.instant_evenement) > timedelta(days=7):
        raise ValueError("Rattrapage limité à un événement passé depuis moins de sept jours.")
    doublon = MailEvenementAbonne.query.filter(
        MailEvenementAbonne.utilisateur_id == compte.id, MailEvenementAbonne.nature == mail.nature,
        MailEvenementAbonne.id != mail.id,
        MailEvenementAbonne.instant_evenement >= mail.instant_evenement - timedelta(seconds=120),
        MailEvenementAbonne.instant_evenement <= mail.instant_evenement + timedelta(seconds=120),
        ((MailEvenementAbonne.date_envoi.isnot(None)) | (MailEvenementAbonne.reference_transport.isnot(None))),
    ).first()
    if doublon:
        raise ValueError("Cet événement possède déjà une remise au transport ; aucun doublon envoyé.")
    if mail.statut not in {"bloque", "expire", "attente_analyse", "planifie"} or not sans_tentative(mail):
        raise ValueError("Une tentative existe déjà. Résultat conservé ; aucune relance automatique.")
    compte, inscription, avant, nouveaux = resynchroniser(email)
    mail = db.session.get(MailEvenementAbonne, mail_id)
    _tracer(mail, "autorisation_rattrapage.json", {"demande": "Cécile : corriger Marion et lui envoyer son mail",
        "date": maintenant, "ancien_calendrier": avant, "ancien_statut": mail.statut,
        "ancienne_erreur": mail.erreur, "date_prevue_initiale": mail.date_prevue,
        "expiration_initiale": mail.expire_le, "nouvelle_signature": inscription.signature_profil})
    # L'échéance initiale est conservée : un redémarrage ne déclenchera pas un rattrapage automatique.
    mail.profil_id, mail.signature_profil = inscription.profil_id, inscription.signature_profil
    mail.statut, mail.erreur = "planifie", None
    db.session.commit()
    statut = traiter_evenement(mail.id, autorisation_rattrapage=True)
    return {"statut": statut, "id": mail.id, "rendez_vous_ajoutes": nouveaux}
