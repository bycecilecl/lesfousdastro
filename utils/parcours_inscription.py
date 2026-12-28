"""Suivi d'inscription : une relance, aucun appel IA et aucune action à l'import."""
from datetime import timedelta, timezone
import os
from uuid import uuid4

from sqlalchemy import String, and_, cast, delete, inspect, literal, select, update

from extensions import db
from models.espace_personnel import SuiviInscriptionEspace, UtilisateurEspace, utcnow

DELAI_RELANCE = timedelta(hours=48)
DELAI_NETTOYAGE = timedelta(days=30)


def utc(date):
    return date.replace(tzinfo=timezone.utc) if date and date.tzinfo is None else date


def stockage_pret():
    return inspect(db.session.get_bind(mapper=SuiviInscriptionEspace)).has_table(SuiviInscriptionEspace.__tablename__)


def automatique_actif():
    return bool(os.getenv("RAILWAY_ENVIRONMENT_ID")) and os.getenv("INSCRIPTIONS_AUTOMATIQUES_ACTIVES", "0").lower() in {"1", "true", "oui"}


def inachevee(utilisateur):
    return bool(utilisateur and utilisateur.actif == 1 and not utilisateur.est_administratrice
                and not utilisateur.mot_de_passe_hash and not utilisateur.mot_de_passe_modifie_le
                and not utilisateur.derniere_connexion_le and not utilisateur.derniere_visite_le)


def enregistrer_demande(utilisateur, suite):
    """Appelé uniquement après une demande explicite sur le formulaire public."""
    if not inachevee(utilisateur):
        return None
    if not stockage_pret():
        raise ValueError("L’inscription est temporairement indisponible. Réessaie un peu plus tard.")
    maintenant = utcnow()
    suivi = db.session.get(SuiviInscriptionEspace, utilisateur.id)
    if suivi is None:
        suivi = SuiviInscriptionEspace(utilisateur_id=utilisateur.id,
            email_reference=utilisateur.email, date_demande=maintenant)
        db.session.add(suivi)
    suivi.demande_id = uuid4().hex
    suivi.email_reference = utilisateur.email
    suivi.derniere_demande = maintenant
    suivi.suite = suite[:500]
    suivi.etat_initial = "attente"
    suivi.a_verifier = False
    suivi.verification_raison = None
    suivi.initial_tente_le = suivi.initial_envoye_le = None
    # Une nouvelle demande ne remet jamais à zéro le quota d'une seule relance.
    db.session.commit()
    return suivi.demande_id


def terminer(utilisateur_id):
    if stockage_pret():
        db.session.execute(update(SuiviInscriptionEspace).where(
            SuiviInscriptionEspace.utilisateur_id == utilisateur_id,
            SuiviInscriptionEspace.terminee_le.is_(None),
        ).values(terminee_le=utcnow()), bind_arguments={"mapper": SuiviInscriptionEspace})
        db.session.commit()


def _proteger_suivi(utilisateur_id, raison):
    db.session.execute(update(SuiviInscriptionEspace).where(
        SuiviInscriptionEspace.utilisateur_id == utilisateur_id,
    ).values(a_verifier=True, verification_raison=raison), bind_arguments={"mapper": SuiviInscriptionEspace})
    db.session.commit()


def _transport(email, lien, *, relance=False):
    from utils.email_espace import envoyer_email_avec_analyse
    sujet = "Ton espace t’attend — termine ton inscription" if relance else "Confirme ton adresse et ouvre ton espace"
    if relance:
        texte = (
            "Bonjour,\n\n"
            "Tu as commencé à créer ton espace Les Fous d’Astro, mais ton inscription n’est pas encore terminée.\n\n"
            "Choisis ton mot de passe avec ce lien personnel, valable 24 heures et utilisable une seule fois :\n"
            + lien + "\n\nTu arriveras ensuite directement dans ton espace gratuit. Aucun paiement n’est nécessaire.\n\n"
            "Si tu n’as pas demandé cette inscription, ignore ce message. Une inscription restée vide et non finalisée est effacée après 30 jours sans nouvelle demande.\n"
            "C’est l’unique rappel pour cette inscription.\n"
            "\nCécile — Les Fous d’Astro"
        )
    else:
        texte = (
            "Bonjour,\n\n"
            "Il reste une étape pour ouvrir ton espace Les Fous d’Astro.\n\n"
            "Choisis ton mot de passe avec ce lien personnel, valable 24 heures et utilisable une seule fois :\n"
            + lien + "\n\nTu arriveras ensuite directement dans ton espace gratuit.\n"
            "Tu pourras ensuite souscrire à un abonnement si tu le souhaites.\n\n"
            "Si tu n’as pas demandé cette inscription, ignore ce message.\n\n"
            "Une inscription restée vide et non finalisée est effacée après 30 jours sans nouvelle demande.\n"
            "Tu recevras au maximum un rappel pour terminer cette inscription.\n\n"
            "Cécile CL ✨\n"
            "Les Fous d’Astro"
        )
    return envoyer_email_avec_analyse(destinataire=email, sujet=sujet, contenu_txt=texte, smtp_timeout=15)


