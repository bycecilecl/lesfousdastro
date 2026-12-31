"""Explicit social selection, separate from the public BD reader categories."""
import os

from services.bd_content import bd_image_sources

ARTICLE_SHARE_TAG = "share"


def tags_for(page):
    tags = page.get("tags") or []
    if isinstance(tags, dict):
        tags = list(tags)
    elif isinstance(tags, str):
        tags = tags.split(",")
    if not isinstance(tags, (list, tuple, set)):
        return set()
    return {str(tag).strip().lower().replace(" ", "-") for tag in tags}


def social_kind(page):
    """Never infer a comic from general astrology categories or its images."""
    slug = page.get("slug")
    if (page.get("type") != "published" or not isinstance(slug, str)
            or not 0 < len(slug) <= 220 or "/" in slug or ".." in slug):
        return None
    category = str(page.get("category") or "").strip().lower().replace(" ", "-")
    if category in {"bd", "bandes-dessinees"}:
        return "bd"
    if ARTICLE_SHARE_TAG in tags_for(page):
        return "article"
    return None


def social_sources(page, kind):
    """Every comic slide; article cover, or only its first illustration."""
    sources = bd_image_sources(str(page.get("content") or ""))
    if kind == "article":
        cover = str(page.get("coverImage") or "").strip()
        sources = [cover] if cover else sources[:1]
    cms = os.getenv("BLUDIT_BLOG_URL", "").rstrip("/")
    result = []
    for source in sources:
        if cms and source.startswith(cms + "/bl-content/uploads/"):
            source = "/blog/media/" + source[len(cms + "/bl-content/uploads/"):]
        elif source.startswith("/bl-content/uploads/"):
            source = "/blog/media/" + source[len("/bl-content/uploads/"):]
        result.append(source)
    return result
