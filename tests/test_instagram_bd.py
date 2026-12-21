"""Offline publishing contract: ordered slides, durable state, no duplicate posts."""
import base64
from contextlib import contextmanager
from io import BytesIO
import os
from pathlib import Path
import importlib.util
from unittest.mock import Mock, patch

import pytest
from flask import Flask
from PIL import Image
from sqlalchemy import create_engine, select

from services import bludit_blog
from services.instagram_bd import (MetaClient, MetaError, article_text, comic_data, initialize,
                                  jpeg_slide, metadata, posts, queue_one, synchronize)
from services.instagram_bd_worker import run_once, start_instagram_bd


def image_source(kind="WEBP"):
    output = BytesIO()
    Image.new("RGB", (108, 135), "red").save(output, kind)
    return f"data:image/{kind.lower()};base64," + base64.b64encode(output.getvalue()).decode()


def page(slug="mars-vierge", count=7, **values):
    return {"slug": slug, "title": "Mars en Vierge", "description": "Deux minutes, qu'il disait.",
            "type": "published", "category": "placements",
            "content": "".join(f'<img src="{image_source()}" alt="Slide {i}">' for i in range(count)),
            **values}


class FakeMeta:
    def __init__(self):
        self.created = []
        self.published = []
        self.states = {}
        self.timeout = False

    def create(self, **fields):
        self.created.append(fields)
        return str(100 + len(self.created))

    def status(self, identifier):
        return self.states.get(identifier, "FINISHED")

    def publish(self, identifier):
        self.published.append(identifier)
        if self.timeout:
            raise MetaError("timeout")
        self.states[identifier] = "PUBLISHED"
        return "999"


@pytest.fixture(autouse=True)
def environment(monkeypatch):
    monkeypatch.setenv("INSTAGRAM_ACCOUNT_ID", "123")
    monkeypatch.setenv("INSTAGRAM_ACCESS_TOKEN", "test-token-never-send")
    monkeypatch.setenv("BLUDIT_BLOG_URL", "https://edition.example.test")
    monkeypatch.setenv("BLUDIT_BLOG_API_TOKEN", "test-cms-token")
    monkeypatch.delenv("INSTAGRAM_BD_AUTO", raising=False)
    monkeypatch.delenv("FACEBOOK_BD_AUTO", raising=False)
    monkeypatch.delenv("INSTAGRAM_BD_PUBLIC_URL", raising=False)
    monkeypatch.setattr("requests.request", Mock(side_effect=AssertionError("Real network forbidden")))
    monkeypatch.setattr("requests.get", Mock(side_effect=AssertionError("Real network forbidden")))


@pytest.fixture
def connection():
    engine = create_engine("sqlite://")
    metadata.create_all(engine)
    with engine.connect() as connection:
        yield connection
    engine.dispose()


def state(connection, slug="mars-vierge"):
    return connection.execute(select(posts).where(posts.c.slug == slug)).mappings().one()


def test_baseline_never_publishes_old_comics_or_edits(connection):
    old = page()
    assert initialize(connection, [old]) == 1
    assert initialize(connection, [old]) == 0
    old["description"] = "Une retouche"
    client = FakeMeta()
    synchronize(connection, [old], client)
    assert client.created == []
    assert state(connection)["status"] == "existing"


def test_seven_slides_in_order_and_only_one_publication_after_edit(connection):
    initialize(connection, [])
    comic = page()
    client = FakeMeta()
    synchronize(connection, [comic], client)
    assert len(client.created) == 8
    assert [f"/instagram/{i}.jpg?" in client.created[i]["image_url"] for i in range(7)] == [True] * 7
    assert all(child["is_carousel_item"] == "true" for child in client.created[:7])
    assert client.created[7]["children"] == "101,102,103,104,105,106,107"
    assert "Deux minutes" in client.created[7]["caption"]
    assert state(connection)["status"] == "published"
    comic["description"] = "Modifié"
    synchronize(connection, [comic], client)
    assert client.published == ["108"]


def test_draft_then_publication_and_opt_out(connection):
    initialize(connection, [])
    client = FakeMeta()
    comic = page(count=1, type="draft")
    synchronize(connection, [comic], client)
    assert client.created == []
    comic["type"] = "published"
    synchronize(connection, [comic], client)
    assert len(client.created) == 1
    assert "caption" in client.created[0]
    excluded = page("excluded", tags="placements, sans-instagram")
    synchronize(connection, [comic, excluded], client)
    assert state(connection, "excluded")["status"] == "excluded"
    assert len(client.created) == 1


