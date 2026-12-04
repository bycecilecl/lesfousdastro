"""Données et consignes de la météo personnelle ; aucun appel à l'import."""
import json
import os

CONSIGNES = """Écris 100 à 150 mots de météo astro personnelle : tutoiement, ton direct et chaleureux, avec du mordant et une ou deux touches d’humour au maximum. Une pointe d’humour noir est bienvenue si elle éclaire le propos ; évite l’accumulation de vannes, les images forcées et les formules absurdes. La lecture doit rester claire et juste.
Respecte la date et le jour de semaine fournis ; n’invente ni heure ni moment de la journée.
Consacre environ deux tiers du texte à l’ambiance du jour. Développe les passages rapides avec des exemples concrets de manifestations possibles, sans inventer ce que la personne vit.
Consacre le dernier tiers au transit de fond. Rappelle brièvement sa dynamique et propose une ou deux manifestations possibles. Ne cherche pas à lui inventer une signification nouvelle chaque jour.
Écris ces deux parties en deux paragraphes, séparés par une ligne vide, sans titre ni séparateur décoratif. Utilise uniquement les lectures, domaines et repères nataux fournis, sans réciter les aspects ni forcer les liens.
Présente le transit lent comme un fil sur la durée, pas comme une nouveauté propre à aujourd’hui. Si aucun climat de fond n’est fourni, appuie ces possibilités sur un passage du jour, sans inventer de transit lent.
Présente-les comme des possibilités alternatives (« ça peut se traduire par… », « ou… »), jamais comme des faits vécus ni comme une liste de choses qui vont arriver ; n'ajoute pas de possibilités sans appui dans les données.
Pour chaque transit, la planète transitante s’applique au point natal : conserve la maison et les maîtrises de ce point natal touché. N’ajoute pas les maisons gouvernées ou occupées au natal par la planète transitante au titre de ce contact ; elles ne servent que si elle est elle-même touchée dans un autre transit fourni.
Fais ressortir les contradictions et travers possibles que ces données suggèrent ; chambre le mécanisme, pas la valeur de la personne. N’invente ni comportement, ni vécu, ni intention cachée : aucun procès d’intention, même pour la blague.
Pas de prédiction, de santé ou de flatterie. Garde un regard lucide et mordant, sans mépris."""

PERSONNELS = {"Soleil", "Lune", "Mercure", "Vénus", "Mars", "Ascendant", "MC"}
PLANETES = {"Soleil", "Lune", "Mercure", "Vénus", "Mars", "Jupiter", "Saturne", "Uranus", "Neptune", "Pluton"}
POINTS = PLANETES | {"Ascendant", "MC"}
ASPECTS = {"conjonction", "sextile", "carré", "trigone", "opposition"}
VERSION_METEO = "20261204-quotidien-developpe-v8"



def _json(valeur):
    return json.dumps(valeur, ensure_ascii=False, indent=2, default=str)



def parametres_meteo(donnees, modele=None):
    from utils.parametres_claude_espace import MODEL, preparer_parametres_claude
    prompt = CONSIGNES + "\n\nDONNÉES\n" + _json(donnees)
    parametres = preparer_parametres_claude({"model": modele or os.getenv("ANTHROPIC_MODEL_METEO_JOUR") or MODEL,
        "max_tokens": 1800, "messages": [{"role": "user", "content": prompt}]})
    return prompt, parametres



def preparer_dossier(theme, jour, fuseau):
    from utils.calendrier_lectures import DOMAINES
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
        # La lecture du calendrier mêle les maîtrises des deux planètes.
        # Conserver la maison et les maîtrises du point natal qui reçoit le transit.
        gouvernees = []
        for numero in (theme.get("house_rulers_map") or {}).get(p["point"], []):
            try:
                numero = int(numero)
            except (TypeError, ValueError):
                continue
            if numero in DOMAINES and numero not in gouvernees:
                gouvernees.append(numero)
        if p.get("maitre_ascendant") and 1 not in gouvernees:
            gouvernees.insert(0, 1)
        cible = (theme.get("planetes") or {}).get(p["point"]) or {}
        try:
            maison_cible = int(cible.get("maison"))
        except (TypeError, ValueError):
            maison_cible = None
        if maison_cible not in DOMAINES:
            maison_cible = None
        maisons = list(dict.fromkeys(([maison_cible] if maison_cible else []) + gouvernees))
        faits = [f"{p['point']} gouverne la maison {n} natale" for n in gouvernees]
        if maison_cible:
            faits.append(f"{p['point']} natal en maison {maison_cible}")
        if p.get("maitre_ascendant"):
            faits.insert(0, f"{p['point']} est maître de l’Ascendant natal")
        return {"transit": f"{p['planete']} {p['aspect']} {p['point']} natal",
                "planete_transitante": p["planete"],
                "point_natal_touche": p["point"],
                "maisons_gouvernees_par_point_natal": gouvernees,
                "maison_point_natal": maison_cible,
                "exact_ce_jour": bool(m.get("exacts")),
                "mouvement": m.get("phase"),
                "lecture": lecture.get("texte", ""),
                "domaines": [DOMAINES[n] for n in maisons],
                "personnalisation": lecture.get("personnalisation", ""),
                "reperes_nataux": faits,
                "source_lecture": lecture.get("source")}

    positions = {}
    for nom in sorted(PLANETES):
        p = (theme.get("planetes") or {}).get(nom) or {}
        if p.get("signe"):
            positions[nom] = {"signe": p["signe"], "maison": p.get("maison")}
    maitre = theme.get("maitre_ascendant")
    if isinstance(maitre, dict):
        maitre = maitre.get("nom")
    jour_semaine = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")[jour.weekday()]
    dossier = {"date": cle_jour, "jour_semaine": jour_semaine, "fuseau": fuseau,
        "natal": {"positions": positions, "ascendant": (theme.get("ascendant") or {}).get("signe"),
                  "maitre_ascendant": maitre},
        "passages_du_jour": [fiche(p) for p in selection(rapides, 2)],
        "climat_de_fond": [fiche(p) for p in selection(fonds, 1)]}
    controle = {"criteres": "Rapides à 1°, lentes à 3°, actifs ce jour dans le calendrier existant.",
        "priorite": "Exact ce jour, cible personnelle, maître d’Ascendant, duo natal, orbe.",
        "nombre_rapides_disponibles": sum(map(retenable, rapides)),
        "nombre_fonds_disponibles": sum(map(retenable, fonds)),
        "regle_maisons": "La planète transitante s’applique au point natal ; conserver la maison et les maîtrises du point natal touché, sans ajouter celles de la planète transitante.",
        "aucun_journal_utilise": True}
    return dossier, calcul, controle

