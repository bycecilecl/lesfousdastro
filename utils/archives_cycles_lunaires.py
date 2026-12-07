"""Rassemble les cycles archivés et leurs mails envoyés, sans calcul ni génération."""
from datetime import datetime, timezone
import json
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from flask import url_for
from sqlalchemy import inspect
from sqlalchemy.orm import load_only

from extensions import db
from models.espace_personnel import MailEvenementAbonne


def _utc(instant):
    return instant.replace(tzinfo=timezone.utc) if instant.tzinfo is None else instant.astimezone(timezone.utc)


def _instant_iso(valeur):
    try:
        instant = datetime.fromisoformat(valeur)
        return instant if instant.tzinfo is not None else None
    except (ValueError, TypeError):
        return None


def completer_archives(utilisateur, profil, cycles):
    """Les seuls mails du compte connecté sont joints aux cycles du même profil."""
    for element in cycles:
        element.update(mail=None, mail_url=None, date_envoi_locale=None,
                       debut_utc=_utc(element["cycle"].debut_cycle_utc))
    cycle_courant_url = None
    moteur = db.session.get_bind(mapper=MailEvenementAbonne)
    if not inspect(moteur).has_table(MailEvenementAbonne.__tablename__):
        return sorted(cycles, key=lambda e: e["debut_utc"], reverse=True), cycle_courant_url
    try:
        fuseau = ZoneInfo((profil.fuseau_cycles or profil.fuseau_horaire) if profil else "Europe/Paris")
    except (TypeError, ValueError, ZoneInfoNotFoundError):
        fuseau = ZoneInfo("Europe/Paris")
    # Les prompts, réponses brutes et corps des mails ne sont pas chargés pour la liste.
    mails = MailEvenementAbonne.query.options(load_only(
        MailEvenementAbonne.id, MailEvenementAbonne.profil_id, MailEvenementAbonne.instant_evenement,
        MailEvenementAbonne.date_envoi, MailEvenementAbonne.dossier_json,
    )).filter_by(utilisateur_id=utilisateur.id, nature="rl", statut="envoye").order_by(
        MailEvenementAbonne.instant_evenement.desc(), MailEvenementAbonne.id).all()
    maintenant = datetime.now(timezone.utc)
    for mail in mails:
        debut = _utc(mail.instant_evenement)
        try:
            dossier = json.loads(mail.dossier_json or "{}")
        except (ValueError, TypeError):
            dossier = {}
        if not isinstance(dossier, dict):
            dossier = {}
        date_locale = _instant_iso(dossier.get("evenement_local"))
        if date_locale is None or abs((_utc(date_locale) - debut).total_seconds()) > 120:
            date_locale = debut.astimezone(fuseau)
        rl = dossier.get("RL_active_a_lenvoi")
        fin = _instant_iso(rl.get("fin_locale")) if isinstance(rl, dict) else None
        lien = url_for("abonnement_client.lire_mail", mail_id=mail.id, depuis="cycles-lunaires")
        if (cycle_courant_url is None and profil and mail.profil_id == profil.id
                and fin and debut <= maintenant < _utc(fin)):
            cycle_courant_url = lien
        # Les calculs enregistrés peuvent différer de quelques fractions de seconde.
        # On conserve les deux contenus sur une même carte, sans réécrire le cycle.
        candidats = [e for e in cycles if e.get("cycle") is not None
            and e["cycle"].profil_id == mail.profil_id
            and abs((e["debut_utc"] - debut).total_seconds()) <= 120
            and e.get("mail") is None]
        element = min(candidats, key=lambda e: abs((e["debut_utc"] - debut).total_seconds())) if candidats else None
        if element is None:
            element = {"cycle": None, "theme": None, "interpretation": None,
                       "date_locale": date_locale, "debut_utc": debut}
            cycles.append(element)
        elif element.get("date_locale") is None:
            element["date_locale"] = date_locale
        element.update(mail=mail, mail_url=lien,
            date_envoi_locale=_utc(mail.date_envoi).astimezone(date_locale.tzinfo) if mail.date_envoi else None)
    return sorted(cycles, key=lambda e: e["debut_utc"], reverse=True), cycle_courant_url
