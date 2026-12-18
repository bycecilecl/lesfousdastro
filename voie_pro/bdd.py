"""Lecture isolée de la colonne PRO fournie par Cécile pour Ma Voie Pro.

Les deux CSV sont relus à chaque génération. Le lecteur et le cache des autres
rapports restent inchangés. Aucun réseau ni écriture à l'import.
"""
from __future__ import annotations

import csv
import hashlib
import io
from pathlib import Path
import re
import unicodedata

BASE_PATH = Path(__file__).resolve().parent / "data"
FICHIER_PLACEMENTS = "LLM_bdd_astro_placements.csv"
FICHIER_ASPECTS = "LLM_bdd_astro_aspects.csv"
COLONNE_PRO = "PRO"


def _cle(valeur: object) -> str:
    texte = unicodedata.normalize("NFKD", str(valeur or "")).casefold()
    texte = "".join(c for c in texte if not unicodedata.combining(c))
    texte = re.sub(r"[\s’'\-]+", "_", texte.replace("œ", "oe")).strip("_")
    return {
        "maitre_mdc": "maitre_de_10", "maitre_mc": "maitre_de_10",
        "maitre_de_x": "maitre_de_10", "maitre_asc": "maitre_de_1",
        "maitre_ascendant": "maitre_de_1", "rahu": "noeud_nord",
        "ketu": "noeud_sud", "fortune": "part_de_fortune",
    }.get(texte, texte)


def _egal(premier: object, second: object) -> bool:
    return _cle(premier) == _cle(second)


class _Catalogue:
    def __init__(self):
        self.sources = []
        self.placements = self._charger(FICHIER_PLACEMENTS, ("TYPE", "DONNEE", "VALEUR"))
        self.aspects = self._charger(FICHIER_ASPECTS, ("PLANETE_1", "ASPECT", "PLANETE_2"))

    def _charger(self, nom: str, champs: tuple[str, ...]) -> dict:
        chemin = BASE_PATH / nom
        try:
            brut = chemin.read_bytes()
            texte = brut.decode("utf-8-sig")
        except (OSError, UnicodeError) as exc:
            raise ValueError(f"BDD PRO illisible : {chemin} ; aucun appel IA effectué.") from exc
        # Détecter seulement le séparateur : Sniffer peut attribuer à tort
        # doublequote=False à ces exports et décaler les textes entre colonnes.
        entete_brute = texte.splitlines()[0] if texte else ""
        separateur = max((",", ";", "\t"), key=entete_brute.count)
        lecteur = csv.reader(io.StringIO(texte, newline=""), delimiter=separateur,
                             quotechar='"', doublequote=True, strict=True)
        index, compte_lignes, compte_pro = {}, 0, 0
        try:
            entete = [c.strip() for c in next(lecteur, [])]
            if len(set(entete)) != len(entete) or not set((*champs, COLONNE_PRO)) <= set(entete):
                raise ValueError(f"Colonnes BDD PRO invalides ou manquantes : {nom}.")
            for cellules in lecteur:
                if not any(c.strip() for c in cellules):
                    continue
                if len(cellules) != len(entete):
                    raise ValueError(f"BDD PRO décalée : {nom}, ligne {lecteur.line_num} ; aucun appel IA effectué.")
                compte_lignes += 1
                ligne = dict(zip(entete, cellules))
                contenu = ligne[COLONNE_PRO].strip()
                if not contenu:
                    continue
                compte_pro += 1
                valeurs = tuple(ligne[c].strip() for c in champs)
                if not all(valeurs):
                    raise ValueError(f"Clé PRO incomplète : {nom}, ligne {lecteur.line_num}.")
                cle = tuple(_cle(v) for v in valeurs)
                entree = {
                    "id": f"{nom}:{lecteur.line_num}",
                    "fichier": nom, "ligne_fin": lecteur.line_num,
                    "criteres": dict(zip(champs, valeurs)), "texte": contenu,
                }
                if cle in index and index[cle]["texte"] != contenu:
                    raise ValueError(f"Deux textes PRO différents pour la même clé dans {nom} : {valeurs}.")
                index.setdefault(cle, entree)
        except csv.Error as exc:
            raise ValueError(f"CSV PRO invalide : {nom}, ligne {lecteur.line_num} ; aucun appel IA effectué.") from exc
        self.sources.append({
            "fichier": str(chemin), "sha256": hashlib.sha256(brut).hexdigest(),
            "nombre_lignes": compte_lignes, "nombre_pro": compte_pro,
        })
        return index


def colonne_pro_disponible() -> bool:
    try:
        _Catalogue()
    except ValueError:
        return False
    return True


def rechercher_placement_pro(type_facteur: str, donnee: str, valeur: object) -> list[str]:
    entree = _Catalogue().placements.get(tuple(_cle(v) for v in (type_facteur, donnee, valeur)))
    return [entree["texte"]] if entree else []


def rechercher_aspect_pro(role: str, aspect: str, facteur: str) -> list[str]:
    index = _Catalogue().aspects
    cle = tuple(_cle(v) for v in (role, aspect, facteur))
    entree = index.get(cle) or index.get((cle[2], cle[1], cle[0]))
    return [entree["texte"]] if entree else []