def test_children_processing_is_resumed_without_recreating_them(connection):
    initialize(connection, [])
    client = FakeMeta()
    comic = page(count=2)
    client.states["101"] = "IN_PROGRESS"
    synchronize(connection, [comic], client)
    assert state(connection)["status"] == "children"
    assert len(client.created) == 2
    client.states["101"] = "FINISHED"
    synchronize(connection, [comic], client)
    assert len(client.created) == 3
    assert len(client.published) == 1


def test_parent_processing_survives_restart(connection):
    initialize(connection, [])
    client = FakeMeta()
    client.states["103"] = "IN_PROGRESS"
    comic = page(count=2)
    synchronize(connection, [comic], client)
    assert state(connection)["status"] == "processing"
    client.states["103"] = "FINISHED"
    synchronize(connection, [comic], client)
    assert len(client.created) == 3
    assert client.published == ["103"]


def test_changed_processing_comic_gets_new_containers(connection):
    initialize(connection, [])
    client = FakeMeta()
    client.states["103"] = "IN_PROGRESS"
    comic = page(count=2)
    synchronize(connection, [comic], client)
    comic["description"] = "Nouvelle version avant publication"
    synchronize(connection, [comic], client)
    assert client.published == ["106"]
    assert client.created[-1]["caption"].startswith("Mars en Vierge\n\nNouvelle version")


def test_ambiguous_publish_is_reconciled_never_automatically_retried(connection):
    initialize(connection, [])
    client = FakeMeta()
    client.timeout = True
    comic = page(count=1)
    synchronize(connection, [comic], client)
    assert state(connection)["status"] == "uncertain"
    synchronize(connection, [comic], client)
    assert len(client.published) == 1
    client.states["101"] = "PUBLISHED"
    synchronize(connection, [comic], client)
    assert state(connection)["status"] == "published"
    assert len(client.published) == 1


def test_withdrawn_processing_comic_is_not_published(connection):
    initialize(connection, [])
    client = FakeMeta()
    client.states["103"] = "IN_PROGRESS"
    synchronize(connection, [page(count=2)], client)
    synchronize(connection, [], client)
    assert state(connection)["status"] == "excluded"
    assert client.published == []


def test_invalid_slide_count_is_not_truncated_or_sent(connection):
    initialize(connection, [])
    client = FakeMeta()
    synchronize(connection, [page(count=21)], client)
    assert state(connection)["status"] == "error"
    assert client.created == []


def test_no_implicit_baseline(connection):
    with pytest.raises(ValueError, match="Initialise"):
        synchronize(connection, [page()], FakeMeta())


def test_trial_sends_only_named_existing_comic_and_leaves_other_jobs_alone(connection):
    trial = page("mars-en-vierge-astrologie", count=7)
    other = page("autre-bd", count=2)
    initialize(connection, [trial, other])
    queue_one(connection, trial)
    queue_one(connection, other)
    client = FakeMeta()
    # The third comic must not even be enrolled by a trial of the first one.
    synchronize(connection, [trial, other, page("new")], client, only_slug=trial["slug"])
    assert state(connection, trial["slug"])["status"] == "published"
    assert state(connection, other["slug"])["status"] == "pending"
    assert len(client.published) == 1
    assert len(connection.execute(select(posts)).all()) == 2
    queue_one(connection, trial)
    synchronize(connection, [trial, other], client, only_slug=trial["slug"])
    assert len(client.published) == 1


def test_trial_never_resets_uncertain_attempt(connection):
    trial = page(count=1)
    initialize(connection, [trial])
    queue_one(connection, trial)
    client = FakeMeta()
    client.timeout = True
    synchronize(connection, [trial], client, only_slug=trial["slug"])
    queue_one(connection, trial)
    synchronize(connection, [trial], client, only_slug=trial["slug"])
    assert state(connection)["status"] == "uncertain"
    assert len(client.published) == 1


def test_different_instagram_account_requires_its_own_baseline(connection, monkeypatch):
    initialize(connection, [page()])
    monkeypatch.setenv("INSTAGRAM_ACCOUNT_ID", "456")
    with pytest.raises(ValueError, match="Initialise"):
        synchronize(connection, [page()], FakeMeta())


def test_child_error_stops_before_publishing(connection):
    initialize(connection, [])
    client = FakeMeta()
    client.states["101"] = "ERROR"
    synchronize(connection, [page(count=2)], client)
    assert state(connection)["status"] == "error"
    assert client.published == []
    synchronize(connection, [page(count=2)], client)
    assert len(client.created) == 2


