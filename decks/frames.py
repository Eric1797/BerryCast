"""Turns a scene name (board, a deck, a cast or a photo) into a finished frame for the TV or the web preview."""

import datetime as dt
import io
import os
import time

from PIL import Image, ImageEnhance

from .board import render, render_photo
from .cast import CAST, CAST_IMG, render_cast
from .config import PHOTOS, RENDER_LOCK, load_cfg
from .framebuffer import fb_geometry
from .gfx import BG, H, W
from .photos import DECK_ORDER
from .screens import render_network, render_planes, render_weather
from .tasks import load
from .weather import wx_now


def make_frame(tasks, cfg, scene, now, night=False, wx=None):
    fw, fh, stride = fb_geometry()
    canvas = compose(scene, tasks, cfg, now, wx, fw, fh)
    if night:
        canvas = ImageEnhance.Brightness(canvas).enhance(cfg["night"]["level"] / 100)
    return canvas, stride


DECK_DRAW = {"weather": render_weather, "network": render_network, "planes": render_planes, "cast": render_cast}
FULL = ("weather", "planes", "cast")  # drawn edge to edge in the TV's own aspect ratio (up to 16:9); the rest keep 3:2
DECK_CACHE = {}


def compose(scene, tasks, cfg, now, wx, fw, fh):
    """A finished fw x fh canvas for any scene: a deck, a cast, or a photo."""
    if scene == "cast" and CAST["kind"] in ("image", "photo"):
        path = CAST_IMG if CAST["kind"] == "image" else os.path.join(PHOTOS, CAST["name"])
        return render_photo(path, fw, fh, {**cfg, "photo_clock": False}, now, None)
    if scene not in DECK_ORDER and scene != "cast":
        return render_photo(os.path.join(PHOTOS, scene), fw, fh, cfg, now, wx)
    if scene in FULL:
        k, size = fh / H, (min(fw / fh, 16 / 9) * H, H)
    else:
        k, size = min(fw / W, fh / H), None  # keep the 3:2 layout, letterbox the rest
    img = render(tasks, now, cfg, k, wx) if scene == "board" else DECK_DRAW[scene](now, cfg, k, size)
    canvas = Image.new("RGB", (fw, fh), BG)
    canvas.paste(img, ((fw - img.width) // 2, (fh - img.height) // 2))
    return canvas


def deck_jpeg(name):
    """16:9 JPEG of a deck for the web page; cached for 10 s so a busy page cannot load the Pi."""
    c = DECK_CACHE.get(name)
    if c and time.time() - c[0] < 10:
        return c[1]
    cfg, now = load_cfg(), dt.datetime.now()
    with RENDER_LOCK:
        img = compose(name, load(), cfg, now, wx_now(cfg), 854, 480)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    DECK_CACHE[name] = (time.time(), buf.getvalue())
    return DECK_CACHE[name][1]
