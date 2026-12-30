"""Données et consignes de la météo personnelle ; aucun appel à l'import."""
from datetime import datetime, timedelta
import json
import os

CONSIGNES = """Écris une météo astro personnelle d’environ 100 à 150 mots quand les passages le justifient. Tutoie la personne. Garde un ton direct, chaleureux et mordant, avec une ou deux touches d’humour au maximum. Une pointe d’humour noir est bienvenue si elle éclaire le propos. Évite l’accumulation de vannes, les images forcées et les formules absurdes.
Ouvre sur ce qui change aujourd’hui dans le premier passage rapide. Utilise les changements indiqués, comme un aspect qui devient exact, une entrée dans l’orbe, une sortie de l’orbe ou un changement de phase. S’il n’y a aucun changement indiqué, décris le mouvement actif aujourd’hui avec précision, sans lui inventer de nouveauté. Respecte la date et le jour de semaine fournis sans inventer d’heure.
Pour un passage de la Lune, mentionne l’aspect exact s’il est indiqué et va directement à ce qu’il peut solliciter. Laisse de côté sa brièveté habituelle et le détail de son entrée et de sa sortie d’orbe quand elles ont lieu le même jour.
Développe ce premier passage à partir d’une situation concrète et plausible, ancrée dans les maisons ou les repères nataux fournis. Le deuxième rapide peut apporter une nuance utile à cette journée.
Quand liens_rapides_fond indique un point natal commun, explique dans le premier paragraphe comment le rapide sollicite aujourd’hui ce que le lent travaille sur la durée. Appuie la relation sur le point partagé et la nature des deux contacts. Dans le deuxième paragraphe, situe brièvement ce fil sur la durée.
Quand des rapides et un transit lent sont fournis sans point natal commun, consacre une seule phrase au fond dans le deuxième paragraphe. Réserve les exemples aux rapides. Quand seuls des rapides sont fournis, écris un seul paragraphe. Quand le lent est seul, décris son mouvement et sa durée en une phrase.
Sépare les paragraphes par une ligne vide, sans titre ni séparateur décoratif. Utilise uniquement les lectures, domaines et repères nataux fournis et évite de réciter les aspects. Présente les manifestations comme des possibilités, jamais comme des faits vécus ou des événements annoncés.
Pour chaque contact, conserve la maison et les maîtrises du point natal touché. Les maisons de la planète transitante ne servent que si elle reçoit elle-même un autre transit du dossier.
Fais ressortir les tensions ou contradictions suggérées par les données. Adresse l’humour au mécanisme. N’invente ni comportement, ni vécu, ni intention cachée, même pour la blague.
Pas de prédiction, de santé ou de flatterie. Garde un regard lucide et mordant, sans mépris."""

PERSONNELS = {"Soleil", "Lune", "Mercure", "Vénus", "Mars", "Ascendant", "MC"}
PLANETES = {"Soleil", "Lune", "Mercure", "Vénus", "Mars", "Jupiter", "Saturne", "Uranus", "Neptune", "Pluton"}
POINTS = PLANETES | {"Ascendant", "MC"}
ASPECTS = {"conjonction", "sextile", "carré", "trigone", "opposition"}
VERSION_METEO = "20261230-passage-lunaire-v10"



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
    cle_veille = (jour - timedelta(days=1)).isoformat()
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

    def changements(p):
        mouvements = p["mouvements"]
        aujourdhui = mouvements[cle_jour]
        signaux = ["aspect_exact"] if aujourdhui.get("exacts") else []
        for borne, signal in (("start", "entree_dans_orbe"), ("end", "sortie_orbe")):
            instant = p.get(borne)
            if instant and datetime.fromisoformat(instant).astimezone(debut.tzinfo).date() == jour:
                signaux.append(signal)
        veille = mouvements.get(cle_veille)
        if veille and veille.get("phase") != aujourdhui.get("phase"):
            signaux.append("changement_de_phase")
        return signaux

    def priorite_rapide(p):
        exact, *criteres = priorite(p)
        return (exact, not changements(p), *criteres)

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
                "changements_du_jour": changements(p),
                "lecture": lecture.get("texte", ""),
                "domaines": [DOMAINES[n] for n in maisons],
                "personnalisation": lecture.get("personnalisation", ""),
                "reperes_nataux": faits,
                "source_lecture": lecture.get("source")}

    fonds_disponibles = sorted(filter(retenable, fonds), key=priorite)
    rapides_disponibles = sorted(filter(retenable, rapides), key=priorite_rapide)
    fond_retenu = fonds_disponibles[0] if fonds_disponibles else None
    rapides_retenus = rapides_disponibles[:1]
    if rapides_retenus:
        premier = rapides_retenus[0]
        suivants = [p for p in rapides_disponibles if p["planete"] != premier["planete"]]
        if fond_retenu and premier["point"] != fond_retenu["point"]:
            suivants.sort(key=lambda p: p["point"] != fond_retenu["point"])
        rapides_retenus.extend(suivants[:1])

    fiches_rapides = [fiche(p) for p in rapides_retenus]
    fiche_fond = fiche(fond_retenu) if fond_retenu else None
    liens = [
        {"transit_rapide": rapide["transit"], "transit_de_fond": fiche_fond["transit"],
         "point_natal_commun": rapide["point_natal_touche"]}
        for rapide in fiches_rapides
        if fiche_fond and rapide["point_natal_touche"] == fiche_fond["point_natal_touche"]
    ]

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
        "passages_du_jour": fiches_rapides,
        "climat_de_fond": [fiche_fond] if fiche_fond else [],
        "liens_rapides_fond": liens}
    controle = {"criteres": "Rapides à 1°, lentes à 3°, actifs ce jour dans le calendrier existant.",
        "priorite": "Exact ce jour, cible personnelle, maître d’Ascendant, duo natal, orbe.",
        "priorite_rapides": "Aspect exact puis changement du jour. Le deuxième rapide peut éclairer le point natal du fond.",
        "nombre_rapides_disponibles": len(rapides_disponibles),
        "nombre_fonds_disponibles": len(fonds_disponibles),
        "nombre_liens_rapides_fond": len(liens),
        "regle_maisons": "La planète transitante s’applique au point natal ; conserver la maison et les maîtrises du point natal touché, sans ajouter celles de la planète transitante.",
        "aucun_journal_utilise": True}
    return dossier, calcul, controle

