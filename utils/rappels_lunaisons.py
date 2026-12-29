"""Rappels de rédaction J-5 à 9 h Paris."""
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from html import escape
from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError

from extensions import db
from models.espace_personnel import AnalyseLunaison, ReglageRappelsLunaisons, RappelRedactionLunaison, UtilisateurEspace
from utils.analyses_lunaisons import FUSEAU_EDITION, TYPES_LUNAISONS, lunaisons_du_mois, utc


def reglages_prets():
    schema = inspect(db.session.get_bind(mapper=ReglageRappelsLunaisons))
    nom = ReglageRappelsLunaisons.__tablename__
    return schema.has_table(nom) and {"messages_prives_depuis", "feedbacks_depuis"} <= {
        colonne["name"] for colonne in schema.get_columns(nom)
    }


def stockage_pret():
    return reglages_prets() and all(inspect(db.session.get_bind(mapper=m)).has_table(m.__tablename__)
                                   for m in (RappelRedactionLunaison, AnalyseLunaison))


def horaire_rappel(fiche):
    jour = fiche["date_locale"].date() - timedelta(days=5)
    # Construction en heure civile de Paris, même lors d'un changement d'heure.
    return datetime(jour.year, jour.month, jour.day, 9, tzinfo=FUSEAU_EDITION).astimezone(timezone.utc)


@lru_cache(maxsize=12)
def _fiches_mois(mois):
    return tuple(lunaisons_du_mois(mois))


def prochaines_fiches(maintenant):
    local = utc(maintenant).astimezone(FUSEAU_EDITION)
    prochain = (local.replace(day=28) + timedelta(days=4)).replace(day=1)
    return [f for mois in (local.strftime("%Y-%m"), prochain.strftime("%Y-%m"))
            for f in _fiches_mois(mois) if f["instant"] > maintenant]


def analyse_validee(nature, date_utc):
    return db.session.execute(select(AnalyseLunaison.id).where(
        AnalyseLunaison.type_lunaison == nature, AnalyseLunaison.date_utc == date_utc,
        AnalyseLunaison.validee_le.isnot(None), AnalyseLunaison.texte_valide.isnot(None),
        AnalyseLunaison.texte_valide != "",
    )).first() is not None


def compte_administratrice(reglage):
    if not reglage:
        return None
    compte = db.session.get(UtilisateurEspace, reglage.utilisateur_id, populate_existing=True)
    if not compte or not compte.actif or not compte.est_administratrice or not compte.email:
        return None
    return compte


def _destinataire():
    reglage = db.session.get(ReglageRappelsLunaisons, 1, populate_existing=True)
    return compte_administratrice(reglage) if reglage and reglage.actif else None


def preparer_message(fiche, rappel):
    # Origine de production fixe : jamais d'URL issue d'une requête extérieure.
    lien = f"https://lesfousdastro.fr/admin/lunaisons/{fiche['type']}/{fiche['date_utc']}"
    libelle = TYPES_LUNAISONS[fiche["type"]]
    date = fiche["date_locale"].strftime("%d/%m/%Y")
    objet = f"À rédiger : {libelle} du {date}"
    texte = (f"Bonjour Cécile,\n\nLa {libelle} du {date} approche et ton analyse n’est pas encore validée.\n\n"
             f"Rédige-la ou reprends ton brouillon, puis valide-la pour les mails de tes abonnés :\n{lien}\n\n"
             "Si tu l’as validée depuis ce rappel, tu n’as plus rien à faire.\n\n"
             "Cécile CL - Les Fous d'Astro ✨")
    html = (f"<p>Bonjour Cécile,</p><p>La {escape(libelle)} du {date} approche et ton analyse n’est pas encore validée.</p>"
            f'<p><a href="{escape(lien, quote=True)}">Rédiger et valider mon analyse</a></p>'
            "<p>Tu peux reprendre ton brouillon. Si tu l’as validée depuis ce rappel, tu n’as plus rien à faire.</p>"
            "<p>Cécile CL - Les Fous d'Astro ✨</p>")
    return SimpleNamespace(id=rappel.id, objet=objet, contenu_texte=texte, contenu_html=html)


def passer_rappels(maintenant=None):
    """Appelé par le seul worker dédié ; une réservation précède toute remise au transport."""
    if not stockage_pret():
        return {"statut": "stockage_absent"}
    maintenant = utc(maintenant or datetime.now(timezone.utc))
    compte = _destinataire()
    if compte is None:
        return {"statut": "desactive"}
    from utils.transport_mails_evenements import envoyer_evenement, verifier_transport
    nombre = 0
    for fiche in prochaines_fiches(maintenant):
        echeance = horaire_rappel(fiche)
        # Rattrapage possible après une coupure, jusqu'à la veille à 9 h Paris.
        veille = fiche["date_locale"].date() - timedelta(days=1)
        limite = datetime(veille.year, veille.month, veille.day, 9, tzinfo=FUSEAU_EDITION).astimezone(timezone.utc)
        if not echeance <= maintenant < limite or analyse_validee(fiche["type"], fiche["date_utc"]):
            continue
        if RappelRedactionLunaison.query.filter_by(type_lunaison=fiche["type"], date_utc=fiche["date_utc"]).first():
            continue
        verifier_transport()  # Absence de configuration : aucune tentative réservée.
        rappel = RappelRedactionLunaison(id=str(uuid4()), type_lunaison=fiche["type"], date_utc=fiche["date_utc"],
            utilisateur_id=compte.id, destinataire=compte.email.strip().lower(), statut="envoi_en_cours",
            date_prevue=echeance, date_tentative=maintenant)
        db.session.add(rappel)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            continue
        # Relit la validation et le réglage immédiatement avant la remise au transport.
        compte_actuel = _destinataire()
        if (not compte_actuel or compte_actuel.id != rappel.utilisateur_id
                or compte_actuel.email.strip().lower() != rappel.destinataire
                or analyse_validee(fiche["type"], fiche["date_utc"])):
            rappel.statut = "annule"
            db.session.commit()
            continue
        try:
            identifiant = envoyer_evenement(preparer_message(fiche, rappel), rappel.destinataire, notification_administratrice=True)
        except Exception:
            db.session.rollback()
            rappel = db.session.get(RappelRedactionLunaison, rappel.id)
            rappel.statut = "envoi_incertain"
            rappel.erreur = "Remise au transport non confirmée. Aucun renvoi automatique."
            db.session.commit()
        else:
            rappel.identifiant_transport = identifiant
            rappel.statut, rappel.date_envoi = "envoye", datetime.now(timezone.utc)
            db.session.commit()
            nombre += 1
    return {"statut": "actif", "envoyes": nombre}
