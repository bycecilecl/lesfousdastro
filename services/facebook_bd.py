"""Native Facebook Page photo posts, with independent durable delivery state."""
from datetime import datetime, timezone
import hashlib
import json
import os
import re
from urllib.parse import quote

from sqlalchemy import (Column, DateTime, Integer, MetaData, String, Table, Text,
                        insert, select, update)

from services.social_content import social_kind, social_sources, tags_for
from services.instagram_bd import MetaClient, MetaError, article_intro, article_text, jpeg_slide, plain, public_origin, social_jpeg
from services.article_social_cover import ARTICLE_COVER_VERSION

metadata = MetaData()
accounts = Table("facebook_bd_accounts", metadata,
    Column("scope", String(64), primary_key=True),
    Column("initialized_at", DateTime(timezone=True), nullable=False))
posts = Table("facebook_bd_posts", metadata,
    Column("scope", String(64), primary_key=True),
    Column("slug", String(220), primary_key=True),
    Column("status", String(24), nullable=False),
    Column("attempts", Integer, nullable=False, default=0),
    Column("photos", Text), Column("fingerprint", String(64)),
    Column("post_id", String(100)), Column("error", Text),
    Column("updated_at", DateTime(timezone=True), nullable=False))


def enabled():
    return os.getenv("FACEBOOK_BD_AUTO", "").lower() in {"1", "true", "on", "yes"}


def scope_key():
    page_id = os.getenv("FACEBOOK_PAGE_ID", "")
    if not re.fullmatch(r"[0-9]+", page_id):
        raise ValueError("FACEBOOK_PAGE_ID manquant ou invalide")
    cms = os.getenv("BLUDIT_BLOG_URL", "").rstrip("/")
    if not cms.startswith("https://"):
        raise ValueError("BLUDIT_BLOG_URL HTTPS requis")
    return hashlib.sha256(f"{page_id}|{cms}|{public_origin()}".encode()).hexdigest()


def facebook_data(page):
    kind = social_kind(page)
    if not kind:
        return None
    excluded = "sans-facebook" in tags_for(page)
    content = str(page.get("content") or "")
    sources = social_sources(page, kind)
    if kind == "article":
        body = article_intro(content, page.get("title") or page["slug"])
        if not body:
            return None
    else:
        body = article_text(content) or plain(page.get("description"))
    message = "\n\n".join(filter(None, [plain(page.get("title") or page["slug"]), body]))
    # Preserve the existing link-free comic text. Selected articles get their
    # one canonical blog link below, after removing links from the prose.
    message = re.sub(r"(?:https?://|www\.)[^\s<>]+", "", message, flags=re.IGNORECASE)
    message = re.sub(r"(?<![\w@#])(?:[^\W_](?:[\w-]*[^\W_])?\.)+[^\W\d_]{2,63}(?:[/?#][^\s<>]*)?",
                     "", message, flags=re.IGNORECASE)
    message = re.sub(r"[ \t]+\n", "\n", message)
    message = re.sub(r"\n{3,}", "\n\n", message).strip()
    if kind == "article":
        message += "\n\nLire la suite sur le blog :\n" + public_origin() + "/blog/" + quote(page["slug"], safe="")
    if len(message) > 60000:
        raise ValueError("Le texte dépasse les 60 000 caractères pris en charge ; raccourcis-le avant publication")
    rendering = [sources, message]
    if kind == "article":
        rendering.append(ARTICLE_COVER_VERSION)
    fingerprint = hashlib.sha256(json.dumps(rendering, ensure_ascii=False).encode()).hexdigest()
    return {"slug": page["slug"], "sources": sources, "message": message,
            "excluded": excluded, "fingerprint": fingerprint, "kind": kind,
            "title": plain(page.get("title") or page["slug"])}


class FacebookClient(MetaClient):
    def __init__(self):
        self.account = os.getenv("FACEBOOK_PAGE_ID", "")
        self.token = os.getenv("FACEBOOK_PAGE_ACCESS_TOKEN", "").strip()
        self.version = os.getenv("FACEBOOK_API_VERSION", os.getenv("INSTAGRAM_API_VERSION", "v27.0"))
        self.host = "graph.facebook.com"
        if not self.token or not re.fullmatch(r"v[0-9]+\.0", self.version):
            raise ValueError("Connexion à la Page Facebook non configurée")

    def verify(self):
        page = self.call("GET", "me", fields="id,name,category")
        if not page.get("category") or (self.account and str(page.get("id")) != self.account):
            raise ValueError("Le jeton doit appartenir à la Page Facebook choisie")
        return page

    def upload(self, image):
        response = self.call("POST", f"{self.account}/photos", published="false",
            files={"source": ("slide.jpg", image, "image/jpeg")})
        identifier = str(response.get("id") or "")
        if not re.fullmatch(r"[0-9]+", identifier):
            raise MetaError("Identifiant de la photo Facebook manquant")
        return identifier

    def publish_photos(self, photo_ids, message):
        response = self.call("POST", f"{self.account}/feed", message=message, published="true",
            attached_media=json.dumps([{"media_fbid": photo} for photo in photo_ids]))
        identifier = str(response.get("id") or "")
        if not re.fullmatch(r"[0-9]+(?:_[0-9]+)?", identifier):
            raise MetaError("Identifiant du post Facebook non reçu")
        return identifier

    def find_published_post(self, photo_ids):
        stories = [self.call("GET", photo, fields="page_story_id").get("page_story_id") for photo in photo_ids]
        if stories and all(stories) and len(set(stories)) == 1:
            return str(stories[0])
        return None


