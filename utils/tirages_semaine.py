"""Publication des tirages selon la semaine civile en France métropolitaine."""

from datetime import date, datetime, timedelta
from io import BytesIO
from zoneinfo import ZoneInfo

from sqlalchemy.orm import undefer

from extensions import db
from models.espace_personnel import TirageSemaine
from utils.contenus_communaute import stockage_pret


FUSEAU_PUBLICATION = ZoneInfo("Europe/Paris")
TAILLES_CHAMPS = {"titre": 140, "interpretation": 12000, "question": 500}
TAILLE_MAX_PHOTO = 15 * 1024 * 1024


def lundi_de_la_semaine(instant=None):
    jour = (instant or datetime.now(FUSEAU_PUBLICATION)).astimezone(FUSEAU_PUBLICATION).date()
    return jour - timedelta(days=jour.weekday())


def lire_lundi(valeur):
    try:
        lundi = date.fromisoformat(valeur)
    except (ValueError, TypeError):
        raise ValueError("Choisis la date d’un lundi.") from None
    if lundi.weekday() != 0:
        raise ValueError("Choisis la date d’un lundi.")
    return lundi


def tirage_public(lundi=None, *, instant=None, avec_photo=False):
    semaine = lundi_de_la_semaine(instant)
    lundi = lundi or semaine
    if lundi > semaine or not stockage_pret(TirageSemaine):
        return None
    requete = db.select(TirageSemaine).filter_by(lundi=lundi, programme=True)
    if avec_photo:
        requete = requete.options(undefer(TirageSemaine.photo_webp))
    return db.session.execute(requete).scalar_one_or_none()


def contenu_formulaire(formulaire):
    champs = {champ: formulaire.get(champ, "").strip() for champ in TAILLES_CHAMPS}
    action = formulaire.get("action")
    if action not in {"brouillon", "programmer"}:
        raise ValueError("Choisis d’enregistrer un brouillon ou de programmer le tirage.")
    if any(len(champs[champ]) > taille for champ, taille in TAILLES_CHAMPS.items()):
        raise ValueError("Un des champs dépasse la longueur indiquée.")
    if action == "programmer" and not all(champs.values()):
        raise ValueError("Renseigne le titre, l’interprétation et la question avant de programmer le tirage.")
    return dict(champs, programme=(action == "programmer"))


def preparer_photo(fichier):
    """Redimensionne et réencode la photo pour l’accueil, sans métadonnées."""
    if fichier is None or not fichier.filename:
        return None
    contenu = fichier.stream.read(TAILLE_MAX_PHOTO + 1)
    if not contenu or len(contenu) > TAILLE_MAX_PHOTO:
        raise ValueError("Choisis une photo de 15 Mo maximum.")
    if contenu.startswith(b"%PDF-"):
        raise ValueError("Choisis une photo au format JPG, PNG ou WebP.")

    from PIL import Image
    from utils.images_cartes_natales import image_de_travail

    image, _ = image_de_travail(contenu)
    image.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
    image.info.clear()
    sortie = BytesIO()
    image.save(sortie, format="WEBP", quality=86, method=4)
    return sortie.getvalue()
