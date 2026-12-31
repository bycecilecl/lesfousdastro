"""Deterministic article poster; no AI, no image upload, no crop of foreground."""
from pathlib import Path
import re

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

ARTICLE_COVER_VERSION = "article-poster-1"
SIZE = (1080, 1350)
PANEL = (48, 390, 1032, 1128)
CREAM = "#FFF9F0"
BLUE = "#163D55"
YELLOW = "#FFD85C"
_FONT = Path(__file__).resolve().parents[1] / "static/fonts/DejaVuSans.ttf"


def _font(size):
    try:
        return ImageFont.truetype(str(_FONT), size)
    except OSError:
        raise ValueError("La police du gabarit d’article est indisponible") from None


def _lines(draw, text, font, max_width):
    lines, line = [], ""
    for word in text.split():
        if draw.textbbox((0, 0), word, font=font)[2] > max_width:
            return None
        candidate = (line + " " + word).strip()
        if draw.textbbox((0, 0), candidate, font=font)[2] > max_width and line:
            lines.append(line)
            line = word
        else:
            line = candidate
    if line:
        lines.append(line)
    return lines


def _trim_uniform_margin(image):
    # Remove only a near-uniform outside margin, not part of the drawing.
    corners = [image.getpixel(point) for point in [(0, 0), (image.width-1, 0),
               (0, image.height-1), (image.width-1, image.height-1)]]
    if any(max(abs(c[i]-corners[0][i]) for i in range(3)) > 12 for c in corners):
        return image
    difference = ImageChops.difference(image, Image.new("RGB", image.size, corners[0]))
    channels = difference.split()
    mask = ImageChops.lighter(ImageChops.lighter(channels[0], channels[1]), channels[2])
    mask = mask.point(lambda value: 255 if value > 18 else 0)
    bounds = mask.getbbox()
    if bounds is None:
        return image
    # Preserve a narrow safety margin around the visible content.
    x0, y0, x1, y1 = bounds
    return image.crop((max(0, x0-12), max(0, y0-12), min(image.width, x1+12), min(image.height, y1+12)))


def article_cover(image, title):
    """Fixed title and image zones for landscape, square or portrait originals."""
    image = ImageOps.exif_transpose(image).convert("RGBA")
    title = re.sub(r"\s+", " ", str(title)).strip()
    if not title:
        raise ValueError("Le gabarit d’article nécessite un titre")
    canvas = Image.new("RGB", SIZE, CREAM)
    draw = ImageDraw.Draw(canvas)
    chip_font = _font(25)
    chip = "À LIRE SUR LE BLOG"
    chip_width = draw.textbbox((0, 0), chip, font=chip_font)[2]
    draw.rounded_rectangle((540-chip_width//2-24, 38, 540+chip_width//2+24, 94), radius=16, fill=YELLOW)
    draw.text((540, 66), chip, font=chip_font, fill=BLUE, anchor="mm")

    # Keep a generous safe area so the title also survives the profile preview.
    fitted = None
    for size in range(72, 35, -2):
        font = _font(size)
        lines = _lines(draw, title, font, 952)
        line_height = size + 17
        if lines and len(lines) <= 4 and len(lines)*line_height <= 252:
            fitted = (font, lines, line_height)
            break
    if fitted is None:
        raise ValueError("Le titre est trop long pour le visuel : raccourcis-le avant le partage")
    font, lines, line_height = fitted
    y = 225 - (len(lines)-1)*line_height/2
    for line in lines:
        draw.text((540, y), line, font=font, fill=BLUE, stroke_width=1, stroke_fill=BLUE, anchor="mm")
        y += line_height

    left, top, right, bottom = PANEL
    panel_size = (right-left, bottom-top)
    opaque = Image.new("RGB", image.size, CREAM)
    opaque.paste(image, mask=image.getchannel("A"))
    opaque = _trim_uniform_margin(opaque)
    # Only the blurred decorative backdrop is cropped; the readable artwork
    # always remains whole and retains its proportions in the foreground.
    background = ImageOps.fit(opaque, panel_size, method=Image.Resampling.LANCZOS)
    background = background.filter(ImageFilter.GaussianBlur(34))
    background = Image.blend(background, Image.new("RGB", panel_size, CREAM), 0.62)
    foreground = ImageOps.contain(opaque, (panel_size[0]-32, panel_size[1]-32), Image.Resampling.LANCZOS)
    background.paste(foreground, ((panel_size[0]-foreground.width)//2,
                                  (panel_size[1]-foreground.height)//2))
    mask = Image.new("L", panel_size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, panel_size[0]-1, panel_size[1]-1), radius=28, fill=255)
    canvas.paste(background, (left, top), mask)
    draw.rounded_rectangle(PANEL, radius=28, outline=BLUE, width=3)
    draw.line((400, 1190, 680, 1190), fill=YELLOW, width=8)
    draw.text((540, 1240), "Les Fous d’Astro — Le blog", font=_font(34), fill=BLUE, anchor="mm")
    return canvas
