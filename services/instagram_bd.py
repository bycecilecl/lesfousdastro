"""Publish newly observed Bludit comics to Instagram; disabled until configured.

No web request triggers publishing. A separate polling worker holds a PostgreSQL
advisory lock, and persists the publish intention BEFORE calling Meta. Ambiguous
publish results are reconciled, never blindly retried.
"""
from __future__ import annotations

import base64
from datetime import datetime, timezone
import hashlib
from html.parser import HTMLParser
from io import BytesIO
import json
import os
from pathlib import Path
import re
from urllib.parse import quote, unquote, urljoin, urlsplit

import requests
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import (Column, DateTime, Integer, MetaData, String, Table,
                        Text, insert, select, update)

from services.social_content import social_kind, social_sources, tags_for
from services.article_social_cover import ARTICLE_COVER_VERSION, article_cover

metadata = MetaData()
accounts = Table("instagram_bd_accounts", metadata,
    Column("scope", String(64), primary_key=True),
    Column("initialized_at", DateTime(timezone=True), nullable=False))
posts = Table("instagram_bd_posts", metadata,
    Column("scope", String(64), primary_key=True),
    Column("slug", String(220), primary_key=True),
    Column("status", String(24), nullable=False),
    Column("attempts", Integer, nullable=False, default=0),
    Column("container_id", String(100)),
    Column("children", Text),
    Column("fingerprint", String(24)),
    Column("media_id", String(100)),
    Column("error", Text),
    Column("updated_at", DateTime(timezone=True), nullable=False))

MAX_IMAGE_BYTES = 8 * 1024 * 1024
LOCK_KEY = 2026121201
_STATIC_ROOT = Path(__file__).resolve().parents[1] / "static"


def enabled():
    return os.getenv("INSTAGRAM_BD_AUTO", "").lower() in {"1", "true", "on", "yes"}


def public_origin():
    value = os.getenv("INSTAGRAM_BD_PUBLIC_URL", "https://lesfousdastro.fr").rstrip("/")
    parsed = urlsplit(value)
    if parsed.scheme != "https" or not parsed.hostname or parsed.path or parsed.query or parsed.fragment or parsed.username:
        raise ValueError("INSTAGRAM_BD_PUBLIC_URL doit être une origine HTTPS")
    return value


def scope_key():
    account = os.getenv("INSTAGRAM_ACCOUNT_ID", "")
    if not re.fullmatch(r"[0-9]+", account):
        raise ValueError("INSTAGRAM_ACCOUNT_ID manquant ou invalide")
    cms = os.getenv("BLUDIT_BLOG_URL", "").rstrip("/")
    if not cms.startswith("https://"):
        raise ValueError("BLUDIT_BLOG_URL HTTPS requis")
    return hashlib.sha256(f"{account}|{cms}|{public_origin()}".encode()).hexdigest()


class _Text(HTMLParser):
    blocks = {"p", "div", "section", "article", "h1", "h2", "h3", "h4", "h5", "h6",
              "blockquote", "ul", "ol", "table", "tr", "pre", "figure", "figcaption"}
    hidden = {"script", "style", "noscript", "template", "svg", "head"}

    def __init__(self):
        super().__init__()
        self.parts = []
        self.ignored = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.hidden:
            self.ignored += 1
        elif not self.ignored:
            if tag in self.blocks:
                self.parts.append("\n\n")
            elif tag == "li":
                self.parts.append("• " if self.parts and self.parts[-1].endswith("\n") else "\n• ")
            elif tag == "br":
                self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.hidden:
            self.ignored = max(0, self.ignored - 1)
        elif not self.ignored:
            if tag in self.blocks:
                self.parts.append("\n\n")
            elif tag == "li":
                self.parts.append("\n")

    def handle_data(self, data):
        if not self.ignored:
            value = re.sub(r"\s+", " ", data)
            if value == " " and self.parts and self.parts[-1].endswith("\n"):
                return
            self.parts.append(value)


