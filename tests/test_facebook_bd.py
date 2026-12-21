"""Facebook photo delivery stays separate from Instagram and carries no links."""
import base64
from io import BytesIO
import json
from unittest.mock import Mock, patch

from flask import Flask
from PIL import Image
import pytest
from sqlalchemy import create_engine, select

from services.facebook_bd import (FacebookClient, MetaError, facebook_data, initialize,
                                 metadata, posts, queue_one, synchronize)
from services import instagram_bd_worker as worker
from services import instagram_bd as instagram


def page(slug="mars-vierge", count=7, **values):
    output = BytesIO()
    Image.new("RGB", (108,135), "red").save(output, "PNG")
    image = "data:image/png;base64," + base64.b64encode(output.getvalue()).decode()
    return {"slug":slug, "type":"published", "category":"placements", "title":"Mars en Vierge",
            "description":"Description SEO",
            "content": "".join(f'<img src="{image}">' for _ in range(count)) + '<p>Ton action précise. #mars #vierge</p>',
            **values}


class FakeFacebook:
    def __init__(self):
        self.uploaded = []
        self.published = []
        self.timeout = False
        self.found = None

    def verify(self):
        return {"id":"1234", "name":"Les Fous d’Astro", "category":"Astrologue"}

    def upload(self, image):
        assert image.startswith(b"\xff\xd8")
        self.uploaded.append(image)
        return str(100+len(self.uploaded))

    def publish_photos(self, photo_ids, message):
        self.published.append((list(photo_ids), message))
        if self.timeout:
            raise MetaError("timeout")
        return "1234_5678"

    def find_published_post(self, photo_ids):
        return self.found


@pytest.fixture(autouse=True)
def environment(monkeypatch):
    monkeypatch.setenv("FACEBOOK_PAGE_ID", "1234")
    monkeypatch.setenv("FACEBOOK_PAGE_ACCESS_TOKEN", "facebook-test-never-send")
    monkeypatch.setenv("BLUDIT_BLOG_URL", "https://edition.example.test")
    monkeypatch.delenv("FACEBOOK_BD_AUTO", raising=False)
    monkeypatch.delenv("INSTAGRAM_BD_AUTO", raising=False)
    monkeypatch.setattr("requests.request", Mock(side_effect=AssertionError("Real network forbidden")))
    monkeypatch.setattr("requests.get", Mock(side_effect=AssertionError("Real network forbidden")))


@pytest.fixture
def connection():
    engine = create_engine("sqlite://")
    metadata.create_all(engine)
    instagram.metadata.create_all(engine)
    with engine.connect() as connection:
        yield connection
    engine.dispose()


def status(connection, slug="mars-vierge"):
    return connection.execute(select(posts).where(posts.c.slug == slug)).mappings().one()


def test_facebook_message_uses_full_article_without_adding_or_preserving_outbound_links():
    comic = facebook_data(page(content='<p>Texte complet. <a href="https://lesfousdastro.fr/offre">Profil amoureux</a></p>'
        '<p>https://example.test/texte www.example.test lesfousdastro.fr/bd/test exemple.fr/contact étoiles.fr</p><p>#mars #énergie</p>'))
    assert comic["message"].startswith("Mars en Vierge\n\nTexte complet. Profil amoureux")
    assert "http" not in comic["message"]
    assert "www." not in comic["message"]
    assert "lesfousdastro.fr" not in comic["message"]
    assert "exemple.fr" not in comic["message"]
    assert "étoiles.fr" not in comic["message"]
    assert comic["message"].endswith("#mars #énergie")


def test_facebook_text_is_not_limited_to_instagram_caption():
    comic = facebook_data(page(content="<p>" + "Phrase complète. "*300 + "</p><p>#mars #vierge</p>"))
    assert len(comic["message"]) > 2200
    assert comic["message"].endswith("#mars #vierge")
    assert "Suite de l’article" not in comic["message"]


def test_baseline_does_not_send_old_comics(connection):
    old = page()
    assert initialize(connection, [old]) == 1
    client = FakeFacebook()
    synchronize(connection, [old], client)
    assert client.uploaded == []
    assert status(connection)["status"] == "existing"


def test_trial_publishes_seven_photos_in_order_in_one_native_post(connection):
    comic = page()
    initialize(connection, [comic])
    queue_one(connection, comic)
    client = FakeFacebook()
    synchronize(connection, [comic], client, only_slug=comic["slug"])
    assert len(client.uploaded) == 7
    assert len(client.published) == 1
    assert client.published[0][0] == [str(i) for i in range(101,108)]
    assert "https://" not in client.published[0][1]
    assert status(connection)["status"] == "published"
    queue_one(connection, comic)
    synchronize(connection, [comic], client, only_slug=comic["slug"])
    assert len(client.published) == 1


def test_facebook_trial_does_not_modify_instagram_history(connection, monkeypatch):
    monkeypatch.setenv("INSTAGRAM_ACCOUNT_ID", "777")
    comic = page()
    instagram.initialize(connection, [comic])
    initialize(connection, [comic])
    queue_one(connection, comic)
    synchronize(connection, [comic], FakeFacebook(), only_slug=comic["slug"])
    assert connection.execute(select(instagram.posts.c.status)).scalar_one() == "existing"
    assert status(connection)["status"] == "published"


