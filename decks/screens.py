"""The weather, network and aircraft decks drawn on the TV, plus the frosted-glass panel helper."""

import datetime as dt
import math
import time

from PIL import Image, ImageDraw, ImageFilter

from . import gfx
from .aircraft import KW, PL, plane_stats
from .basemap import AREAS, CITIES, map_bg, map_view, merc
from .gfx import BG, CARD, DIM, GREEN, H, MUTED, RAINBLUE, RED, SUN, TEXT, W, draw_icon, fit, font, kind_of, tconv
from .network import NET
from .weather import wx_now


def kit(cfg, k, size=None):
    """Drawing toolkit for a canvas of `size` design px (default 720x480) at scale k: (image, draw, scale, box, text, accent)."""
    gfx.S = k * (2 if k <= 1.2 else 1)  # supersample only small canvases: on the TV it costs 4x the time for little gain
    dw, dh = size or (W, H)
    accent = tuple(int(cfg["accent"][i:i + 2], 16) for i in (1, 3, 5))
    img = Image.new("RGB", (int(dw * gfx.S), int(dh * gfx.S)), BG)
    d = ImageDraw.Draw(img, "RGBA")  # RGBA draw: translucent fills blend with what is underneath
    r = lambda v: int(v * gfx.S)

    def box(x0, y0, x1, y1):
        d.rounded_rectangle([r(x0), r(y0), r(x1), r(y1)], radius=r(16), fill=CARD)

    def txt(x, y, s, f, c, a="lm", halo=False):
        kw = {"stroke_width": max(1, int(2 * gfx.S)), "stroke_fill": (10, 11, 14)} if halo else {}
        d.text((r(x), r(y)), s, font=f, fill=c, anchor=a, **kw)

    return img, d, r, box, txt, accent


