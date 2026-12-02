"""The task-board scene and the photo scene (clock and weather overlay on a picture)."""

import datetime as dt

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps

from . import gfx
from .gfx import BG, CARD, DIM, GREEN, H, MUTED, RED, TEXT, W, draw_icon, fit, fmt_time, font, kind_of, tconv
from .tasks import order


def render(tasks, now, cfg, k=1.0, wx=None):
    """Task board at k x design size (k=1 -> 720x480), supersampled for smooth edges."""
    gfx.S = k * (2 if k <= 1.2 else 1)  # supersample only small canvases: on the TV it costs 4x the time for little gain
    accent = tuple(int(cfg["accent"][i:i + 2], 16) for i in (1, 3, 5))
    if not cfg["show_done"]:
        tasks = [t for t in tasks if not t["done"]]
    img = Image.new("RGB", (int(W * gfx.S), int(H * gfx.S)), BG)
    d = ImageDraw.Draw(img)
    r = lambda v: int(v * gfx.S)

    def box(x0, y0, x1, y1):
        d.rounded_rectangle([r(x0), r(y0), r(x1), r(y1)], radius=r(16), fill=CARD)

    def txt(x, y, s, f, c, a="lm"):
        d.text((r(x), r(y)), s, font=f, fill=c, anchor=a)

    big, ampm = fmt_time(now, cfg)
    txt(30, 96, big, font(84, True), TEXT, "ls")
    end = 30 + font(84, True).getlength(big) / gfx.S
    if ampm:
        txt(end + 10, 96, ampm, font(26, True), MUTED, "ls")
        end += 10 + font(26, True).getlength(ampm) / gfx.S
    wd, dl = now.strftime("%A"), f"{now.strftime('%B')} {now.day}"
    txt(692, 62, wd, font(34, True), TEXT, "rs")
    txt(692, 96, dl, font(24), MUTED, "rs")
    today = now.date().isoformat()

    if wx:  # weather block between the clock and the date; the hi/lo line is dropped if it does not fit
        room = 692 - max(font(34, True).getlength(wd), font(24).getlength(dl)) / gfx.S - 14 - (end + 26)
        temp = f"{tconv(wx['temp'], cfg)}°"
        td = next((x for x in wx["days"] if x["date"] == today), None)
        hl = f"H {tconv(td['hi'], cfg)}°  L {tconv(td['lo'], cfg)}°" if td else ""
        if 58 + max(font(40, True).getlength(temp), font(15).getlength(hl)) / gfx.S > room:
            hl = ""
        if 58 + font(40, True).getlength(temp) / gfx.S <= room:
            x0 = end + 26
            draw_icon(d, gfx.S, x0 + 24, 62, 52, kind_of(wx["code"]), wx["day"], BG)
            txt(x0 + 58, 56 if hl else 62, temp, font(40, True), TEXT)
            if hl:
                txt(x0 + 58, 90, hl, font(15), MUTED)

    box(28, 116, 444, 452)
    rows = order([t for t in tasks if t["date"] == today or (t["date"] < today and not t["done"])])
    left = sum(1 for t in rows if not t["done"])
    txt(50, 142, "TODAY", font(16, True), accent)
    txt(422, 142, f"{left} left" if rows else "", font(16), MUTED, "rm")
    if not rows:
        txt(236, 300, "Nothing planned.", font(26, True), MUTED, "mm")
        txt(236, 334, "Enjoy your day.", font(20), DIM, "mm")
    maxrows = 6
    shown = rows if len(rows) <= maxrows else rows[: maxrows - 1]
    for i, t in enumerate(shown):
        cy = 188 + i * 44
        late = t["date"] < today
        cx = 62
        if t["done"]:
            d.ellipse([r(cx - 11), r(cy - 11), r(cx + 11), r(cy + 11)], fill=GREEN)
            d.line([(r(cx - 5), r(cy)), (r(cx - 1), r(cy + 4)), (r(cx + 6), r(cy - 4))],
                   fill=BG, width=r(2.6), joint="curve")
        else:
            d.ellipse([r(cx - 11), r(cy - 11), r(cx + 11), r(cy + 11)],
                      outline=RED if late else MUTED, width=r(2))
        room = 424 - 86
        if late and not t["done"]:
            lab = dt.date.fromisoformat(t["date"]).strftime("%b ") + str(int(t["date"][8:]))
            txt(424, cy, lab, font(15), RED, "rm")
            room -= 70
        txt(86, cy, fit(t["text"], font(24), room), font(24), MUTED if t["done"] else TEXT)
    if len(rows) > maxrows:
        txt(86, 188 + (maxrows - 1) * 44, f"+{len(rows) - maxrows + 1} more", font(20), MUTED)

    for i in range(1, 4):
        day = now.date() + dt.timedelta(days=i)
        y0 = 116 + (i - 1) * 115
        box(460, y0, 692, y0 + 105)
        wk, dd = day.strftime("%a").upper(), f"{day.strftime('%b')} {day.day}"
        txt(480, y0 + 24, wk, font(16, True), accent)
        fc = next((x for x in (wx or {"days": []})["days"] if x["date"] == day.isoformat()), None)
        if fc:  # date moves next to the weekday, forecast takes the right side
            txt(480 + font(16, True).getlength(wk) / gfx.S + 8, y0 + 24, dd, font(14), MUTED)
            hl = f"{tconv(fc['hi'], cfg)}°/{tconv(fc['lo'], cfg)}°"
            txt(672, y0 + 24, hl, font(15, True), TEXT, "rm")
            draw_icon(d, gfx.S, 672 - font(15, True).getlength(hl) / gfx.S - 20, y0 + 24, 26, kind_of(fc["code"]), 1, CARD)
        else:
            txt(672, y0 + 24, dd, font(16), MUTED, "rm")
        ts = order([t for t in tasks if t["date"] == day.isoformat()])
        if not ts:
            txt(480, y0 + 62, "Free", font(18), DIM)
        for j, t in enumerate(ts[:2 if len(ts) <= 2 else 1]):
            txt(480, y0 + 54 + j * 26, fit(t["text"], font(18), 190), font(18), TEXT)
        if len(ts) > 2:
            txt(480, y0 + 80, f"+{len(ts) - 1} more", font(16), MUTED)

    return img.resize((int(W * k), int(H * k)), Image.LANCZOS)