def article_text(value):
    """Keep the article's visible paragraphs, never image alt text or HTML."""
    parser = _Text()
    parser.feed(str(value or ""))
    lines = [line.strip() for line in "".join(parser.parts).splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def plain(value):
    return " ".join(article_text(value).split())


def article_intro(content, title="", *, max_chars=1400):
    """Up to three opening paragraphs; never replace the text with SEO copy."""
    paragraphs = [part.strip() for part in article_text(content).split("\n\n") if part.strip()]
    if paragraphs and " ".join(paragraphs[0].split()).casefold() == plain(title).casefold():
        paragraphs.pop(0)
    chosen = []
    for paragraph in paragraphs[:3]:
        proposed = "\n\n".join([*chosen, paragraph])
        if len(proposed) > max_chars:
            if not chosen:
                # A single giant paragraph must still fit a social caption.
                # Prefer a complete sentence; fall back to a complete word.
                prefix = paragraph[:max_chars - 2]
                ends = list(re.finditer(r"[.!?…](?=\s|$)", prefix))
                if ends:
                    chosen.append(prefix[:ends[-1].end()].rstrip())
                else:
                    space = prefix.rfind(" ")
                    if space > 0:
                        chosen.append(prefix[:space].rstrip() + "…")
                    else:
                        raise ValueError("Le début de l’article contient un mot trop long pour la légende")
            break
        chosen.append(paragraph)
    return "\n\n".join(chosen)


def _hashtags(text):
    # Protect real text hashtags, not fragments belonging to an article URL.
    links = [(match.start(), match.end()) for match in re.finditer(r"https?://\S+", text)]
    return [match for match in re.finditer(r"(?<![\w/#])#[\w\u0300-\u036f]+", text)
            if not any(start <= match.start() < end for start, end in links)]


def caption_for(comic, content):
    if comic.get("kind") == "article":
        url = public_origin() + "/blog/" + quote(comic["slug"], safe="")
        title = plain(comic["title"])
        suffix = "Lire la suite sur le blog — lien dans ma bio.\n" + url
        budget = min(1400, 2200 - len(title) - len(suffix) - 4)
        if budget < 100:
            raise ValueError("Le titre de l’article est trop long pour sa légende")
        body = article_intro(content, comic["title"], max_chars=budget)
        if not body:
            raise ValueError("Ajoute du texte au début de l’article avant son partage")
        caption = "\n\n".join([title, body, suffix])
        if len(_hashtags(caption)) > 30:
            raise ValueError("Le début de l’article contient trop de hashtags")
        return caption, "article-intro", len(article_text(content)) > len(body)
    body = article_text(content)
    source = "article" if body else "description"
    text = "\n\n".join(filter(None, [plain(comic["title"]), body or plain(comic["description"])]))
    matches = _hashtags(text)
    if len(matches) > 30:
        raise ValueError("La légende contient plus de 30 hashtags ; réduis leur nombre avant publication")
    hashtags = {}
    for match in matches:
        hashtags.setdefault(match.group().casefold(), match.group())
    section = "blog" if comic.get("kind") == "article" else "bd"
    url = public_origin() + "/" + section + "/" + quote(comic["slug"], safe="")
    complete = text + "\n\n" + url
    if len(complete) <= 2200:
        return complete, source, False
    suffix = "\n\n… Suite de l’article :\n" + url
    reserved = suffix + ("\n\n" + " ".join(hashtags.values()) if hashtags else "")
    budget = 2200 - len(reserved)
    if budget <= 0:
        raise ValueError("Les hashtags et le lien dépassent la place disponible ; raccourcis-les avant publication")
    excerpt = text[:budget].rstrip()
    # Prefer a complete paragraph or sentence near the limit; otherwise a word.
    boundaries = [excerpt.rfind("\n\n")]
    boundaries.extend(match.end() for match in re.finditer(r"[.!?…](?=\s|$)", excerpt))
    natural = max(boundaries)
    if natural >= budget * 0.6:
        excerpt = excerpt[:natural].rstrip()
    elif len(text) > budget and not text[budget].isspace():
        space = excerpt.rfind(" ")
        if space > 0:
            excerpt = excerpt[:space].rstrip()
    # Never leave half a hashtag in the excerpt. Full tokens are restored below.
    for match in matches:
        if match.start() < len(excerpt) < match.end():
            excerpt = excerpt[:match.start()].rstrip()
            break
    present = {match.group().casefold() for match in _hashtags(excerpt)}
    missing = [tag for key, tag in hashtags.items() if key not in present]
    if missing:
        suffix += "\n\n" + " ".join(missing)
    return excerpt + suffix, source, True


def comic_data(page):
    kind = social_kind(page)
    if not kind:
        return None
    comic = {"slug": page["slug"], "title": str(page.get("title") or page["slug"]),
             "description": str(page.get("description") or ""), "kind": kind}
    excluded = "sans-instagram" in tags_for(page)
    content = str(page.get("content") or "")
    if kind == "article" and not article_intro(content, comic["title"]):
        return None
    sources = social_sources(page, kind)
    caption, caption_source, caption_truncated = caption_for(comic, content)
    rendering = [sources, caption]
    if kind == "article":
        rendering.append(ARTICLE_COVER_VERSION)
    fingerprint = hashlib.sha256(json.dumps(rendering, ensure_ascii=False).encode()).hexdigest()[:24]
    return {**comic, "sources": sources, "caption": caption,
            "caption_source": caption_source, "caption_truncated": caption_truncated,
            "excluded": excluded, "fingerprint": fingerprint}


def jpeg_slide(source, *, article_title=None):
    """Fetch only a published site's own media; preserve all lettering, no crop."""
    if source.startswith("data:image/"):
        header, _, encoded = source.partition(",")
        if header not in {f"data:image/{kind};base64" for kind in ("png", "webp", "jpeg", "gif")} or len(encoded) > 11 * 1024 * 1024:
            raise ValueError("Image intégrée invalide")
        try:
            body = base64.b64decode(encoded, validate=True)
        except ValueError:
            raise ValueError("Image intégrée invalide") from None
    else:
        url = urljoin(public_origin() + "/", source)
        parsed = urlsplit(url)
        if (parsed.netloc != urlsplit(public_origin()).netloc or parsed.scheme != "https"
                or parsed.query or parsed.fragment or parsed.username
                or not parsed.path.startswith(("/blog/media/", "/static/"))
                or ".." in unquote(parsed.path).split("/")):
            raise ValueError("Utilise les images hébergées sur ton site pour Instagram")
        # Meta may fetch all carousel slides concurrently. Calling our own
        # Flask media routes here can occupy every worker and deadlock them.
        # Read trusted static files locally and Bludit uploads directly.
        if parsed.path.startswith("/static/"):
            root = _STATIC_ROOT.resolve()
            path = (root / unquote(parsed.path.removeprefix("/static/"))).resolve()
            if not path.is_relative_to(root):
                raise ValueError("Chemin de l'image invalide")
            try:
                with path.open("rb") as source_file:
                    body = source_file.read(MAX_IMAGE_BYTES + 1)
            except OSError:
                raise ValueError("Image du site indisponible") from None
        else:
            cms = os.getenv("BLUDIT_BLOG_URL", "").rstrip("/")
            if not cms.startswith("https://"):
                raise ValueError("Bludit HTTPS non configuré")
            upstream = cms + "/bl-content/uploads/" + parsed.path.removeprefix("/blog/media/")
            try:
                with requests.get(upstream, headers={"User-Agent": "LesFousDAstroBlog/1.0"},
                                  timeout=(5, 20), stream=True, allow_redirects=False) as response:
                    if response.status_code != 200:
                        raise ValueError("Image du site indisponible")
                    data = bytearray()
                    for chunk in response.iter_content(65536):
                        data.extend(chunk)
                        if len(data) > MAX_IMAGE_BYTES:
                            raise ValueError("Image source trop lourde")
                    body = bytes(data)
            except requests.RequestException:
                raise ValueError("Téléchargement de l'image indisponible") from None
    if not body or len(body) > MAX_IMAGE_BYTES:
        raise ValueError("Image source vide ou trop lourde")
    try:
        with Image.open(BytesIO(body)) as original:
            if original.width * original.height > 25_000_000:
                raise ValueError("Dimensions de l'image trop grandes")
            image = ImageOps.exif_transpose(original).convert("RGBA")
            if article_title is not None:
                canvas = article_cover(image, article_title)
            else:
                image = ImageOps.contain(image, (1080, 1350), Image.Resampling.LANCZOS)
                canvas = Image.new("RGB", (1080, 1350), "#FFF9F0")
                canvas.paste(image, ((1080-image.width)//2, (1350-image.height)//2), image)
            output = BytesIO()
            canvas.save(output, "JPEG", quality=94, optimize=True)
            return output.getvalue()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise ValueError("Image illisible") from None


def social_jpeg(source, publication):
    if publication.get("kind") == "article":
        return jpeg_slide(source, article_title=plain(publication["title"]))
    return jpeg_slide(source)


class MetaError(RuntimeError):
    pass


class MetaClient:
    def __init__(self):
        self.account = os.getenv("INSTAGRAM_ACCOUNT_ID", "")
        self.token = os.getenv("INSTAGRAM_ACCESS_TOKEN", "")
        self.version = os.getenv("INSTAGRAM_API_VERSION", "v27.0")
        mode = os.getenv("INSTAGRAM_LOGIN_MODE", "unified").strip().lower()
        hosts = {"unified": "graph.facebook.com", "instagram": "graph.instagram.com"}
        if mode not in hosts:
            raise ValueError("INSTAGRAM_LOGIN_MODE doit être unified ou instagram")
        self.host = hosts[mode]
        if not self.token or not re.fullmatch(r"v[0-9]+\.0", self.version):
            raise ValueError("Connexion Meta non configurée")

    def call(self, method, path, *, files=None, **data):
        try:
            response = requests.request(method, f"https://{self.host}/{self.version}/{path}",
                headers={"Authorization": f"Bearer {self.token}"},
                params=data if method == "GET" else None,
                data=data if method == "POST" else None,
                files=files,
                timeout=(5, 30), allow_redirects=False)
            payload = response.json()
        except (requests.RequestException, ValueError):
            raise MetaError("Réponse Meta indisponible ; vérifie la connexion") from None
        if not isinstance(payload, dict) or response.status_code != 200 or "error" in payload:
            error = payload.get("error", {}) if isinstance(payload, dict) else {}
            # Never persist/log Meta's raw messages, tokens or response URLs.
            code = error.get("code") if isinstance(error, dict) else None
            raise MetaError(f"Meta a refusé la requête (HTTP {response.status_code}, code {code if isinstance(code, int) else 'inconnu'})")
        return payload

    def create(self, **data):
        result = self.call("POST", f"{self.account}/media", **data)
        value = result.get("id", "")
        if not re.fullmatch(r"[0-9]+", str(value)):
            raise MetaError("Identifiant du conteneur Meta manquant")
        return str(value)

    def status(self, container):
        return self.call("GET", container, fields="status_code").get("status_code")

    def publish(self, container):
        result = self.call("POST", f"{self.account}/media_publish", creation_id=container)
        value = result.get("id", "")
        if not re.fullmatch(r"[0-9]+", str(value)):
            raise MetaError("Publication envoyée mais identifiant non reçu")
        return str(value)


def _record(connection, scope, slug, status, **values):
    connection.execute(update(posts).where(posts.c.scope == scope, posts.c.slug == slug)
        .values(status=status, updated_at=datetime.now(timezone.utc), **values))
    connection.commit()


def initialize(connection, pages):
    """Explicit baseline: existing comics are skipped, never sent to Meta."""
    scope = scope_key()
    if connection.execute(select(accounts).where(accounts.c.scope == scope)).first():
        return 0
    count = 0
    for page in pages:
        comic = comic_data(page)
        if comic:
            connection.execute(insert(posts).values(scope=scope, slug=comic["slug"],
                status="existing", attempts=0, updated_at=datetime.now(timezone.utc)))
            count += 1
    connection.execute(insert(accounts).values(scope=scope, initialized_at=datetime.now(timezone.utc)))
    connection.commit()
    return count


def queue_one(connection, page):
    """Explicitly select one existing comic for a trial; never reset an attempt."""
    comic = comic_data(page)
    if not comic or comic["excluded"]:
        raise ValueError("Choisis une BD ou un article marqué share, publié et sans sans-instagram")
    if not 1 <= len(comic["sources"]) <= 20:
        raise ValueError("Il faut entre 1 et 20 slides pour Instagram")
    scope = scope_key()
    row = connection.execute(select(posts).where(posts.c.scope == scope,
        posts.c.slug == comic["slug"])).mappings().first()
    if row is None:
        connection.execute(insert(posts).values(scope=scope, slug=comic["slug"],
            status="pending", attempts=0, updated_at=datetime.now(timezone.utc)))
        connection.commit()
    elif row["status"] in {"existing", "excluded"}:
        _record(connection, scope, comic["slug"], "pending", error=None)
    # published/error/uncertain and ongoing attempts keep their durable state.
    return comic["slug"]


def synchronize(connection, pages, client=None, *, only_slug=None):
    scope = scope_key()
    if not connection.execute(select(accounts).where(accounts.c.scope == scope)).first():
        raise ValueError("Initialise d'abord les BD existantes avec scripts/instagram_bd.py init")
    comics = {}
    for page in pages:
        comic = comic_data(page)
        if comic and (only_slug is None or comic["slug"] == only_slug):
            comics[comic["slug"]] = comic
    known = {row.slug: dict(row._mapping) for row in connection.execute(select(posts).where(posts.c.scope == scope))}
    for slug, comic in comics.items():
        if slug not in known:
            connection.execute(insert(posts).values(scope=scope, slug=slug,
                status="excluded" if comic["excluded"] else "pending", attempts=0,
                updated_at=datetime.now(timezone.utc)))
        elif (comic["kind"] == "article" and not comic["excluded"]
              and known[slug]["status"] in {"existing", "excluded"}):
            # The explicit article tag is consent even for a previously seen
            # article. Published, failed and ambiguous attempts stay untouched.
            _record(connection, scope, slug, "pending", error=None)
    connection.commit()
    client = client or MetaClient()
    query = select(posts).where(posts.c.scope == scope,
        posts.c.status.in_(["pending", "preparing", "children", "processing", "publishing", "uncertain"]))
    if only_slug is not None:
        query = query.where(posts.c.slug == only_slug)
    rows = connection.execute(query.order_by(posts.c.updated_at)).mappings().all()
    for row in rows[:3]:
        slug, status = row["slug"], row["status"]
        # A publish may have succeeded before a process died. Only query Meta;
        # never issue another media_publish automatically for that attempt.
        if status in {"publishing", "uncertain"}:
            try:
                state = client.status(row["container_id"])
                _record(connection, scope, slug, "published" if state == "PUBLISHED" else "uncertain")
            except MetaError:
                _record(connection, scope, slug, "uncertain", error="Vérifie Instagram avant toute relance")
            continue
        comic = comics.get(slug)
        if not comic or comic["excluded"]:
            _record(connection, scope, slug, "excluded", error="BD retirée ou exclue")
            continue
        try:
            if not 1 <= len(comic["sources"]) <= 20:
                raise ValueError("Il faut entre 1 et 20 slides pour Instagram")
            container = row["container_id"]
            if status in {"children", "processing"} and row["fingerprint"] != comic["fingerprint"]:
                status = "pending"
            if status in {"pending", "preparing"}:
                if row["attempts"] >= 3:
                    raise ValueError("Préparation interrompue trois fois ; relance manuelle nécessaire")
                # A crash while preparing only leaves unpublished containers.
                _record(connection, scope, slug, "preparing", attempts=row["attempts"] + 1)
                for source in comic["sources"]:
                    social_jpeg(source, comic)
                children = []
                for index, source in enumerate(comic["sources"]):
                    image_url = (public_origin() + "/bd/" + quote(slug, safe="")
                        + f"/instagram/{index}.jpg?v=" + comic["fingerprint"])
                    fields = {"image_url": image_url}
                    if len(comic["sources"]) > 1:
                        fields["is_carousel_item"] = "true"
                    else:
                        fields["caption"] = comic["caption"]
                    children.append(client.create(**fields))
                _record(connection, scope, slug, "children", children=json.dumps(children),
                        fingerprint=comic["fingerprint"], error=None)
                status = "children"
            if status == "children":
                if row["status"] == "children" and row["fingerprint"] == comic["fingerprint"]:
                    children = json.loads(row["children"])
                states = [client.status(child) for child in children]
                if any(state in {"ERROR", "EXPIRED"} for state in states):
                    raise MetaError("Une slide a été refusée ou a expiré")
                if not all(state == "FINISHED" for state in states):
                    _record(connection, scope, slug, "children")
                    continue
                container = (children[0] if len(children) == 1 else client.create(
                    media_type="CAROUSEL", children=",".join(children), caption=comic["caption"]))
                _record(connection, scope, slug, "processing", container_id=container,
                        fingerprint=comic["fingerprint"], error=None)
            state = client.status(container)
            if state == "PUBLISHED":
                _record(connection, scope, slug, "published")
            elif state in {"ERROR", "EXPIRED"}:
                raise MetaError("Conteneur Instagram refusé ou expiré")
            elif state == "FINISHED":
                # Persist BEFORE the external side effect, even on timeout.
                _record(connection, scope, slug, "publishing")
                try:
                    media_id = client.publish(container)
                except MetaError:
                    _record(connection, scope, slug, "uncertain", error="Vérifie Instagram avant toute relance")
                else:
                    _record(connection, scope, slug, "published", media_id=media_id, error=None)
        except (ValueError, MetaError) as error:
            _record(connection, scope, slug, "error", error=str(error))
    return len(rows)
