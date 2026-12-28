"""Tarifs des abonnements mensuels et fenêtre du tarif de lancement."""
from calendar import monthrange
from datetime import date, datetime, timezone
import os
from zoneinfo import ZoneInfo

BOUSSOLE = "boussole_lunaire"
ACCOMPAGNEMENT = "accompagnement_astral"
TARIF_BOUSSOLE = 500
TARIF_BOUSSOLE_HISTORIQUE = 499
TARIF_LANCEMENT = 1300
PARIS = ZoneInfo("Europe/Paris")
OFFRES = {
    BOUSSOLE: ("Boussole lunaire", "boussole", "boussole.index", "BOUSSOLE"),
    ACCOMPAGNEMENT: ("Accompagnement Astral", "accompagnement-astral", "boussole.accompagnement", "ACCOMPAGNEMENT"),
}


def ajouter_mois(instant, nombre):
    annee, mois = divmod(instant.year * 12 + instant.month - 1 + nombre, 12)
    mois += 1
    return instant.replace(year=annee, month=mois, day=min(instant.day, monthrange(annee, mois)[1]))


def prix_affiche(centimes):
    euros, reste = divmod(centimes, 100)
    return f"{euros},{reste:02d}" if reste else str(euros)


def offre_mensuelle(formule, maintenant=None):
    libelle, ancre, endpoint, suffixe = OFFRES[formule]
    offre = dict(formule=formule, libelle=libelle, ancre=ancre, endpoint=endpoint,
                 chemin=f"/mon-espace/{ancre}", suffixe=suffixe, lancement=False,
                 suffixe_tarif=f"{suffixe}_{TARIF_BOUSSOLE}" if formule == BOUSSOLE else suffixe,
                 fin_lancement=None, disponible=True,
                 cle_ouverture="BOUSSOLE_OUVERTE" if formule == BOUSSOLE else "ACCOMPAGNEMENT_OUVERT")
    if formule == BOUSSOLE:
        centimes = TARIF_BOUSSOLE
        version = "boussole_500_mensuelle_v1"
    else:
        valeur = os.getenv("ACCOMPAGNEMENT_DATE_OUVERTURE", "").strip()
        ouverture = date.fromisoformat(valeur) if valeur else None
        jour = (maintenant or datetime.now(timezone.utc)).astimezone(PARIS).date()
        fin = ajouter_mois(ouverture, 3) if ouverture else None
        lancement = not fin or jour < fin
        centimes = TARIF_LANCEMENT if lancement else int(os.getenv("ACCOMPAGNEMENT_PRIX_CENTIMES", str(TARIF_LANCEMENT)))
        if centimes <= 0:
            raise ValueError("Le tarif d’Accompagnement Astral doit être positif.")
        offre.update(lancement=lancement, fin_lancement=fin, disponible=bool(ouverture and jour >= ouverture))
        version = "accompagnement_mensuel_v1"
    return dict(offre, centimes=centimes, prix=prix_affiche(centimes), cgv_version=version)