def glass(img, d, r, x0, y0, x1, y1, rad=16, tint=(14, 15, 18, 150)):
    """Frosted-glass panel: what is under it is blurred and darkened, so text stays readable on a busy map."""
    xy = (r(x0), r(y0), r(x1), r(y1))
    reg = img.crop(xy)
    soft = reg.resize((max(1, reg.width // 6), max(1, reg.height // 6)), Image.BILINEAR)
    soft = soft.filter(ImageFilter.GaussianBlur(2)).resize(reg.size, Image.BILINEAR)
    mask = Image.new("L", reg.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, reg.width - 1, reg.height - 1], radius=r(rad), fill=255)
    img.paste(soft, xy[:2], mask)
    d.rounded_rectangle(list(xy), radius=r(rad), fill=tint, outline=(255, 255, 255, 30), width=max(1, int(gfx.S)))


def deck_header(txt, cfg, now, title, sub):
    return  # corner title/clock removed on request


def map_header(img, d, r, txt, cfg, now, dw, title, sub):
    """Corner title/clock cards removed on request; kept as a no-op so callers stay unchanged."""


def finish(img, k, size=None):
    dw, dh = size or (W, H)
    return img.resize((int(dw * k), int(dh * k)), Image.LANCZOS)


def render_weather(now, cfg, k=1.0, size=None):
    """Week at a glance on top of the map: temperature range, rainfall and sunshine, 3 days back to 3 ahead."""
    img, d, r, box, txt, accent = kit(cfg, k, size)
    dw, dh = size or (W, H)
    wl = cfg["weather"]
    bg = map_bg(*img.size) if abs(wl["lat"] - 29.4) < 1.0 and abs(wl["lon"] - 47.75) < 1.5 else None  # map only covers Kuwait
    if bg:
        img.paste(bg)
    map_header(img, d, r, txt, cfg, now, dw, "Weather", wl["city"])
    glass(img, d, r, 20, 20, dw - 20, dh - 20)
    wx = wx_now(cfg)
    days = (wx or {}).get("days", [])[:7]
    if not days or "rain" not in days[0]:
        msg = "Waiting for weather data…" if wl["enabled"] else "Weather is turned off"
        txt(dw / 2, dh / 2, msg, font(24, True), MUTED, "mm")
        return finish(img, k, size)
    today, n = now.date().isoformat(), len(days)
    x0, cw = 110, (dw - 40 - 110) / n
    tmin, tmax = min(x["lo"] for x in days), max(x["hi"] for x in days)
    yt = lambda t: 258 - (t - tmin) / ((tmax - tmin) or 1) * 80
    for label, y in (("TEMP", 220), ("RAIN mm", 318), ("SUN", 384)):
        txt(40, y, label, font(13, True), DIM)
    rmax = max(5, max(x["rain"] for x in days))
    for i, x in enumerate(days):
        c, late = x0 + cw * (i + 0.5), x["date"] < today
        wk = dt.date.fromisoformat(x["date"]).strftime("%a").upper()
        if x["date"] == today:
            d.rounded_rectangle([r(c - 34), r(40), r(c + 34), r(68)], radius=r(14), fill=accent)
            txt(c, 54, wk, font(18, True), (255, 255, 255), "mm")
        else:
            txt(c, 54, wk, font(18, True), MUTED, "mm")
        draw_icon(d, gfx.S, c, 118, 56, kind_of(x["code"]), 1, CARD)
        yh = yt(x["hi"])
        yl = max(yt(x["lo"]), yh + 10)
        d.rounded_rectangle([r(c - 8), r(yh), r(c + 8), r(yl)], radius=r(8), fill=(150, 100, 50) if late else (255, 159, 67))
        txt(c, yh - 16, f"{tconv(x['hi'], cfg)}°", font(21, True), MUTED if late else TEXT, "mm")
        txt(c, yl + 16, f"{tconv(x['lo'], cfg)}°", font(18), MUTED, "mm")
        wet = x["rain"] > 0.05
        h = max(2, x["rain"] / rmax * 44)
        d.rounded_rectangle([r(c - 12), r(342 - h), r(c + 12), r(342)], radius=r(4), fill=RAINBLUE if wet else (70, 75, 88))
        txt(c, 358, f"{x['rain']:.1f}" if wet else "–", font(15), MUTED, "mm")
        h = max(2, x["sun"] / 12 * 30)
        d.rounded_rectangle([r(c - 12), r(398 - h), r(c + 12), r(398)], radius=r(4), fill=SUN if x["sun"] > 0.5 else (70, 75, 88))
        txt(c, 414, f"{x['sun']:.0f}h", font(15), MUTED, "mm")
    hot = max(days, key=lambda x: x["hi"])
    stats = (("RAIN THIS WEEK", f"{sum(x['rain'] for x in days):.1f} mm"),
             ("SUNNY DAYS", f"{sum(1 for x in days if x['sun'] >= 6)} of {n}"),
             ("HOTTEST", f"{tconv(hot['hi'], cfg)}°  {dt.date.fromisoformat(hot['date']).strftime('%a')}"),
             ("WINDIEST", f"{max(x['wind'] for x in days):.0f} km/h"))
    step = (dw - 40 - 80) / 4
    for i, (label, val) in enumerate(stats):
        txt(50 + i * step, 430, label, font(12, True), accent)
        txt(50 + i * step, 447, val, font(18, True), TEXT)
    return finish(img, k, size)


def render_network(now, cfg, k=1.0, size=None):
    """Internet, gateway and every tracked device with an up/down history strip."""
    img, d, r, box, txt, accent = kit(cfg, k)
    devs, inet = NET["devices"], NET["inet"]
    up = sum(1 for x in devs if x["up"])
    deck_header(txt, cfg, now, "Network", f"{up} of {len(devs)} devices online" if devs else "Internet and devices")
    dot = lambda x, y, ok, rad=7: d.ellipse([r(x - rad), r(y - rad), r(x + rad), r(y + rad)], fill=GREEN if ok else RED)
    box(28, 100, 236, 222)
    txt(48, 124, "INTERNET", font(13, True), MUTED)
    if inet["up"] is None:
        txt(48, 162, "Checking…", font(26, True), MUTED)
    else:
        dot(55, 162, inet["up"])
        txt(72, 162, "Online" if inet["up"] else "Offline", font(28, True), TEXT)
        dns = "" if NET["dns"] is None else "  ·  DNS ok" if NET["dns"] else "  ·  DNS down"
        txt(48, 198, (f"{inet['ms']} ms" if inet["up"] else "No reply") + dns, font(14), MUTED)
    box(28, 234, 236, 346)
    txt(48, 258, "GATEWAY", font(13, True), MUTED)
    gw = NET["gw"]
    if gw["ip"]:
        dot(55, 296, gw["up"])
        txt(72, 296, gw["ip"], font(22, True), TEXT)
        txt(48, 330, f"{gw['ms']} ms" if gw["up"] else "No reply", font(14), MUTED)
    else:
        txt(48, 296, "Unknown", font(22, True), MUTED)
    box(28, 358, 236, 452)
    if devs:
        txt(48, 394, f"{up}/{len(devs)}", font(40, True), GREEN if up == len(devs) else RED)
        txt(48, 428, "devices online", font(14), MUTED)
    else:
        txt(48, 396, "No devices yet", font(20, True), MUTED)
        txt(48, 424, "Add some in the web page", font(13), DIM)
    box(252, 100, 692, 452)
    rows = sorted(devs, key=lambda x: (x["up"], x["name"].lower()))  # problems first
    shown = rows if len(rows) <= 8 else rows[:7]
    for i, x in enumerate(shown):
        y = 112 + i * 42
        dot(272, y + 20, x["up"], 6)
        txt(290, y + 14, fit(x["name"], font(19, True), 175), font(19, True), TEXT)
        txt(290, y + 33, x["host"], font(12), MUTED)
        for j, ms in enumerate(x["hist"][-24:]):
            d.rounded_rectangle([r(480 + j * 5), r(y + 12), r(483 + j * 5), r(y + 28)], radius=r(1), fill=GREEN if ms is not None else RED)
        txt(676, y + 20, f"{x['ms']} ms" if x["up"] else "offline", font(17, True), TEXT if x["up"] else RED, "rm")
    if len(rows) > 8:
        txt(290, 112 + 7 * 42 + 20, f"+{len(rows) - 7} more", font(16), MUTED)
    if not devs:
        txt(472, 276, "No devices tracked yet", font(22, True), MUTED, "mm")
    return finish(img, k)


# airplane outline, nose up, unit size; rotated by the track and scaled when drawn
PLANE = ((0, -1), (.13, -.72), (.13, -.28), (1, .18), (1, .34), (.13, .12), (.1, .66), (.42, .86), (.42, 1),
         (0, .9), (-.42, 1), (-.42, .86), (-.1, .66), (-.13, .12), (-1, .34), (-1, .18), (-.13, -.28), (-.13, -.72))


def render_planes(now, cfg, k=1.0, size=None):
    """Full-screen map of Kuwait with every aircraft in range; the numbers sit on a glass panel over it."""
    img, d, r, box, txt, accent = kit(cfg, k, size)
    dw, dh = size or (W, H)
    ac, rad = PL["ac"], cfg["planes"]["radius"]
    st = plane_stats(ac)
    bg = map_bg(*img.size)
    if bg:
        img.paste(bg)
    left, top, vw, vh = map_view(dw / dh)
    P = lambda lon, lat: ((merc(lon, lat)[0] - left) / vw * img.width, (merc(lon, lat)[1] - top) / vh * img.height)
    for name, lon, lat in AREAS:
        x, y = P(lon, lat)
        txt(x / gfx.S, y / gfx.S, " ".join(name), font(14, True), (150, 154, 164), "mm", halo=True)
    for name, lon, lat, dx, dy in CITIES:
        x, y = P(lon, lat)
        d.ellipse([x - 2.5 * gfx.S, y - 2.5 * gfx.S, x + 2.5 * gfx.S, y + 2.5 * gfx.S], fill=(205, 208, 216))
        txt(x / gfx.S + dx, y / gfx.S + dy, name, font(12), (215, 218, 226), "lm" if dx > 0 else "rm", halo=True)
    x, y = P(KW[1], KW[0])
    d.ellipse([x - 5 * gfx.S, y - 5 * gfx.S, x + 5 * gfx.S, y + 5 * gfx.S], fill=accent, outline=(255, 255, 255), width=max(1, int(1.5 * gfx.S)))
    txt(x / gfx.S + 9, y / gfx.S + 9, "KWI", font(12, True), TEXT, "lm", halo=True)
    near = sorted((a for a in ac if a["dst"] is not None and not a["ground"]), key=lambda a: a["dst"])[:5]
    for a in ac:
        x, y = P(a["lon"], a["lat"])
        if not (0 <= x <= img.width and 0 <= y <= img.height):
            continue
        if a["ground"]:
            d.ellipse([x - 2 * gfx.S, y - 2 * gfx.S, x + 2 * gfx.S, y + 2 * gfx.S], fill=(150, 154, 162))
            continue
        t = math.radians(a["track"] or 0)
        c, s = math.cos(t), math.sin(t)
        d.polygon([(x + (px * c - py * s) * 11 * gfx.S, y + (px * s + py * c) * 11 * gfx.S) for px, py in PLANE],
                  fill=(255, 204, 0), outline=(40, 30, 0))
        if a in near:
            txt(x / gfx.S + 14, y / gfx.S - 10, a["call"], font(12, True), TEXT, "lm", halo=True)
    if not bg:
        txt(dw / 2, dh / 2 + 60, "Downloading the map…", font(16), MUTED, "mm")
    txt(16, 361, "© Esri  © OpenStreetMap contributors", font(10), (175, 179, 187), "lm", halo=True)
    map_header(img, d, r, txt, cfg, now, dw, "Aircraft", f"Within {rad} nm of Kuwait")
    glass(img, d, r, 24, 372, dw - 24, 464)  # slim bar along the bottom: keeps the whole map visible
    if not PL["ts"]:
        txt(dw / 2, 418, "Waiting for aircraft data…" if not PL["err"] else "Aircraft feed unreachable", font(18, True), MUTED, "mm")
        return finish(img, k, size)
    txt(44, 392, "IN THE AIR", font(12, True), accent)
    txt(44, 428, str(st["air"]), font(48, True), TEXT)
    nx = 44 + font(48, True).getlength(str(st["air"])) / gfx.S + 14
    txt(nx, 420, "aircraft", font(15), TEXT)
    txt(nx, 440, f"{st['ground']} on ground", font(13), MUTED)
    fmt = {"highest": lambda a: f"{a['alt']:,} ft", "fastest": lambda a: f"{a['gs']:.0f} kt", "nearest": lambda a: f"{a['dst']:.0f} nm"}
    x0 = max(dw * 0.40, nx + 110)
    col = (dw - 24 - 20 - x0) / 3
    for i, key in enumerate(("highest", "fastest", "nearest")):
        a, x = st[key], x0 + i * col
        txt(x, 394, {"highest": "HIGHEST", "fastest": "FASTEST", "nearest": "CLOSEST"}[key], font(11, True), DIM)
        txt(x, 420, fmt[key](a) if a else "–", font(22, True), TEXT)
        if a:
            txt(x, 444, a["call"], font(13), MUTED)
    txt(dw - 44, 454, f"updated {int(time.time() - PL['ts'])} s ago · adsb.lol", font(10), DIM, "rm")
    return finish(img, k, size)