@pytest.mark.parametrize("kind", ["PNG", "WEBP", "JPEG"])
def test_jpeg_exports_preserve_portrait_size(kind):
    result = jpeg_slide(image_source(kind))
    with Image.open(BytesIO(result)) as image:
        assert image.format == "JPEG"
        assert image.size == (1080, 1350)
        assert image.mode == "RGB"


@pytest.mark.parametrize("source", ["https://evil.example/x.webp", "http://127.0.0.1/secret", "file:///etc/passwd",
    "https://lesfousdastro.fr/blog/media/%2e%2e/private.png"])
def test_export_rejects_external_or_unsafe_sources(source):
    with pytest.raises(ValueError):
        jpeg_slide(source)


def test_uploaded_slides_do_not_call_our_own_flask_workers(monkeypatch):
    raw = base64.b64decode(image_source().split(",", 1)[1])
    @contextmanager
    def response():
        result = Mock(status_code=200)
        result.iter_content.return_value = [raw]
        yield result
    request = Mock(return_value=response())
    monkeypatch.setattr("requests.get", request)
    assert jpeg_slide("/blog/media/pages/test/1.webp").startswith(b"\xff\xd8")
    assert request.call_args.args[0] == "https://edition.example.test/bl-content/uploads/pages/test/1.webp"
    assert request.call_args.kwargs["headers"]["User-Agent"] == "LesFousDAstroBlog/1.0"


def test_static_slides_are_read_locally_without_worker_recursion(monkeypatch, tmp_path):
    import services.instagram_bd as module
    monkeypatch.setattr(module, "_STATIC_ROOT", tmp_path)
    Image.new("RGB", (108, 135), "blue").save(tmp_path / "test.png")
    assert jpeg_slide("/static/test.png").startswith(b"\xff\xd8")


def test_fresh_cms_failure_never_uses_cache():
    with patch.object(bludit_blog, "urlopen", side_effect=OSError), patch.object(bludit_blog, "_cache", {
        "key": (os.environ["BLUDIT_BLOG_URL"], "test-cms-token"), "until": float("inf"),
        "last_success": float("inf"), "pages": [page()] }):
        assert len(bludit_blog.published_pages()) == 1
        with pytest.raises(RuntimeError):
            bludit_blog.published_pages(fresh=True)


def test_export_route_only_serves_current_published_revision():
    spec = importlib.util.spec_from_file_location("ig_blog_test", Path(__file__).resolve().parents[1] / "routes/blog.py")
    blog = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(blog)
    app = Flask(__name__)
    app.register_blueprint(blog.blog_bp)
    comic = page()
    fingerprint = comic_data(comic)["fingerprint"]
    with patch.object(blog, "published_pages", return_value=[comic]):
        client = app.test_client()
        path = f"/bd/mars-vierge/instagram/0.jpg?v={fingerprint}"
        response = client.get(path)
        assert response.status_code == 200
        assert response.content_type == "image/jpeg"
        assert client.get(path.replace("0.jpg", "8.jpg")).status_code == 404
        assert client.get(path + "wrong").status_code == 404
        comic["type"] = "draft"
        assert client.get(path).status_code == 404


@pytest.mark.parametrize("stale_revision", [False, True])
def test_export_refreshes_a_worker_cache_that_predates_publication(stale_revision):
    spec = importlib.util.spec_from_file_location("ig_fresh_blog_test", Path(__file__).resolve().parents[1] / "routes/blog.py")
    blog = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(blog)
    app = Flask(__name__)
    app.register_blueprint(blog.blog_bp)
    comic = page()
    fingerprint = comic_data(comic)["fingerprint"]
    cached = [dict(comic, description="Ancienne version")] if stale_revision else []
    with patch.object(blog, "published_pages", side_effect=[cached, [comic]]) as read:
        response = app.test_client().get(f"/bd/mars-vierge/instagram/0.jpg?v={fingerprint}")
    assert response.status_code == 200
    assert response.content_type == "image/jpeg"
    assert read.call_args_list[0].kwargs == {}
    assert read.call_args_list[1].kwargs == {"fresh": True}


def test_export_cache_miss_does_not_mask_a_temporary_cms_outage_as_not_found():
    spec = importlib.util.spec_from_file_location("ig_outage_blog_test", Path(__file__).resolve().parents[1] / "routes/blog.py")
    blog = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(blog)
    app = Flask(__name__)
    app.register_blueprint(blog.blog_bp)
    fingerprint = comic_data(page())["fingerprint"]
    with patch.object(blog, "published_pages", side_effect=[[], RuntimeError("Bludit indisponible")]):
        response = app.test_client().get(f"/bd/mars-vierge/instagram/0.jpg?v={fingerprint}")
    assert response.status_code == 503


