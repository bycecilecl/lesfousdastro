"""Offline-only contract; fake clients, fictitious pages, in-memory database."""
from datetime import datetime, timezone
from unittest.mock import Mock

import pytest
from sqlalchemy import create_engine, insert, select

from services import facebook_bd as fb, instagram_bd as ig
from services.social_content import social_kind


def page(**changes):
    return {"slug": "article-fictif", "title": "Article fictif", "type": "published",
            "category": "Les Bases", "tags": "", "description": "Présentation fictive.",
            "coverImage": "https://edition.example.test/bl-content/uploads/couverture.webp",
            "content": '<p>Texte complet fictif.</p><img src="/static/schema.webp">', **changes}


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setenv("INSTAGRAM_ACCOUNT_ID", "123")
    monkeypatch.setenv("FACEBOOK_PAGE_ID", "1234")
    monkeypatch.setenv("BLUDIT_BLOG_URL", "https://edition.example.test")
    monkeypatch.setenv("INSTAGRAM_BD_PUBLIC_URL", "https://site.example.test")
    monkeypatch.setattr("requests.request", Mock(side_effect=AssertionError("Réseau interdit")))
    monkeypatch.setattr("requests.get", Mock(side_effect=AssertionError("Réseau interdit")))
    monkeypatch.setattr(ig, "jpeg_slide", lambda source: b"fake-jpeg")
    monkeypatch.setattr(fb, "jpeg_slide", lambda source: b"fake-jpeg")


@pytest.mark.parametrize("category", ["Les Bases", "placements", "aspects", "sitcom-astro", "Analyses"])
def test_articles_need_explicit_choice(category):
    item = page(category=category)
    assert social_kind(item) is None
    assert ig.comic_data(item) is None
    assert fb.facebook_data(item) is None
    assert social_kind({**item, "tags": "share"}) == "article"


@pytest.mark.parametrize("category", ["BD", "bd", "bandes-dessinees"])
def test_comics_remain_automatic(category):
    assert social_kind(page(category=category)) == "bd"


@pytest.mark.parametrize("state", ["draft", "autosave", "scheduled", "static"])
def test_no_unpublished_content_is_shared(state):
    assert social_kind(page(type=state, tags="share")) is None
    assert social_kind(page(type=state, category="BD")) is None


def test_article_uses_cover_opening_text_and_correct_public_link():
    item = page(tags={"share": "Partager réseaux"})
    instagram = ig.comic_data(item)
    facebook = fb.facebook_data(item)
    assert instagram["sources"] == facebook["sources"] == ["/blog/media/couverture.webp"]
    for text in [instagram["caption"], facebook["message"]]:
        assert "Présentation fictive." not in text
        assert "Texte complet fictif." in text
        assert "https://site.example.test/blog/article-fictif" in text
        assert "/bd/article-fictif" not in text


def test_article_without_cover_uses_only_first_illustration():
    item = page(tags=["share"], coverImage="",
                content='<p>Introduction.</p><img src="/static/one.webp"><img src="/static/two.webp">')
    assert ig.comic_data(item)["sources"] == ["/static/one.webp"]
    assert fb.facebook_data(item)["sources"] == ["/static/one.webp"]


def test_comic_keeps_all_slides_and_full_text():
    item = page(category="BD", content='<p>Texte complet fictif.</p><img src="/static/one.webp"><img src="/static/two.webp">')
    for data, field in [(ig.comic_data(item), "caption"), (fb.facebook_data(item), "message")]:
        assert data["sources"] == ["/static/one.webp", "/static/two.webp"]
        assert "Texte complet fictif." in data[field]


class FakeInstagram:
    def __init__(self):
        self.sent = []

    def create(self, **data):
        return "111"

    def status(self, identifier):
        return "FINISHED"

    def publish(self, identifier):
        self.sent.append(identifier)
        return "222"


class FakeFacebook:
    def __init__(self):
        self.sent = []

    def verify(self):
        return {}

    def upload(self, image):
        return "111"

    def publish_photos(self, photos, message):
        self.sent.append(message)
        return "222"

    def find_published_post(self, photos):
        return None


