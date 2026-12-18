"""Relevé technique lisible de Ma Voie Pro, sans interprétation IA."""

from __future__ import annotations

from .methode import NOM_PRODUIT, VERSION_METHODE


def _format_aspects(aspects: list[dict]) -> list[str]:
    if not aspects:
        return ["  - Aucun aspect calculé."]
    return [
        f"  - {item['planete1']} {item['aspect'].lower()} {item['planete2']} — orbe {float(item['orbe']):.2f}°"
        for item in aspects
    ]


def _format_maitre(fiche: dict | None, etiquette: str) -> list[str]:
    if not fiche:
        return []
    if fiche.get("indisponible"):
        return [f"- {etiquette} : {fiche['nom']} (donnée indisponible)"]
    retrograde = " — rétrograde" if fiche.get("retrograde") else ""
    degre = fiche.get("degre_dans_signe")
    degre_texte = f" {float(degre):.2f}°" if degre is not None else " (degré indisponible)"
    lignes = [
        f"- {etiquette} : {fiche['nom']} en {fiche['signe']}{degre_texte}, maison {fiche['maison']}{retrograde}",
        "  Aspects :",
    ]
    lignes += _format_aspects(fiche.get("aspects") or [])
    return lignes


def _format_maison(donnees: dict, titre: str) -> list[str]:
    planetes = donnees.get("planetes") or []
    lignes = [
        f"## {titre}",
        f"- Maison {donnees['numero']} en {donnees['signe']} {float(donnees['degre_dans_signe']):.2f}°",
    ]
    if planetes:
        lignes.append("- Planètes présentes :")
        for planete in planetes:
            retrograde = " — rétrograde" if planete.get("retrograde") else ""
            lignes.append(
                f"  - {planete['nom']} en {planete['signe']} {float(planete['degre_dans_signe']):.2f}°{retrograde}"
            )
            lignes += _format_aspects(planete.get("aspects") or [])
    else:
        lignes.append("- Planètes présentes : aucune")
    lignes += _format_maitre(donnees.get("maitre_principal"), "Maître principal")
    lignes += _format_maitre(donnees.get("second_maitre"), "Second maître")
    return lignes


