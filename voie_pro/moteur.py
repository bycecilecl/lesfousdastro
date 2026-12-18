"""Parcours local complet : calcul partagé, relevé, une rédaction, archives.

Aucun appel réseau n'est effectué à l'import de ce module. Le lancement est
explicite via ``generer(PROFIL)``. Aucun échec ne provoque une nouvelle requête IA.
"""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
import json
import os
from pathlib import Path
import re
import sys
from uuid import uuid4

from .methode import CIBLE_MOTS, NOM_PRODUIT, SECTIONS, TITRES_LIBRES, VERSION_METHODE


RACINE = Path(__file__).resolve().parents[1]
CHAMPS_CALCUL = (
    "nom", "date_naissance", "heure_naissance", "lieu_naissance", "lat", "lon", "tzid",
)


def _masquer_secrets(texte: str) -> str:
    for cle, valeur in os.environ.items():
        if any(mot in cle.upper() for mot in ("KEY", "SECRET", "TOKEN", "PASSWORD")):
            if len(valeur.strip()) >= 8:
                texte = texte.replace(valeur, "[SECRET MASQUÉ]")
    return re.sub(r"\bsk-[A-Za-z0-9_-]+", "[CLÉ MASQUÉE]", texte)


class _Trace:
    def __init__(self, terminal, journal):
        self.terminal = terminal
        self.journal = journal

    def write(self, texte):
        propre = _masquer_secrets(texte)
        self.terminal.write(propre)
        self.journal.write(propre)
        self.journal.flush()
        return len(texte)

    def flush(self):
        self.terminal.flush()
        self.journal.flush()


def _json(dossier: Path, nom: str, objet) -> None:
    (dossier / nom).write_text(
        _masquer_secrets(json.dumps(objet, ensure_ascii=False, indent=2, default=str)),
        encoding="utf-8",
    )


def _archiver_message(dossier: Path, message, *, partiel=False) -> str:
    brut = message.model_dump(mode="json")
    _json(dossier, "reponse_partielle.json" if partiel else "reponse_brute.json", brut)
    texte = "\n".join(
        bloc.text for bloc in message.content if getattr(bloc, "type", None) == "text"
    ).strip()
    nom = "rapport_partiel.md" if partiel else "texte_brut.md"
    (dossier / nom).write_text(_masquer_secrets(texte), encoding="utf-8")
    return texte


def _rediger(dossier: Path, prompt: str):
    # Même client, même modèle et même préparation que les autres moteurs.
    # Pas de ask_llm : ce wrapper historique possède des mécanismes de repli.
    from utils.claude_llm import (
        CLIENT, MODEL, ouvrir_flux_claude, preparer_parametres_claude,
    )
    from .prompt import SYSTEME

    requete = {
        "model": MODEL,
        "max_tokens": 12000,
        "messages": [{"role": "user", "content": prompt}],
    }
    if SYSTEME:
        requete["system"] = SYSTEME
    parametres = preparer_parametres_claude(requete)
    _json(dossier, "requete_ia.json", parametres)
    print("4. Rédaction IA : un seul appel, aucune relance ni fournisseur de repli.")
    print("Timeout : 600 secondes ; tentatives automatiques : 0.")
    # ouvrir_flux_claude affiche le payload effectif, la réponse brute et l'usage.
    client = CLIENT.with_options(max_retries=0, timeout=600.0)
    with ouvrir_flux_claude(client=client, **parametres) as flux:
        try:
            message = flux.get_final_message()
        except BaseException:
            try:
                _archiver_message(dossier, flux.current_message_snapshot, partiel=True)
            except Exception:
                print("Aucun message partiel récupérable auprès du fournisseur.")
            raise
        texte = _archiver_message(dossier, message)
    _json(dossier, "tokens.json", message.usage.model_dump(mode="json"))
    print("TOKENS :", json.dumps(message.usage.model_dump(mode="json"), ensure_ascii=False))
    return texte, message.stop_reason


def _controler(texte: str, raison_fin: str) -> dict:
    from .donnees import contient_point_exclu

    titres = [ligne.strip()[3:].strip() for ligne in texte.splitlines() if ligne.startswith("## ")]
    attendus = [] if TITRES_LIBRES else [section["titre"] for section in SECTIONS]
    bloquants = []
    if raison_fin != "end_turn":
        bloquants.append(f"Réponse inachevée ou fin inattendue : {raison_fin}.")
    if not texte.strip():
        bloquants.append("Le rapport est vide.")
    point_exclu_present = contient_point_exclu(texte)
    if point_exclu_present:
        bloquants.append("La réponse mentionne un point exclu de la lecture carrière.")
    if not TITRES_LIBRES and titres != attendus:
        bloquants.append(f"Les {len(attendus)} parties attendues ne sont pas présentes dans l'ordre demandé.")
    mots = len(texte.split())
    avertissements = []
    minimum, maximum = CIBLE_MOTS
    if not minimum <= mots <= maximum:
        avertissements.append(f"Longueur hors cible indicative : {mots} mots (cible {minimum}–{maximum}).")
    return {
        "forme_complete": not bloquants,
        "point_exclu_present": point_exclu_present,
        "raison_fin": raison_fin,
        "titres_libres": TITRES_LIBRES,
        "titres_attendus": attendus,
        "titres_recus": titres,
        "nombre_mots": mots,
        "erreurs": bloquants,
        "avertissements": avertissements,
        "validation_editoriale": "À relire et valider par Cécile.",
        "limite": "Contrôles de forme uniquement : les interprétations et convergences ne sont pas vérifiées automatiquement.",
    }