def envoyer_initial(app, utilisateur_id, demande_id, lien):
    """Le lien reste en mémoire ; un envoi engagé n'est jamais rejoué automatiquement."""
    with app.app_context():
        try:
            utilisateur = db.session.get(UtilisateurEspace, utilisateur_id)
            suivi = db.session.get(SuiviInscriptionEspace, utilisateur_id)
            if not inachevee(utilisateur) or not suivi or suivi.email_reference != utilisateur.email:
                return
            resultat = db.session.execute(update(SuiviInscriptionEspace).where(
                SuiviInscriptionEspace.utilisateur_id == utilisateur_id,
                SuiviInscriptionEspace.demande_id == demande_id,
                SuiviInscriptionEspace.etat_initial == "attente",
                SuiviInscriptionEspace.terminee_le.is_(None),
            ).values(etat_initial="en_cours", initial_tente_le=utcnow()), bind_arguments={"mapper": SuiviInscriptionEspace})
            db.session.commit()
            if resultat.rowcount != 1:
                return
            reussi = _transport(utilisateur.email, lien)
            db.session.execute(update(SuiviInscriptionEspace).where(
                SuiviInscriptionEspace.utilisateur_id == utilisateur_id,
                SuiviInscriptionEspace.demande_id == demande_id,
                SuiviInscriptionEspace.etat_initial == "en_cours",
            ).values(etat_initial="envoye" if reussi else "incertain",
                     initial_envoye_le=utcnow() if reussi else None), bind_arguments={"mapper": SuiviInscriptionEspace})
            db.session.commit()
        except Exception:
            db.session.rollback()
            app.logger.warning("[INSCRIPTION] Envoi non confirmé ; aucun lien ni destinataire journalisé")
        finally:
            db.session.remove()


def _inventaire(moteur):
    """Inspecte aussi les tables futures : toute donnée liée interdit l'effacement."""
    from sqlalchemy import MetaData, Table
    schema = inspect(moteur)
    ignores = {UtilisateurEspace.__tablename__, SuiviInscriptionEspace.__tablename__,
               "liens_mot_de_passe_espace", "liens_connexion_espace"}
    noms_ids = {"utilisateur_id", "membre_id", "auteur_id", "administratrice_id", "membre_un_id", "membre_deux_id", "ajoutee_par"}
    resultat = []
    for nom in sorted(schema.get_table_names()):
        if nom in ignores:
            continue
        colonnes = schema.get_columns(nom)
        ids = {c["name"] for c in colonnes if c["name"] in noms_ids}
        for fk in schema.get_foreign_keys(nom):
            if fk.get("referred_table") == UtilisateurEspace.__tablename__:
                ids.update(fk["constrained_columns"])
        emails = {c["name"] for c in colonnes if isinstance(c["type"], String) and (
            c["name"].lower() in {"email", "courriel"} or c["name"].lower().endswith("_email") or (
                c["name"].lower().startswith("email_") and getattr(c["type"], "length", None)
                and c["type"].length <= 512))}
        if ids or emails:
            table = Table(nom, MetaData(), autoload_with=moteur, resolve_fks=False)
            resultat.append((table, ids, emails))
    return resultat


