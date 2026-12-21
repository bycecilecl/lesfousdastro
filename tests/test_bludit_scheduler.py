"""Scheduled pages must become public before the social publishers read them."""
from unittest.mock import Mock, patch

from flask import Flask
import pytest

from services import bludit_blog, instagram_bd_worker as worker


def test_tick_executes_normal_bludit_boot_without_downloading_a_page_or_token(monkeypatch):
    monkeypatch.setenv("BLUDIT_BLOG_URL", "https://edition.example.test/subdir/")
    monkeypatch.setenv("BLUDIT_BLOG_API_TOKEN", "must-not-be-sent")
    response = Mock(status=200)
    opened = Mock()
    opened.__enter__ = Mock(return_value=response)
    opened.__exit__ = Mock(return_value=False)
    with patch.object(bludit_blog, "time") as clock, \
         patch.object(bludit_blog, "urlopen", return_value=opened) as fetch:
        clock.time.return_value = 120
        bludit_blog.trigger_scheduled_pages()
    request = fetch.call_args.args[0]
    assert request.get_method() == "HEAD"
    assert request.full_url == "https://edition.example.test/subdir/?_fda_schedule_tick=2"
    assert request.get_header("Cache-control") == "no-cache"
    assert "must-not-be-sent" not in request.full_url
    response.read.assert_not_called()


@pytest.mark.parametrize("base", ["", "http://edition.example.test"])
def test_tick_never_calls_an_unconfigured_or_non_https_site(monkeypatch, base):
    monkeypatch.setenv("BLUDIT_BLOG_URL", base)
    with patch.object(bludit_blog, "urlopen") as fetch:
        with pytest.raises(RuntimeError, match="HTTPS"):
            bludit_blog.trigger_scheduled_pages()
        fetch.assert_not_called()


def test_tick_failure_reports_no_private_url(monkeypatch):
    monkeypatch.setenv("BLUDIT_BLOG_URL", "https://edition.example.test")
    with patch.object(bludit_blog, "urlopen", side_effect=OSError("private URL or credential")):
        with pytest.raises(RuntimeError) as error:
            bludit_blog.trigger_scheduled_pages()
    assert "private" not in str(error.value)
    assert "example.test" not in str(error.value)


def test_scheduler_runs_before_fresh_catalogue_and_sends_only_due_published_pages(monkeypatch):
    monkeypatch.setenv("INSTAGRAM_BD_AUTO", "on")
    monkeypatch.setenv("FACEBOOK_BD_AUTO", "on")
    connection = Mock()
    connection.execute.return_value.scalar_one.return_value = True
    engine = Mock()
    engine.connect.return_value.__enter__ = Mock(return_value=connection)
    engine.connect.return_value.__exit__ = Mock(return_value=False)
    pages = [{"slug": "due-now", "type": "scheduled"},
             {"slug": "tomorrow", "type": "scheduled"},
             {"slug": "unfinished", "type": "draft"}]
    events = []

    def tick():
        events.append("scheduler")
        pages[0]["type"] = "published"

    def catalogue(*, fresh):
        assert fresh is True
        events.append("catalogue")
        return [page for page in pages if page["type"] == "published"]

    def send(label):
        def publish(connection, available):
            events.append(label)
            assert [page["slug"] for page in available] == ["due-now"]
        return publish

    with patch.object(worker, "trigger_scheduled_pages", side_effect=tick), \
         patch.object(worker, "published_pages", side_effect=catalogue), \
         patch.object(worker, "synchronize", side_effect=send("instagram")), \
         patch.object(worker, "facebook_synchronize", side_effect=send("facebook")):
        worker.run_once(Flask(__name__), engine)
    assert events == ["scheduler", "catalogue", "instagram", "facebook"]
    assert pages[1]["type"] == "scheduled"
    assert pages[2]["type"] == "draft"


def test_failed_scheduler_releases_lock_for_next_minute_without_sending():
    connection = Mock()
    connection.execute.return_value.scalar_one.return_value = True
    engine = Mock()
    engine.connect.return_value.__enter__ = Mock(return_value=connection)
    engine.connect.return_value.__exit__ = Mock(return_value=False)
    with patch.object(worker, "trigger_scheduled_pages", side_effect=RuntimeError("unavailable")), \
         patch.object(worker, "published_pages") as fetch, \
         patch.object(worker, "synchronize") as instagram, \
         patch.object(worker, "facebook_synchronize") as facebook:
        with pytest.raises(RuntimeError):
            worker.run_once(Flask(__name__), engine)
    fetch.assert_not_called()
    instagram.assert_not_called()
    facebook.assert_not_called()
    assert "pg_advisory_unlock" in str(connection.execute.call_args.args[0])
