"""Profils choisis par les abonnés ; aucune donnée du journal ou du thème recopiée."""
from datetime import timezone
from hashlib import sha256

from flask import g, url_for
from sqlalchemy import and_, inspect, or_

from extensions import db
from models.espace_personnel import (
    AbonnementEspace, CarteNataleMembre, ProfilAstral, ProfilCommunaute, ProfilMembrePartage,
    UtilisateurEspace, utcnow,
)
from utils.acces_abonnement import droits_pour_compte
from utils.auth_espace import utilisateur_connecte


def stockage_pret():
    if not hasattr(g, "profils_membres_prets"):
        schema = inspect(db.session.get_bind(mapper=ProfilMembrePartage))
        g.profils_membres_prets = all(schema.has_table(m.__tablename__) for m in
            (ProfilMembrePartage, ProfilCommunaute, AbonnementEspace))
        if g.profils_membres_prets:
            g.profils_membres_prets = set(ProfilMembrePartage.__table__.c.keys()).issubset(
                c["name"] for c in schema.get_columns(ProfilMembrePartage.__tablename__))
    return g.profils_membres_prets


def acces(utilisateur):
    return bool(utilisateur and utilisateur.actif == 1 and
                (utilisateur.est_administratrice or droits_pour_compte(utilisateur.id).get("actif")))


def critere_abonne():
    """Même échéance que les droits effectifs, utilisable sur un lot de profils."""
    maintenant = utcnow()
    return and_(UtilisateurEspace.actif == 1, or_(UtilisateurEspace.est_administratrice.is_(True), and_(
        AbonnementEspace.formule.in_(("boussole_lunaire", "accompagnement_astral", "beta_accompagnement")),
        AbonnementEspace.statut.in_(("actif", "test")),
        or_(AbonnementEspace.date_debut.is_(None), AbonnementEspace.date_debut <= maintenant),
        or_(AbonnementEspace.date_fin.is_(None), AbonnementEspace.date_fin > maintenant))))


def profils_visibles():
    return ProfilMembrePartage.query.join(UtilisateurEspace,
        UtilisateurEspace.id == ProfilMembrePartage.utilisateur_id).outerjoin(AbonnementEspace,
        AbonnementEspace.utilisateur_id == UtilisateurEspace.id).filter(
            ProfilMembrePartage.visible.is_(True), critere_abonne())


def liens_profils(identifiants):
    """Pas de lien révélant un profil masqué, expiré ou inaccessible au lecteur."""
    if not identifiants or not stockage_pret() or not acces(utilisateur_connecte()):
        return {}
    return {p.utilisateur_id: url_for("profils_membres.fiche", identifiant=p.identifiant)
            for p in profils_visibles().filter(ProfilMembrePartage.utilisateur_id.in_(identifiants)).all()}


def pseudo(utilisateur_id):
    profil = db.session.get(ProfilCommunaute, utilisateur_id)
    return profil.pseudo if profil else "Membre"


def carte_du_membre(utilisateur_id):
    if not inspect(db.session.get_bind(mapper=CarteNataleMembre)).has_table(CarteNataleMembre.__tablename__):
        return None
    return db.session.get(CarteNataleMembre, utilisateur_id)


def reference_carte(carte):
    if carte is None:
        return None
    date = carte.date_modification
    if date.tzinfo is None:
        date = date.replace(tzinfo=timezone.utc)
    version = date.astimezone(timezone.utc).isoformat(timespec="microseconds")
    return sha256((version + "|" + str(carte.taille_octets) + "|" + carte.type_mime).encode()).hexdigest()


def carte_partagee(profil):
    if not profil or not profil.visible or not profil.partager_carte:
        return None
    from utils.cartes_partagees import copie_validee, reference_partagee
    carte = copie_validee(profil.utilisateur_id)
    return carte if carte and profil.carte_reference == reference_partagee(carte) else None