class _Selection:
    def __init__(self, catalogue: _Catalogue):
        self.catalogue = catalogue
        self.extraits = {}
        self.manquants = {}

    def _retenir(self, genre: str, criteres: tuple, contexte: str):
        cle = tuple(_cle(v) for v in criteres)
        index = getattr(self.catalogue, genre)
        entree = index.get(cle)
        if not entree and genre == "aspects":
            entree = index.get((cle[2], cle[1], cle[0]))
        if not entree:
            self.manquants.setdefault((genre, *cle), {"genre": genre, "criteres": list(criteres)})
            return
        retenu = self.extraits.setdefault(entree["id"], {**entree, "contextes": []})
        if contexte not in retenu["contextes"]:
            retenu["contextes"].append(contexte)

    def placement(self, type_facteur: str, donnee: str, valeur: object, contexte: str):
        if valeur is not None and valeur != "":
            self._retenir("placements", (type_facteur, donnee, valeur), contexte)

    def point(self, fiche: dict | None, contexte: str, role: str | None = None):
        if not fiche or fiche.get("indisponible"):
            return
        nom = fiche["nom"]
        for type_facteur in dict.fromkeys([role, nom]):
            if not type_facteur:
                continue
            for donnee, valeur in (("Signe", fiche.get("signe")), ("Maison", fiche.get("maison"))):
                self.placement(type_facteur, donnee, valeur, contexte)
            for aspect in fiche.get("aspects") or []:
                premier, second = aspect.get("planete1"), aspect.get("planete2")
                autre = second if _egal(premier, nom) else premier if _egal(second, nom) else None
                if not autre or _egal(autre, nom):
                    continue
                precision = f"{contexte} ; {premier} {aspect['aspect']} {second}, orbe {aspect.get('orbe')}°"
                self._retenir("aspects", (type_facteur, aspect["aspect"], autre), precision)


def recuperer_contenus_voie_pro(donnees: dict) -> dict:
    """Sélectionne les seules cellules PRO correspondant aux faits du thème."""
    catalogue = _Catalogue()
    selection = _Selection(catalogue)
    for numero in (6, 10, 2):
        maison = donnees[f"maison_{numero}"]
        selection.placement(f"maison_{numero}", "Signe", maison["signe"], f"Cuspide de la maison {numero}")
        for cle, titre in (("maitre_principal", "Maître principal"), ("second_maitre", "Second maître")):
            selection.point(maison.get(cle), f"{titre} de la maison {numero}", f"maitre_de_{numero}")
        for planete in maison.get("planetes") or []:
            selection.point(planete, f"Planète en maison {numero} : {planete['nom']}")

    profil = donnees.get("profil_natal") or {}
    ascendant = profil.get("ascendant") or {}
    selection.placement("ascendant", "Signe", ascendant.get("signe"), "Ascendant natal")
    for cle in ("maitre_principal_ascendant", "second_maitre_ascendant"):
        selection.point(profil.get(cle), "Maître de l’Ascendant", "maitre_asc")
    for planete in profil.get("planetes_personnelles_et_saturne") or []:
        selection.point(planete, "Confrontation au profil natal")
    for cle in ("mercure", "saturne"):
        selection.point(donnees.get(cle), "Fonction complémentaire")

    fortune = donnees.get("part_de_fortune")
    selection.point(fortune, "Part de Fortune : épanouissement")
    if fortune:
        for cle in ("maitre_principal", "second_maitre"):
            selection.point(fortune.get(cle), "Maître du signe de la Part de Fortune")
    for cle, role in (("nord", "maitre_nn"), ("sud", "maitre_ns")):
        noeud = (donnees.get("noeuds_lunaires") or {}).get(cle)
        selection.point(noeud, f"Nœud {cle}")
        if noeud:
            for champ in ("maitre_principal", "second_maitre"):
                selection.point(noeud.get(champ), f"Maître du Nœud {cle}", role)
    chiron = donnees.get("chiron")
    selection.point(chiron, "Chiron : contribution possible")
    if chiron:
        for cle in ("maitre_principal", "second_maitre"):
            selection.point(chiron.get(cle), "Maître du signe de Chiron")
    for detail in (donnees.get("interceptions") or {}).get("details") or []:
        for cle in ("maitre_principal", "second_maitre"):
            selection.point(detail.get(cle), f"Maître du signe intercepté {detail['signe']}")
    for lien in donnees.get("liens_maitrise") or []:
        for fiche in lien.get("dispositeurs") or []:
            selection.point(fiche, f"Dispositaire de {lien['maitre']['nom']}")

    extraits = list(selection.extraits.values())
    if not extraits:
        raise ValueError("Aucun contenu PRO ne correspond au thème ; aucun appel IA effectué.")
    return {
        "pro_disponible": True, "sources": catalogue.sources,
        "nombre_extraits": len(extraits), "extraits": extraits,
        "sans_texte_pro": list(selection.manquants.values()),
        "limite": "Seule la colonne PRO est utilisée. Une entrée absente n’est jamais remplacée par une autre colonne.",
    }


def formater_contenus_voie_pro(contenus: dict) -> str:
    """Restitue chaque extrait une seule fois, avec ses correspondances factuelles."""
    if not contenus or not contenus.get("pro_disponible") or not contenus.get("extraits"):
        raise ValueError("Référentiel PRO absent du prompt ; aucun appel IA effectué.")
    blocs = [
        "Extraits de la colonne PRO sélectionnés pour ce thème uniquement.",
        "Ce sont des repères d’interprétation : les positions, maîtrises et aspects du relevé restent les seules données factuelles.",
        "Un extrait réutilisé dans plusieurs contextes ne constitue pas plusieurs confirmations indépendantes.",
    ]
    for numero, extrait in enumerate(contenus["extraits"], 1):
        criteres = ", ".join(f"{cle}={valeur}" for cle, valeur in extrait["criteres"].items())
        blocs.append(
            f"[{numero}] {extrait['id']} — {criteres}\n"
            + "Contexte : " + " ; ".join(extrait["contextes"]) + "\n"
            + extrait["texte"]
        )
    return "\n\n".join(blocs)