@pytest.mark.parametrize("module,client_class", [(ig, FakeInstagram), (fb, FakeFacebook)])
def test_choice_once_and_no_republication_on_edit(module, client_class):
    engine = create_engine("sqlite://")
    module.metadata.create_all(engine)
    with engine.connect() as connection:
        module.initialize(connection, [])
        client = client_class()
        item = page()
        module.synchronize(connection, [item], client)
        assert not client.sent
        item["tags"] = "share"
        module.synchronize(connection, [item], client)
        assert len(client.sent) == 1
        item["description"] = "Retouche fictive."
        module.synchronize(connection, [item], client)
        item["tags"] = ""
        module.synchronize(connection, [item], client)
        item["tags"] = "share"
        module.synchronize(connection, [item], client)
        assert len(client.sent) == 1
    engine.dispose()


@pytest.mark.parametrize("module,client_class", [(ig, FakeInstagram), (fb, FakeFacebook)])
def test_old_pending_article_is_cancelled_without_choice(module, client_class):
    engine = create_engine("sqlite://")
    module.metadata.create_all(engine)
    with engine.connect() as connection:
        module.initialize(connection, [])
        connection.execute(insert(module.posts).values(scope=module.scope_key(), slug="article-fictif",
            status="pending", attempts=0, updated_at=datetime.now(timezone.utc)))
        connection.commit()
        client = client_class()
        module.synchronize(connection, [page()], client)
        assert not client.sent
        row = connection.execute(select(module.posts)).mappings().one()
        assert row["status"] == "excluded"
        module.synchronize(connection, [page(tags="share")], client)
        assert len(client.sent) == 1
    engine.dispose()


@pytest.mark.parametrize("module,client_class", [(ig, FakeInstagram), (fb, FakeFacebook)])
def test_existing_comics_are_not_republished(module, client_class):
    engine = create_engine("sqlite://")
    module.metadata.create_all(engine)
    with engine.connect() as connection:
        item = page(category="BD")
        module.initialize(connection, [item])
        client = client_class()
        module.synchronize(connection, [{**item, "description": "Retouche"}], client)
        assert not client.sent
    engine.dispose()


@pytest.mark.parametrize("module,client_class", [(ig, FakeInstagram), (fb, FakeFacebook)])
@pytest.mark.parametrize("status", ["error", "published", "uncertain"])
def test_opt_in_does_not_reset_a_previous_attempt(module, client_class, status):
    engine = create_engine("sqlite://")
    module.metadata.create_all(engine)
    with engine.connect() as connection:
        module.initialize(connection, [])
        values = {"container_id": "111"} if module is ig else {"photos": "[]"}
        connection.execute(insert(module.posts).values(scope=module.scope_key(), slug="article-fictif",
            status=status, attempts=1, updated_at=datetime.now(timezone.utc), **values))
        connection.commit()
        client = client_class()
        module.synchronize(connection, [page(tags="share")], client)
        assert not client.sent
    engine.dispose()


def test_existing_explicit_exclusions_remain_in_force():
    item = page(tags="share, sans-facebook, sans-instagram")
    assert ig.comic_data(item)["excluded"]
    assert fb.facebook_data(item)["excluded"]


def test_only_first_three_paragraphs_and_no_duplicate_heading():
    content = '<h1>Article fictif</h1><p>Premier paragraphe.</p><p>Deuxième paragraphe.</p><p>Troisième paragraphe.</p><p>Ne pas montrer la suite.</p>'
    for data, field in [(ig.comic_data(page(tags="share", content=content)), "caption"),
                        (fb.facebook_data(page(tags="share", content=content)), "message")]:
        text = data[field]
        assert text.count("Article fictif") == 1
        assert "Premier paragraphe.\n\nDeuxième paragraphe.\n\nTroisième paragraphe." in text
        assert "Ne pas montrer la suite." not in text


def test_excerpt_stops_before_a_paragraph_that_does_not_fit():
    assert ig.article_intro('<p>Petit début.</p><p>' + 'Mot '*1000 + '</p>') == "Petit début."


def test_first_giant_paragraph_stops_after_a_sentence():
    content = '<p>' + 'Une phrase complète. '*200 + '</p>'
    intro = ig.article_intro(content)
    assert len(intro) <= 1400
    assert intro.endswith("Une phrase complète.")
    assert len(ig.comic_data(page(tags="share", content=content))["caption"]) <= 2200


def test_image_only_article_is_not_sent_as_seo_description():
    item = page(tags="share", content='<h1>Article fictif</h1><img src="/static/one.webp">')
    assert ig.comic_data(item) is None
    assert fb.facebook_data(item) is None


def test_no_hidden_html_or_image_alt_in_the_excerpt():
    content = '<script>secret()</script><p>Texte visible.</p><img src="/static/one.webp" alt="ALT non partagé">'
    assert ig.article_intro(content) == "Texte visible."