def render_photo(path, fw, fh, cfg, now, wx=None):
    """Full-screen photo. 'fit' keeps the whole picture on a blurred (or black) background, 'fill' crops."""
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    if cfg["photo_fit"] == "fill":
        canvas = ImageOps.fit(im, (fw, fh), Image.LANCZOS)
    else:
        if cfg["photo_bg"] == "blur":
            bg = ImageOps.fit(im, (max(fw // 16, 1), max(fh // 16, 1))).filter(ImageFilter.GaussianBlur(2))
            bg = Image.blend(bg.resize((fw, fh), Image.BILINEAR), Image.new("RGB", (fw, fh), BG), 0.45)
        else:
            bg = Image.new("RGB", (fw, fh), (0, 0, 0))
        fg = ImageOps.contain(im, (fw, fh), Image.LANCZOS)
        bg.paste(fg, ((fw - fg.width) // 2, (fh - fg.height) // 2))
        canvas = bg
    if cfg["photo_brightness"] != 100:
        canvas = ImageEnhance.Brightness(canvas).enhance(cfg["photo_brightness"] / 100)
    if cfg["photo_clock"]:
        base = fh / 480
        gfx.S = base * cfg["clock_size"] / 100
        f = font(30, True)
        label = " ".join(x for x in fmt_time(now, cfg) if x)
        if cfg["clock_date"]:
            label += f"  \u00b7  {now.strftime('%a %b')} {now.day}"
        ov = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(ov)
        l, t, rr, b = d.textbbox((0, 0), label, font=f)
        th, pad = b - t, int(14 * gfx.S)
        show_wx = bool(wx) and cfg["weather"]["on_photos"]
        wtxt = f"{tconv(wx['temp'], cfg)}°" if show_wx else ""
        isz, gap = int(th * 1.5), int(18 * gfx.S)
        extra = gap + isz + int(6 * gfx.S) + int(d.textlength(wtxt, font=f)) if show_wx else 0
        pw, ph, m = (rr - l) + extra + 2 * pad, max(th, isz if show_wx else 0) + 2 * pad, int(28 * base)
        x = m if cfg["clock_pos"][1] == "l" else fw - m - pw
        y = m if cfg["clock_pos"][0] == "t" else fh - m - ph
        d.rounded_rectangle([x, y, x + pw, y + ph], radius=int(14 * gfx.S), fill=(0, 0, 0, 150))
        d.text((x + pad - l, y + (ph - th) // 2 - t), label, font=f, fill=TEXT)
        if show_wx:
            ix = x + pad + (rr - l) + gap
            draw_icon(d, 1, ix + isz / 2, y + ph / 2, isz, kind_of(wx["code"]), wx["day"], (0, 0, 0, 150))
            d.text((ix + isz + int(6 * gfx.S), y + ph / 2), wtxt, font=f, fill=TEXT, anchor="lm")
        canvas = Image.alpha_composite(canvas.convert("RGBA"), ov).convert("RGB")
    return canvas
