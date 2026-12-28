"""Repères de l'accueil : calcul astronomique et lectures privées, aucun appel IA."""
from datetime import datetime, timezone
from functools import lru_cache
from math import cos, radians
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from flask import current_app
from sqlalchemy import inspect

from extensions import db
from models.espace_personnel import CycleLunaire, InscriptionMailsBeta, MailEvenementAbonne

MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre")
JOURS = ("Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche")
PHASES = (
    ("Autour de la Nouvelle Lune", "🌑"), ("Premier croissant", "🌒"),
    ("Autour du premier quartier", "🌓"), ("Lune gibbeuse croissante", "🌔"),
    ("Autour de la Pleine Lune", "🌕"), ("Lune gibbeuse décroissante", "🌖"),
    ("Autour du dernier quartier", "🌗"), ("Dernier croissant", "🌘"),
)


def _utc(instant):
    return instant.replace(tzinfo=timezone.utc) if instant.tzinfo is None else instant.astimezone(timezone.utc)


@lru_cache(maxsize=192)
def _ciel_au_quart_d_heure(reference):
    from utils.lunaisons import _phase, prochain_instant_lunaison
    instant = datetime.fromisoformat(reference)
    angle = _phase(instant)
    libelle, icone = PHASES[int((angle + 22.5) // 45) % 8]
    phases = [(nature, prochain_instant_lunaison(nature, apres=instant))
              for nature in ("nouvelle_lune", "pleine_lune")]
    return {"libelle": libelle, "icone": icone,
            "eclairement": round((1 - cos(radians(angle))) * 50)}, phases


def reperes_accueil(utilisateur, profil, droits, maintenant=None):
    """Ne réserve ni génération, ni envoi, ni bilan ; ne modifie aucune donnée."""
    instant = _utc(maintenant or datetime.now(timezone.utc))
    try:
        zone = ZoneInfo((profil.fuseau_cycles or profil.fuseau_horaire) if profil else "Europe/Paris")
    except (TypeError, ValueError, ZoneInfoNotFoundError):
        zone = ZoneInfo("Europe/Paris")
    local = instant.astimezone(zone)
    contexte = {"date": local.date().isoformat(), "fuseau": str(zone),
                "date_libelle": f"{JOURS[local.weekday()]} {local.day} {MOIS[local.month - 1]}",
                "lune": None, "rendez_vous": None, "bilan": None}
    candidats = []
    try:
        reference = instant.replace(minute=instant.minute // 15 * 15, second=0, microsecond=0)
        lune, phases = _ciel_au_quart_d_heure(reference.isoformat())
        contexte["lune"] = lune
        for nature, date in phases:
            if date >= instant:
                candidats.append({"nature": nature, "instant": date, "personnel": False})
    except Exception:
        current_app.logger.exception("Phase lunaire de l'accueil indisponible")
    if profil and droits.get("cycle_lunaire"):
        try:
            # La fin d'un cycle enregistré est le retour lunaire suivant.
            # Lire ces dates ne calcule ni n'interprète un nouveau rapport.
            cycles = CycleLunaire.query.filter(
                CycleLunaire.profil_id == profil.id,
                CycleLunaire.fin_cycle_utc > instant,
            ).order_by(CycleLunaire.debut_cycle_utc).limit(2).all()
            for cycle in cycles:
                date = (_utc(cycle.debut_cycle_utc) if _utc(cycle.debut_cycle_utc) >= instant
                        else _utc(cycle.fin_cycle_utc))
                candidats.append({"nature": "rl", "instant": date, "personnel": True})
        except Exception:
            db.session.rollback()
            current_app.logger.exception("Dates lunaires enregistrées indisponibles à l'accueil")
    if droits.get("emails_evenements"):
        try:
            moteur = db.session.get_bind(mapper=MailEvenementAbonne)
            if all(inspect(moteur).has_table(modele.__tablename__)
                   for modele in (MailEvenementAbonne, InscriptionMailsBeta)):
                mails = MailEvenementAbonne.query.filter(
                    MailEvenementAbonne.utilisateur_id == utilisateur.id,
                    MailEvenementAbonne.instant_evenement >= instant,
                    MailEvenementAbonne.statut.in_(("planifie", "attente_analyse", "generation_en_cours", "pret", "envoi_en_cours", "envoye")),
                )
                if droits.get("code") == "accompagnement_astral" and droits.get("date_debut") and droits.get("date_fin"):
                    from utils.mails_boussole import PREFIXES
                    mails = mails.filter(MailEvenementAbonne.cle_evenement.startswith(PREFIXES["accompagnement_astral"]),
                        MailEvenementAbonne.date_prevue >= _utc(droits["date_debut"]),
                        MailEvenementAbonne.date_prevue < _utc(droits["date_fin"]))
                else:
                    inscription = db.session.get(InscriptionMailsBeta, utilisateur.id)
                    if inscription and inscription.actif and _utc(inscription.debut) <= instant < _utc(inscription.fin):
                        mails = mails.filter(MailEvenementAbonne.profil_id == inscription.profil_id,
                            MailEvenementAbonne.signature_profil == inscription.signature_profil,
                            MailEvenementAbonne.date_prevue >= _utc(inscription.debut),
                            MailEvenementAbonne.date_prevue < _utc(inscription.fin))
                    else:
                        mails = None
                if mails is not None:
                    for mail in mails.order_by(MailEvenementAbonne.instant_evenement).limit(3).all():
                        candidats.append({"nature": mail.nature, "instant": _utc(mail.instant_evenement),
                                          "personnel": mail.nature == "rl",
                                          "mail_id": mail.id if mail.statut == "envoye" else None})
        except Exception:
            db.session.rollback()
            current_app.logger.exception("Rendez-vous de l'accueil indisponibles")
    if candidats:
        prochain = min(candidats, key=lambda e: e["instant"])
        # Les deux calculs du même événement peuvent différer d'une seconde.
        # S'il existe, ouvrir le mail envoyé pour cet événement précis.
        mail_envoye = next((e for e in candidats if e.get("mail_id")
                            and e["nature"] == prochain["nature"]
                            and abs((e["instant"] - prochain["instant"]).total_seconds()) <= 120), None)
        prochain = mail_envoye or prochain
        date = prochain["instant"].astimezone(zone)
        libelles = {"nouvelle_lune": "Nouvelle Lune", "pleine_lune": "Pleine Lune", "rl": "Ta Révolution Lunaire"}
        contexte["rendez_vous"] = {**prochain, "libelle": libelles.get(prochain["nature"], "Ton prochain rendez-vous"),
                                    "date": date, "jours": (date.date() - local.date()).days,
                                    "date_libelle": f"{date.day} {MOIS[date.month - 1]} à {date:%H:%M}"}
    if droits.get("bilan_journal_30j"):
        try:
            from utils.suivi_journal import MIN_NOTES_BILAN, notes_de_la_periode, periode_suivi
            # Même fuseau et même fenêtre que « Mon suivi ».
            periode = periode_suivi(utilisateur, (profil.fuseau_cycles if profil else None) or "Europe/Paris", instant)
            nombre = len(notes_de_la_periode(utilisateur.id, periode))
            bilan = periode["existant"]
            contexte["bilan"] = {"periode": periode, "nombre": nombre, "minimum": MIN_NOTES_BILAN,
                                  "jauge": min(nombre, MIN_NOTES_BILAN),
                                  "manquantes": max(0, MIN_NOTES_BILAN - nombre),
                                  "statut": bilan.statut if bilan else None,
                                  "id": bilan.id if bilan else None}
        except Exception:
            db.session.rollback()
            current_app.logger.exception("Progression du bilan de l'accueil indisponible")
    return contexte