def generer(profil: dict) -> Path:
    """Exécute le parcours sans pause, puis laisse la lecture finale à Cécile."""
    from dotenv import load_dotenv
    load_dotenv(RACINE / ".env", override=True)

    dossier = Path(os.getenv("VOIE_PRO_ARCHIVE_ROOT", str(RACINE / "rapports_test" / "voie_pro"))) / (
        datetime.now().strftime("%Y%m%d_%H%M%S_%f") + "_" + uuid4().hex[:8]
    )
    dossier.mkdir(parents=True, exist_ok=False)
    with (dossier / "execution.log").open("w", encoding="utf-8") as journal:
        with redirect_stdout(_Trace(sys.stdout, journal)), redirect_stderr(_Trace(sys.stderr, journal)):
            try:
                print(f"{NOM_PRODUIT} — méthode {VERSION_METHODE} — local : {RACINE}")
                print("Fichiers de cette exécution :", dossier)
                print("1. Contrôle du profil et préparation des calculs.")
                for cle in CHAMPS_CALCUL[:4]:
                    if not str(profil.get(cle) or "").strip():
                        raise ValueError(f"Renseigne le champ {cle} dans lancer_voie_pro.py.")
                # Ne transmet ni n'archive de champs arbitraires du profil.
                entree = {cle: profil[cle] for cle in CHAMPS_CALCUL if cle in profil}
                genre = str(profil.get("gender") or "").strip().lower()
                genre = {"female": "femme", "male": "homme"}.get(genre, genre)
                if genre not in {"", "femme", "homme", "neutre"}:
                    raise ValueError("gender doit être femme, homme, neutre ou vide.")
                _json(dossier, "profil.json", {**entree, "gender": genre})
                print(json.dumps({**entree, "gender": genre}, ensure_ascii=False))

                print("2. Calcul natal : utils.calcul_theme.calcul_theme, Placidus.")
                from utils.calcul_theme import calcul_theme
                from .donnees import extraire_donnees_voie_pro
                from .releve_technique import generer_releve_technique
                from .prompt import construire_prompt_voie_pro
                from .bdd import recuperer_contenus_voie_pro, formater_contenus_voie_pro

                theme = calcul_theme(**entree)
                _json(dossier, "theme.json", theme)
                donnees = extraire_donnees_voie_pro(theme)
                _json(dossier, "donnees_carriere.json", donnees)
                releve = generer_releve_technique(donnees)
                (dossier / "releve_technique.md").write_text(releve, encoding="utf-8")
                print(releve)
                print("CONTRÔLE : placements des dix planètes, maisons I/II/VI/X et cohérence MC/X vérifiés.")

                print("3. Sélection des interprétations de la colonne PRO (data/BDD ASTRO).")
                contenus_bdd = recuperer_contenus_voie_pro(donnees)
                _json(dossier, "contenus_bdd_pro.json", contenus_bdd)
                reference_pro = formater_contenus_voie_pro(contenus_bdd)
                (dossier / "reference_pro.md").write_text(reference_pro, encoding="utf-8")
                print("SOURCES PRO :", json.dumps(contenus_bdd["sources"], ensure_ascii=False))
                print("EXTRAITS PRO RETENUS :", contenus_bdd["nombre_extraits"])
                print("CRITÈRES SANS TEXTE PRO :", len(contenus_bdd["sans_texte_pro"]))
                print(reference_pro)
                prompt = construire_prompt_voie_pro(entree["nom"], donnees, contenus_bdd, genre=genre)
                (dossier / "prompt.txt").write_text(_masquer_secrets(prompt), encoding="utf-8")
                texte, raison_fin = _rediger(dossier, prompt)

                print("5. Contrôles de forme — aucune validation du fond automatisée.")
                controles = _controler(texte, raison_fin)
                _json(dossier, "controles.json", controles)
                print(json.dumps(controles, ensure_ascii=False, indent=2))
                if not controles["forme_complete"]:
                    raise RuntimeError("Rapport à contrôler : " + " ".join(controles["erreurs"]))
                rapport = dossier / "rapport_a_relire.md"
                rapport.write_text(_masquer_secrets(texte), encoding="utf-8")
                _json(dossier, "statut.json", {"etat": "a_relire", "methode": VERSION_METHODE})
                print("TERMINÉ — rapport à lire et à valider par Cécile :", rapport)
                return dossier
            except BaseException as exc:
                # Les messages du fournisseur peuvent contenir des éléments de
                # configuration : même masquage dans le journal et les fichiers.
                detail = f"{type(exc).__name__} : {exc}"
                _json(dossier, "statut.json", {"etat": "echec", "erreur": detail})
                print("ÉCHEC :", detail)
                print("Résultats disponibles conservés dans", dossier)
                print("Aucune nouvelle requête IA ne sera lancée automatiquement.")
                raise RuntimeError(f"Ma Voie Pro interrompu ; consulte {dossier / 'execution.log'}") from None
