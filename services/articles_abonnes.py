"""Lecture privée de publications explicitement diffusées depuis Bludit.

Aucun brouillon n'est parcouru via l'API du blog public. Le jeton reste côté
serveur. Aucun cache de texte ni fichier n'est écrit sur Railway.
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime
from html import escape
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from flask import url_for
from lxml import etree, html


IDENTIFIANT = re.compile(r"[a-f0-9]{32,64}\Z")
MIMES = {"image/jpeg", "image/png", "image/webp", "image/gif", "image/avif", "application/pdf"}
MAX_JSON = 3 * 1024 * 1024
MAX_MEDIA = 12 * 1024 * 1024


class ArticlesIndisponibles(RuntimeError):
    pass


class ArticleIntrouvable(RuntimeError):
    pass


class _SansRedirection(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Le jeton privé ne doit jamais suivre une redirection vers un autre site.
        return None


def configuration_articles():
    origine = os.getenv("BLUDIT_BLOG_URL", "").strip().rstrip("/")
    jeton = os.getenv("BLUDIT_BLOG_API_TOKEN", "").strip()
    url = urlsplit(origine)
    if (url.scheme != "https" or not url.hostname or url.username or url.password
            or url.query or url.fragment or len(jeton) < 32 or "\n" in jeton or "\r" in jeton):
        return None
    return origine, jeton


def acces_articles_abonnes(utilisateur):
    """Boussole, Accompagnement, bêta actifs et administratrice active.

    Ne dépend ni de la visibilité d'un bouton ni de la valeur envoyée par le
    navigateur. Le rôle et les dates d'abonnement sont relus en base.
    """
    from utils.auth_espace import administratrice_connectee
    from utils.acces_abonnement import droits_pour_compte
    if utilisateur is None:
        return False
    if administratrice_connectee():
        return True
    return droits_pour_compte(utilisateur.id).get("code") in {
        "boussole_lunaire", "accompagnement_astral", "beta_accompagnement",
    }


def _requete(action, **parametres):
    config = configuration_articles()
    if config is None:
        raise ArticlesIndisponibles("Raccordement Bludit non configuré.")
    origine, jeton = config
    requete = Request(
        origine + "/fous-espace-abonne.json?" + urlencode(dict(action=action, **parametres)),
        headers={"X-Fous-Membres-Token": jeton, "Accept": "application/json" if action != "media" else "*/*",
                 "User-Agent": "LesFousDAstroMembres/1.0"},
    )
    try:
        with build_opener(_SansRedirection()).open(requete, timeout=8) as reponse:
            limite = MAX_MEDIA if action == "media" else MAX_JSON
            contenu = reponse.read(limite + 1)
            mime = reponse.headers.get_content_type()
        if len(contenu) > limite:
            raise ArticlesIndisponibles("Publication trop volumineuse.")
        if action == "media":
            if mime not in MIMES:
                raise ArticlesIndisponibles("Format de média non autorisé.")
            return contenu, mime
        if mime != "application/json":
            raise ArticlesIndisponibles("Réponse Bludit non reconnue.")
        donnees = json.loads(contenu)
        if not isinstance(donnees, dict) or donnees.get("schema") != 1:
            raise ArticlesIndisponibles("Version de publication non reconnue.")
        return donnees
    except HTTPError as erreur:
        if erreur.code == 404 and action in {"article", "media"}:
            raise ArticleIntrouvable() from None
        raise ArticlesIndisponibles("Le serveur de publications est indisponible.") from None
    except (OSError, ValueError, TypeError):
        # Aucun log d'URL, de jeton ou de texte privé.
        raise ArticlesIndisponibles("Les publications sont momentanément indisponibles.") from None


def _identifiant(valeur):
    return isinstance(valeur, str) and bool(IDENTIFIANT.fullmatch(valeur))


def _texte(valeur, limite=500):
    return valeur[:limite] if isinstance(valeur, str) else ""


def _presentation(source, acces):
    identifiant = source.get("id")
    if not _identifiant(identifiant):
        raise ArticlesIndisponibles("Publication non reconnue.")
    date = _texte(source.get("diffuse_le"), 40)
    try:
        libelle = datetime.fromisoformat(date.replace("Z", "+00:00")).strftime("%d/%m/%Y")
    except ValueError:
        libelle = ""
    couverture = source.get("couverture")
    return {
        "id": identifiant, "titre": _texte(source.get("titre"), 250),
        "description": _texte(source.get("description"), 700),
        "categorie": _texte(source.get("categorie"), 100), "format": "Article",
        "date_libelle": libelle, "diffuse_le": date,
        "url": url_for("espace_personnel.article_abonne", article_id=identifiant),
        "image": url_for("espace_personnel.media_article_abonne", article_id=identifiant, media_id=couverture)
        if acces and _identifiant(couverture) else "",
        "image_alt": _texte(source.get("titre"), 250),
    }


def catalogue_articles(acces=False):
    donnees = _requete("catalogue").get("articles")
    if not isinstance(donnees, list) or len(donnees) > 1000:
        raise ArticlesIndisponibles("Catalogue non reconnu.")
    return [_presentation(source, acces) for source in donnees if isinstance(source, dict)]


_BALISES = {"p", "br", "h2", "h3", "h4", "h5", "h6", "strong", "em", "b", "i", "u", "s",
            "ul", "ol", "li", "blockquote", "figure", "figcaption", "img", "a", "hr", "div", "span",
            "table", "caption", "thead", "tbody", "tfoot", "tr", "th", "td", "sup", "sub", "code", "pre"}
_SUPPRIMER = {"script", "style", "iframe", "object", "embed", "form", "input", "button", "textarea",
              "select", "link", "meta", "base", "svg", "math", "template", "audio", "video", "source"}


def _html_prive(texte, article_id, medias):
    if not isinstance(texte, str) or len(texte) > MAX_JSON:
        raise ArticlesIndisponibles("Texte non reconnu.")
    try:
        racine = html.fragment_fromstring(texte, create_parent="div")
    except (etree.ParserError, ValueError):
        raise ArticlesIndisponibles("Texte illisible.") from None
    for element in list(racine.iterdescendants()):
        if element.getparent() is None:
            continue
        balise = element.tag.lower() if isinstance(element.tag, str) else ""
        if balise in _SUPPRIMER or not balise:
            if isinstance(element.tag, str):
                element.drop_tree()
            else:
                element.getparent().remove(element)
            continue
        if balise not in _BALISES:
            element.drop_tag()
            continue
        attributs = dict(element.attrib)
        element.attrib.clear()
        if balise in {"img", "a"}:
            attribut = "src" if balise == "img" else "href"
            valeur = attributs.get(attribut, "").strip()
            if valeur.startswith("fous-media:"):
                identifiant = valeur[len("fous-media:"):]
                if identifiant not in medias:
                    raise ArticlesIndisponibles("Média de publication non reconnu.")
                element.set(attribut, url_for("espace_personnel.media_article_abonne",
                                             article_id=article_id, media_id=identifiant))
            elif balise == "a" and _lien_externe(valeur):
                element.set("href", valeur)
                element.set("rel", "noopener noreferrer")
            elif balise == "a" and valeur.startswith("#"):
                element.set("href", valeur)
            elif balise == "a" and valeur.startswith("/") and not valeur.startswith("//"):
                element.set("href", valeur)
            elif balise == "img":
                # Aucun chargement direct d'une image Bludit ou d'un tiers.
                raise ArticlesIndisponibles("Une image n’a pas été protégée lors de la diffusion.")
            if balise == "img":
                element.set("alt", attributs.get("alt", "")[:500])
                element.set("loading", "lazy")
                element.set("decoding", "async")
        if balise in {"th", "td"}:
            for cle in ("colspan", "rowspan"):
                if attributs.get(cle, "").isdigit() and 0 < int(attributs[cle]) <= 20:
                    element.set(cle, attributs[cle])
        if attributs.get("id") and re.fullmatch(r"[\w-]{1,100}", attributs["id"]):
            element.set("id", attributs["id"])
    return escape(racine.text or "") + "".join(html.tostring(enfant, encoding="unicode") for enfant in racine)


def _lien_externe(valeur):
    try:
        return urlsplit(valeur).scheme in {"https", "http", "mailto"}
    except ValueError:
        return False


def lire_article(article_id):
    if not _identifiant(article_id):
        raise ArticleIntrouvable()
    source = _requete("article", id=article_id).get("article")
    if not isinstance(source, dict) or source.get("id") != article_id:
        raise ArticlesIndisponibles("Publication non reconnue.")
    medias = source.get("medias", [])
    if not isinstance(medias, list) or not all(_identifiant(media) for media in medias):
        raise ArticlesIndisponibles("Médias non reconnus.")
    article = _presentation(source, True)
    article["contenu"] = _html_prive(source.get("html"), article_id, set(medias))
    return article


def lire_media(article_id, media_id):
    if not _identifiant(article_id) or not _identifiant(media_id):
        raise ArticleIntrouvable()
    # Bludit relit la diffusion et son manifeste à chaque accès, même image seule.
    return _requete("media", id=article_id, media=media_id)
