"""Photo library, per-photo settings and the slideshow timeline (which scene is on screen at any moment)."""

import io
import json
import os
import random
import time

from PIL import Image, ImageOps

from .config import LOCK, META, PHOTOS, PHOTO_RE, isbool, isint, write_json


Image.MAX_IMAGE_PIXELS = 30_000_000  # reject decompression bombs from uploads


def photo_list():
    try:
        return sorted(f for f in os.listdir(PHOTOS) if PHOTO_RE.fullmatch(f))
    except OSError:
        return []


def photo_meta():
    try:
        with open(META) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def set_meta(name, patch):
    """Per-photo settings: hide (skip in slideshow) and secs (own duration, None = default)."""
    if not PHOTO_RE.fullmatch(name):
        raise ValueError("bad name")
    with LOCK:
        meta = photo_meta()
        e = meta.setdefault(name, {})
        if "hide" in patch:
            if not isbool(patch["hide"]):
                raise ValueError("hide")
            e["hide"] = patch["hide"]
        if "secs" in patch:
            if patch["secs"] is None:
                e.pop("secs", None)
            elif isint(patch["secs"], 3, 600):
                e["secs"] = patch["secs"]
            else:
                raise ValueError("secs")
        write_json(META, meta)


def slides(cfg):
    """[(photo, seconds)] for photos that are not hidden."""
    meta = photo_meta()
    return [(n, meta.get(n, {}).get("secs") or cfg["photo_secs"])
            for n in photo_list() if not meta.get(n, {}).get("hide")]


def add_photo(raw):
    if len(photo_list()) >= 60:
        raise ValueError("too many photos")
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert("RGB")  # raises on non-images
    name = f"{int(time.time() * 1000):x}{os.urandom(1).hex()}.jpg"
    os.makedirs(PHOTOS + "/thumbs", exist_ok=True)
    thumb = im.copy()
    thumb.thumbnail((320, 320))
    thumb.save(f"{PHOTOS}/thumbs/{name}", "JPEG", quality=80)
    im.thumbnail((1920, 1080))
    im.save(f"{PHOTOS}/{name}", "JPEG", quality=85)
    return name


def del_photo(name):
    if not PHOTO_RE.fullmatch(name):
        raise ValueError("bad name")
    for p in (f"{PHOTOS}/{name}", f"{PHOTOS}/thumbs/{name}"):
        if os.path.exists(p):
            os.remove(p)
    with LOCK:
        meta = photo_meta()
        if meta.pop(name, None) is not None:
            write_json(META, meta)


DECK_ORDER = ("board", "weather", "network", "planes")  # also the order decks appear when several are due


def build_slots(cfg, photos):
    """One slideshow round as [(scene, seconds)]. photos = [(name, secs)] in display order."""
    decks = [(i, cfg["decks"][i]) for i in DECK_ORDER if cfg["decks"][i]["show"]]
    if cfg["mode"] == "board" or not photos:  # decks only
        return [(i, d["secs"]) for i, d in decks] or [("board", cfg["decks"]["board"]["secs"])]
    if cfg["mode"] == "photos":
        return list(photos)
    slots = []
    for n, p in enumerate(photos, 1):
        slots.append(p)
        slots += [(i, d["secs"]) for i, d in decks if d["every"] > 0 and n % d["every"] == 0]
    # "once per round" decks, and decks whose N is bigger than the photo count, close the round
    return slots + [(i, d["secs"]) for i, d in decks if d["every"] == 0 or d["every"] > len(photos)]


def scene_at(cfg, photos, ts):
    """Stateless slideshow position. Returns (scene, slot_start, slot_end): scene is a deck id or a
    photo name, times are on the same clock as ts."""
    total = sum(s for _, s in build_slots(cfg, photos))
    cyc = int(ts // total)
    ph = list(photos)
    if cfg["shuffle"]:
        random.Random(cyc).shuffle(ph)  # new order every round, same order within a round
    t0 = cyc * total
    for name, secs in build_slots(cfg, ph):
        if ts < t0 + secs:
            return name, t0, t0 + secs
        t0 += secs
    return name, t0 - secs, t0  # float rounding at the very end of a round