def generer_releve_technique(donnees: dict) -> str:
    """Produit les faits calculés dans l'ordre de Ma Voie Pro."""
    lignes = [
        f"# {NOM_PRODUIT} — relevé technique",
        "",
        f"- Méthode : v{VERSION_METHODE}",
        "- Ce document expose les données astrologiques retenues. Il ne constitue pas encore une interprétation.",
        "",
    ]
    if donnees.get("placements_formates"):
        lignes += ["## Placements du thème natal", donnees["placements_formates"], ""]
    lignes += _format_maison(donnees["maison_6"], "Ton travail au quotidien")
    lignes += [""]
    lignes += _format_maison(donnees["maison_10"], "Ta vocation et ta direction professionnelle")
    mc = donnees.get("mc")
    if mc:
        lignes.append(f"- MC calculé : {mc['signe']} {float(mc['degre_dans_signe']):.2f}° (cuspide X, Placidus)")
        lignes.append("- Aspects au MC :")
        lignes += _format_aspects(mc.get("aspects") or [])
    lignes += ["", "## La cohérence entre métier et vocation"]
    coherence = donnees["coherence_6_10"]
    lignes.append("- Maîtres de VI : " + ", ".join(coherence["maitres_6"]))
    lignes.append("- Maîtres de X : " + ", ".join(coherence["maitres_10"]))
    lignes.append("- Maîtres communs à VI et X : " + (", ".join(coherence.get("maitres_communs") or []) or "aucun"))
    lignes.append("- Un maître commun est un lien de gouvernance ; ce n'est pas une conjonction à lui-même.")
    lignes.append("- Aspects entre ces maîtres :")
    lignes += _format_aspects(coherence.get("aspects_entre_maitres") or [])

    lignes += [""]
    lignes += _format_maison(donnees["maison_2"], "Tes ressources et les voies à explorer")
    lignes += ["", "### Mercure et Saturne"]
    for nom in ("mercure", "saturne"):
        planete = donnees.get(nom)
        if planete:
            lignes += _format_maitre(planete, "Fonction complémentaire")

    interceptions = donnees.get("interceptions") or {}
    if interceptions.get("signes"):
        lignes.append("- Signes interceptés : " + ", ".join(interceptions["signes"]))
        for signe, maison in interceptions.get("maisons", {}).items():
            lignes.append(f"  - {signe} intercepté en {maison}")
        for detail in interceptions.get("details") or []:
            lignes.append(f"### Interception en {detail['signe']}")
            lignes.append("- Planètes dans le signe intercepté : " + (", ".join(detail["planetes"]) or "aucune"))
            lignes += _format_maitre(detail.get("maitre_principal"), "Maître du signe intercepté")
            lignes += _format_maitre(detail.get("second_maitre"), "Second maître du signe intercepté")
    else:
        lignes.append("- Interceptions : aucune détectée")

    fortune = donnees.get("part_de_fortune")
    if fortune:
        lignes += [
            "", "### Part de Fortune — épanouissement et fluidité",
            f"- Part de Fortune en {fortune['signe']} {float(fortune['degre_dans_signe']):.2f}°, maison {fortune['maison']}",
            "- Position issue du calcul natal partagé, avec formule diurne/nocturne.",
            f"- Contacts calculés pour Ma Voie Pro : conjonction, opposition, trigone, carré et sextile, orbe maximal {fortune['orbe_max']:g}°.",
            "- Cibles : dix planètes, Chiron si disponible, Ascendant et MC. Les contacts aux axes opposés ne sont pas dupliqués.",
            "- Aspects de la Part de Fortune :",
        ]
        lignes += _format_aspects(fortune.get("aspects") or [])
        lignes += _format_maitre(fortune.get("maitre_principal"), "Maître du signe de la Part de Fortune")
        lignes += _format_maitre(fortune.get("second_maitre"), "Second maître du signe de la Part de Fortune")

    noeuds = donnees.get("noeuds_lunaires") or {}
    if noeuds:
        lignes += [
            "", "### Nœuds lunaires — axe complémentaire",
            "- Positions et aspects repris du thème natal partagé : Rahu = Nœud Nord ; Ketu = Nœud Sud.",
            "- Les deux extrémités décrivent un seul axe ; leurs contacts symétriques ne sont pas des confirmations indépendantes.",
        ]
        for cle in ("nord", "sud"):
            noeud = noeuds.get(cle)
            if not noeud:
                continue
            lignes.append(
                f"- {noeud['libelle']} ({noeud['nom']}) : {noeud['signe']} {float(noeud['degre_dans_signe']):.2f}°, maison {noeud['maison']}"
            )
            lignes.append("  Aspects au thème natal :")
            lignes += _format_aspects(noeud.get("aspects") or [])
            lignes += _format_maitre(noeud.get("maitre_principal"), f"Maître du signe du {noeud['libelle']}")
            lignes += _format_maitre(noeud.get("second_maitre"), f"Second maître du signe du {noeud['libelle']}")

    chiron = donnees.get("chiron")
    if chiron:
        lignes += [
            "", "### Chiron — point complémentaire",
            f"- Chiron : {chiron['signe']} {float(chiron['degre_dans_signe']):.2f}°, maison {chiron['maison']}",
            "- Position et aspects repris du thème natal partagé.",
            "- Aspects de Chiron :",
        ]
        lignes += _format_aspects(chiron.get("aspects") or [])
        lignes += _format_maitre(chiron.get("maitre_principal"), "Maître du signe de Chiron")
        lignes += _format_maitre(chiron.get("second_maitre"), "Second maître du signe de Chiron")
    else:
        lignes += ["", "- Chiron : données indisponibles, aucune interprétation à en tirer."]

    liens = donnees.get("liens_maitrise") or []
    if liens:
        lignes += [
            "", "## Liens de maîtrise utiles",
            "- Un seul niveau : maître étudié → maître(s) du signe où il se trouve. Aucun lien d’aspect n’est nécessaire à cette relation.",
            "- Une flèche établit seulement le lien indiqué, sans impliquer sa réciproque. Les réceptions mutuelles sont vérifiées dans les deux sens selon les maîtres retenus.",
            "- Les rôles partagés et liens répétés ne constituent pas autant de confirmations indépendantes ; la Fortune, les Nœuds et Chiron restent complémentaires.",
        ]
        noms_maitres = {lien["maitre"]["nom"] for lien in liens}
        complets = set()
        for lien in liens:
            maitre = lien["maitre"]
            roles = ", ".join(lien["roles"])
            lignes.append(
                f"- {maitre['nom']} ({roles}) en {maitre['signe']}, maison {maitre['maison']} :"
            )
            for fiche in lien["dispositeurs"]:
                roles_dispositeur = ", ".join(fiche["roles"])
                etiquette = "Maître de son signe" + (f" ({roles_dispositeur})" if roles_dispositeur else "")
                if fiche.get("reception_mutuelle") is True:
                    etiquette += " — réception mutuelle vérifiée"
                elif fiche.get("reception_mutuelle") is False and fiche["nom"] != maitre["nom"]:
                    etiquette += " — lien non réciproque"
                if fiche["nom"] == maitre["nom"]:
                    lignes.append(f"  - {fiche['nom']} gouverne son propre signe ; ce n’est pas un lien avec une autre planète.")
                elif fiche["nom"] not in noms_maitres and fiche["nom"] not in complets:
                    lignes += ["  " + ligne for ligne in _format_maitre(fiche, etiquette)]
                    complets.add(fiche["nom"])
                elif fiche.get("indisponible"):
                    lignes.append(f"  - {etiquette} : {fiche['nom']} (donnée indisponible)")
                else:
                    lignes.append(
                        f"  - {etiquette} : {fiche['nom']} en {fiche['signe']}, maison {fiche['maison']} (voir sa fiche)."
                    )

    profil = donnees.get("profil_natal")
    if profil:
        lignes += ["", "## Profil natal pour confronter les pistes professionnelles"]
        ascendant = profil["ascendant"]
        lignes.append(
            f"- Ascendant : {ascendant['signe']} {float(ascendant['degre_dans_signe']):.2f}°"
        )
        lignes += _format_maitre(profil.get("maitre_principal_ascendant"), "Maître de l'Ascendant")
        lignes += _format_maitre(profil.get("second_maitre_ascendant"), "Second maître de l'Ascendant")
        for planete in profil.get("planetes_personnelles_et_saturne") or []:
            if planete:
                lignes += _format_maitre(planete, "Repère natal")
    return "\n".join(lignes)