def _record(connection, scope, slug, status, **values):
    connection.execute(update(posts).where(posts.c.scope == scope, posts.c.slug == slug)
        .values(status=status, updated_at=datetime.now(timezone.utc), **values))
    connection.commit()


def initialize(connection, pages):
    scope = scope_key()
    if connection.execute(select(accounts).where(accounts.c.scope == scope)).first():
        return 0
    count = 0
    for page in pages:
        if social_kind(page):
            connection.execute(insert(posts).values(scope=scope, slug=page["slug"], status="existing",
                attempts=0, updated_at=datetime.now(timezone.utc)))
            count += 1
    connection.execute(insert(accounts).values(scope=scope, initialized_at=datetime.now(timezone.utc)))
    connection.commit()
    return count


def queue_one(connection, page):
    comic = facebook_data(page)
    if not comic or comic["excluded"]:
        raise ValueError("Choisis une BD ou un article marqué share, publié et sans sans-facebook")
    if not 1 <= len(comic["sources"]) <= 20:
        raise ValueError("Le programme prend en charge 1 à 20 slides, sans en supprimer")
    scope = scope_key()
    row = connection.execute(select(posts).where(posts.c.scope == scope,
        posts.c.slug == comic["slug"])).mappings().first()
    if row is None:
        connection.execute(insert(posts).values(scope=scope, slug=comic["slug"], status="pending",
            attempts=0, updated_at=datetime.now(timezone.utc)))
        connection.commit()
    elif row["status"] in {"existing", "excluded"}:
        _record(connection, scope, comic["slug"], "pending", error=None)
    return comic["slug"]


def synchronize(connection, pages, client=None, *, only_slug=None):
    scope = scope_key()
    if not connection.execute(select(accounts).where(accounts.c.scope == scope)).first():
        raise ValueError("Initialise d'abord Facebook avec scripts/facebook_bd.py init")
    raw = {page["slug"]: page for page in pages if social_kind(page)
           and (only_slug is None or page["slug"] == only_slug)}
    known = {row.slug: dict(row._mapping) for row in connection.execute(select(posts).where(posts.c.scope == scope))}
    for slug in raw:
        if slug not in known:
            connection.execute(insert(posts).values(scope=scope, slug=slug, status="pending",
                attempts=0, updated_at=datetime.now(timezone.utc)))
        elif (social_kind(raw[slug]) == "article" and "sans-facebook" not in tags_for(raw[slug])
              and known[slug]["status"] in {"existing", "excluded"}):
            _record(connection, scope, slug, "pending", error=None)
    connection.commit()
    query = select(posts).where(posts.c.scope == scope,
        posts.c.status.in_(["pending", "preparing", "publishing", "uncertain"]))
    if only_slug is not None:
        query = query.where(posts.c.slug == only_slug)
    rows = connection.execute(query.order_by(posts.c.updated_at)).mappings().all()
    if not rows:
        return 0
    client = client or FacebookClient()
    client.verify()
    for row in rows[:3]:
        slug = row["slug"]
        photos = json.loads(row["photos"] or "[]")
        if row["status"] in {"publishing", "uncertain"}:
            try:
                post_id = client.find_published_post(photos)
            except MetaError:
                post_id = None
            _record(connection, scope, slug, "published" if post_id else "uncertain", post_id=post_id)
            continue
        try:
            comic = facebook_data(raw[slug]) if slug in raw else None
            if not comic or comic["excluded"]:
                _record(connection, scope, slug, "excluded", error="BD retirée ou exclue")
                continue
            if not 1 <= len(comic["sources"]) <= 20:
                raise ValueError("Le programme prend en charge 1 à 20 slides, sans en supprimer")
            if row["attempts"] >= 3:
                raise ValueError("Trois préparations interrompues ; relance manuelle nécessaire")
            previous = row["updated_at"].replace(tzinfo=timezone.utc)
            if row["fingerprint"] != comic["fingerprint"] or (datetime.now(timezone.utc)-previous).total_seconds() > 23*3600:
                photos = []
            _record(connection, scope, slug, "preparing", attempts=row["attempts"]+1,
                fingerprint=comic["fingerprint"], photos=json.dumps(photos), error=None)
            images = [social_jpeg(source, comic) if comic["kind"] == "article" else jpeg_slide(source)
                      for source in comic["sources"]]
            for image in images[len(photos):]:
                photos.append(client.upload(image))
                _record(connection, scope, slug, "preparing", photos=json.dumps(photos))
            _record(connection, scope, slug, "publishing")
            try:
                post_id = client.publish_photos(photos, comic["message"])
            except MetaError:
                _record(connection, scope, slug, "uncertain", error="Vérifie la Page Facebook avant toute relance")
            else:
                _record(connection, scope, slug, "published", post_id=post_id, error=None)
        except (ValueError, MetaError) as error:
            _record(connection, scope, slug, "error", error=str(error))
    return len(rows)
