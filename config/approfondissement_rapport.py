"""Formats d'échange avec Cécile après l'achat d'un rapport, sans paiement ici."""

from urllib.parse import quote, urlencode


CONTACT = "contact@lesfousdastro.fr"


def _demande_mail(sujet: str, message: str) -> str:
    return f"mailto:{CONTACT}?" + urlencode({"subject": sujet, "body": message}, quote_via=quote)


APPROFONDISSEMENT_RAPPORT = {
    "questions_prix": 25,
    "questions_nombre": 3,
    "questions_delai_envoi": 30,
    "questions_delai_reponse": 10,
    "visio_prix": 53,
    "visio_prix_virement": 49,
    "visio_remise_virement": 4,
    "visio_minutes": 45,
    "contact": CONTACT,
    "visio_url": _demande_mail(
        "Visio autour de mon rapport, 45 minutes à 53 €",
        "Bonjour Cécile,\n\nJe souhaite réserver une visio de 45 minutes à 53 € "
        "(49 € par virement avec la remise de 4 €) pour approfondir mon rapport.\n\nRapport concerné :\nRéférence de commande "
        "ou adresse e-mail utilisée pour l’achat :\nPoints que j’aimerais aborder :"
        "\nMes disponibilités :\n\nMerci !",
    ),
}

# Même libellé pour la carte, le formulaire et sa validation serveur.
APPROFONDISSEMENT_RAPPORT["visio_libelle"] = (
    f"Approfondissement de rapport, {APPROFONDISSEMENT_RAPPORT['visio_minutes']} min "
    f"à {APPROFONDISSEMENT_RAPPORT['visio_prix']} €"
)
