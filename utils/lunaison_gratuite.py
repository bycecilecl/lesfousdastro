"""Lecture courte par maison natale, commune aux formules, sans IA ni envoi.

Seuls les instants et longitudes collectifs sont mis en cache. Les maisons et
les lectures du membre sont recalculées depuis son profil privé à chaque vue.
"""
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
import json
import math
import re
from zoneinfo import ZoneInfo

from utils.lunaisons import _longitudes_luminaires, prochain_instant_lunaison
from utils.transits.maisons import extraire_cuspides, trouver_maison


PARIS = ZoneInfo("Europe/Paris")
NATURES = {"nouvelle_lune": "Nouvelle Lune", "pleine_lune": "Pleine Lune"}
# Un texte éditorial par maison et par phase : aucun texte individuel à générer.
# Le domaine est celui de la Lune dans les maisons natales réellement enregistrées.
MAISONS = {
    1: (
        "Toi, ta présence, ta façon de prendre ta place",
        "Tu peux regarder ce que tu as envie d’exprimer à ta manière. Prendre ta place ne demande pas forcément de faire plus de bruit.",
        "Tu peux observer la place que tu prends, et celle que tu laisses aux attentes des autres. Ce que tu montres de toi ressemble-t-il à ce que tu vis ?",
        "Qu’aimerais-tu exprimer davantage à ta façon ?",
        "Dans quelles situations te sens-tu libre d’être toi-même en ce moment ?",
    ),
    2: (
        "Tes ressources, ton argent, ce qui a de la valeur pour toi",
        "Tu peux faire le point sur ce qui te soutient : tes moyens, tes compétences, tes priorités. Tout ce qui a de la valeur ne figure pas sur ton relevé bancaire.",
        "Tu peux observer ce que tu investis et ce que tu en retires, en argent comme en efforts. La question peut aussi être celle de ce qui te paraît suffisant.",
        "Qu’aimerais-tu mieux reconnaître parmi les ressources dont tu disposes déjà ?",
        "Qu’est-ce qui prend de la valeur à tes yeux, et qu’est-ce qui en perd ?",
    ),
    3: (
        "Tes échanges, tes apprentissages, ton entourage proche",
        "Tu peux prêter attention à ce que tu veux dire, apprendre ou demander. Une conversation ordinaire peut offrir plus de matière qu’un grand discours soigneusement répété sous la douche.",
        "Tu peux regarder comment se passent tes échanges du quotidien. Entre ce que tu penses, ce que tu dis et ce qui est entendu, il y a parfois du monde.",
        "Quel échange ou apprentissage aimerais-tu ouvrir en ce moment ?",
        "Qu’observes-tu dans ta manière de dire les choses et d’écouter les autres ?",
    ),
    4: (
        "Ton foyer, tes racines, ta vie privée",
        "Tu peux regarder ce qui te permet de te sentir chez toi : un lieu, des liens, une façon de vivre. Les habitudes familiales peuvent soutenir autant qu’elles peuvent encombrer.",
        "Tu peux observer la place que prennent ton chez-toi et tes habitudes familiales. Le confort peut être un refuge, ou une habitude qui ne te ressemble plus.",
        "Qu’aimerais-tu cultiver pour te sentir davantage chez toi ?",
        "Qu’est-ce qui te fait te sentir chez toi en ce moment ?",
    ),
    5: (
        "Ta créativité, tes plaisirs, les enfants et ce que tu crées",
        "Tu peux regarder ce que tu aimerais créer ou vivre pour le plaisir. Tout n’a pas besoin de devenir un projet rentable avec un tableau de suivi.",
        "Tu peux observer ce qui te donne du plaisir, ce que tu exprimes et la place laissée au jeu. Les projets créatifs ou les liens avec les enfants peuvent aussi faire partie de ce domaine, s’ils te concernent.",
        "À quoi aimerais-tu faire une place pour le simple plaisir de le vivre ?",
        "Quand as-tu eu le sentiment de créer ou de t’amuser à ta façon dernièrement ?",
    ),
    6: (
        "Ton organisation, ton travail quotidien, tes habitudes",
        "Tu peux regarder comment tes journées s’organisent, et ce que tes habitudes te permettent réellement. Un emploi du temps rempli n’est pas toujours un emploi du temps qui te convient.",
        "Tu peux observer ce que ton quotidien te demande et la manière dont tu y réponds. Le travail, les tâches et la répartition des efforts sont des pistes à regarder sans te distribuer de bons ou de mauvais points.",
        "Qu’aimerais-tu voir évoluer dans l’organisation de tes journées ?",
        "Quelles habitudes te soutiennent, et lesquelles te pèsent en ce moment ?",
    ),
    7: (
        "Tes relations à deux, tes accords, tes engagements",
        "Tu peux regarder la façon dont tu entres en relation et ce que tu attends d’un accord à deux. Couple, association ou collaboration : ce domaine ne se limite pas à la vie amoureuse.",
        "Tu peux observer la place de chacun dans tes relations et tes engagements. Être d’accord sur le papier et vivre cet accord au quotidien sont deux expériences à comparer.",
        "Qu’aimerais-tu pouvoir exprimer dans tes relations à deux ?",
        "Qu’observes-tu dans l’équilibre de tes accords avec les autres ?",
    ),
    8: (
        "L’intimité, la confiance, les ressources et engagements partagés",
        "Tu peux regarder ce que tu acceptes de partager, de recevoir ou de confier. Cela peut concerner l’intimité comme les arrangements matériels avec quelqu’un.",
        "Tu peux observer les accords qui te lient à d’autres : confiance, argent partagé, engagements. Ce qui appartient à chacun et ce qui se décide ensemble mérite parfois d’être distingué.",
        "Qu’aimerais-tu mieux comprendre dans ta manière de partager ou de faire confiance ?",
        "Comment vis-tu ce qui te lie aux autres, dans l’intimité ou les engagements partagés ?",
    ),
    9: (
        "Tes horizons, tes convictions, tes études et tes voyages",
        "Tu peux regarder ce que tu aimerais découvrir ou approfondir. Un déplacement, une formation ou une autre façon de penser peuvent ouvrir le paysage.",
        "Tu peux observer les idées qui te guident et ce que tes expériences en font. Une conviction peut évoluer sans que tout l’édifice ait besoin de finir à la déchetterie.",
        "Quel horizon ou sujet aimerais-tu explorer davantage ?",
        "Qu’est-ce que tes expériences récentes ont changé dans ta manière de voir les choses ?",
    ),
    10: (
        "Ta direction, ta vie professionnelle, ta place publique",
        "Tu peux regarder la direction que tu souhaites donner à tes projets et la place que tu veux occuper. Cela concerne aussi ce qui compte pour toi au-delà d’un intitulé de poste.",
        "Tu peux observer ce qui devient visible dans ton parcours, et la façon dont tu le vis. Reconnaissance, responsabilités ou choix de direction peuvent être des sujets à relire.",
        "Quelle direction aimerais-tu donner à ce que tu construis ?",
        "Comment vis-tu la place que tu occupes et les responsabilités qui vont avec ?",
    ),
    11: (
        "Tes amitiés, tes groupes, tes projets collectifs",
        "Tu peux regarder les liens et les projets auxquels tu aimerais contribuer. Appartenir à un groupe peut aussi laisser une place à ta propre façon de penser.",
        "Tu peux observer ce que tes amitiés et tes projets communs nourrissent chez toi. La place que tu y prends, les attentes et les envies partagées sont des pistes possibles.",
        "Quels liens ou projets collectifs aimerais-tu nourrir en ce moment ?",
        "Qu’est-ce qui te rapproche des groupes et des amis qui comptent pour toi ?",
    ),
    12: (
        "Ton retrait, ton intimité intérieure, ce qui se vit en coulisses",
        "Tu peux regarder la place que tu laisses au calme et à ce qui n’a pas encore besoin d’être montré. Une chose peut compter sans être publiée, expliquée ni justifiée.",
        "Tu peux observer ce qui se vit loin du regard des autres et les moments où tu as besoin de te retirer. Il n’y a aucune obligation d’y trouver un message caché.",
        "À quoi aimerais-tu laisser de la place, à l’abri du regard des autres ?",
        "Qu’observes-tu dans les moments que tu gardes pour toi ?",
    ),
}


