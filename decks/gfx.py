"""Drawing basics: the design size, the global scale S, colours, fonts, text fitting and weather icons."""

import glob
import math
from functools import lru_cache

from PIL import ImageFont


W, H, S = 720, 480, 2  # design size; S = supersample/scale factor, set per render (main thread only)
BG, CARD = (15, 18, 24), (26, 31, 43)
TEXT, MUTED, DIM = (232, 236, 243), (138, 148, 167), (84, 92, 110)
GREEN, RED = (62, 207, 142), (255, 107, 107)


def font(size, bold=False):
    return _font(size, bold, S)


@lru_cache(None)
def _font(size, bold, s):
    name = "Roboto-Bold.ttf" if bold else "Roboto-Medium.ttf"
    for fallback in (name, "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"):
        for root in ("/usr/share/fonts", "C:/Windows/Fonts"):
            hit = glob.glob(root + "/**/" + fallback, recursive=True)
            if hit:
                return ImageFont.truetype(hit[0], int(size * s))
    return ImageFont.load_default()


def fit(text, f, maxw):
    if f.getlength(text) <= maxw * S:
        return text
    while text and f.getlength(text + "…") > maxw * S:
        text = text[:-1]
    return text.rstrip() + "…"


def fmt_time(now, cfg):
    if cfg["clock24"]:
        return f"{now.hour:02d}:{now.minute:02d}", ""
    return f"{now.hour % 12 or 12}:{now.minute:02d}", "AM" if now.hour < 12 else "PM"


def tconv(c, cfg):
    return round(c * 9 / 5 + 32) if cfg["weather"]["units"] == "f" else round(c)


def kind_of(code):
    """WMO weather code -> icon kind."""
    if code == 0:
        return "clear"
    if code in (1, 2):
        return "partly"
    if code in (45, 48):
        return "fog"
    if code in (51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82):
        return "rain"
    if code in (71, 73, 75, 77, 85, 86):
        return "snow"
    if code in (95, 96, 99):
        return "storm"
    return "cloud"


SUN, CLOUD, RAINBLUE, MOON = (255, 196, 0), (208, 213, 224), (96, 165, 250), (232, 232, 240)


def draw_icon(d, S, cx, cy, size, kind, day, bg):
    """Weather icon in a size x size box centred on (cx, cy); all coordinates are multiplied by S.
    bg is the surface colour, used to cut the moon into a crescent."""
    u = size / 48
    P = lambda x, y: (int((cx + x * u) * S), int((cy + y * u) * S))

    def circ(x, y, rad, fill):
        (px, py), rr = P(x, y), rad * u * S
        d.ellipse([px - rr, py - rr, px + rr, py + rr], fill=fill)

    def sun(x, y, rad):
        for i in range(8):
            a = i * math.pi / 4
            d.line([P(x + math.cos(a) * rad * 1.5, y + math.sin(a) * rad * 1.5),
                    P(x + math.cos(a) * rad * 1.95, y + math.sin(a) * rad * 1.95)], fill=SUN, width=max(1, int(2.4 * u * S)))
        circ(x, y, rad, SUN)

    def moon(x, y, rad):
        circ(x, y, rad, MOON)
        circ(x + rad * 0.55, y - rad * 0.4, rad * 0.85, bg)

    def cloud(x, y, k, col):
        d.rounded_rectangle([*P(x - 17 * k, y + k), *P(x + 17 * k, y + 14 * k)], radius=int(6.5 * k * u * S), fill=col)
        circ(x - 6 * k, y + 2 * k, 8 * k, col)
        circ(x + 5 * k, y - k, 10.5 * k, col)

    if kind == "clear":
        sun(0, 0, 9) if day else moon(0, 0, 13)
    elif kind == "partly":
        sun(-7, -7, 7) if day else moon(-7, -7, 9)
        cloud(3, 3, 1.0, CLOUD)
    elif kind == "cloud":
        cloud(0, 0, 1.15, CLOUD)
    elif kind == "fog":
        cloud(0, -6, 0.95, (150, 155, 165))
        for i, y in enumerate((11, 16, 21)):
            d.line([P(-13 + i * 3, y), P(13 - i * 3, y)], fill=(150, 155, 165), width=max(1, int(2.6 * u * S)))
    elif kind == "rain":
        cloud(0, -6, 1.0, (170, 176, 190))
        for i in (-1, 0, 1):
            d.line([P(i * 8 + 3, 10), P(i * 8 - 1, 19)], fill=RAINBLUE, width=max(1, int(2.6 * u * S)))
    elif kind == "snow":
        cloud(0, -6, 1.0, (190, 196, 208))
        for i in (-1, 0, 1):
            circ(i * 8, 13 + (i % 2) * 5, 2.2, (255, 255, 255))
    else:  # storm
        cloud(0, -7, 1.0, (120, 126, 142))
        d.polygon([P(3, 4), P(-5, 15), P(0, 15), P(-3, 23), P(7, 11), P(2, 11)], fill=SUN)
