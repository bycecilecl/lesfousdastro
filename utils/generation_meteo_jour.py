"""Météo de l'accueil : préparation unique à la visite, sans journal ni e-mail."""
from datetime import datetime, timezone
import hashlib
import json
import os
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from flask import current_app, url_for
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError

from extensions import db
from models.espace_personnel import MeteoJour, ProfilAstral
from utils.acces_abonnement import droits_pour_compte
from utils.meteo_jour import VERSION_METEO, _json, parametres_meteo, preparer_dossier
from utils.presentation_meteo_jour import decouper_meteo


def actif():
    return os.getenv("METEO_JOUR_ACTIVE", "0") == "1"


def stockage_pret():
    return inspect(db.session.get_bind(mapper=MeteoJour)).has_table(MeteoJour.__tablename__)


def _utc(instant):
    return instant.replace(tzinfo=timezone.utc) if instant.tzinfo is None else instant.astimezone(timezone.utc)


def _cadre(profil):
    try:
        fuseau = ZoneInfo(profil.fuseau_cycles or profil.fuseau_horaire)
    except (ValueError, TypeError, ZoneInfoNotFoundError):
        fuseau = ZoneInfo("Europe/Paris")
    theme = json.loads(profil.theme_natal or "{}")
    if not isinstance(theme, dict) or not theme.get("planetes"):
        raise ValueError("ThemeAbsent")
    empreinte = hashlib.sha256(_json({"theme": theme, "fuseau": str(fuseau)}).encode()).hexdigest()
    return datetime.now(fuseau).date(), str(fuseau), empreinte, theme


def _vue(ligne, date_locale, fuseau, signature, profil_id):
    base = {"visible": True, "date": date_locale.isoformat(), "date_libelle": date_locale.strftime("%d/%m/%Y"),
            "fuseau": fuseau, "etat": "nouvelle", "texte": ""}
    if ligne is None:
        return base
    if ligne.signature_profil != signature or ligne.profil_id != profil_id:
        return {**base, "etat": "profil_modifie"}
    if ligne.statut == "generee":
        return {**base, "etat": "generee", "texte": ligne.texte or "", **decouper_meteo(ligne.texte),
                "journal_url": url_for("espace_personnel.journal", meteo_source=ligne.id,
                                       date=ligne.date_locale.isoformat(), _anchor="page-journal")}
    if ligne.statut == "en_cours":
        anciennete = (datetime.now(timezone.utc) - _utc(ligne.date_creation)).total_seconds()
        return {**base, "etat": "en_cours" if anciennete < 300 else "indisponible"}
    return {**base, "etat": "indisponible"}


def contexte_meteo(utilisateur, profil=None):
    """Lecture uniquement : l'ouverture HTML ne réserve ni ne génère rien."""
    if not actif() or not droits_pour_compte(utilisateur.id).get("meteo_jour"):
        return {"visible": False}
    if not stockage_pret():
        return {"visible": False}
    profil = profil or ProfilAstral.query.filter_by(utilisateur_id=utilisateur.id).first()
    if profil is None or profil.utilisateur_id != utilisateur.id or not profil.theme_natal:
        return {"visible": True, "etat": "profil", "texte": ""}
    try:
        jour, fuseau, signature, _ = _cadre(profil)
    except (ValueError, TypeError):
        return {"visible": True, "etat": "profil", "texte": ""}
    ligne = MeteoJour.query.filter_by(utilisateur_id=utilisateur.id, date_locale=jour).first()
    return _vue(ligne, jour, fuseau, signature, profil.id)


def _trace(ligne, titre, donnees=None, fichier=None):
    contenu = titre + ("\n" + (donnees if isinstance(donnees, str) else _json(donnees)) if donnees is not None else "")
    ligne.journal_execution = (ligne.journal_execution or "") + contenu + "\n"
    db.session.commit()
    print("\n[METEO " + ligne.id + "] " + contenu, flush=True)
    # La base conserve les traces même si le disque éphémère Railway est remplacé.
    try:
        from utils.stockage_espace import racine_privee_espace
        dossier = racine_privee_espace() / "meteos_jour" / str(ligne.utilisateur_id) / ligne.id
        dossier.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(dossier, 0o700)
        with (dossier / "execution.log").open("a", encoding="utf-8") as f:
            os.chmod(dossier / "execution.log", 0o600)
            f.write(contenu + "\n")
        if fichier:
            with (dossier / fichier).open("w", encoding="utf-8") as f:
                os.chmod(dossier / fichier, 0o600)
                f.write(donnees if isinstance(donnees, str) else _json(donnees))
    except (OSError, ValueError):
        current_app.logger.warning("[METEO %s] Copie disque indisponible ; traces conservées en base", ligne.id)