def contient_des_donnees(connexion, inventaire, utilisateur):
    from sqlalchemy import func, or_
    email = (utilisateur.email or "").strip().lower()
    for table, ids, emails in inventaire:
        criteres = [table.c[nom] == cast(literal(utilisateur.id), table.c[nom].type) for nom in ids]
        if email:
            criteres.extend(func.lower(table.c[nom]) == email for nom in emails)
        if criteres and connexion.execute(select(literal(1)).select_from(table).where(or_(*criteres)).limit(1)).first() is not None:
            return True
    return False


def relancer(utilisateur_id, *, manuel=False, apercu=False, inventaire=None):
    """Une seule tentative de rappel, automatique ou manuelle, avec relecture avant envoi."""
    from utils.auth_espace import creer_lien_mot_de_passe, labo_local
    from urllib.parse import urlencode
    if not stockage_pret():
        raise ValueError("Le suivi des inscriptions n’est pas disponible.")
    utilisateur = db.session.get(UtilisateurEspace, utilisateur_id)
    if not inachevee(utilisateur):
        _proteger_suivi(utilisateur_id, "compte_complete_ou_inactif")
        raise ValueError("Ce compte n’est pas une inscription inachevée.")
    moteur = db.session.get_bind(mapper=UtilisateurEspace)
    inventaire = _inventaire(moteur) if inventaire is None else inventaire
    with moteur.connect() as connexion:
        protege = contient_des_donnees(connexion, inventaire, utilisateur)
    if protege:
        _proteger_suivi(utilisateur_id, "donnees_ou_historique")
        raise ValueError("Ce compte possède des données ou un historique : il est à vérifier manuellement.")
    suivi = db.session.get(SuiviInscriptionEspace, utilisateur_id)
    if apercu:
        if not manuel or not labo_local():
            raise ValueError("Cet aperçu est réservé à ton local.")
        lien = creer_lien_mot_de_passe(utilisateur, inscription=True, conserver_liens_existants=True)
        return {"statut": "apercu_local", "lien": lien + "?" + urlencode({"suivant": suivi.suite if suivi else "/mon-espace/"})}
    if not os.getenv("RAILWAY_ENVIRONMENT_ID"):
        raise ValueError("Aucun envoi de relance n’est autorisé hors production.")
    if suivi is None:
        if not manuel:
            raise ValueError("Cette inscription ancienne nécessite une reprise manuelle.")
        # Reprise explicite d'une ancienne inscription vide : nouveau délai de 30 jours.
        enregistrer_demande(utilisateur, "/mon-espace/")
        suivi = db.session.get(SuiviInscriptionEspace, utilisateur_id)
        suivi.etat_initial = "historique_inconnu"
        db.session.commit()
    maintenant = utcnow()
    if suivi.email_reference != utilisateur.email or suivi.terminee_le or suivi.etat_relance != "non_tentee":
        raise ValueError("Ce compte a déjà été relancé ou son inscription a changé.")
    if not manuel and utc(suivi.derniere_demande) > maintenant - DELAI_RELANCE:
        return "trop_tot"
    if utc(suivi.derniere_demande) <= maintenant - DELAI_NETTOYAGE:
        return "expiree"
    demande_id = suivi.demande_id
    resultat = db.session.execute(update(SuiviInscriptionEspace).where(
        SuiviInscriptionEspace.utilisateur_id == utilisateur_id,
        SuiviInscriptionEspace.demande_id == suivi.demande_id,
        SuiviInscriptionEspace.etat_relance == "non_tentee",
        SuiviInscriptionEspace.terminee_le.is_(None),
    ).values(etat_relance="en_cours", relance_tentee_le=maintenant), bind_arguments={"mapper": SuiviInscriptionEspace})
    db.session.commit()
    if resultat.rowcount != 1:
        return "deja_engagee"
    # Une relance ne doit pas remplacer un lien demandé récemment par la personne.
    db.session.expire_all()
    utilisateur = db.session.get(UtilisateurEspace, utilisateur_id)
    suivi = db.session.get(SuiviInscriptionEspace, utilisateur_id)
    if not inachevee(utilisateur) or suivi.terminee_le or suivi.email_reference != utilisateur.email or suivi.demande_id != demande_id:
        return "inscription_modifiee"
    lien = creer_lien_mot_de_passe(utilisateur, inscription=True, conserver_liens_existants=True)
    lien += "?" + urlencode({"suivant": suivi.suite})
    try:
        reussi = _transport(utilisateur.email, lien, relance=True)
    except Exception:
        reussi = False
    db.session.execute(update(SuiviInscriptionEspace).where(
        SuiviInscriptionEspace.utilisateur_id == utilisateur_id,
        SuiviInscriptionEspace.demande_id == demande_id,
        SuiviInscriptionEspace.etat_relance == "en_cours",
    ).values(etat_relance="envoyee" if reussi else "incertain",
             relance_envoyee_le=utcnow() if reussi else None), bind_arguments={"mapper": SuiviInscriptionEspace})
    db.session.commit()
    return "envoyee" if reussi else "incertain"


