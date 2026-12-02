"""Paths, shared runtime state, default settings and their validation, and the settings file."""

import json
import os
import re
import threading


BASE = os.environ.get("TB_DIR", "/opt/taskboard")
DATA, CONF, PHOTOS, META = BASE + "/tasks.json", BASE + "/config.json", BASE + "/photos", BASE + "/photos.json"
UI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ui.html")
FB = os.environ.get("TB_FB", "/dev/fb0")
LOCK = threading.Lock()
RENDER_LOCK = threading.Lock()  # every renderer shares the global S, so only one may run at a time
PREVIEW = {"img": None, "scene": "board"}
CTRL = {"shift": 0.0, "hold": None, "cmd": None, "wake_until": 0.0}  # set by the web UI, read by the main loop
PHOTO_RE = re.compile(r"[0-9a-f]{11,16}\.jpg")

DEFAULTS = {
    "mode": "alternate", "photo_secs": 12, "shuffle": False,
    # decks: show it, after every N photos (0 = once per round), for this many seconds
    "decks": {
        "board": {"show": True, "every": 2, "secs": 20},
        "weather": {"show": True, "every": 4, "secs": 15},
        "network": {"show": False, "every": 4, "secs": 12},
        "planes": {"show": False, "every": 4, "secs": 15},
    },
    "planes": {"radius": 100},
    "transition": "fade", "transition_ms": 800, "ease": True,
    "photo_fit": "fit", "photo_bg": "blur", "photo_brightness": 100,
    "photo_clock": True, "clock_pos": "bl", "clock_size": 100, "clock_date": False, "clock24": False,
    "show_done": True, "accent": "#4f8cff", "ui_bg": "",
    "night": {"enabled": False, "from": "22:00", "to": "06:00", "level": 35},
    "standby": {"enabled": False, "by_time": True, "from": "00:00", "to": "06:00", "with_tv": True, "hdmi_off": True},
    "weather": {"enabled": True, "city": "Kuwait City", "lat": 29.3759, "lon": 47.9774, "units": "c", "on_photos": False},
    "tv": {"schedule": False, "on": "07:00", "off": "23:00", "days": [0, 1, 2, 3, 4, 5, 6],
           "on_at_boot": True, "off_at_shutdown": True},
}

HHMM = re.compile(r"([01]\d|2[0-3]):[0-5]\d")
isint = lambda v, lo, hi: type(v) is int and lo <= v <= hi
isbool = lambda v: type(v) is bool
isnum = lambda v, lo, hi: type(v) in (int, float) and lo <= v <= hi
oneof = lambda *o: lambda v: isinstance(v, str) and v in o
hhmm = lambda v: isinstance(v, str) and bool(HHMM.fullmatch(v))

CHECKS = {
    "mode": oneof("board", "alternate", "photos"), "shuffle": isbool,
    "photo_secs": lambda v: isint(v, 3, 600), "show": isbool, "every": lambda v: isint(v, 0, 20),
    "secs": lambda v: isint(v, 5, 300), "radius": lambda v: isint(v, 25, 250),
    "transition": oneof("none", "fade", "fade_black", "slide", "wipe", "random"),
    "transition_ms": lambda v: isint(v, 100, 3000), "ease": isbool,
    "photo_fit": oneof("fit", "fill"), "photo_bg": oneof("blur", "black"),
    "photo_brightness": lambda v: isint(v, 50, 150),
    "photo_clock": isbool, "clock_pos": oneof("bl", "br", "tl", "tr"),
    "clock_size": lambda v: isint(v, 50, 200), "clock_date": isbool, "clock24": isbool,
    "show_done": isbool, "ui_bg": lambda v: isinstance(v, str) and (v == "" or bool(PHOTO_RE.fullmatch(v))),
    "accent": lambda v: isinstance(v, str) and bool(re.fullmatch(r"#[0-9a-f]{6}", v)),
    "enabled": isbool, "from": hhmm, "to": hhmm, "level": lambda v: isint(v, 5, 100),
    "city": lambda v: isinstance(v, str) and 1 <= len(v) <= 60 and v.isprintable(),
    "lat": lambda v: isnum(v, -90, 90), "lon": lambda v: isnum(v, -180, 180),
    "units": oneof("c", "f"), "on_photos": isbool, "with_tv": isbool, "hdmi_off": isbool, "by_time": isbool,
    "schedule": isbool, "on": hhmm, "off": hhmm, "on_at_boot": isbool, "off_at_shutdown": isbool,
    "days": lambda v: isinstance(v, list) and all(isint(d, 0, 6) for d in v) and len(set(v)) == len(v),
}


def merge(base, new):
    return {k: merge(v, new.get(k) or {}) if isinstance(v, dict) else new.get(k, v) for k, v in base.items()}


def load_cfg():
    try:
        with open(CONF) as f:
            return merge(DEFAULTS, json.load(f))
    except (OSError, ValueError, AttributeError):
        return merge(DEFAULTS, {})


def set_checked(d, k, v):
    if k not in d or isinstance(d[k], dict) or not CHECKS[k](v):
        raise ValueError("bad setting " + str(k))
    d[k] = v


def write_json(path, data):
    os.makedirs(BASE, exist_ok=True)
    with open(path + ".tmp", "w") as f:
        json.dump(data, f)
    os.replace(path + ".tmp", path)


def apply_patch(d, patch):
    for k, v in patch.items():
        if isinstance(d.get(k), dict):
            if not isinstance(v, dict):
                raise ValueError("bad setting " + str(k))
            apply_patch(d[k], v)
        else:
            set_checked(d, k, v)


def update_cfg(patch):
    cfg = load_cfg()
    apply_patch(cfg, patch)
    write_json(CONF, cfg)


def night_active(now, night):
    if not night["enabled"]:
        return False
    t, a, b = now.strftime("%H:%M"), night["from"], night["to"]
    return a <= t < b if a <= b else t >= a or t < b


def mtime(p):
    try:
        return os.path.getmtime(p)
    except OSError:
        return 0