def verifier_reference(nature, date_utc):
    if nature not in NATURES or not isinstance(date_utc, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_utc):
        raise ValueError("Cette référence de lunaison n’est pas valide.")
    jour = date.fromisoformat(date_utc)
    if not 1900 <= jour.year <= 2200:
        raise ValueError("Cette date de lunaison n’est pas disponible.")
    return nature, jour.isoformat()


@lru_cache(maxsize=256)
def evenement_verifie(nature, date_utc):
    from utils.analyses_lunaisons import retrouver_lunaison
    verifier_reference(nature, date_utc)
    # Une URL erronée ne doit pas lancer une recherche d’un mois entier.
    debut = datetime.fromisoformat(date_utc).replace(tzinfo=timezone.utc) - timedelta(seconds=2)
    cible = 0 if nature == "nouvelle_lune" else 180
    ecarts = []
    for borne in (debut, debut + timedelta(days=1, seconds=2)):
        soleil, lune = _longitudes_luminaires(borne)
        ecarts.append((lune - soleil - cible + 180) % 360 - 180)
    if not ecarts[0] <= 0 <= ecarts[1]:
        raise ValueError("Cette date ne correspond pas à la lunaison demandée.")
    return retrouver_lunaison(nature, date_utc)["instant"]


def _cuspides_du_profil(profil):
    """Pas d’heure de naissance déduite, de maison au signe ou de natal recalculé."""
    if profil is None:
        return None
    if any(getattr(profil, cle, None) is None for cle in (
            "date_naissance", "heure_naissance", "latitude", "longitude")):
        return None
    if not profil.ville_naissance or not profil.fuseau_horaire:
        return None
    try:
        ZoneInfo(profil.fuseau_horaire)
        lat, lon = float(profil.latitude), float(profil.longitude)
        if not math.isfinite(lat) or not math.isfinite(lon) or not -90 <= lat <= 90 or not -180 <= lon <= 180:
            return None
        theme = json.loads(profil.theme_natal or "{}")
        cuspides = extraire_cuspides(theme)
        if not all(math.isfinite(c) and 0 <= c < 360 for c in cuspides):
            return None
        arcs = [(cuspides[(i + 1) % 12] - c) % 360 for i, c in enumerate(cuspides)]
        if any(arc <= 0 for arc in arcs) or not math.isclose(sum(arcs), 360, abs_tol=0.001):
            return None
        return cuspides
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
        return None