def test_cms_media_paths_and_caption_are_prepared_without_flask():
    comic = comic_data(page(content='<img src="https://edition.example.test/bl-content/uploads/pages/a/1.webp"><img src="/bl-content/uploads/pages/a/2.webp">'))
    assert comic["sources"] == ["/blog/media/pages/a/1.webp", "/blog/media/pages/a/2.webp"]
    assert comic["caption"].endswith("https://lesfousdastro.fr/bd/mars-vierge")


def test_caption_uses_article_body_and_preserves_paragraphs_not_seo_description():
    comic = comic_data(page(content='<img src="/static/test.png" alt="Ne pas copier ce texte">'
        '<h2>On décortique</h2><p>Mars représente l’<strong>action</strong> &amp; l’énergie.</p>'
        '<p>Choisir où placer ton effort.</p>', description="Texte SEO à ignorer"))
    assert comic["caption"].startswith("Mars en Vierge\n\nOn décortique\n\nMars représente l’action & l’énergie.\n\nChoisir où placer ton effort.")
    assert "Texte SEO" not in comic["caption"]
    assert "Ne pas copier" not in comic["caption"]
    assert comic["caption_source"] == "article"
    assert comic["caption_truncated"] is False


def test_image_only_comic_keeps_description_fallback():
    comic = comic_data(page())
    assert comic["caption_source"] == "description"
    assert "Deux minutes" in comic["caption"]


def test_article_text_skips_scripts_and_styles_keeps_lists_and_breaks():
    value = '<style>.private { color:red; }</style><script>privateCode()</script>'
    value += '<p>Bonjour<br>à toi.</p><ul><li>Premier <em>point</em></li><li>Deuxième</li></ul>'
    assert article_text(value) == "Bonjour\nà toi.\n\n• Premier point\n• Deuxième"


def test_long_article_uses_explicit_excerpt_and_never_exceeds_caption_limit():
    comic = comic_data(page(content="<p>" + "Une phrase complète. " * 200 + "</p>"))
    assert len(comic["caption"]) <= 2200
    assert comic["caption_truncated"] is True
    assert "… Suite de l’article :\nhttps://lesfousdastro.fr/bd/mars-vierge" in comic["caption"]
    assert comic["caption"].split("\n\n… Suite")[0].endswith("Une phrase complète.")


def test_caption_at_exact_limit_is_kept_in_full():
    ending = "\n\nhttps://lesfousdastro.fr/bd/mars-vierge"
    prefix = "Mars en Vierge\n\n"
    body = "é" * (2200-len(prefix)-len(ending))
    comic = comic_data(page(content=f"<p>{body}</p>"))
    assert len(comic["caption"]) == 2200
    assert comic["caption_truncated"] is False
    assert body in comic["caption"]


def test_long_article_retains_all_trailing_hashtags():
    tags = "#mars #vierge #astrologie #signesduzodiaque #themeastral"
    comic = comic_data(page(content="<p>" + "Une phrase complète. " * 200 + "</p><p>" + tags + "</p>"))
    assert len(comic["caption"]) <= 2200
    assert comic["caption_truncated"] is True
    assert comic["caption"].endswith(tags)
    for tag in tags.split():
        assert comic["caption"].count(tag) == 1


def test_hashtags_already_present_in_excerpt_are_not_duplicated():
    body = "<p>#Mars accompagne ton action.</p><p>" + "Une phrase complète. " * 200
    comic = comic_data(page(content=body + "</p><p>#mars #énergie #新月 #theme_astral</p>"))
    assert len(comic["caption"]) <= 2200
    assert comic["caption"].count("#Mars") == 1
    assert "#mars" not in comic["caption"]
    assert comic["caption"].endswith("#énergie #新月 #theme_astral")


def test_hashtag_intersecting_cut_is_kept_whole_at_end():
    from services.instagram_bd import _hashtags
    tag = "#" + "theme" * 80
    body = "<p>" + "L’action avance avec méthode. " * 65 + tag + " encore des mots. " * 100 + "</p>"
    comic = comic_data(page(content=body))
    assert len(comic["caption"]) <= 2200
    assert [match.group() for match in _hashtags(comic["caption"])] == [tag]


