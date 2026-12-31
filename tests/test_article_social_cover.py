"""Offline image fixtures only; no CMS, Meta calls, account or real database."""
import base64
from io import BytesIO

import pytest
from PIL import Image, ImageDraw

from services.article_social_cover import PANEL, article_cover, _trim_uniform_margin
from services.instagram_bd import comic_data, jpeg_slide, social_jpeg
from services.facebook_bd import facebook_data


def source(size=(1200, 630)):
    image = Image.new("RGB", size, "#1c6589")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, size[0]//5, size[1]), fill="red")
    draw.rectangle((size[0]*4//5, 0, size[0]-1, size[1]-1), fill="green")
    return image


def inline(image):
    data = BytesIO()
    image.save(data, "PNG")
    return "data:image/png;base64," + base64.b64encode(data.getvalue()).decode()


@pytest.mark.parametrize("size", [(1200, 630), (1200, 1200), (630, 1200)])
def test_common_canvas_and_image_panel_for_all_source_ratios(size):
    original = source(size)
    before = original.tobytes()
    poster = article_cover(original, "Un titre d’article fictif")
    assert poster.size == (1080, 1350)
    assert poster.mode == "RGB"
    assert original.tobytes() == before
    left, top, right, bottom = PANEL
    panel = poster.crop((left+20, top+20, right-20, bottom-20))
    colors = panel.getcolors(panel.width*panel.height)
    assert any(color == (255, 0, 0) for _, color in colors)
    assert any(color == (0, 128, 0) for _, color in colors)


def test_only_empty_border_is_trimmed():
    padded = Image.new("RGB", (1200, 1000), "#FFF9F0")
    drawing = source((800, 400))
    padded.paste(drawing, (200, 300))
    trimmed = _trim_uniform_margin(padded)
    assert trimmed.size == (824, 424)
    assert trimmed.crop((12, 12, 812, 412)).tobytes() == drawing.tobytes()


def test_no_crop_if_the_corners_do_not_match():
    original = source()
    original.putpixel((0, 0), (255, 255, 0))
    assert _trim_uniform_margin(original).size == original.size


def test_empty_title_is_rejected():
    with pytest.raises(ValueError):
        article_cover(source(), "  ")


def test_long_title_wraps_and_overflow_is_explicit():
    assert article_cover(source(), "Comprendre les transits astrologiques et leur influence sur notre quotidien").size == (1080, 1350)
    with pytest.raises(ValueError):
        article_cover(source(), "Un titre interminable "*100)


def test_comic_export_does_not_get_an_article_title():
    image = inline(source())
    assert social_jpeg(image, {"kind": "bd", "title": "Une BD"}) == jpeg_slide(image)


def test_selected_article_gets_a_different_rendering_than_comic():
    image = inline(source())
    poster = social_jpeg(image, {"kind": "article", "title": "Article fictif"})
    assert poster != jpeg_slide(image)
    with Image.open(BytesIO(poster)) as rendered:
        assert rendered.size == (1080, 1350)


def test_only_the_article_fingerprint_adds_the_template_version(monkeypatch):
    monkeypatch.setenv("INSTAGRAM_BD_PUBLIC_URL", "https://example.test")
    page = {"slug": "fictif", "type": "published", "category": "BD", "title": "Fictif",
            "content": '<p>Un texte fictif.</p><img src="/static/fictif.webp">', "description": "", "tags": "share"}
    import services.instagram_bd as instagram
    import services.facebook_bd as facebook
    bd_before = [comic_data(page)["fingerprint"], facebook_data(page)["fingerprint"]]
    article = {**page, "category": "Les Bases"}
    article_before = [comic_data(article)["fingerprint"], facebook_data(article)["fingerprint"]]
    monkeypatch.setattr(instagram, "ARTICLE_COVER_VERSION", "next-version")
    monkeypatch.setattr(facebook, "ARTICLE_COVER_VERSION", "next-version")
    assert [comic_data(page)["fingerprint"], facebook_data(page)["fingerprint"]] == bd_before
    assert [comic_data(article)["fingerprint"], facebook_data(article)["fingerprint"]] != article_before
