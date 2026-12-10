"""Ressenti quotidien privé : six catégories ordonnées, aucun jour implicite ni IA."""
from datetime import date, datetime
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import inspect

from extensions import db
from models.espace_personnel import EtatJournalQuotidien, ProfilAstral, utcnow

ETATS = (
    {"niveau": 1, "code": "au_plus_bas", "libelle": "Au plus bas"},
    {"niveau": 2, "code": "pas_top", "libelle": "Pas top"},
    {"niveau": 3, "code": "ok", "libelle": "It’s OK"},
    {"niveau": 4, "code": "bien", "libelle": "Bien"},
    {"niveau": 5, "code": "au_top", "libelle": "Au top"},
    {"niveau": 6, "code": "extase", "libelle": "L’extase"},
)
PAR_NIVEAU = {etat["niveau"]: etat for etat in ETATS}


def stockage_pret():
    return inspect(db.session.get_bind(mapper=EtatJournalQuotidien)).has_table(EtatJournalQuotidien.__tablename__)


def cadre(utilisateur):
    profil = ProfilAstral.query.filter_by(utilisateur_id=utilisateur.id).first()
    try:
        zone = ZoneInfo((profil.fuseau_cycles or profil.fuseau_horaire) if profil else "Europe/Paris")
    except (ValueError, TypeError, ZoneInfoNotFoundError):
        zone = ZoneInfo("Europe/Paris")
    return datetime.now(zone).date(), str(zone)


def valider_jour(texte, aujourd_hui):
    if not isinstance(texte, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", texte):
        raise ValueError("Choisis une date valide.")
    try:
        jour = date.fromisoformat(texte)
    except ValueError:
        raise ValueError("Choisis une date valide.") from None
    if not date(1900, 1, 1) <= jour <= aujourd_hui:
        raise ValueError("Choisis aujourd’hui ou un jour passé.")
    return jour


def valider_saisie(formulaire):
    try:
        niveau = int(formulaire.get("niveau", ""))
    except (TypeError, ValueError):
        raise ValueError("Choisis comment tu te sens avant d’enregistrer.") from None
    if niveau not in PAR_NIVEAU:
        raise ValueError("Choisis l’un des six états proposés.")
    commentaire = formulaire.get("commentaire", "").strip()
    if len(commentaire) > 500 or "\x00" in commentaire:
        raise ValueError("Garde quelques mots, jusqu’à 500 caractères.")
    return niveau, commentaire or None


def contexte(utilisateur, date_texte=None):
    if not stockage_pret():
        return {"visible": False}
    aujourd_hui, fuseau = cadre(utilisateur)
    jour = valider_jour(date_texte, aujourd_hui) if date_texte is not None else aujourd_hui
    ligne = db.session.get(EtatJournalQuotidien, (utilisateur.id, jour))
    niveau = ligne.niveau if ligne else None
    return {"visible": True, "jour": jour.isoformat(), "date_libelle": jour.strftime("%d/%m/%Y"),
            "aujourd_hui": aujourd_hui.isoformat(), "est_aujourdhui": jour == aujourd_hui,
            "fuseau": fuseau, "existe": ligne is not None, "niveau": niveau,
            "libelle": PAR_NIVEAU[niveau]["libelle"] if niveau is not None else None,
            "commentaire": (ligne.commentaire or "") if ligne else "", "choix": ETATS}


def enregistrer(utilisateur, jour, fuseau, niveau, commentaire, *, modifier_commentaire=True):
    dialecte = db.session.get_bind(mapper=EtatJournalQuotidien).dialect.name
    if dialecte == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    elif dialecte == "sqlite":
        from sqlalchemy.dialects.sqlite import insert
    else:
        raise RuntimeError("Stockage non pris en charge")
    maintenant = utcnow()
    # La clé primaire composée garantit une seule ligne par compte et journée,
    # même lors de deux envois simultanés. La date de création reste conservée.
    requete = insert(EtatJournalQuotidien).values(utilisateur_id=utilisateur.id, date_locale=jour,
        fuseau=fuseau, niveau=niveau, commentaire=commentaire,
        date_creation=maintenant, date_modification=maintenant)
    changements = {"niveau": niveau, "fuseau": fuseau, "date_modification": maintenant}
    # Le formulaire simplifié n'envoie plus de texte. Une modification d'humeur
    # doit conserver les mots éventuellement saisis avec l'ancienne interface.
    if modifier_commentaire:
        changements["commentaire"] = commentaire
    requete = requete.on_conflict_do_update(index_elements=("utilisateur_id", "date_locale"),
        set_=changements)
    db.session.execute(requete)
    db.session.commit()
    db.session.expire_all()


def effacer(utilisateur, jour):
    EtatJournalQuotidien.query.filter_by(utilisateur_id=utilisateur.id, date_locale=jour).delete(synchronize_session=False)
    db.session.commit()
    db.session.expire_all()
