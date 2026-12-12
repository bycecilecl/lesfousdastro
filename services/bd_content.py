"""Shared, side-effect-free BD classification and image order."""
from html.parser import HTMLParser

BD_THEMES = {
    "bases": "Les bases", "placements": "Les placements",
    "aspects": "Les aspects", "sitcom-astro": "Sitcom astro",
}
BD_THEME_ALIASES = {
    "les-bases": "bases", "les-placements": "placements", "les-aspects": "aspects",
}


def is_bd_page(page):
    category = str(page.get("category") or "").strip().lower().replace(" ", "-")
    slug = page.get("slug")
    return (page.get("type") == "published"
            and (category in {"bd", "bandes-dessinees"}
                 or BD_THEME_ALIASES.get(category, category) in BD_THEMES)
            and isinstance(slug, str) and 0 < len(slug) <= 220
            and "/" not in slug and ".." not in slug)


class _ImageSources(HTMLParser):
    def __init__(self):
        super().__init__()
        self.sources = []

    def handle_starttag(self, tag, attrs):
        if tag == "img":
            source = dict(attrs).get("src", "")
            if source:
                self.sources.append(source)


def bd_image_sources(content):
    parser = _ImageSources()
    parser.feed(content)
    return parser.sources