def contact_ouvert(utilisateur_id):
    if not stockage_pret():
        return False
    return profils_visibles().filter(ProfilMembrePartage.utilisateur_id == utilisateur_id,
        ProfilMembrePartage.accepter_messages.is_(True)).first() is not None


def ville_cycles(utilisateur_id):
    """Ne lit que le libellé de ville, jamais les coordonnées ou la naissance."""
    if not inspect(db.session.get_bind(mapper=ProfilAstral)).has_table(ProfilAstral.__tablename__):
        return ""
    ligne = db.session.query(ProfilAstral.ville_cycles).filter_by(utilisateur_id=utilisateur_id).first()
    return (ligne[0] or "").strip() if ligne else ""


def villes_rl_partagees(profils):
    consentements = {p.utilisateur_id: p.ville_rl_reference for p in profils
        if p.visible and p.partager_ville_rl and p.ville_rl_reference}
    if not consentements:
        return {}
    lignes = db.session.query(ProfilAstral.utilisateur_id, ProfilAstral.ville_cycles).filter(
        ProfilAstral.utilisateur_id.in_(consentements)).all()
    return {identifiant: (ville or "").strip() for identifiant, ville in lignes
        if (ville or "").strip() == consentements[identifiant]}


def choix_partage(utilisateur):
    if not acces(utilisateur) or not stockage_pret():
        return {"disponible": False}
    profil = db.session.get(ProfilMembrePartage, utilisateur.id)
    carte = carte_du_membre(utilisateur.id)
    from utils.cartes_partagees import copie_validee, reference_partagee
    copie = copie_validee(utilisateur.id)
    ville = ville_cycles(utilisateur.id)
    return {"disponible": True, "profil": profil, "carte_disponible": carte is not None,
        "carte_preparee": copie is not None, "carte_version": reference_partagee(copie),
        "carte_confirmee": bool(profil and profil.partager_carte and copie and
            profil.carte_reference == reference_partagee(copie)), "ville_rl": ville,
        "ville_rl_confirmee": bool(profil and profil.partager_ville_rl and ville and
            profil.ville_rl_reference == ville)}


def enregistrer_choix_sous_pseudo(utilisateur, formulaire):
    """Prépare les choix dans la transaction du pseudo, sans commit séparé."""
    from uuid import uuid4
    if not acces(utilisateur) or not stockage_pret():
        raise ValueError("Ces choix de partage nécessitent un abonnement actif.")
    partage_carte = formulaire.get("partager_carte") == "1"
    partage_ville = formulaire.get("partager_ville_rl") == "1"
    from utils.cartes_partagees import copie_validee, reference_partagee
    carte = copie_validee(utilisateur.id)
    ville = ville_cycles(utilisateur.id)
    if partage_carte and carte is None:
        raise ValueError("Prépare et vérifie d’abord la version masquée de ta carte avant de la partager.")
    if partage_carte and formulaire.get("carte_reference_affichee") != reference_partagee(carte):
        raise ValueError("La version partagée de ta carte a changé. Recharge la page pour la confirmer.")
    if partage_ville and not ville:
        raise ValueError("Choisis d’abord la ville de tes cycles avant de la partager.")
    if partage_ville and formulaire.get("ville_rl_affichee") != ville:
        raise ValueError("La ville de tes cycles a changé. Recharge la page pour confirmer celle que tu partages.")
    profil = db.session.get(ProfilMembrePartage, utilisateur.id) or ProfilMembrePartage(
        utilisateur_id=utilisateur.id, identifiant=str(uuid4()))
    profil.visible = formulaire.get("profil_visible") == "1"
    profil.partager_carte = partage_carte
    profil.carte_reference = reference_partagee(carte) if partage_carte else None
    profil.partager_ville_rl = partage_ville
    profil.ville_rl_reference = ville if partage_ville else None
    profil.date_modification = utcnow()
    db.session.add(profil)
