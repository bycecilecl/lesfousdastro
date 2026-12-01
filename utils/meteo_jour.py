"""Données et prompt validés de la météo personnelle ; aucun appel à l'import."""
import json
import os

CONSIGNES = """Écris 100 à 150 mots de météo astro personnelle : tutoiement, ton de copine sarcastique, humour noir et images concrètes qui font rire et grincent.
Relie un ou deux transits du jour au climat de fond, uniquement à partir des données fournies, sans réciter les aspects.
Fais ressortir les contradictions et travers possibles que ces données suggèrent ; chambre le mécanisme, pas la valeur de la personne, et ne lui invente ni comportement ni vécu.
Pas de prédiction, de santé, de flatterie ou de conseil tiède : du mordant, pas de mépris."""

PERSONNELS = {"Soleil", "Lune", "Mercure", "Vénus", "Mars", "Ascendant", "MC"}
PLANETES = {"Soleil", "Lune", "Mercure", "Vénus", "Mars", "Jupiter", "Saturne", "Uranus", "Neptune", "Pluton"}
POINTS = PLANETES | {"Ascendant", "MC"}
ASPECTS = {"conjonction", "sextile", "carré", "trigone", "opposition"}
VERSION_METEO = "20261201-mordant-v1"



def _json(valeur):
    return json.dumps(valeur, ensure_ascii=False, indent=2, default=str)



def parametres_meteo(donnees, modele=None):
    from utils.parametres_claude_espace import MODEL, preparer_parametres_claude
    prompt = CONSIGNES + "\n\nDONNÉES\n" + _json(donnees)
    parametres = preparer_parametres_claude({"model": modele or os.getenv("ANTHROPIC_MODEL_METEO_JOUR") or MODEL,
        "max_tokens": 1800, "messages": [{"role": "user", "content": prompt}]})
    return prompt, parametres



def preparer_dossier(theme, jour, fuseau):
    from utils.calendrier_personnel import cadre_mois, donnees_astrales
    debut, fin, _ = cadre_mois(jour.year, jour.month, fuseau)
    calcul = donnees_astrales(theme, debut, fin, mars_actif=True, lune_active=True)
    cle_jour = jour.isoformat()
    fonds = [p for p in calcul["periods"] if p["lente"]]
    rapides = [p for p in calcul["periods_1"] if not p["lente"]]

    def retenable(p):
        return (p["planete"] in PLANETES and p["point"] in POINTS and p["aspect"] in ASPECTS
                and cle_jour in p.get("mouvements", {}))

    def priorite(p):
        m = p["mouvements"][cle_jour]
        return (not bool(m.get("exacts")), p["point"] not in PERSONNELS,
                not p.get("maitre_ascendant", False), not bool(p.get("lien_natal")),
                m["orbe"], p["planete"], p["point"], p["aspect"])

    def selection(contacts, maximum):
        retenus, vus = [], set()
        for p in sorted(filter(retenable, contacts), key=priorite):
            if p["planete"] not in vus:
                retenus.append(p)
                vus.add(p["planete"])
            if len(retenus) == maximum:
                break
        return retenus

    def fiche(p):
        m, lecture = p["mouvements"][cle_jour], p.get("lecture_courte") or {}
        return {"transit": f"{p['planete']} {p['aspect']} {p['point']} natal",
                "exact_ce_jour": bool(m.get("exacts")),
                "mouvement": m.get("phase"),
                "lecture": lecture.get("texte", ""),
                "domaines": lecture.get("domaines", []),
                "personnalisation": lecture.get("personnalisation", ""),
                "reperes_nataux": lecture.get("faits", []),
                "source_lecture": lecture.get("source")}

    positions = {}
    for nom in sorted(PLANETES):
        p = (theme.get("planetes") or {}).get(nom) or {}
        if p.get("signe"):
            positions[nom] = {"signe": p["signe"], "maison": p.get("maison")}
    maitre = theme.get("maitre_ascendant")
    if isinstance(maitre, dict):
        maitre = maitre.get("nom")
    dossier = {"date": cle_jour, "fuseau": fuseau,
        "natal": {"positions": positions, "ascendant": (theme.get("ascendant") or {}).get("signe"),
                  "maitre_ascendant": maitre},
        "passages_du_jour": [fiche(p) for p in selection(rapides, 2)],
        "climat_de_fond": [fiche(p) for p in selection(fonds, 1)]}
    controle = {"criteres": "Rapides à 1°, lentes à 3°, actifs ce jour dans le calendrier existant.",
        "priorite": "Exact ce jour, cible personnelle, maître d’Ascendant, duo natal, orbe.",
        "nombre_rapides_disponibles": sum(map(retenable, rapides)),
        "nombre_fonds_disponibles": sum(map(retenable, fonds)),
        "aucun_journal_utilise": True}
    return dossier, calcul, controle

