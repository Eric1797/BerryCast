"""Dark map of Kuwait from Esri 'World Dark Gray' tiles, cached to one image. (c) Esri, (c) OpenStreetMap contributors."""

import concurrent.futures
import io
import math
import os
import time
import urllib.request

from PIL import Image

from .config import BASE


# Fetched once, stitched into one big still image, cached on disk. Planes and labels are drawn on top of it.
MAPIMG = BASE + "/basemap.png"

MZ, MTS = 10, 256  # zoom level and tile size in pixels
MAPW = 2 ** MZ * MTS
MAPF = 0.5  # the in-memory copy is half size: still 1.5x a 1360 px TV, a quarter of the RAM, much faster crops
BASEMAP = {"img": None, "ox": 0, "oy": 0}
MAPBG = {}  # (width, height) -> cropped and scaled background, shared by the weather and aircraft decks

# (label, lon, lat, dx, dy): offset of the text from the dot, in design px
CITIES = (("Kuwait City", 47.9774, 29.3759, 9, -12), ("Jahra", 47.658, 29.3375, -9, -9), ("Ahmadi", 48.0838, 29.0769, 9, 10),
          ("Abdali", 47.7, 30.03, 9, -9), ("Al Wafra", 47.93, 28.62, 9, 0), ("Khafji", 48.49, 28.43, -9, 0),
          ("Basra", 47.78, 30.51, 9, 0), ("Umm Qasr", 47.93, 30.04, 9, 8))

AREAS = (("KUWAIT", 47.45, 29.15), ("IRAQ", 46.9, 30.4), ("SAUDI ARABIA", 47.1, 28.25), ("IRAN", 49.3, 30.2))


def merc(lon, lat):
    """lon/lat -> pixel in the zoom-MZ Web Mercator world image."""
    la = math.radians(lat)
    return (lon + 180) / 360 * MAPW, (1 - math.log(math.tan(la) + 1 / math.cos(la)) / math.pi) / 2 * MAPW


def map_view(aspect):
    """World-pixel rectangle (left, top, width, height) shown on a canvas with this width/height ratio."""
    clat, clon, dlat = 29.4, 47.75, 2.7  # height in degrees of latitude; width follows the aspect ratio
    cx, cy = merc(clon, clat)
    vh = abs(merc(clon, clat - dlat / 2)[1] - merc(clon, clat + dlat / 2)[1])
    return cx - vh * aspect / 2, cy - vh / 2, vh * aspect, vh


def load_basemap():
    left, top, vw, vh = map_view(16 / 9)  # the widest canvas we draw (16:9) decides which tiles are needed
    tx0, tx1, ty0, ty1 = int((left - MTS) // MTS), int((left + vw + MTS) // MTS), int((top - MTS) // MTS), int((top + vh + MTS) // MTS)
    size = ((tx1 - tx0 + 1) * MTS, (ty1 - ty0 + 1) * MTS)
    try:
        im = Image.open(MAPIMG).convert("RGB")
        if im.size != size:
            raise ValueError("stale basemap")
    except (OSError, ValueError):
        def tile(xy):
            x, y = xy
            req = urllib.request.Request(  # note the order: .../tile/{zoom}/{row}/{column}
                f"https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{MZ}/{y}/{x}",
                headers={"User-Agent": "decks-tv-board/1.0"})
            with urllib.request.urlopen(req, timeout=20) as r:
                return xy, Image.open(io.BytesIO(r.read())).convert("RGB")
        im = Image.new("RGB", size)
        with concurrent.futures.ThreadPoolExecutor(6) as ex:
            for (x, y), t in ex.map(tile, [(x, y) for y in range(ty0, ty1 + 1) for x in range(tx0, tx1 + 1)]):
                im.paste(t, ((x - tx0) * MTS, (y - ty0) * MTS))
        os.makedirs(BASE, exist_ok=True)
        im.save(MAPIMG)
    MAPBG.clear()
    BASEMAP.update(img=im.resize((int(im.width * MAPF), int(im.height * MAPF)), Image.LANCZOS), ox=tx0 * MTS, oy=ty0 * MTS)


def map_loop():
    while not BASEMAP["img"]:
        try:
            load_basemap()
        except (OSError, ValueError):
            time.sleep(600)  # retry later; until then the decks show a flat background


def map_bg(pw, ph):
    """The map cropped to the aspect ratio of a pw x ph canvas and scaled to it, or None until it is downloaded."""
    if not BASEMAP["img"]:
        return None
    if (pw, ph) not in MAPBG:
        left, top, vw, vh = map_view(pw / ph)
        f, ox, oy = MAPF, BASEMAP["ox"], BASEMAP["oy"]
        MAPBG.clear()  # keep only the size in use
        MAPBG[(pw, ph)] = BASEMAP["img"].resize(
            (pw, ph), Image.LANCZOS, box=((left - ox) * f, (top - oy) * f, (left - ox + vw) * f, (top - oy + vh) * f))
    return MAPBG[(pw, ph)].copy()
