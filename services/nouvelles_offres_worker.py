"""Processus de génération lancé uniquement par un formulaire local confirmé."""
from contextlib import redirect_stdout, redirect_stderr
import importlib
import json
import os
from pathlib import Path
import sys


def ecrire_statut(dossier, **valeurs):
    temporaire = dossier / "statut.tmp"
    temporaire.write_text(json.dumps(valeurs, ensure_ascii=False, indent=2), encoding="utf-8")
    temporaire.replace(dossier / "statut.json")


def generer_amour(profil, dossier):
    # Les quatre blocs et leurs prompts restent ceux du Profil amoureux existant.
    os.environ["AMOUR_SINGLE_ATTEMPT"] = "1"
    from utils.calcul_theme import calcul_theme
    theme = calcul_theme(**{k: v for k, v in profil.items() if k != "gender"})
    (dossier / "theme.json").write_text(json.dumps(theme, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    polarite = "Femme" if profil["gender"] == "femme" else "Homme"
    m1 = importlib.import_module("module.amour_blocs.maniere_aimer")
    bilan = m1.generer_snippets_maniere_aimer(theme, polarite=polarite)
    blocs = (
        ("maniere_aimer", "Ma manière d'aimer"),
        ("partenaire_ideal", "Le profil qui m'attire"),
        ("couple_ideal", "Ma dynamique de couple"),
        ("intimite_sexualite", "Mon rapport à l'intimité"),
    )
    textes = []
    for numero, (module, titre) in enumerate(blocs, 1):
        print(f"PROFIL AMOUREUX — bloc {numero}/4 : {titre}", flush=True)
        fonction = getattr(importlib.import_module("module.amour_blocs." + module), "generer_bloc_" + module)
        arguments = {"polarite": polarite}
        if module == "couple_ideal":
            arguments["bilan_amour"] = bilan
        texte = fonction(theme, **arguments)
        if not texte or not texte.strip():
            raise RuntimeError(f"Bloc {numero} vide ; aucune relance.")
        (dossier / f"bloc_{numero}.md").write_text(texte, encoding="utf-8")
        textes.append(f"## {titre}\n\n{texte}")
    return "\n\n".join(textes)


def executer(dossier):
    import importlib
    # These aliases live only in this child process, never in the web workers.
    for cible, source in (
        ("utils.claude_llm", "offres_moteurs.claude_llm"),
        ("utils.formatage", "offres_moteurs.formatage"),
        ("utils.pdf_utils", "offres_moteurs.pdf_utils"),
        ("utils.llm_system_prompts", "offres_moteurs.llm_system_prompts"),
        ("module.amour_bdd", "offres_moteurs.amour_bdd"),
        ("module.amour_blocs", "offres_moteurs.amour_blocs"),
    ):
        sys.modules[cible] = importlib.import_module(source)
    from dotenv import load_dotenv
    racine = Path(__file__).resolve().parents[1]
    load_dotenv(racine / ".env", override=True)
    from voie_pro.moteur import _Trace, _masquer_secrets
    from voie_pro.rendu import rapport_html
    from utils.pdf_utils import html_to_pdf

    demande = json.loads((dossier / "demande.json").read_text(encoding="utf-8"))
    resultats = []
    with (dossier / "execution.log").open("a", encoding="utf-8") as journal:
        with redirect_stdout(_Trace(sys.stdout, journal)), redirect_stderr(_Trace(sys.stderr, journal)):
            try:
                ecrire_statut(dossier, etat="en_cours", pid=os.getpid(), resultats=[])
                for index, profil in enumerate(demande["profils"]):
                    individuel = dossier / str(index)
                    individuel.mkdir(exist_ok=True)
                    print("PROFIL", index + 1, json.dumps(profil, ensure_ascii=False), flush=True)
                    if demande["offre"] == "voie_pro":
                        from voie_pro.moteur import generer
                        archive = generer(profil)
                        (individuel / "archive.txt").write_text(str(archive), encoding="utf-8")
                        texte = (archive / "rapport_a_relire.md").read_text(encoding="utf-8")
                        titre = "Ma Voie Pro"
                    else:
                        texte = generer_amour(profil, individuel)
                        titre = "Mon Profil Amoureux"
                    (individuel / "rapport.md").write_text(texte, encoding="utf-8")
                    html = rapport_html(texte, titre, profil["nom"])
                    (individuel / "rapport.html").write_text(html, encoding="utf-8")
                    if not html_to_pdf(html, str(individuel / "rapport.pdf"), page_header=titre):
                        raise RuntimeError("Conversion PDF interrompue ; texte et HTML conservés.")
                    resultats.append({"index": index, "nom": profil["nom"], "titre": titre})
                    ecrire_statut(dossier, etat="en_cours", pid=os.getpid(), resultats=resultats)
                ecrire_statut(dossier, etat="terminee", resultats=resultats)
            except BaseException as exc:
                detail = _masquer_secrets(f"{type(exc).__name__} : {exc}")
                print("ÉCHEC", detail, "— aucune relance automatique.", flush=True)
                ecrire_statut(dossier, etat="echec", erreur=detail, resultats=resultats)


if __name__ == "__main__":
    dossier_execution = Path(sys.argv[1]).resolve()
    ecrire_statut(dossier_execution, etat="en_cours", pid=os.getpid(), resultats=[])
    try:
        executer(dossier_execution)
    except BaseException as exc:
        # Erreur de démarrage avant l'installation du journal masquant les secrets.
        ecrire_statut(dossier_execution, etat="echec", erreur=type(exc).__name__, resultats=[])
