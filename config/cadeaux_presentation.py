"""Textes de présentation communs au catalogue des bons cadeaux."""

DESCRIPTIONS_CADEAUX = {
    "voie_pro": "Tes moteurs, tes ressources et tes pistes professionnelles à travers ton thème natal.",
    "profil_amoureux_duo": "Deux profils amoureux complets pour découvrir vos façons d’aimer. Deux rapports individuels, sans analyse de compatibilité.",
    "flash_astral": "Une lecture de ton identité, de tes émotions et des grandes dynamiques de ton thème natal.",
    "point_astral_famille": "Une lecture approfondie des thèmes du Point Astral Essentiel et une exploration de ton enfance, de tes racines et des schémas familiaux qui influencent ta vie.",
    "forces_defis": "Tes forces naturelles, les tensions de ton thème et les ressources sur lesquelles t’appuyer.",
    "profil_amoureux": "Ta façon d’aimer, tes attirances, tes besoins dans le couple et ton rapport à l’intimité.",
    "analyse_karmique": "Une exploration de tes blessures, de tes schémas répétitifs et des pistes d’évolution de ton thème.",
    "pack_essence": "Trois analyses réunies : Point Astral Essentiel, Mes Potentiels et Défis et Profil amoureux.",
    "pack_origines": "Deux analyses réunies pour explorer tes racines : Point Astral Racines familiales et Analyse karmique.",
    "pack_integral": "Quatre analyses réunies : Point Astral Racines familiales, Analyse karmique, Profil amoureux et Mes Potentiels et Défis.",
}


def presentation_cadeau(cle, produit):
    libelle = "Profil Amoureux Duo" if cle == "profil_amoureux_duo" else produit["label"]
    libelle = " ".join(libelle.replace("—", " ").replace("–", " ").split())
    return {"label": libelle, "description": DESCRIPTIONS_CADEAUX[cle]}
