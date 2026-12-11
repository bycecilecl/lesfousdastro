"""Masquage physique d'une copie raster, sans IA et sans modifier l'original."""
from hashlib import sha256
import json
import math

from flask import current_app, g
from itsdangerous import BadSignature, URLSafeTimedSerializer
from PIL import Image, ImageDraw
from sqlalchemy import inspect

from extensions import db
from models.espace_personnel import CarteNatalePartagee, ProfilMembrePartage, utcnow
from utils.images_cartes_natales import image_de_travail, recadrer, webp

TAILLE_MAX = 4 * 1024 * 1024


def stockage_pret():
    if not hasattr(g, "cartes_partagees_pretes"):
        g.cartes_partagees_pretes = inspect(db.session.get_bind(mapper=CarteNatalePartagee)).has_table(
            CarteNatalePartagee.__tablename__)
    return g.cartes_partagees_pretes


def source(utilisateur_id):
    from utils.profils_membres import carte_du_membre, reference_carte
    carte = carte_du_membre(utilisateur_id)
    return carte, reference_carte(carte)


def copie_validee(utilisateur_id):
    if not stockage_pret():
        return None
    copie = db.session.get(CarteNatalePartagee, utilisateur_id)
    if copie is None:
        return None
    original, reference = source(utilisateur_id)
    return copie if original and reference == copie.source_reference else None


def reference_partagee(copie):
    return sha256((copie.source_reference + "|" + copie.empreinte).encode()).hexdigest() if copie else None


def _rectangle(valeur):
    if not isinstance(valeur, list) or len(valeur) != 4:
        raise ValueError("Sélectionne à nouveau une zone de l’image.")
    if any(type(n) not in (int, float) or not math.isfinite(n) for n in valeur):
        raise ValueError("La zone sélectionnée n’est pas valide.")
    x, y, largeur, hauteur = valeur
    if min(x, y) < 0 or min(largeur, hauteur) <= 0 or x + largeur > 1.000001 or y + hauteur > 1.000001:
        raise ValueError("Les zones sélectionnées doivent rester dans l’image.")
    return [float(n) for n in valeur]


def recette_valide(texte):
    if not isinstance(texte, str) or len(texte) > 12000:
        raise ValueError("La sélection est trop volumineuse.")
    try:
        donnees = json.loads(texte)
        if not isinstance(donnees, dict) or set(donnees) != {"page", "zone", "masques"}:
            raise ValueError()
        if type(donnees["page"]) is not int or not 1 <= donnees["page"] <= 100:
            raise ValueError()
        masques = donnees["masques"]
        if not isinstance(masques, list) or len(masques) > 30:
            raise ValueError()
        recette = {"page": donnees["page"], "zone": _rectangle(donnees["zone"]),
                   "masques": [_rectangle(rectangle) for rectangle in masques]}
    except (ValueError, KeyError, TypeError, RecursionError):
        raise ValueError("Sélectionne les zones à conserver et les informations à masquer.") from None
    return recette, json.dumps(recette, sort_keys=True, separators=(",", ":"), allow_nan=False)


def rendre(original, recette):
    image, _ = image_de_travail(original.contenu, page=recette["page"])
    # Canvas neuf : ni EXIF, ni texte caché d'un PDF, ni métadonnées de l'original.
    copie = Image.new("RGB", image.size, "white")
    copie.paste(image)
    dessin = ImageDraw.Draw(copie)
    for x, y, largeur, hauteur in recette["masques"]:
        # Débord de deux pixels pour ne pas conserver un bord de lettre antialiasé.
        gauche = max(0, math.floor(x * copie.width) - 2)
        haut = max(0, math.floor(y * copie.height) - 2)
        droite = min(copie.width - 1, math.ceil((x + largeur) * copie.width) + 2)
        bas = min(copie.height - 1, math.ceil((y + hauteur) * copie.height) + 2)
        dessin.rectangle((gauche, haut, droite, bas), fill="white")
    copie = recadrer(copie, json.dumps(recette["zone"]))
    copie.info.clear()
    resultat = webp(copie)
    if len(resultat) > TAILLE_MAX:
        raise ValueError("Cette version est trop lourde. Recadre davantage la carte avant de recommencer.")
    return resultat, copie.width, copie.height


def _signature():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="carte-partagee-apercu-v1")


def preparer_apercu(utilisateur_id, reference, texte_recette):
    original, actuelle = source(utilisateur_id)
    if original is None or reference != actuelle:
        raise ValueError("Ta carte a changé. Recharge la page avant de préparer son partage.")
    recette, canonique = recette_valide(texte_recette)
    contenu, largeur, hauteur = rendre(original, recette)
    empreinte = sha256(contenu).hexdigest()
    jeton = _signature().dumps({"membre": utilisateur_id, "source": actuelle,
        "recette": sha256(canonique.encode()).hexdigest(), "image": empreinte})
    return contenu, jeton, canonique, largeur, hauteur


def enregistrer(utilisateur_id, formulaire):
    if not stockage_pret():
        raise ValueError("La préparation des cartes n’est pas encore disponible.")
    if formulaire.get("confirmer") != "1":
        raise ValueError("Vérifie l’aperçu puis confirme que tes informations de naissance sont masquées.")
    original, actuelle = source(utilisateur_id)
    if original is None or formulaire.get("source_reference") != actuelle:
        raise ValueError("Ta carte a changé. Recharge la page et prépare un nouvel aperçu.")
    recette, canonique = recette_valide(formulaire.get("recette", ""))
    try:
        donnees = _signature().loads(formulaire.get("apercu_jeton", ""), max_age=1800)
    except (BadSignature, TypeError):
        raise ValueError("L’aperçu doit être préparé à nouveau avant de confirmer.") from None
    if not isinstance(donnees, dict) or donnees.get("membre") != utilisateur_id or donnees.get("source") != actuelle or donnees.get("recette") != sha256(canonique.encode()).hexdigest():
        raise ValueError("La sélection a changé. Prépare un nouvel aperçu avant de confirmer.")
    contenu, largeur, hauteur = rendre(original, recette)
    empreinte = sha256(contenu).hexdigest()
    if empreinte != donnees.get("image"):
        raise ValueError("L’image ne correspond plus à l’aperçu. Prépare un nouvel aperçu.")
    copie = db.session.get(CarteNatalePartagee, utilisateur_id) or CarteNatalePartagee(utilisateur_id=utilisateur_id)
    copie.source_reference, copie.recette, copie.empreinte = actuelle, canonique, empreinte
    copie.contenu, copie.taille_octets = contenu, len(contenu)
    copie.largeur, copie.hauteur, copie.approuvee_le = largeur, hauteur, utcnow()
    db.session.add(copie)
    profil = db.session.get(ProfilMembrePartage, utilisateur_id)
    if profil:
        # Préparer une image ne publie rien ; le partage sera choisi séparément.
        profil.partager_carte, profil.carte_reference = False, None
        profil.date_modification = utcnow()
    db.session.commit()
    return copie
