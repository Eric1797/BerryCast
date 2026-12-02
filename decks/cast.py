"""Cast: show a message, picture or surprise on the TV for a moment, then return to the slideshow."""

import io
import os
import random
import time

from PIL import Image, ImageDraw, ImageOps

from . import gfx
from .config import BASE, isint
from .gfx import H, W, font
from .photos import photo_list
from .screens import finish, kit


CAST = {"until": 0.0, "kind": None, "text": "", "bg": "#0a84ff", "name": ""}
CAST_IMG = BASE + "/cast.jpg"
CAST_BG = ("#0a84ff", "#30d158", "#ff9f0a", "#ff375f", "#bf5af2", "#636366")

FACTS = (
    "Octopuses have three hearts.", "Honey found in ancient tombs is still good to eat.",
    "A day on Venus is longer than its year.", "Bananas are berries. Strawberries are not.",
    "Sharks are older than trees.", "Hot water can freeze faster than cold water. Scientists still argue why.",
    "The name Kuwait comes from the Arabic word for a small fort near water.", "Your stomach lining replaces itself every few days.",
    "A group of flamingos is called a flamboyance.", "Lightning is five times hotter than the surface of the Sun.",
    "There are more stars in the universe than grains of sand on Earth.", "Wombats make cube-shaped droppings.",
    "Sound travels about four times faster in water than in air.", "A cloud can weigh as much as a hundred elephants.",
    "Cats can rotate their ears 180 degrees.", "The shortest war in history lasted about 40 minutes.",
    "Sea otters hold hands while they sleep so they don't drift apart.", "Dolphins give each other names.",
    "A jiffy is a real unit of time: one hundredth of a second.", "Hummingbirds can fly backwards.",
    "The Moon is drifting away from Earth by about 4 cm every year.", "Crows can recognise human faces.",
    "Time for a stretch. Your future self says thanks.", "Drink some water. Seriously.",
    "Small steps still count as steps.", "Done is better than perfect.",
    "Today's tasks are smaller than they look.", "Take three slow breaths.",
    "Look out of a window for twenty seconds.", "Great things are built one boring day at a time.")


CASTPI_READY = "/run/castpi.ready"  # written by the castpi YouTube receiver once it can take casts


def castpi_ready():
    return os.path.exists(CASTPI_READY)


def cast_badge(canvas):
    """Small cast icon in the top-right corner: this TV can be picked in YouTube's cast menu."""
    s = max(28, canvas.width // 40)  # icon size, px
    u = s / 24  # the icon is drawn on a 24-unit grid
    icon = Image.new("RGBA", (s, s))
    d = ImageDraw.Draw(icon)
    w = max(2, round(2 * u))
    d.rounded_rectangle((2 * u, 4 * u, 22 * u, 20 * u), radius=2 * u, outline="white", width=w)
    d.rectangle((0, 12 * u, 10 * u, s), fill=(0, 0, 0, 0))  # open the bottom-left corner for the waves
    o = (2 * u, 20 * u)  # waves radiate from the bottom-left corner
    for r in (5, 9):
        d.arc((o[0] - r * u, o[1] - r * u, o[0] + r * u, o[1] + r * u), 270, 360, fill="white", width=w)
    d.pieslice((o[0] - 2.5 * u, o[1] - 2.5 * u, o[0] + 2.5 * u, o[1] + 2.5 * u), 270, 360, fill="white")
    pad = s // 3
    disc = Image.new("RGBA", (s + 2 * pad,) * 2)
    ImageDraw.Draw(disc).ellipse((0, 0, disc.width - 1, disc.height - 1), fill=(0, 0, 0, 110))
    disc.alpha_composite(icon, (pad, pad))
    out = canvas.convert("RGBA")
    out.alpha_composite(disc, (canvas.width - disc.width - s // 2, s // 2))
    return out.convert(canvas.mode)


def cast_active():
    return CAST["until"] > time.time()


def start_cast(kind, secs, **kw):
    if not isint(secs, 3, 600):
        raise ValueError("seconds")
    CAST.update(kind=kind, until=time.time() + secs, **kw)


def cast_text(text, bg, secs):
    text = str(text).strip()
    if not 1 <= len(text) <= 200 or bg not in CAST_BG:
        raise ValueError("bad message")
    start_cast("text", secs, text=text, bg=bg)


def cast_random(secs):
    photos, roll = photo_list(), random.random()
    if photos and roll < 0.25:
        start_cast("photo", secs, name=random.choice(photos))
    elif roll < 0.4:
        text = random.choice((f"Dice roll: {random.randint(1, 6)}", "Coin flip: " + random.choice(("Heads", "Tails")),
                              f"Lucky number: {random.randint(1, 99)}"))
        start_cast("text", secs, text=text, bg=random.choice(CAST_BG))
    else:
        start_cast("text", secs, text=random.choice(FACTS), bg=random.choice(CAST_BG))


def cast_image(raw, secs):
    if not isint(secs, 3, 600):
        raise ValueError("seconds")
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert("RGB")  # raises on non-images
    im.thumbnail((1920, 1080))
    os.makedirs(BASE, exist_ok=True)
    im.save(CAST_IMG, "JPEG", quality=88)
    start_cast("image", secs)


def wrap_text(text, f, maxw):
    lines, line = [], ""
    for word in text.split():
        t = (line + " " + word).strip()
        if line and f.getlength(t) > maxw:
            lines.append(line)
            line = word
        else:
            line = t
    return lines + [line] if line else lines


def render_cast(now, cfg, k=1.0, size=None):
    """A message on a colour gradient, as large as it fits."""
    img, d, r, box, txt, accent = kit(cfg, k, size)
    dw, dh = size or (W, H)
    c = tuple(int(CAST["bg"][i:i + 2], 16) for i in (1, 3, 5))
    dark, light = (Image.new("RGB", img.size, tuple(int(v * m) for v in c)) for m in (0.22, 0.75))
    img.paste(Image.composite(light, dark, Image.linear_gradient("L").resize(img.size)))  # light at the bottom
    for fs in range(120, 23, -4):
        f = font(fs, True)
        lines = wrap_text(CAST["text"], f, (dw - 120) * gfx.S)
        if len(lines) * fs * 1.22 <= dh - 110 and all(f.getlength(x) <= (dw - 120) * gfx.S for x in lines):
            break
    y0 = dh / 2 - len(lines) * fs * 1.22 / 2 + fs * 0.61
    for i, line in enumerate(lines):
        txt(dw / 2, y0 + i * fs * 1.22, line, f, (255, 255, 255), "mm")
    return finish(img, k, size)