def test_url_fragments_are_not_moved_as_hashtags():
    comic = comic_data(page(content="<p>https://example.test/page/#sommaire</p><p>" +
        "Une phrase complète. " * 200 + "</p><p>#mars</p>"))
    assert comic["caption"].endswith("#mars")
    assert comic["caption"].count("#sommaire") == 1


def test_hashtags_over_platform_count_limit_are_not_silently_removed():
    with pytest.raises(ValueError, match="plus de 30 hashtags"):
        comic_data(page(content="<p>" + " ".join(f"#tag{i}" for i in range(31)) + "</p>"))


def test_hashtags_too_long_for_caption_stop_instead_of_being_cut():
    with pytest.raises(ValueError, match="hashtags et le lien"):
        comic_data(page(content="<p>#" + "a" * 2200 + "</p>"))


def test_article_edit_does_not_change_or_duplicate_already_published_post(connection):
    initialize(connection, [])
    comic = page()
    comic["content"] += "<p>Texte initial.</p>"
    client = FakeMeta()
    synchronize(connection, [comic], client)
    original_caption = client.created[-1]["caption"]
    comic["content"] += "<p>Ajout après publication.</p>"
    synchronize(connection, [comic], client)
    assert len(client.published) == 1
    assert client.created[-1]["caption"] == original_caption
    assert "Ajout après publication" not in original_caption


def test_worker_disabled_by_default():
    app = Flask(__name__)
    assert start_instagram_bd(app) is False
    assert "instagram_bd_worker" not in app.extensions


def test_other_worker_holding_lock_prevents_any_poll():
    connection = Mock()
    connection.execute.return_value.scalar_one.return_value = False
    engine = Mock()
    engine.connect.return_value.__enter__ = Mock(return_value=connection)
    engine.connect.return_value.__exit__ = Mock(return_value=False)
    with patch("services.instagram_bd_worker.trigger_scheduled_pages") as trigger, \
         patch("services.instagram_bd_worker.published_pages") as fetch:
        run_once(Flask(__name__), engine)
        trigger.assert_not_called()
        fetch.assert_not_called()


def test_cms_outage_releases_postgres_lock():
    connection = Mock()
    connection.execute.return_value.scalar_one.return_value = True
    engine = Mock()
    engine.connect.return_value.__enter__ = Mock(return_value=connection)
    engine.connect.return_value.__exit__ = Mock(return_value=False)
    with patch("services.instagram_bd_worker.trigger_scheduled_pages"), \
         patch("services.instagram_bd_worker.published_pages", side_effect=RuntimeError("outage")):
        with pytest.raises(RuntimeError):
            run_once(Flask(__name__), engine)
    assert "pg_advisory_unlock" in str(connection.execute.call_args.args[0])


def test_meta_errors_never_expose_tokens(monkeypatch):
    response = Mock(status_code=400)
    response.json.return_value = {"error": {"code": 190, "message": "SECRET test-token-never-send"}}
    request = Mock(return_value=response)
    monkeypatch.setattr("requests.request", request)
    with pytest.raises(MetaError) as error:
        MetaClient().create(image_url="https://lesfousdastro.fr/test.jpg")
    assert "SECRET" not in str(error.value)
    assert "test-token" not in str(error.value)
    assert request.call_args.kwargs["headers"]["Authorization"] == "Bearer test-token-never-send"
    assert request.call_args.kwargs["allow_redirects"] is False


@pytest.mark.parametrize("mode,host", [("unified", "graph.facebook.com"),
                                      ("instagram", "graph.instagram.com")])
def test_meta_uses_host_matching_login_mode(monkeypatch, mode, host):
    monkeypatch.setenv("INSTAGRAM_LOGIN_MODE", mode)
    response = Mock(status_code=200)
    response.json.return_value = {"id": "987"}
    request = Mock(return_value=response)
    monkeypatch.setattr("requests.request", request)
    assert MetaClient().create(image_url="https://lesfousdastro.fr/test.jpg") == "987"
    assert request.call_args.args[1] == f"https://{host}/v27.0/123/media"


def test_meta_defaults_to_unified_and_rejects_unknown_mode(monkeypatch):
    monkeypatch.delenv("INSTAGRAM_LOGIN_MODE", raising=False)
    assert MetaClient().host == "graph.facebook.com"
    monkeypatch.setenv("INSTAGRAM_LOGIN_MODE", "arbitrary-host")
    with pytest.raises(ValueError, match="INSTAGRAM_LOGIN_MODE"):
        MetaClient()