def nettoyer(utilisateur_id, *, inventaire=None):
    """Efface seulement une inscription suivie, sans aucun contenu ni historique."""
    from sqlalchemy import text
    from models.espace_personnel import LienConnexionEspace, LienMotDePasseEspace
    moteur = db.session.get_bind(mapper=UtilisateurEspace)
    if moteur.dialect.name != "postgresql":
        raise ValueError("L’effacement automatique est réservé au serveur de production.")
    inventaire = _inventaire(moteur) if inventaire is None else inventaire
    # Les écritures concurrentes sont bloquées pendant le contrôle et l'effacement.
    # Échec fermé au bout d'une seconde si une autre opération tient un verrou.
    tables = sorted({t.name for t, _, _ in inventaire} | {UtilisateurEspace.__tablename__,
        SuiviInscriptionEspace.__tablename__, LienConnexionEspace.__tablename__, LienMotDePasseEspace.__tablename__})
    citer = moteur.dialect.identifier_preparer.quote
    with moteur.begin() as connexion:
        connexion.execute(text("SET LOCAL lock_timeout = '1s'"))
        connexion.execute(text("SET LOCAL statement_timeout = '3s'"))
        connexion.execute(text("LOCK TABLE " + ", ".join(citer(n) for n in tables) + " IN SHARE ROW EXCLUSIVE MODE"))
        compte = connexion.execute(select(UtilisateurEspace.__table__).where(UtilisateurEspace.id == utilisateur_id)).mappings().first()
        suivi = connexion.execute(select(SuiviInscriptionEspace.__table__).where(SuiviInscriptionEspace.utilisateur_id == utilisateur_id)).mappings().first()
        from types import SimpleNamespace
        utilisateur = SimpleNamespace(**compte) if compte else None
        if not inachevee(utilisateur) or not suivi or suivi["terminee_le"] or suivi["a_verifier"] or suivi["email_reference"] != utilisateur.email:
            if suivi:
                connexion.execute(update(SuiviInscriptionEspace.__table__).where(
                    SuiviInscriptionEspace.utilisateur_id == utilisateur_id).values(
                    a_verifier=True, verification_raison="compte_modifie_ou_complete"))
            return "protege"
        if utc(suivi["derniere_demande"]) > utcnow() - DELAI_NETTOYAGE:
            return "trop_tot"
        if contient_des_donnees(connexion, inventaire, utilisateur):
            connexion.execute(update(SuiviInscriptionEspace.__table__).where(
                SuiviInscriptionEspace.utilisateur_id == utilisateur_id).values(
                a_verifier=True, verification_raison="donnees_ou_historique"))
            return "donnees_presentes"
        maintenant = utcnow()
        for modele in (LienConnexionEspace, LienMotDePasseEspace):
            if connexion.execute(select(modele.id).where(modele.utilisateur_id == utilisateur_id,
                modele.utilise_le.is_(None), modele.expire_le > maintenant).limit(1)).first():
                return "lien_encore_valide"
        # Rien d'autre n'est supprimé : tout lien de données aurait arrêté le parcours.
        for modele in (LienConnexionEspace, LienMotDePasseEspace, SuiviInscriptionEspace):
            connexion.execute(delete(modele.__table__).where(modele.utilisateur_id == utilisateur_id))
        resultat = connexion.execute(delete(UtilisateurEspace.__table__).where(UtilisateurEspace.id == utilisateur_id))
        return "supprimee" if resultat.rowcount == 1 else "absente"