def _generer(ligne, utilisateur, theme):
    identifiant = ligne.id
    try:
        _trace(ligne, "1. Sélection des transits du jour ; aucun journal transmis.")
        dossier, _, selection = preparer_dossier(theme, ligne.date_locale, ligne.fuseau)
        ligne.dossier_json = _json(dossier)
        _trace(ligne, "2. Données envoyées à l’IA", dossier, "dossier.json")
        if not dossier["passages_du_jour"] and not dossier["climat_de_fond"]:
            ligne.statut, ligne.erreur = "indisponible", "AucunTransitRetenu"
            ligne.controle_json = _json(selection)
            db.session.commit()
            return
        courant = ProfilAstral.query.filter_by(utilisateur_id=utilisateur.id).execution_options(populate_existing=True).first()
        if courant is None or courant.id != ligne.profil_id:
            raise ValueError("ProfilModifie")
        jour, _, signature, _ = _cadre(courant)
        if signature != ligne.signature_profil or jour != ligne.date_locale:
            raise ValueError("ProfilOuJourModifie")
        if not actif() or not droits_pour_compte(utilisateur.id).get("meteo_jour"):
            raise ValueError("AbonnementInactif")
        prompt, parametres = parametres_meteo(dossier)
        ligne.prompt, ligne.parametres_json = prompt, _json(parametres)
        _trace(ligne, "3. Prompt complet et paramètres effectifs", parametres, "requete.json")
        cle = (os.getenv("ANTHROPIC_API_KEY") or "").replace("\r", "").replace("\n", "").strip()
        if not cle:
            raise ValueError("ConfigurationIAAbsente")
        from anthropic import Anthropic
        client = Anthropic(api_key=cle, max_retries=0, timeout=180)
        _trace(ligne, "4. Appel IA unique ; aucune relance automatique.")
        reponse = client.messages.create(**parametres)
        ligne.reponse_brute = reponse.model_dump_json(indent=2)
        texte = "\n".join(b.text for b in reponse.content if getattr(b, "type", None) == "text").strip()
        ligne.texte = texte
        ligne.usage_json = _json({"modele": reponse.model, **reponse.usage.model_dump(), "fin": reponse.stop_reason})
        nombre = len(texte.split())
        controle = {**selection, "nombre_mots": nombre, "longueur_demandee": 100 <= nombre <= 150,
                    "reponse_complete": reponse.stop_reason == "end_turn", "texte_non_vide": bool(texte),
                    # La cible éditoriale reste tracée, sans masquer une réponse complète.
                    "nombre_caracteres": len(texte), "longueur_cible_indicative": True,
                    "format_affichable": bool(texte) and len(texte) <= 12000}
        ligne.controle_json = _json(controle)
        _trace(ligne, "5. Réponse brute", ligne.reponse_brute, "reponse_brute.json")
        _trace(ligne, "6. Tokens", json.loads(ligne.usage_json), "usage.json")
        _trace(ligne, "7. Contrôles", controle, "controle.json")
        if not texte or reponse.stop_reason != "end_turn" or not controle["format_affichable"]:
            raise ValueError("ReponseHorsFormat")
        ligne.statut, ligne.date_generation, ligne.erreur = "generee", datetime.now(timezone.utc), None
        _trace(ligne, "8. Météo enregistrée pour cette journée", texte, "meteo.txt")
    except Exception as erreur:
        db.session.rollback()
        ligne = db.session.get(MeteoJour, identifiant)
        if ligne and ligne.statut == "en_cours":
            ligne.statut = "echec"
            # Ne jamais stocker de clé ou de corps d'erreur HTTP sensible.
            cause = str(erreur) if isinstance(erreur, ValueError) and str(erreur) in {
                "ProfilModifie", "ProfilOuJourModifie", "AbonnementInactif", "ConfigurationIAAbsente", "ReponseHorsFormat"
            } else type(erreur).__name__
            ligne.erreur = cause
            _trace(ligne, "Préparation interrompue ; aucun second appel automatique.", {"cause": cause})
        current_app.logger.warning("[METEO %s] Préparation arrêtée : %s", identifiant, type(erreur).__name__)


def generer_a_la_visite(utilisateur):
    """Réserve la journée par contrainte unique avant tout calcul ou appel payant."""
    contexte = contexte_meteo(utilisateur)
    if not contexte.get("visible") or contexte.get("etat") != "nouvelle":
        return contexte
    profil = ProfilAstral.query.filter_by(utilisateur_id=utilisateur.id).first()
    jour, fuseau, signature, theme = _cadre(profil)
    ligne = MeteoJour(id=str(uuid4()), utilisateur_id=utilisateur.id, profil_id=profil.id,
        date_locale=jour, fuseau=fuseau, signature_profil=signature, version_moteur=VERSION_METEO,
        statut="en_cours", date_creation=datetime.now(timezone.utc))
    db.session.add(ligne)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return contexte_meteo(utilisateur)
    _generer(ligne, utilisateur, theme)
    # Relire les droits et le jour après l'appel ; ne jamais livrer la météo d'un autre contexte.
    return contexte_meteo(utilisateur)