def test_retry_unknown_result_only_reconciles_photos(connection):
    comic = page()
    initialize(connection, [])
    client = FakeFacebook()
    client.timeout = True
    synchronize(connection, [comic], client)
    assert status(connection)["status"] == "uncertain"
    queue_one(connection, comic)
    synchronize(connection, [comic], client)
    assert len(client.published) == 1
    client.found = "1234_5678"
    synchronize(connection, [comic], client)
    assert status(connection)["status"] == "published"
    assert len(client.published) == 1


def test_interrupted_upload_resumes_photos_instead_of_uploading_existing_again(connection):
    comic = page(count=3)
    initialize(connection, [])
    queue_one(connection, comic)
    from sqlalchemy import update
    connection.execute(update(posts).values(status="preparing", attempts=1, photos='["101"]',
        fingerprint=facebook_data(comic)["fingerprint"]))
    connection.commit()
    client = FakeFacebook()
    client.uploaded = [b"already-uploaded"]
    synchronize(connection, [comic], client)
    assert len(client.uploaded) == 3
    assert client.published[0][0] == ["101","102","103"]


def test_facebook_opt_out_does_not_opt_out_instagram(connection):
    comic = page(tags="sans-facebook")
    initialize(connection, [])
    client = FakeFacebook()
    synchronize(connection, [comic], client)
    assert status(connection)["status"] == "excluded"
    assert client.published == []
    assert instagram.comic_data(comic)["excluded"] is False


def test_unpublished_or_removed_comics_cannot_be_sent(connection):
    initialize(connection, [])
    client = FakeFacebook()
    synchronize(connection, [page(type="draft")], client)
    assert client.uploaded == []
    comic = page()
    queue_one(connection, comic)
    synchronize(connection, [], client)
    assert status(connection)["status"] == "excluded"


def test_scoped_trial_does_not_send_other_waiting_facebook_posts(connection):
    target, other = page(), page("autre-bd")
    initialize(connection, [target, other])
    queue_one(connection, target)
    queue_one(connection, other)
    client = FakeFacebook()
    synchronize(connection, [target, other], client, only_slug=target["slug"])
    assert len(client.published) == 1
    assert status(connection, "autre-bd")["status"] == "pending"


def test_invalid_photo_count_never_silently_truncates(connection):
    initialize(connection, [])
    client = FakeFacebook()
    synchronize(connection, [page(count=21)], client)
    assert status(connection)["status"] == "error"
    assert client.uploaded == []


def test_facebook_client_sends_binary_photos_and_no_link_parameter(monkeypatch):
    client = FacebookClient()
    response = Mock(status_code=200)
    response.json.return_value = {"id":"555"}
    request = Mock(return_value=response)
    monkeypatch.setattr("requests.request", request)
    assert client.upload(b"jpeg-bytes") == "555"
    assert request.call_args.kwargs["data"] == {"published":"false"}
    assert request.call_args.kwargs["files"]["source"][1] == b"jpeg-bytes"
    response.json.return_value = {"id":"1234_888"}
    client.publish_photos(["555","556"], "Du texte #mars")
    assert request.call_args.args[1] == "https://graph.facebook.com/v27.0/1234/feed"
    data = request.call_args.kwargs["data"]
    assert "link" not in data
    assert json.loads(data["attached_media"]) == [{"media_fbid":"555"},{"media_fbid":"556"}]


def test_facebook_page_token_identity_is_checked(monkeypatch):
    client = FacebookClient()
    client.call = Mock(return_value={"id":"9999","name":"Autre Page","category":"Astrologue"})
    with pytest.raises(ValueError, match="Page Facebook choisie"):
        client.verify()


def test_published_photos_confirm_same_facebook_story():
    client = FacebookClient()
    client.call = Mock(return_value={"page_story_id":"1234_888"})
    assert client.find_published_post(["101","102"]) == "1234_888"
    client.call = Mock(side_effect=[{"page_story_id":"1234_888"},{}])
    assert client.find_published_post(["101","102"]) is None


def test_instagram_failure_does_not_prevent_facebook_worker(monkeypatch):
    monkeypatch.setenv("INSTAGRAM_BD_AUTO","on")
    monkeypatch.setenv("FACEBOOK_BD_AUTO","on")
    connection = Mock()
    connection.execute.return_value.scalar_one.return_value = True
    engine = Mock()
    engine.connect.return_value.__enter__ = Mock(return_value=connection)
    engine.connect.return_value.__exit__ = Mock(return_value=False)
    with patch.object(worker,"trigger_scheduled_pages"), \
         patch.object(worker,"published_pages",return_value=[page()]), \
         patch.object(worker,"synchronize",side_effect=ValueError("IG unavailable")), \
         patch.object(worker,"facebook_synchronize") as facebook:
        with pytest.raises(RuntimeError):
            worker.run_once(Flask(__name__),engine)
        facebook.assert_called_once()
    assert "pg_advisory_unlock" in str(connection.execute.call_args.args[0])


def test_instagram_only_worker_does_not_send_facebook(monkeypatch):
    monkeypatch.setenv("INSTAGRAM_BD_AUTO","on")
    connection = Mock()
    connection.execute.return_value.scalar_one.return_value = True
    engine = Mock()
    engine.connect.return_value.__enter__ = Mock(return_value=connection)
    engine.connect.return_value.__exit__ = Mock(return_value=False)
    with patch.object(worker,"trigger_scheduled_pages"), \
         patch.object(worker,"published_pages",return_value=[]), \
         patch.object(worker,"synchronize") as instagram_send, \
         patch.object(worker,"facebook_synchronize") as facebook:
        worker.run_once(Flask(__name__),engine)
        instagram_send.assert_called_once()
        facebook.assert_not_called()
