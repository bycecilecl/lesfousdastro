"""Configuration dédiée : aucune vente activée implicitement."""
import os
from urllib.parse import urlsplit
from config.cadeaux_presentation import presentation_cadeau
from flask import current_app, url_for
from config.products import PRODUCTS, get_product

CONTENUS_CADEAUX = {
    "voie_pro": ("voie_pro",),
    "flash_astral": ("flash_astral",),
    "point_astral_famille": ("point_astral_famille",),
    "forces_defis": ("forces_defis",),
    "profil_amoureux": ("profil_amoureux",),
    "profil_amoureux_duo": ("duo_amoureux_1", "duo_amoureux_2"),
    "analyse_karmique": ("analyse_karmique",),
    "pack_essence": ("flash_astral", "forces_defis", "profil_amoureux"),
    "pack_origines": ("point_astral_famille", "analyse_karmique"),
    "pack_integral": ("point_astral_famille", "analyse_karmique", "profil_amoureux", "forces_defis"),
}
PRODUITS_CADEAUX = tuple(CONTENUS_CADEAUX)
ANALYSES_CADEAUX = frozenset(p for contenu in CONTENUS_CADEAUX.values() for p in contenu)

def option(nom, defaut=""):
    return current_app.config.get(nom, os.getenv(nom, defaut))

def actif(nom):
    return str(option(nom)).lower() in {"true", "1", "yes", "on"}

def mode():
    valeur = option("CADEAUX_MODE", "test")
    if valeur not in {"test", "live"}:
        raise ValueError("CADEAUX_MODE doit valoir test ou live.")
    return valeur

def catalogue():
    produits = []
    for key, contenu in CONTENUS_CADEAUX.items():
        produit = get_product(key)
        if produit and all(p in PRODUCTS for p in contenu):
            produits.append({"key": key, **produit, **presentation_cadeau(key, produit), "analyses": [PRODUCTS[p]["label"] for p in contenu]})
    return produits

def secret():
    valeur = option("CADEAUX_SECRET")
    if not isinstance(valeur, str) or len(valeur) < 32:
        raise ValueError("Configurer un CADEAUX_SECRET stable de 32 caractères minimum.")
    return valeur.encode()

def cle_stripe():
    suffixe = mode().upper()
    valeur = option("CADEAUX_STRIPE_SECRET_" + suffixe) or option(
        "STRIPE_SECRET_KEY_TEST" if suffixe == "TEST" else "STRIPE_SECRET_KEY"
    )
    if not isinstance(valeur, str) or not valeur.startswith("sk_" + mode() + "_"):
        raise ValueError("Clé Stripe cadeaux absente ou incompatible avec le mode.")
    return valeur

def url_publique(endpoint, **valeurs):
    origine = option("CADEAUX_ORIGINE", "http://127.0.0.1:5050").rstrip("/")
    morceaux = urlsplit(origine)
    if morceaux.path or morceaux.query or morceaux.fragment or not morceaux.netloc:
        raise ValueError("CADEAUX_ORIGINE doit être une origine sans chemin.")
    if mode() == "live" and morceaux.scheme != "https":
        raise ValueError("Une origine HTTPS est obligatoire en mode live.")
    if morceaux.scheme not in {"https", "http"}:
        raise ValueError("Origine cadeaux invalide.")
    return origine + url_for(endpoint, **valeurs)

def verifier_configuration():
    secret()
    cle_stripe()
    url_publique("cadeaux.offrir")
    if not option("CADEAUX_STRIPE_WEBHOOK_" + mode().upper()).startswith("whsec_"):
        raise ValueError("Configurer le secret du webhook Stripe cadeaux.")
    if mode() == "live" and not actif("CADEAUX_GENERATION_ENABLED"):
        raise ValueError("La génération doit être ouverte avant les ventes réelles.")
    if mode() == "live" and not actif("CADEAUX_EMAILS_ENABLED"):
        raise ValueError("Activer les emails transactionnels avant les ventes réelles.")
