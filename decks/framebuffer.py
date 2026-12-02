"""Writing frames to /dev/fb0, transitions between frames, and stopping the text console."""

import os
import random
import time

from PIL import Image

from .config import FB
from .gfx import H, W


def fb_geometry():
    g = "/sys/class/graphics/fb0/"
    try:
        fw, fh = map(int, open(g + "virtual_size").read().strip().split(","))
        return fw, fh, int(open(g + "stride").read())
    except (OSError, ValueError):
        return W, H, W * 4


def to_bytes(canvas, stride):
    # shortcut: assumes 32-bit BGRA framebuffer (config.txt sets framebuffer_depth=32)
    return canvas.convert("RGBA").tobytes("raw", "BGRA", stride, 1)


def blit(frame):
    with open(FB, "r+b") as f:
        f.write(frame)


def mix(a, b, t, kind, black):
    """Frame at progress t (0..1) of a transition from image a to image b."""
    w, h = a.size
    # integer mask compositing is ~40% faster than Image.blend on a Pi 2B
    blend = lambda p, q, f: Image.composite(q, p, Image.new("L", p.size, int(f * 255)))
    if kind == "fade":
        return blend(a, b, t)
    if kind == "fade_black":
        return blend(a, black, t * 2) if t < 0.5 else blend(black, b, t * 2 - 1)
    x = int(w * t)
    if kind == "slide":  # new picture pushes the old one out to the left
        out = Image.new("RGB", (w, h))
        out.paste(a, (-x, 0))
        out.paste(b, (w - x, 0))
        return out
    out = a.copy()  # wipe: new picture revealed from the left
    if x > 0:
        out.paste(b.crop((0, 0, x, h)), (0, 0))
    return out


def transition(a, b, cfg, stride):
    """Animate a -> b for transition_ms. Progress follows the clock, so a slow Pi drops frames, not time."""
    kind = cfg["transition"]
    if kind == "random":
        kind = random.choice(("fade", "fade_black", "slide", "wipe"))
    if a.size != b.size:
        return
    black, dur, t0 = Image.new("RGB", a.size), cfg["transition_ms"] / 1000, time.time()
    while (p := (time.time() - t0) / dur) < 1:
        e = p * p * (3 - 2 * p) if cfg["ease"] else p
        blit(to_bytes(mix(a, b, e, kind, black), stride))


def graphics_mode():
    """Stop the text console drawing over the framebuffer (kernel messages, cursor)."""
    try:
        import fcntl
        fd = os.open("/dev/tty1", os.O_RDWR)
        fcntl.ioctl(fd, 0x4B3A, 1)  # KDSETMODE, KD_GRAPHICS
        return fd  # keep open
    except OSError:
        return None
