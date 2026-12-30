"""Draws the app icons from the FitNova flower. Run again only if the logo changes: python scripts/make_icons.py"""
import math
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parents[1] / "frontend" / "assets" / "icons"
COLORS = ["#83DFC0", "#83C9F4", "#FFA9C5", "#FFD66B", "#B9A2F5", "#FF8F87"]
CURVES = [((0, -13), (-19, -27), (-21, -58), (0, -80)), ((0, -80), (21, -58), (19, -27), (0, -13))]


def petal(angle: float, scale: float, center: float):
    a = math.radians(angle)
    for p0, p1, p2, p3 in CURVES:
        for n in range(41):
            t = n / 40
            x, y = (((1 - t) ** 3 * p0[i] + 3 * (1 - t) ** 2 * t * p1[i] + 3 * (1 - t) * t * t * p2[i] + t ** 3 * p3[i]) for i in (0, 1))
            yield center + (x * math.cos(a) - y * math.sin(a)) * scale, center + (x * math.sin(a) + y * math.cos(a)) * scale


def draw(size: int, reach: float, background=None, radius=0.0, single=None) -> Image.Image:
    big = size * 4
    img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if background:
        d.rounded_rectangle((0, 0, big - 1, big - 1), big * radius, fill=background)
    s, c = big * reach / 160, big / 2
    for n, color in enumerate(COLORS):
        d.polygon(list(petal(n * 60, s, c)), fill=single or color)
    if not single:
        d.ellipse((c - 9 * s, c - 9 * s, c + 9 * s, c + 9 * s), fill="#FFD66B")
    return img.resize((size, size), Image.LANCZOS)


OUT.mkdir(parents=True, exist_ok=True)
draw(192, 0.84, "#FFF9F2", 0.22).save(OUT / "icon-192.png")
draw(512, 0.84, "#FFF9F2", 0.22).save(OUT / "icon-512.png")
draw(512, 0.62, "#FFF9F2").save(OUT / "maskable-512.png")
draw(96, 0.96, single="#FFFFFF").save(OUT / "badge.png")
paths = "".join(f'<path transform="rotate({n * 60})" d="M0-13C-19-27-21-58 0-80 21-58 19-27 0-13Z" fill="{c}"/>' for n, c in enumerate(COLORS))
(OUT / "icon.svg").write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-84 -84 168 168">{paths}<circle r="9.5" fill="#FFD66B"/></svg>\n', encoding="utf-8")