def passer():
    """Lot borné sur les seules inscriptions suivies, jamais sur tous les comptes."""
    if not automatique_actif() or not stockage_pret():
        return {"statut": "desactive"}
    maintenant = utcnow()
    resultat = {"statut": "termine", "relances": 0, "supprimees": 0, "protegees": 0, "incidents": 0}
    inventaire = None
    candidats = db.session.execute(select(SuiviInscriptionEspace.utilisateur_id).where(
        SuiviInscriptionEspace.terminee_le.is_(None),
        SuiviInscriptionEspace.a_verifier.is_(False),
        SuiviInscriptionEspace.derniere_demande <= maintenant - DELAI_NETTOYAGE,
    ).order_by(SuiviInscriptionEspace.utilisateur_id).limit(10)).scalars().all()
    db.session.rollback()
    for identifiant in candidats:
        try:
            if inventaire is None:
                inventaire = _inventaire(db.session.get_bind(mapper=UtilisateurEspace))
            statut = nettoyer(identifiant, inventaire=inventaire)
            resultat["supprimees" if statut == "supprimee" else "protegees"] += 1
        except Exception:
            db.session.rollback()
            resultat["incidents"] += 1
    for identifiant, in db.session.execute(select(SuiviInscriptionEspace.utilisateur_id).where(
        SuiviInscriptionEspace.terminee_le.is_(None), SuiviInscriptionEspace.etat_relance == "non_tentee",
        SuiviInscriptionEspace.a_verifier.is_(False),
        SuiviInscriptionEspace.derniere_demande <= maintenant - DELAI_RELANCE,
        SuiviInscriptionEspace.derniere_demande > maintenant - DELAI_NETTOYAGE,
    ).order_by(SuiviInscriptionEspace.utilisateur_id).limit(10)):
        try:
            if inventaire is None:
                inventaire = _inventaire(db.session.get_bind(mapper=UtilisateurEspace))
            statut = relancer(identifiant, inventaire=inventaire)
            resultat["relances" if statut == "envoyee" else "protegees"] += 1
        except Exception:
            db.session.rollback()
            resultat["incidents"] += 1
    return resultat


def etats_pour_comptes(identifiants):
    """Indicateurs administratifs sans charger ni transmettre les empreintes des mots de passe."""
    if not identifiants:
        return {}
    lignes = db.session.execute(select(UtilisateurEspace.id, UtilisateurEspace.actif,
        UtilisateurEspace.est_administratrice, UtilisateurEspace.derniere_connexion_le,
        UtilisateurEspace.derniere_visite_le, and_(UtilisateurEspace.mot_de_passe_hash.isnot(None),
        UtilisateurEspace.mot_de_passe_hash != "").label("mot_de_passe_defini"),
    ).where(UtilisateurEspace.id.in_(identifiants))).all()
    suivis = {s.utilisateur_id: s for s in SuiviInscriptionEspace.query.filter(
        SuiviInscriptionEspace.utilisateur_id.in_(identifiants)).all()} if stockage_pret() else {}
    resultat = {}
    for identifiant, actif, admin, connexion, visite, mot_de_passe in lignes:
        if admin:
            code, libelle = "admin", "Administratrice"
        elif actif != 1:
            code, libelle = "desactive", "Compte désactivé"
        elif connexion or visite:
            code, libelle = "utilise", "Compte utilisé"
        elif mot_de_passe:
            code, libelle = "premiere_connexion", "Première connexion à faire"
        else:
            code, libelle = "mot_de_passe", "Mot de passe à définir"
        suivi = suivis.get(identifiant)
        resultat[identifiant] = {"code": code, "libelle": libelle,
            "suivi": suivi is not None, "etat_initial": suivi.etat_initial if suivi else None,
            "a_verifier": suivi.a_verifier if suivi else False,
            "etat_relance": suivi.etat_relance if suivi else None,
            "relance_le": suivi.relance_envoyee_le if suivi else None,
            "nettoyage_apres": utc(suivi.derniere_demande) + DELAI_NETTOYAGE if suivi and code == "mot_de_passe" else None,
            "peut_relancer": code == "mot_de_passe" and (not suivi or suivi.etat_relance == "non_tentee")}
    return resultat
