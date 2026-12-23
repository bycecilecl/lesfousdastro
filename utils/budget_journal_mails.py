"""Extraits du journal pour les mails : budget local, sans IA ni écriture."""
from copy import deepcopy
import json

from utils.dossier_mail_essentiel import LIMITE_PROMPT_CARACTERES, verifier_budget_prompt


LIMITE_JOURNAL_CARACTERES = 6000  # JSON compris, à l'intérieur des 36 000 caractères.
MINIMUM_EXTRAIT_PAR_NOTE = 80


def _serialiser(valeur):
    return json.dumps(valeur, ensure_ascii=False, separators=(",", ":"), default=str)


def _repartir(budget, longueurs):
    """Partage équitable entre champs ; les champs courts rendent leur reliquat."""
    parts = [0] * len(longueurs)
    actifs = [i for i, longueur in enumerate(longueurs) if longueur > 0]
    reste = budget
    while actifs and reste > 0:
        part, supplement = divmod(reste, len(actifs))
        for rang, i in enumerate(actifs):
            ajout = min(longueurs[i] - parts[i], part + (rang < supplement))
            parts[i] += ajout
            reste -= ajout
        actifs = [i for i in actifs if parts[i] < longueurs[i]]
    return parts


def _extrait(texte, limite):
    if len(texte) <= limite:
        return texte
    if limite < 2:
        return "…" if limite else ""
    debut = texte[:limite - 1]
    espace = debut.rfind(" ")
    if espace >= len(debut) * .75:
        debut = debut[:espace]
    return debut.rstrip() + "…"


def _journal_abrege(journal, budget_par_note):
    copie = deepcopy(journal)
    for observation in copie["observations"]:
        declaration = observation.get("declaration") or {}
        champs = list(declaration)
        parts = _repartir(budget_par_note, [len(declaration[champ]) for champ in champs])
        abreges = set(observation.get("champs_abreges_pour_le_mail") or [])
        for champ, part in zip(champs, parts):
            texte = declaration[champ]
            if len(texte) > part:
                abreges.add(champ)
                declaration[champ] = _extrait(texte, part)
        if abreges:
            observation["champs_abreges_pour_le_mail"] = sorted(abreges)
    copie["extraits_pour_le_mail"] = {
        "mode": "debuts_de_notes_partiels_pas_un_resume",
        "nombre_notes_conservees": len(copie["observations"]),
        "nombre_notes_omises": 0,
    }
    return copie


def adapter_journal_au_budget(dossier, consignes):
    """Retourne une copie du dossier et des compteurs, jamais les notes originales.

    Toutes les dates, périodes, niveaux d'énergie et notes restent représentés.
    Seuls les champs de déclaration sont raccourcis, avec marqueurs explicites.
    Le reste du dossier et les consignes restent intacts. Si même les extraits
    minimaux ne tiennent pas, le blocage reste explicite avant tout appel payant.
    """
    copie = deepcopy(dossier)
    journal = copie.get("journal_30_jours") or {}
    if not isinstance(journal, dict):
        raise ValueError("Le contexte journal est invalide. Aucun appel effectué.")
    observations = journal.get("observations") or []
    if not isinstance(observations, list):
        raise ValueError("Le contexte journal est invalide. Aucun appel effectué.")
    for observation in observations:
        if not isinstance(observation, dict) or not isinstance(observation.get("declaration") or {}, dict):
            raise ValueError("Une observation du journal est invalide. Aucun appel effectué.")
        if any(not isinstance(texte, str) for texte in (observation.get("declaration") or {}).values()):
            raise ValueError("Un champ du journal est invalide. Aucun appel effectué.")

    taille_avant = len(consignes) + len(_serialiser(copie))
    journal_avant = len(_serialiser(journal))

    def tailles(valeur):
        return len(consignes) + len(_serialiser(valeur)), len(_serialiser(valeur.get("journal_30_jours") or {}))

    def tient(valeur):
        total, taille_journal = tailles(valeur)
        return total <= LIMITE_PROMPT_CARACTERES and taille_journal <= LIMITE_JOURNAL_CARACTERES

    if not tient(copie):
        if copie.get("journal_autorise") is not True or not observations:
            verifier_budget_prompt(consignes + _serialiser(copie))
            raise ValueError("Le contexte journal dépasse son budget sans extrait réductible. Aucun appel effectué.")

        def candidat(budget_par_note):
            valeur = dict(copie)
            valeur["journal_30_jours"] = _journal_abrege(journal, budget_par_note)
            return valeur

        minimum = candidat(MINIMUM_EXTRAIT_PAR_NOTE)
        if not tient(minimum):
            raise ValueError(
                "Budget du mail insuffisant pour garder un extrait lisible de chaque note "
                f"({len(observations)} notes). Plafonds conservés : journal "
                f"{LIMITE_JOURNAL_CARACTERES}, prompt {LIMITE_PROMPT_CARACTERES} caractères. "
                "Les notes originales sont intactes. Aucun appel effectué."
            )
        meilleur = minimum
        bas = MINIMUM_EXTRAIT_PAR_NOTE + 1
        haut = max(sum(len(texte) for texte in (o.get("declaration") or {}).values()) for o in observations)
        # Recherche locale bornée sur des tailles de texte : aucun client IA.
        while bas <= haut:
            milieu = (bas + haut) // 2
            valeur = candidat(milieu)
            if tient(valeur):
                meilleur, bas = valeur, milieu + 1
            else:
                haut = milieu - 1
        copie = meilleur

    prompt_apres = consignes + _serialiser(copie)
    verifier_budget_prompt(prompt_apres)
    taille_apres, journal_apres = tailles(copie)
    return copie, {
        "reduction_effectuee": copie != dossier,
        "nombre_notes": len(observations),
        "nombre_notes_omises": 0,
        "caracteres_prompt_avant": taille_avant,
        "caracteres_prompt_apres": taille_apres,
        "caracteres_journal_avant": journal_avant,
        "caracteres_journal_apres": journal_apres,
        "plafond_journal": LIMITE_JOURNAL_CARACTERES,
        "plafond_prompt": LIMITE_PROMPT_CARACTERES,
        "appels_ia_supplementaires": 0,
    }