@lru_cache(maxsize=256)
def _longitude_lune(instant_iso):
    return _longitudes_luminaires(datetime.fromisoformat(instant_iso))[1]


def lecture_pour_profil(profil, nature, instant):
    if nature not in NATURES:
        raise ValueError("Type de lunaison non reconnu.")
    if instant.tzinfo is None:
        instant = instant.replace(tzinfo=timezone.utc)  # Dates SQL SQLite.
    instant = instant.astimezone(timezone.utc)
    reference = {"nature": nature, "date_utc": instant.date().isoformat(),
                 "libelle": NATURES[nature], "date_locale": instant.astimezone(PARIS),
                 "statut": "a_completer" if profil is None else "a_actualiser"}
    cuspides = _cuspides_du_profil(profil)
    if cuspides is None:
        return reference
    maison = trouver_maison(_longitude_lune(instant.isoformat()), cuspides)
    if maison not in MAISONS:
        return dict(reference, statut="indisponible")
    domaine, nouvelle, pleine, question_nouvelle, question_pleine = MAISONS[maison]
    return dict(reference, statut="pret", maison=maison, domaine=domaine,
                texte=nouvelle if nature == "nouvelle_lune" else pleine,
                question=question_nouvelle if nature == "nouvelle_lune" else question_pleine)


@lru_cache(maxsize=8)
def _evenements_autour_du_jour(jour_utc):
    debut = datetime.fromisoformat(jour_utc).replace(tzinfo=timezone.utc)
    evenements = []
    for nature in NATURES:
        curseur = debut - timedelta(days=32)
        for _ in range(3):
            instant = prochain_instant_lunaison(nature, apres=curseur)
            evenements.append((nature, instant))
            if instant >= debut + timedelta(days=1):
                break
            curseur = instant
    return tuple(evenements)


def reperes_pour_profil(profil, maintenant=None):
    instant = maintenant or datetime.now(timezone.utc)
    if instant.tzinfo is None:
        raise ValueError("Le repère de date doit avoir un fuseau horaire.")
    instant = instant.astimezone(timezone.utc)
    evenements = _evenements_autour_du_jour(instant.date().isoformat())
    actuelle = max((e for e in evenements if e[1] <= instant), key=lambda e: e[1])
    prochaine = min((e for e in evenements if e[1] > instant), key=lambda e: e[1])
    return {"actuelle": lecture_pour_profil(profil, *actuelle),
            "prochaine": lecture_pour_profil(profil, *prochaine), "indisponible": False}


def source_pour_journal(profil, reference):
    if not isinstance(reference, str) or len(reference) > 40:
        raise ValueError("Cette référence de lunaison n’est pas valide.")
    nature, _, jour = reference.partition(":")
    verifier_reference(nature, jour)
    lecture = lecture_pour_profil(profil, nature, evenement_verifie(nature, jour))
    if lecture["statut"] != "pret":
        raise ValueError("Complète ton profil de naissance avant de relier une note à ta lunaison.")
    # La question est choisie par le serveur, jamais lue dans un champ libre du navigateur.
    return {**{cle: lecture[cle] for cle in (
        "nature", "date_utc", "libelle", "maison", "domaine", "texte", "question")},
        "date_libelle": lecture["date_locale"].strftime("%d.%m.%Y")}


def reference_entree(entree):
    """La question conservée reste lisible même si le profil ou les textes évoluent."""
    if entree is None:
        return None
    try:
        source = json.loads(entree.transits_actifs or "{}").get("lunaison_journal")
        verifier_reference(source["nature"], source["date_utc"])
        if type(source["maison"]) is not int or source["maison"] not in MAISONS:
            return None
        if not all(isinstance(source.get(cle), str) and 1 <= len(source[cle]) <= 2000
                   for cle in ("domaine", "texte", "question")):
            return None
        return {**{cle: source[cle] for cle in ("nature", "date_utc", "maison", "domaine", "texte", "question")},
                "libelle": NATURES[source["nature"]],
                "date_libelle": source.get("date_libelle") if isinstance(source.get("date_libelle"), str)
                    and re.fullmatch(r"\d{2}\.\d{2}\.\d{4}", source["date_libelle"])
                    else date.fromisoformat(source["date_utc"]).strftime("%d.%m.%Y")}
    except (ValueError, TypeError, KeyError, AttributeError):
        return None
