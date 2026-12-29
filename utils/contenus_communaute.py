"""Liens de ressources et mot d'accueil éditoriaux ; aucun appel IA ni envoi."""
from urllib.parse import urlsplit

from sqlalchemy import inspect

from extensions import db
from models.espace_personnel import MotAccueil

def stockage_pret(modele):
    return inspect(db.session.get_bind(mapper=modele)).has_table(modele.__tablename__)


def valider_lien_drive(url):
    """Accepte un lien de partage Google sans récupérer ni copier le document."""
    url = url.strip()
    erreur = "Colle un lien de partage HTTPS provenant de drive.google.com ou docs.google.com."
    if not url or len(url) > 1000 or any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in url) or "\\" in url:
        raise ValueError(erreur)
    try:
        parties = urlsplit(url)
        valide = (parties.scheme == "https"
                  and parties.hostname in {"drive.google.com", "docs.google.com"}
                  and not parties.username and not parties.password
                  and parties.port in {None, 443}
                  and parties.path not in {"", "/"})
    except ValueError:
        raise ValueError(erreur) from None
    if not valide:
        raise ValueError(erreur)
    return url


def valider_lien(url, libelle):
    url, libelle = url.strip(), libelle.strip()
    if not url:
        return None, None
    if len(url) > 1000 or not 1 <= len(libelle) <= 100 or any(ord(c) < 32 for c in url) or "\\" in url:
        raise ValueError("Ajoute un lien valide et un libellé de 100 caractères maximum.")
    parties = urlsplit(url)
    interne = url.startswith("/") and not url.startswith("//") and not parties.netloc and not parties.scheme
    externe = parties.scheme == "https" and bool(parties.hostname) and not parties.username and not parties.password
    if not (interne or externe):
        raise ValueError("Le lien doit être une adresse HTTPS ou une page de ton site commençant par /.")
    return url, libelle


def dernier_mot_publie():
    if not stockage_pret(MotAccueil):
        return None
    return MotAccueil.query.filter_by(publie=True).order_by(
        MotAccueil.date_publication.desc().nullslast(), MotAccueil.date_creation.desc(), MotAccueil.id.desc()).first()


def mot_accueil_visible(droits, administratrice=False):
    """L’accueil reste vide si le dernier mot publié est réservé aux archives."""
    mot = dernier_mot_publie()
    return mot if mot and not mot.masque_accueil else None

